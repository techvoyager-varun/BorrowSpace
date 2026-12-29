"""Exercise real Qt buttons, the worker thread and the local recovery journal together."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QPushButton

from borrowspace import storage
from borrowspace.engine import RESERVE
from borrowspace.journal import Journal
from borrowspace.views import MoveTable
from borrowspace.window import Window


@pytest.fixture
def desktop(tmp_path, qtbot, monkeypatch):
    roots = [tmp_path / key for key in ("laptop", "first", "second")]
    for root in roots:
        root.mkdir()
    volumes = [storage.Volume(p, p.name, p.name, RESERVE + 800_000, 10**11, "test") for p in roots]
    monkeypatch.setattr(
        storage, "volume", lambda p: next(v for v in volumes if p.is_relative_to(v.root))
    )
    monkeypatch.setattr(storage, "list_volumes", lambda: volumes)
    monkeypatch.setattr(storage, "volume_key", lambda p: storage.volume(p).key)
    window = Window(Journal(tmp_path / "test.db"), animate=False)
    qtbot.addWidget(window)
    window.warnings = []
    window.warn = lambda msg: window.warnings.append(str(msg))
    window.show()
    return window, roots[0]


def press(w, caption):
    b = next(btn for btn in w.current.findChildren(QPushButton) if btn.text() == caption)
    assert b.isEnabled()
    b.click()


def wait(w, qtbot):
    qtbot.waitUntil(lambda: not w.busy, timeout=15000)
    assert w.nav.isEnabled()
    assert not w.warnings


def test_sample_never_moves_files(desktop, qtbot):
    w, root = desktop
    press(w, "Try a sample")
    table = w.current.findChild(MoveTable)
    assert table.model().rowCount() == 6
    w.current.findChild(QLineEdit).setText("INTERVIEW")
    assert table.model().rowCount() == 1
    press(w, "Simulate move")
    wait(w, qtbot)
    press(w, "Simulate restore")
    wait(w, qtbot)
    assert not w.db.get() and not w.db.history()
    assert not list(root.iterdir())


def prepare(w, root, before_scan=lambda: None):
    folder = root / "inputs"
    folder.mkdir()
    originals = {
        folder / name: symbol * 600000
        for name, symbol in [("first clip.mp4", b"a"), ("second.mp4", b"b")]
    }
    for f, data in originals.items():
        f.write_bytes(data)
    w.set_folder(folder)
    w.target.setValue(0.001)
    assert not w.plan_button.isEnabled()
    drives = [
        w.drive_layout.itemAt(i).widget().findChild(QCheckBox)
        for i in range(w.drive_layout.count())
    ]
    assert len(drives) == 2
    for cb in drives:
        cb.setChecked(True)
    assert w.plan_button.isEnabled()
    before_scan()
    w.plan_button.click()
    return originals


def test_changed_spare_before_preview_requires_reselection(desktop, qtbot, monkeypatch):
    from dataclasses import replace

    w, root = desktop
    previous = storage.volume

    def swap():
        def volume(path):
            v = previous(path)
            return replace(v, key="another") if v.key == "first" else v

        monkeypatch.setattr(storage, "volume", volume)

    originals = prepare(w, root, swap)
    qtbot.waitUntil(lambda: not w.busy)
    assert w.warnings and "drive changed" in w.warnings[0]
    assert not w.db.get() and all(f.read_bytes() == data for f, data in originals.items())


def test_approval_filter_and_restore_across_restart(desktop, qtbot):
    w, root = desktop
    ui_threads = []
    on_result = w.review_result

    def update(result):
        ui_threads.append(QThread.currentThread())
        on_result(result)

    w.review_result = update
    originals = prepare(w, root)
    wait(w, qtbot)
    assert ui_threads == [w.thread()]
    assert all(p.read_bytes() == data for p, data in originals.items())
    accept = w.current.findChild(QCheckBox)
    go = w.current.findChild(QPushButton, "main")
    assert not go.isEnabled()
    accept.setChecked(True)
    query = w.current.findChild(QLineEdit)
    query.setText("first")
    assert not accept.isEnabled() and not go.isEnabled()
    query.clear()
    assert not go.isEnabled()
    accept.click()
    go.click()
    wait(w, qtbot)
    job = w.db.get()
    assert job.phase == "parked"
    for m in job.moves:
        assert not Path(m.src).exists()
        assert Path(m.dst).read_bytes() == originals[Path(m.src)]
    w.close()
    reopened = Window(Journal(w.db.path), animate=False)
    qtbot.addWidget(reopened)
    reopened.warnings = []
    reopened.warn = lambda msg: reopened.warnings.append(str(msg))
    reopened.show()
    press(reopened, "Restore files")
    wait(reopened, qtbot)
    assert not w.db.get()
    assert all(p.read_bytes() == data for p, data in originals.items())
    reopened.tabs[2].click()
    assert any(item.text() == "2 files" for item in reopened.current.findChildren(QLabel))


def test_reset_exclusions_if_replanning_fails(desktop, qtbot):
    w, root = desktop
    originals = prepare(w, root)
    wait(w, qtbot)
    table = w.current.findChild(MoveTable)
    table.selectRow(0)
    press(w, "Exclude selected")
    qtbot.waitUntil(lambda: not w.busy)
    assert w.warnings and w.excluded
    assert not w.db.get() and all(f.exists() for f in originals)
    press(w, "Reset exclusions")
    assert not w.excluded
