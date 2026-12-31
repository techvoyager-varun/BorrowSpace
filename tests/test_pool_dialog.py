"""Virtual drive desktop workflow with real encrypted files and synthetic volumes."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
from io import BytesIO
from threading import Event
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QLineEdit

from borrowspace import storage
from borrowspace.journal import Journal, Move, Session
from borrowspace.pool import dialog, download, mount
from borrowspace.pool.blocks import BLOCK
from borrowspace.window import Window


@pytest.fixture
def ui(qtbot, monkeypatch, tmp_path):
    root = tmp_path.resolve()
    drives = [root / "internal", root / "external"]
    for d in drives:
        d.mkdir()

    def volume(path):
        folder = next((d for d in drives if path.is_relative_to(d)), root)
        return storage.Volume(folder, folder.name, folder.name, 10**9, 10**10, "test")

    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    window = Window(Journal(root / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    errors, opened = [], []
    monkeypatch.setattr(window, "warn", lambda msg: errors.append(str(msg)))
    monkeypatch.setattr(dialog.QDesktopServices, "openUrl", lambda url: opened.append(url) or True)
    monkeypatch.setattr(dialog, "confirm", lambda *a: False)
    panel = dialog.VirtualDrive(window)
    qtbot.addWidget(panel)
    panel.show()

    def finish():
        qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
        assert not errors

    def add(index=0):
        panel.tabs.button(1).click()
        monkeypatch.setattr(
            QFileDialog, "getExistingDirectory", lambda *a, **kw: str(drives[index])
        )
        panel.limit.setValue(0.01)
        panel.add.click()
        finish()

    def store(*paths):
        panel.tabs.button(0).click()
        monkeypatch.setattr(
            QFileDialog, "getOpenFileNames", lambda *a, **kw: ([str(p) for p in paths], "")
        )
        panel.import_button.click()
        finish()

    finish()
    return SimpleNamespace(
        panel=panel,
        window=window,
        root=root,
        drives=drives,
        errors=errors,
        finish=finish,
        add=add,
        store=store,
        opened=opened,
    )


def test_split_file_browser_seek_offline_verify_save_delete(ui, monkeypatch):
    d = ui.panel
    assert d.pages.currentIndex() == 1 and d.restore.isEnabled()
    assert not d.mount_button.isEnabled() and not d.import_button.isEnabled()
    ui.add()
    ui.add(1)
    assert len(d.drives) == 2
    assert not d.restore.isEnabled() and d.mount_button.isEnabled()
    d.locations.selectRow(0)
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a, **kw: (0.004, True))
    d.change_limit.click()
    ui.finish()
    assert d.drives[0].limit == 4_000_000
    source = ui.root / "Travel notes.txt"
    data = b"x" * BLOCK + b"actual second part"
    source.write_bytes(data)
    ui.store(source)
    assert source.read_bytes() == data
    selected = d.files.selected()
    assert selected and selected.drives == selected.parts == 2
    d.locations.selectRow(0)
    assert not d.detach.isEnabled()
    d.browser.click()
    assert not ui.opened and not d.job
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    d.browser.click()
    ui.finish()
    try:
        assert not d.remove.isEnabled() and not d.mount_button.isEnabled()
        link = ui.opened[-1]
        assert link.host() == "127.0.0.1"
        with closing(HTTPConnection(link.host(), link.port(), timeout=5)) as connection:
            connection.request(
                "GET",
                link.path(QUrl.FullyEncoded),
                headers={"Range": f"bytes={BLOCK - 2}-{BLOCK + 5}"},
            )
            response = connection.getresponse()
            assert response.status == 206 and response.read() == data[BLOCK - 2 : BLOCK + 6]
    finally:
        d.stop.click()
        ui.finish()
    assert not d.bridge and d.check.isEnabled()
    d.check.click()
    ui.finish()
    assert "Verified" in d.note.text()
    export = ui.root / "export"
    export.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(export))
    d.save.click()
    ui.finish()
    assert (export / source.name).read_bytes() == data

    with monkeypatch.context() as patch:
        previous = storage.volume_key
        patch.setattr(
            storage,
            "volume_key",
            lambda p: "other" if p.is_relative_to(ui.drives[1]) else previous(p),
        )
        d.refresh()
        ui.finish()
        assert "1 offline" in d.capacity.text()
        for action in (d.mount_button, d.browser, d.folder, d.check, d.remove, d.save):
            assert not action.isEnabled()

    d.refresh()
    ui.finish()
    monkeypatch.setattr(dialog, "confirm", lambda *a: False)
    d.remove.click()
    assert not d.job and d.pool.items() == [selected]
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    d.remove.click()
    ui.finish()
    assert not d.items and source.read_bytes() == data
    d.tabs.button(1).click()
    d.locations.selectRow(0)
    d.detach.click()
    ui.finish()
    assert len(d.drives) == 1 and ui.drives[0].is_dir()


def test_busy_mount_stays_locked_and_retries_on_close(ui, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    calls = []

    class Drive:
        path = ui.root / "virtual drive"
        running = True

        def __init__(self, pool):
            assert pool is d.pool

        def start(self):
            calls.append("start")
            return self

        def close(self):
            calls.append("close")
            if calls.count("close") == 1:
                raise OSError("busy")

    monkeypatch.setattr(mount, "DriveMount", Drive)
    d.mount_button.click()
    assert not calls and not d.job
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    d.mount_button.click()
    ui.finish()
    assert d.mount and ui.opened == [QUrl.fromLocalFile(str(Drive.path))]
    assert not d.controls.isEnabled() and d.stop.text() == "Unmount"
    d.close()
    qtbot.waitUntil(lambda: d.job is None)
    assert len(ui.errors) == 1 and "disconnect" in ui.errors.pop()
    assert d.isVisible() and d.mount and not d.controls.isEnabled()
    d.close()
    ui.finish()
    assert not d.isVisible() and not d.mount
    assert calls == ["start", "close", "close"]


def test_cancel_keeps_finished_import_and_blocks_window_close(ui, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    paths = [ui.root / name for name in ("first.csv", "second.csv")]
    for path in paths:
        path.write_bytes(b"keep both originals")
    original = d.pool.store
    release = Event()

    def store(path, tick):
        if path == paths[1]:
            tick(5, 10)
            release.wait(10)
            tick(7, 10)
        return original(path, tick=tick)

    monkeypatch.setattr(d.pool, "store", store)
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", lambda *a, **kw: ([str(p) for p in paths], "")
    )
    d.tabs.button(0).click()
    d.import_button.click()
    try:
        qtbot.waitUntil(lambda: "2 of 2" in d.note.text() and d.bar.value() == 500)
        d.close()
        assert d.isVisible() and not d.stop.isEnabled() and d.job.stop.is_set()
    finally:
        release.set()
        ui.finish()
    assert d.note.text().startswith("Stopped")
    assert [f.name for f in d.items] == ["first.csv"]
    assert all(p.read_bytes() == b"keep both originals" for p in paths)
    assert not d.browser.isEnabled() and d.folder.isEnabled()


def test_download_uses_typed_name_and_redacts_private_links(ui, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    d.tabs.button(0).click()
    private = "https://example.org/asset?q=private-parameter"
    data = b"data supplied directly"
    seen = []

    def fill(form):
        assert form.link.echoMode() == QLineEdit.Password
        form.filename.setText("meeting.txt")
        for bad in (
            "https://me:pw@example.org/file",
            "http://example.org/file",
            "file:///tmp/name",
        ):
            form.link.setText(bad)
            assert not form.submit.isEnabled()
        form.link.setText(private)
        assert form.submit.isEnabled() and form.host.text() == "Request to example.org"
        return dialog.QDialog.Accepted

    @contextmanager
    def request(url):
        seen.append(url)
        if len(seen) == 1:
            raise OSError(url)
        yield SimpleNamespace(read=BytesIO(data).read, size=len(data))

    monkeypatch.setattr(dialog.Download, "exec", fill)
    monkeypatch.setattr(download, "download", request)
    d.download_button.click()
    qtbot.waitUntil(lambda: d.job is None)
    assert not d.items and len(ui.errors) == 1
    assert "private-parameter" not in ui.errors.pop() + d.note.text()
    d.download_button.click()
    ui.finish()
    assert seen == [private, private]
    item = d.files.selected()
    assert item.name == "meeting.txt"
    assert d.pool.read(item, 0, len(data)) == data
    assert b"private-parameter" not in d.pool.path.read_bytes()


def test_backup_requires_matching_password_and_recovers_in_empty_library(ui, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    source = ui.root / "notes.txt"
    source.write_bytes(b"test recovery")
    ui.store(source)
    d.tabs.button(2).click()
    target = ui.root / "snapshot"
    backup = ui.root / "snapshot.bspool"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), ""))
    passwords = iter(["first password", "second password"])
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: (next(passwords), True))
    d.back_up.click()
    assert not backup.exists() and "matching" in ui.errors.pop()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: ("password for test", True))
    d.back_up.click()
    ui.finish()
    assert backup.is_file() and not target.exists()
    d.close()

    window = Window(Journal(ui.root / "other" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(window, "warn", lambda msg: ui.errors.append(str(msg)))
    new = dialog.VirtualDrive(window)
    qtbot.addWidget(new)
    new.show()
    qtbot.waitUntil(lambda: new.job is None)
    new.tabs.button(2).click()
    assert new.restore.isEnabled()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(backup), ""))
    new.restore.click()
    qtbot.waitUntil(lambda: new.job is None, timeout=20000)
    assert not ui.errors and not new.restore.isEnabled()
    assert new.pages.currentIndex() == 0
    assert new.pool.read(new.files.selected(), 0, source.stat().st_size) == source.read_bytes()


def test_read_only_folder_unmounts_before_closing_the_link(ui, monkeypatch):
    ui.add()
    d = ui.panel
    path = ui.root / "inventory.csv"
    path.write_bytes(b"count,unit")
    ui.store(path)
    events = []

    class ReadOnly:
        def __init__(self, url):
            assert url.startswith("http://127.0.0.1:")
            self.path = ui.root / "folder"

        def start(self):
            events.append("start")
            return self

        def close(self):
            events.append("unmount")

    close = dialog.Access.close

    def finish(access):
        close(access)
        events.append("close link")

    monkeypatch.setattr(dialog.Access, "close", finish)
    monkeypatch.setattr(dialog, "Mount", ReadOnly)
    d.folder.click()
    ui.finish()
    assert d.mount and d.bridge and not d.remove.isEnabled()
    d.stop.click()
    ui.finish()
    assert not d.mount and not d.bridge
    assert events == ["start", "unmount", "close link"]


def test_cleanup_and_failed_refresh_disable_mutations(ui, monkeypatch, qtbot):
    ui.add()
    d = ui.panel
    pending = [2]
    monkeypatch.setattr(d.pool, "pending_cleanup", lambda: pending[0])
    monkeypatch.setattr(d.pool, "cleanup", lambda: pending.__setitem__(0, 0) or 0)
    d.refresh()
    ui.finish()
    assert d.cleanup_button.isVisible() and "2" in d.pending.text()
    d.cleanup_button.click()
    ui.finish()
    assert not d.cleanup_button.isVisible()

    def unavailable():
        raise OSError("unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(d.pool, "items", unavailable)
        d.refresh()
        qtbot.waitUntil(lambda: d.job is None)
        assert ui.errors.pop() == "unavailable"
        assert not d.pages.isEnabled() and not d.mount_button.isEnabled()
    d.refresh()
    ui.finish()
    assert d.pages.isEnabled() and d.mount_button.isEnabled()


def test_restore_reminder_checks_original_volume_and_never_starts_automatically(ui):
    root = ui.root
    move = Move(
        str(root / "notes.txt"),
        str(root / "elsewhere.txt"),
        "other",
        str(root),
        7,
        0,
        "1",
        "abc",
        "parked",
    )
    window = ui.window
    for key, expected in ((root.name, True), ("different", False)):
        window.session(Session("test", 0, str(root), key, str(root), 10, (move,), "parked"))
        labels = " ".join(node.text() for node in window.current.findChildren(QLabel))
        assert ("parked files appear to fit" in labels) == expected
        assert not window.busy


def test_filter_preserves_selected_file_and_never_targets_a_hidden_record(ui, monkeypatch):
    ui.add()
    d = ui.panel
    source = ui.root / "map.txt"
    other = ui.root / "photos.csv"
    source.write_bytes(b"first")
    other.write_bytes(b"second")
    ui.store(source, other)
    d.query.setText("MAP")
    assert d.files.model().rowCount() == 1
    assert d.files.selected().name == source.name
    d.query.setText("missing")
    assert d.files.selected() is None
    assert not d.remove.isEnabled() and not d.save.isEnabled()
    d.query.setText("map")
    d.query.clear()
    assert d.files.model().rowCount() == 2
    assert d.files.selected().name == source.name
    d.refresh()
    ui.finish()
    assert d.files.selected().name == source.name
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    d.remove.click()
    ui.finish()
    assert [item.name for item in d.items] == [other.name]
    assert source.read_bytes() == b"first" and other.read_bytes() == b"second"


def test_failed_browser_start_revokes_link_and_unlocks_controls(ui, monkeypatch, qtbot):
    ui.add()
    d = ui.panel
    path = ui.root / "news.txt"
    path.write_bytes(b"sample data")
    ui.store(path)
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    monkeypatch.setattr(dialog.QDesktopServices, "openUrl", lambda url: False)
    d.browser.click()
    qtbot.waitUntil(lambda: d.job is None)
    assert "browser" in ui.errors.pop()
    assert not d.bridge and not d.mount
    assert d.remove.isEnabled()
