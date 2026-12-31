"""Virtual drive desktop workflow with real encrypted files and synthetic volumes."""

import errno
from contextlib import ExitStack, closing, contextmanager
from http.client import HTTPConnection
from io import BytesIO
from threading import Event, current_thread, main_thread
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QLineEdit

from borrowspace import storage
from borrowspace.journal import Journal, Move, Session
from borrowspace.pool import dialog, download, mount
from borrowspace.pool.blocks import BLOCK
from borrowspace.window import Window
from borrowspace.wireless.peer import Host, PoolPeer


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


def test_local_library_close_ends_versioned_backup_session(ui):
    ui.add()
    panel = ui.panel
    panel.pool.enable_backups(ui.root, "disposable kit password")
    assert panel.pool.automatic
    panel.close()
    ui.finish()
    assert not panel.isVisible()
    assert panel.pool.automatic is None


def test_spare_policy_does_not_deprioritize_a_different_device_when_first_offline(ui):
    ui.add()
    ui.add(1)
    panel = ui.panel
    first, second = panel.drives
    third = panel.pool.add_drive(ui.root)
    panel.pool.set_policy("spare")
    first.root.rename(first.folder / "detached")
    source = ui.root / "notes.txt"
    source.write_bytes(b"remember me")
    ui.store(source)
    assert not panel.drives[0].online
    assert panel.pool.affected(second.id) == [panel.files.selected()]
    assert not panel.pool.affected(third.id)


def test_overview_keeps_file_and_verification_status_in_sync(ui):
    from borrowspace.pool import mobility

    ui.add()
    ui.add(1)
    panel = ui.panel
    view = panel.overview
    first = ui.root / "first.txt"
    first.write_bytes(b"first")
    ui.store(first)
    first_item = panel.files.selected()
    view.find.setText("first")
    view.drives.selectRow(0)
    second = ui.root / "second.txt"
    second.write_bytes(b"second")
    ui.store(second)
    item = panel.files.selected()
    assert item.name == "second.txt"
    panel.tabs.button(4).click()
    assert view.files.selected().id == item.id
    assert not view.find.text()
    assert view.drives.selected() == panel.drives[0]
    mobility.verify_set(panel.pool, item, {panel.drives[0].id})
    panel.refresh()
    ui.finish()

    def access():
        table = view.files
        selected = table.selectionModel().selectedRows()[0].row()
        return table.model().index(selected, 2).data()

    assert access() == "Offline tested"
    panel.pool.write(item, 0, b"changed")
    panel.refresh()
    ui.finish()
    assert access() == "Test again"
    view.find.setText(first_item.name)
    panel.refresh()
    ui.finish()
    assert view.files.selected().id == first_item.id
    assert view.find.text() == first_item.name


def test_overview_filters_by_device_and_name_and_keeps_file_selection(ui):
    panel = ui.panel
    view = panel.overview
    ui.add()
    first = ui.root / "Board notes.pdf"
    first.write_bytes(b"record")
    ui.store(first)
    ui.add(1)
    second = ui.root / "Family video.mp4"
    second.write_bytes(b"b" * (BLOCK + 10))
    ui.store(second)
    panel.tabs.button(4).click()
    assert panel.pages.currentIndex() == 4
    assert view.replace.isEnabled()
    assert "2 of 2" in view.health.text()
    assert sum(view.bar.values[:2]) == sum(d.used for d in panel.drives)
    view.drives.selectRow(1)
    assert [f.name for f in view.files.model().records] == [second.name]
    assert all(d.label in view.info.toolTip() for d in panel.drives)
    assert "internal" in view.info.text() and "external" in view.info.text()
    view.find.setText("board")
    assert not view.open.isEnabled()
    view.all.click()
    view.find.setText("BOARD")
    view.open.click()
    assert panel.pages.currentIndex() == 0
    assert panel.files.selected().name == first.name
    panel.tabs.button(4).click()
    view.drives.selectRow(1)
    view.device.click()
    assert panel.pages.currentIndex() == 1
    assert panel.locations.selected() == panel.drives[1]
    panel.refresh(initial=True)
    ui.finish()
    assert panel.pages.currentIndex() == 4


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
        assert d.mount_button.isEnabled()
        for action in (d.browser, d.folder, d.check, d.remove, d.save):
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


