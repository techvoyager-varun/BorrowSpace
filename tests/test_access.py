"""Save a working copy without changing the session's recovery data."""

import os
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QLabel, QPushButton

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal
from borrowspace.views import MoveTable
from borrowspace.window import Window

DATA = (b"first recording", b"second recording")
INVALID = (ValueError, OSError)


def snapshot(root):
    return {
        p: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
        for p in root.rglob("*")
        if p.is_file()
    }


@dataclass
class Access:
    app: engine.Engine
    originals: list[Path]
    parked: list[Path]
    spare: Path
    output: Path
    volumes: dict[Path, storage.Volume]

    @contextmanager
    def unchanged(self):
        db = self.app.db
        before = db.get(), db.history(), snapshot(self.spare)
        yield
        assert (db.get(), db.history(), snapshot(self.spare)) == before
        assert not any(p.exists() for p in self.originals)


@pytest.fixture
def pending(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("copy")
    pc, spare, output = (root / name for name in ("pc", "usb", "out"))
    volumes = {}
    for p in (pc, spare, output):
        p.mkdir()
        volumes[p] = storage.Volume(p, p.name, p.name, engine.RESERVE + 100, 2**32, "test")

    def identify(path):
        for base, volume in volumes.items():
            if path.is_relative_to(base):
                return volume
        raise OSError("Drive unavailable")

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda path: identify(path).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: list(volumes.values()))
    folder = pc / "media"
    originals = [folder / name / "clip.mp4" for name in ("left", "right")]
    for p, content in zip(originals, DATA, strict=True):
        p.parent.mkdir(parents=True)
        p.write_bytes(content)
    plan = engine.preview(folder, originals, [spare], volumes[pc].free + sum(map(len, DATA)))
    app = engine.Engine(Journal(root / "session.db"))
    app.start(plan)
    return Access(app, originals, [Path(m.dst) for m in plan.moves], spare, output, volumes)


@pytest.fixture
def ready(pending):
    assert pending.app.run().phase == "parked"
    return pending


def test_selected_row_is_an_independent_copy_and_restore_still_works(ready):
    events = []
    with ready.unchanged():
        result = ready.app.save_copy(1, ready.output, progress=events.append)
        assert result == ready.output / "clip.mp4"
        assert result.read_bytes() == DATA[1]
        assert events
        result.write_bytes(b"edited")
    reopened = engine.Engine(Journal(ready.app.db.path))
    assert reopened.run(restore=True).phase == "done"
    assert tuple(p.read_bytes() for p in ready.originals) == DATA
    assert result.read_bytes() == b"edited"
    assert not list(ready.spare.iterdir())


def test_requires_fully_parked_session(pending):
    app = pending.app
    assert app.run(cancel=lambda: True).phase == "parking"
    with pytest.raises(INVALID):
        app.save_copy(0, pending.output)
    assert app.run().phase == "parked"
    assert app.run(restore=True, cancel=lambda: True).phase == "restoring"
    with pending.unchanged(), pytest.raises(INVALID):
        app.save_copy(0, pending.output)
    assert app.run(restore=True).phase == "done"
    with pytest.raises(INVALID):
        app.save_copy(0, pending.output)
    assert not list(pending.output.iterdir())


@pytest.mark.parametrize("index", [-1, len(DATA)])
def test_rejects_invalid_row(ready, index):
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(index, ready.output)
    assert not list(ready.output.iterdir())


def test_rejects_reserved_and_unavailable_destinations(ready):
    reserved = ready.output / "BorrowSpace-other" / "subfolder"
    staging = ready.output / ".borrowspace-staging"
    reserved.mkdir(parents=True)
    staging.mkdir()
    for directory in (
        ready.originals[0].parent,
        ready.originals[1].parent,
        ready.parked[0].parent.parent,
        reserved,
        staging,
        ready.output / "missing",
    ):
        with ready.unchanged(), pytest.raises(INVALID):
            ready.app.save_copy(0, directory)
    assert not snapshot(ready.output)


@pytest.mark.parametrize("existing", [DATA[0], DATA[1]])
def test_existing_name_is_never_reused_even_if_contents_match(ready, existing):
    (ready.output / "clip.mp4").write_bytes(existing)
    before = snapshot(ready.output)
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert snapshot(ready.output) == before


def test_destination_created_during_copy_is_never_overwritten(ready, monkeypatch):
    publish = transfer.publish

    def race(staging, target):
        target.write_bytes(b"keep me")
        publish(staging, target)

    monkeypatch.setattr(transfer, "publish", race)
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert [p.read_bytes() for p in ready.output.iterdir()] == [b"keep me"]