def test_unmount_saves_external_catalog_changes_without_sharing_kit_password(ui):
    from borrowspace.pool.store import Pool

    ui.add()
    d = ui.panel
    kits = ui.root / "kits"
    kits.mkdir()
    d.pool.enable_backups(kits, "travel kit password")

    class Drive:
        running = True

        def close(self):
            mounted = Pool(d.pool.path)
            assert mounted.automatic is None
            mounted.create("edited.txt")
            mounted.close()

    d.mount = Drive()
    d.end_access()
    ui.finish()
    assert not d.pool.needs_backup()
    assert len(list(kits.glob("*.bspool"))) == 2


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


def test_mount_preferences_wait_for_original_drive_and_do_not_restart_on_unmount(
    ui, qtbot, monkeypatch
):
    from borrowspace.pool import mount_preferences

    ui.add()
    panel = ui.panel
    path = panel.pool.path
    assert not mount_preferences.reopening(path)
    calls = []

    def configure(settings):
        assert not settings.auto.isEnabled()
        settings.fixed.click()
        settings.auto.click()
        settings.fixed.click()
        assert not settings.auto.isEnabled() and not settings.auto.isChecked()
        settings.fixed.click()
        settings.auto.click()
        return mount_preferences.QDialog.Accepted

    class Drive:
        running = True

        def __init__(self, pool, *, persistent):
            assert persistent
            self.path = mount.stable_path(pool.path)

        def start(self):
            calls.append("start")
            return self

        def close(self):
            calls.append("close")

    monkeypatch.setattr(mount, "DriveMount", Drive)
    monkeypatch.setattr(mount_preferences.MountSettings, "exec", configure)
    panel.mount_settings.click()
    ui.finish()
    assert mount_preferences.reopening(path) and not calls
    marker = panel.drives[0].root / "member.id"
    disconnected = marker.rename(marker.with_name("disconnected"))
    panel.close()
    ui.finish()

    ui.window.show()
    monkeypatch.setattr(ui.window, "virtual_drive", lambda: calls.append("launch"))
    mount_preferences.reopen_at_startup(ui.window)
    qtbot.waitUntil(lambda: calls == ["launch"])
    new = dialog.VirtualDrive(ui.window)
    qtbot.addWidget(new)
    new.show()
    qtbot.waitUntil(lambda: new.job is None)
    assert not new.mount and new.remount.pending
    disconnected.rename(marker)
    new.refresh()
    qtbot.waitUntil(lambda: new.job is None)
    assert new.mount and not new.remount.pending
    assert ui.opened == [QUrl.fromLocalFile(str(mount.stable_path(path)))]
    new.stop.click()
    qtbot.waitUntil(lambda: new.job is None)
    assert not new.mount and calls == ["launch", "start", "close"]
    assert not ui.errors


def test_nested_file_local_link_hides_parent_folders(ui, monkeypatch):
    from borrowspace.pool import tree

    ui.add()
    d = ui.panel
    tree.mkdir(d.pool, "Family")
    item = d.pool.create("Family/hello.txt", nested=True)
    d.pool.write(item, 0, b"hello")
    d.refresh(select_id=item.id)
    ui.finish()
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    d.browser.click()
    ui.finish()
    try:
        url = ui.opened[-1]
        assert "Family" not in url.path()
        with closing(HTTPConnection(url.host(), url.port(), timeout=5)) as conn:
            conn.request("GET", url.path(QUrl.FullyEncoded))
            assert conn.getresponse().read() == b"hello"
    finally:
        d.stop.click()
        ui.finish()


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
        if len(seen) == 2:
            raise OSError(errno.ENOSPC, url)
        yield SimpleNamespace(read=BytesIO(data).read, size=len(data))

    monkeypatch.setattr(dialog.Download, "exec", fill)
    monkeypatch.setattr(download, "download", request)
    d.download_button.click()
    qtbot.waitUntil(lambda: d.job is None)
    assert not d.items and len(ui.errors) == 1
    assert "private-parameter" not in ui.errors.pop() + d.note.text()
    d.download_button.click()
    qtbot.waitUntil(lambda: d.job is None)
    warning = ui.errors.pop()
    assert "Not enough room" in warning and "private-parameter" not in warning + d.note.text()
    d.download_button.click()
    ui.finish()
    assert seen == [private] * 3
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


def test_read_only_folder_unmounts_before_releasing_the_file(ui, monkeypatch):
    ui.add()
    d = ui.panel
    path = ui.root / "inventory.csv"
    path.write_bytes(b"count,unit")
    ui.store(path)
    events = []

    class ReadOnly:
        running = True

        def __init__(self, access):
            assert access._server is None
            assert access.read(1, 3) == b"oun"
            self.path = ui.root / "folder"

        def start(self):
            events.append("start")
            return self

        def close(self):
            events.append("unmount")

    close = dialog.Access.close

    def finish(access):
        close(access)
        events.append("release")

    monkeypatch.setattr(dialog.Access, "close", finish)
    monkeypatch.setattr(dialog.open_with, "_driver_detected", lambda: True)
    monkeypatch.setattr(dialog.open_with, "FileMount", ReadOnly)
    d.folder.click()
    ui.finish()
    assert d.mount and d.bridge and not d.remove.isEnabled()
    d.mount.running = False
    d.poll()
    assert "disconnected" in d.note.text() and "Unmount" in d.note.text()
    d.stop.click()
    ui.finish()
    assert not d.mount and not d.bridge
    assert events == ["start", "unmount", "release"]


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


@pytest.fixture
def wifi(ui, qtbot, monkeypatch):
    """Only the address policy is patched. Use a real host, transport and encrypted pool."""
    connect = PoolPeer.connect
    codes, peers, prompts = [], [], []

    def pair(code):
        assert current_thread() is not main_thread()
        peer = connect(code, loopback=True)
        peers.append(peer)
        return peer

    def fill(form):
        assert form.code.echoMode() == QLineEdit.Password and not form.submit.isEnabled()
        prompts.append(" ".join(label.text() for label in form.findChildren(QLabel)))
        code = codes.pop(0)
        if code is None:
            return dialog.QDialog.Rejected
        form.code.setText(code)
        assert form.submit.isEnabled() and code not in form.code.displayText()
        return dialog.QDialog.Accepted

    def host(name):
        folder = ui.root / name
        folder.mkdir(exist_ok=True)
        return hosts.enter_context(closing(Host(folder, "127.0.0.1", loopback=True).start()))

    monkeypatch.setattr(PoolPeer, "connect", pair)
    monkeypatch.setattr(dialog.Invitation, "exec", fill)
    with ExitStack() as hosts:
        try:
            yield SimpleNamespace(
                host=host, connect=connect, codes=codes, peers=peers, prompts=prompts
            )
        finally:
            qtbot.waitUntil(lambda: ui.panel.job is None, timeout=20000)
            ui.panel.pool.close()