@pytest.mark.parametrize("limit", ["free", "max_file"])
def test_insufficient_space_or_per_file_limit(ready, limit):
    disk = ready.volumes[ready.output]
    room = engine.RESERVE if limit == "free" else 0
    ready.volumes[ready.output] = replace(disk, fs="FAT32", **{limit: room + len(DATA[0]) - 1})
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert not list(ready.output.iterdir())


def test_pause_during_copy_discards_partial_and_allows_retry(ready, monkeypatch):
    monkeypatch.setattr(transfer, "CHUNK", 3)
    events = []
    with ready.unchanged(), pytest.raises(transfer.Halt):
        ready.app.save_copy(0, ready.output, cancel=lambda: bool(events), progress=events.append)
    assert events and not list(ready.output.iterdir())
    with ready.unchanged():
        assert ready.app.save_copy(0, ready.output).read_bytes() == DATA[0]


@pytest.mark.parametrize("fault", ["missing", "different disk", "corrupt"])
def test_unavailable_or_corrupt_parked_file_never_publishes(ready, fault):
    if fault == "missing":
        ready.parked[0].unlink()
    elif fault == "different disk":
        ready.volumes[ready.spare] = replace(ready.volumes[ready.spare], key="other")
    else:
        ready.parked[0].write_bytes(b"X" * len(DATA[0]))
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert not list(ready.output.iterdir())


def test_rejects_corrupt_staged_bytes_before_publication(ready, monkeypatch):
    sync = transfer.sync_file

    def corrupt(stream):
        stream.seek(0)
        stream.write(b"X" * len(DATA[0]))
        sync(stream)

    monkeypatch.setattr(transfer, "sync_file", corrupt)
    monkeypatch.setattr(transfer, "publish", lambda *_: pytest.fail("Published a corrupt copy"))
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert not list(ready.output.iterdir())


def test_detects_corruption_on_readback(ready, monkeypatch):
    publish = transfer.publish
    published = []

    def corrupt(staging, target):
        publish(staging, target)
        published.append(target)
        target.write_bytes(b"X" * len(DATA[0]))

    monkeypatch.setattr(transfer, "publish", corrupt)
    with ready.unchanged(), pytest.raises(INVALID):
        ready.app.save_copy(0, ready.output)
    assert published == [ready.output / "clip.mp4"]


@pytest.mark.parametrize("cancel", [False, True])
def test_save_from_sorted_table(ready, qtbot, monkeypatch, cancel):
    window = Window(ready.app.db, animate=False)
    qtbot.addWidget(window)
    warnings = []
    window.warn = warnings.append
    window.show()

    def button(caption):
        return next(b for b in window.current.findChildren(QPushButton) if b.text() == caption)

    table = window.current.findChild(MoveTable)
    save = button("Save a copy")
    assert not save.isEnabled()
    table.sortByColumn(0, Qt.DescendingOrder)
    table.selectRow(0)
    assert next(table.selected_files()).src == str(ready.originals[1])
    assert save.isEnabled()
    qtbot.keyClick(table, Qt.Key_A, Qt.ControlModifier)
    assert len(table.selectionModel().selectedRows()) == 2
    assert not save.isEnabled()
    table.clearSelection()
    table.selectRow(0)
    assert save.isEnabled()

    folders = iter(["", str(ready.output)])
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: next(folders))
    save.click()  # Dismissing the folder picker leaves the selection intact.
    assert not window.busy and save.isEnabled() and not list(ready.output.iterdir())
    if cancel:
        # Hold the worker until the cancel click to avoid racing a tiny file.
        release = Event()
        copy = window.engine.save_copy

        def wait_for_cancel(*args, **kwargs):
            assert release.wait(10)
            return copy(*args, **kwargs)

        monkeypatch.setattr(window.engine, "save_copy", wait_for_cancel)

    with ready.unchanged():
        save.click()
        if cancel:
            try:
                button("Cancel copy").click()
            finally:
                release.set()
        qtbot.waitUntil(lambda: not window.busy, timeout=15000)
        assert not warnings and window.nav.isEnabled()
        assert button("Restore files").isEnabled()
        if cancel:
            assert not list(ready.output.iterdir())
        else:
            target = ready.output / "clip.mp4"
            assert target.read_bytes() == DATA[1]
            assert any(str(target) in w.text() for w in window.current.findChildren(QLabel))