def test_wifi_split_seek_disconnect_and_reconnect_only_original_host(ui, wifi, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    local = ui.root / "local.txt"
    local.write_bytes(b"local copy")
    ui.store(local)
    d.tabs.button(1).click()
    original = wifi.host("original")
    invite = original.invite
    wifi.codes.append(invite)
    d.limit.setValue(0.015)
    d.computer.click()
    ui.finish()
    drive = d.locations.selected()
    assert drive.wireless and drive.online and drive.limit == 15_000_000
    capacity = dialog.file_capacity([10_000_000 - d.drives[0].used, 15_000_000])
    assert f"{capacity:,} bytes" in d.capacity.toolTip()
    assert drive.vault_id == original.vault_id and drive.vault_id[:8] in d.drive_hint.text()
    assert d.connection.isVisible() and d.connection.text() == "Disconnect"
    assert invite.encode() not in d.pool.path.read_bytes()
    assert all(
        not field.text()
        for field in d.findChildren(QLineEdit)
        if field.echoMode() == QLineEdit.Password
    )

    source = ui.root / "split.mp4"
    data = b"x" * BLOCK + b"remote data"
    source.write_bytes(data)
    ui.store(source)
    d.query.setText("split")
    assert d.files.selected().drives == 2 and d.mount_button.isEnabled()
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)
    d.browser.click()
    ui.finish()
    try:
        reader = d.reader
        link = ui.opened[-1]
        assert reader and link.host() == "127.0.0.1"
        with closing(HTTPConnection(link.host(), link.port(), timeout=5)) as connection:
            connection.request(
                "GET",
                link.path(QUrl.FullyEncoded),
                headers={"Range": f"bytes={BLOCK - 3}-{BLOCK + 4}"},
            )
            response = connection.getresponse()
            assert response.status == 206 and response.read() == data[BLOCK - 3 : BLOCK + 5]
    finally:
        d.stop.click()
        ui.finish()
    assert d.reader is None and reader._closed and not reader.cache

    d.tabs.button(1).click()
    prompts = []
    monkeypatch.setattr(dialog, "confirm", lambda parent, title, body: prompts.append(body))
    d.connection.click()
    ui.finish()
    assert "1 file will need" in prompts[-1] and d.locations.selected().online
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)
    d.connection.click()
    ui.finish()
    assert wifi.peers[0].closed and d.connection.text() == "Reconnect"
    d.refresh()
    ui.finish()
    assert "1 file offline" in d.note.text() and len(wifi.peers) == 1
    assert not d.browser.isEnabled() and not d.remove.isEnabled()
    d.query.setText("local")
    assert d.browser.isEnabled() and d.pool.read(d.files.selected(), 0, 10) == b"local copy"
    monkeypatch.setattr(dialog, "confirm", lambda parent, title, body: prompts.append(body))
    d.mount_button.click()
    assert "Only online storage" in prompts[-1]

    wifi.codes.append(wifi.host("different").invite)
    d.connection.click()
    qtbot.waitUntil(lambda: d.job is None, timeout=20000)
    assert "Wrong shared folder" in ui.errors.pop() and wifi.peers[-1].closed
    assert not d.locations.selected().online and not d.pool.peers
    wifi.codes.append(wifi.host("original").invite)
    d.connection.click()
    ui.finish()
    assert f"Storage ID {drive.vault_id[:8]}" in wifi.prompts[-1]
    assert d.locations.selected().online and d.locations.selected().limit == drive.limit
    d.query.setText("split")
    assert d.pool.read(d.files.selected(), 0, len(data)) == data
    d.close()
    ui.finish()
    assert not d.isVisible() and not d.pool.peers and wifi.peers[-1].closed


def test_recover_requires_every_original_wireless_folder_and_closes_failed_peers(
    ui, wifi, qtbot, monkeypatch
):
    d = ui.panel
    password = "sample backup password"
    backup = ui.root / "library.bspool"
    source = ui.root / "multi.txt"
    source.write_bytes(b"a" * BLOCK + b"b")
    names = {}
    with closing(dialog.Pool(ui.root / "previous" / "pool.sqlite")) as pool:
        for name in ("first", "second"):
            host = wifi.host(name)
            names[host.vault_id] = name
            pool.add_wireless(wifi.connect(host.invite, loopback=True))
        pool.store(source)
        pool.backup(backup, password)
    vaults = d.pool.recovery_vaults(backup, password)
    assert set(vaults) == set(names)
    first = wifi.host(names[vaults[0]])
    second = wifi.host(names[vaults[1]])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(backup), ""))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: (password, True))
    d.tabs.button(2).click()
    wifi.codes.extend([first.invite, None])
    d.restore.click()
    ui.finish()
    assert "cancelled" in d.note.text() and not wifi.peers and d.restore.isEnabled()
    assert all(
        f"Storage ID {v[:8]}" in prompt for v, prompt in zip(vaults, wifi.prompts, strict=True)
    )

    private = "BS1.invalid-private-code"
    wifi.codes.extend([first.invite, private])
    d.restore.click()
    qtbot.waitUntil(lambda: d.job is None, timeout=20000)
    assert private not in ui.errors.pop() + d.note.text()
    assert not d.pool.peers and not d.items and d.restore.isEnabled()
    assert len(wifi.peers) == 1 and wifi.peers[0].closed

    wifi.codes.extend([wifi.host(names[vaults[0]]).invite, second.invite])
    d.restore.click()
    ui.finish()
    assert set(d.pool.peers) == set(names) and all(drive.online for drive in d.drives)
    assert d.files.selected().drives == 2
    assert d.pool.read(d.files.selected(), 0, source.stat().st_size) == source.read_bytes()
    d.close()
    ui.finish()
    assert all(peer.closed for peer in wifi.peers)


def test_folder_start_failure_releases_reader_without_opening_a_link(ui, qtbot, monkeypatch):
    d = ui.panel
    ui.add()
    source = ui.root / "report.csv"
    source.write_bytes(b"example")
    ui.store(source)
    reader = d.pool.reader(d.files.selected())
    monkeypatch.setattr(d.pool, "reader", lambda item: reader)

    def fail(mount):
        assert mount._file._server is None
        raise OSError("unavailable folder")

    monkeypatch.setattr(dialog.open_with, "_driver_detected", lambda: True)
    monkeypatch.setattr(dialog.open_with.FileMount, "start", fail)
    d.folder.click()
    qtbot.waitUntil(lambda: d.job is None)
    assert "unavailable folder" in ui.errors.pop()
    assert reader._closed and d.reader is d.mount is d.bridge is None
    assert d.folder.isEnabled()


def test_manual_refresh_detects_idle_host_loss_without_blocking_local_access(ui, wifi, monkeypatch):
    d = ui.panel
    ui.add()
    host = wifi.host("idle")
    wifi.codes.append(host.invite)
    checked = []
    refresh = PoolPeer.refresh

    def check(peer):
        assert current_thread() is not main_thread()
        checked.append(peer.vault_id)
        return refresh(peer)

    monkeypatch.setattr(PoolPeer, "refresh", check)
    d.computer.click()
    ui.finish()
    d.refresh()
    ui.finish()
    assert not checked
    d.refresh_button.click()
    ui.finish()
    assert checked == [host.vault_id] and d.locations.selected().online

    def busy(peer):
        raise TimeoutError("transfer in progress")

    with monkeypatch.context() as patch:
        patch.setattr(PoolPeer, "refresh", busy)
        d.refresh_button.click()
        ui.finish()
        assert "busy" in d.note.text() and d.locations.selected().online
    host.close()
    d.refresh_button.click()
    ui.finish()
    assert checked == [host.vault_id] * 2 and not d.locations.selected().online
    assert d.connection.text() == "Reconnect" and d.mount_button.isEnabled()
    assert "1 offline" in d.capacity.text()
    assert f"{dialog.file_capacity([10_000_000]):,} bytes" in d.capacity.toolTip()
    d.close()
    ui.finish()


def test_files_transfer_shortcut_shows_and_opens_the_paused_queue(ui, monkeypatch):
    from borrowspace.pool import jobs_dialog
    from borrowspace.transfer import Halt

    ui.add()
    d = ui.panel
    source = ui.root / "batch.bin"
    source.write_bytes(b"x" * (BLOCK + 1))

    def stop(done, total):
        if done:
            raise Halt

    with pytest.raises(Halt):
        dialog.jobs.start_file(d.pool, source, stop)
    d.refresh()
    ui.finish()
    opened = []
    monkeypatch.setattr(jobs_dialog.Transfers, "exec", lambda f: opened.append(len(f.rows)))
    d.tabs.button(0).click()
    assert "1" in d.transfers.text() and "1" in d.tabs.button(3).text()
    d.transfers.click()
    ui.finish()
    assert opened == [1]


def test_rescue_filter_never_exports_hidden_or_damaged_files(ui, monkeypatch):
    from PySide6.QtWidgets import QComboBox, QDialog, QPlainTextEdit

    from borrowspace.pool import organize
    from borrowspace.pool.rescue import Finding

    records = [
        Finding("a", "book.pdf", 10, "Verified", True),
        Finding("b", "notes.txt", 20, "Verified", True),
        Finding("c", "paper.txt", 10, "Needs Drive B", False, (("Drive B",),)),
        Finding("d", "photo.jpg", 2, "Unreadable on Drive C", False, (), ("Drive C",)),
    ]

    def choose(form):
        category = form.findChild(QComboBox)
        assert "2" in form.go.text()
        category.setCurrentText("Needs storage")
        assert not form.go.isEnabled()
        assert form.findChild(QPlainTextEdit).toPlainText() == "Needs Drive B"
        category.setCurrentText("All files")
        form.findChild(QLineEdit).setText("txt")
        assert "1" in form.go.text()
        return QDialog.Accepted

    monkeypatch.setattr(organize.Form, "exec", choose)
    assert organize._rescue_selection(ui.panel, records) == [records[1]]


def test_check_access_predicts_missing_tail_and_tests_chosen_only(ui, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    from borrowspace.pool import availability_ui, organize

    ui.add()
    ui.add(1)
    file = ui.root / "tour.bin"
    file.write_bytes(b"x" * (BLOCK + 17))
    ui.store(file)
    d = ui.panel
    reviews = []

    def choose(form):
        form.devices.item(1).setCheckState(Qt.Unchecked)
        reviews.append(form.action.text())
        assert form.action.isEnabled()
        if len(reviews) == 1:
            assert "17 bytes missing" in form.detail.toPlainText()
            assert str(ui.drives[1]) in form.detail.toPlainText()
        else:
            assert form.table.selected().online
        return QDialog.Accepted

    monkeypatch.setattr(availability_ui.CheckAccess, "exec", choose)
    monkeypatch.setattr(organize.Form, "exec", lambda *_: QDialog.Accepted)
    for _ in range(2):
        d.access_check.click()
        ui.finish()
        assert "Verified offline" in d.note.text()
        assert d.files.model().index(0, 4).data() == "Offline tested"
    assert reviews == ["Prepare offline", "Test offline"]
    assert not d.pool.affected(d.drives[1].id)
    assert file.read_bytes() == b"x" * (BLOCK + 17)


def test_tools_offline_review_and_protection(ui, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QListWidget

    from borrowspace.pool import organize

    d = ui.panel
    ui.add()
    ui.add(1)
    source = ui.root / "take.txt"
    source.write_bytes(b"p" * (BLOCK + 5))
    ui.store(source)
    item = d.files.selected()
    d.tabs.button(3).click()
    assert d.offline_action.isVisible()
    assert d.kit_action.isEnabled()
    panels = []

    def take(form):
        panels.append(form.windowTitle())
        boxes = form.findChildren(QListWidget)
        if len(boxes) == 2:
            assert boxes[0].item(0).checkState() == Qt.Checked
            boxes[1].item(1).setCheckState(Qt.Unchecked)
        return QDialog.Accepted

    monkeypatch.setattr(organize.Form, "exec", take)
    d.offline_action.click()
    ui.finish()
    assert len(panels) == 2
    assert "Verified offline" in d.note.text()
    assert item == d.pool.get(item.id)
    assert d.pool.affected(d.drives[1].id) == []
    d.placement.activated.emit(1)
    ui.finish()
    assert d.pool.policy == "local"
    assert d.placement.currentData() == "local"
    d.tabs.button(2).click()
    assert "updating" in d.kit_status.text()


def test_review_return_before_any_move(ui, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from borrowspace.pool import organize

    d = ui.panel
    ui.add()
    ui.add(1)
    file = ui.root / "return.txt"
    file.write_bytes(b"sample")
    ui.store(file)
    d.tabs.button(3).click()
    monkeypatch.setattr(organize.Form, "exec", lambda *_: QDialog.Accepted)
    monkeypatch.setattr(organize, "confirm", lambda *args: False)
    d.return_action.click()
    ui.finish()
    assert d.drives[0].used and not d.drives[1].used
    monkeypatch.setattr(organize, "confirm", lambda *args: True)
    d.return_action.click()
    ui.finish()
    assert d.drives[1].used and not d.drives[0].used
