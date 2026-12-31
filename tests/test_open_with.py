"""Exercise the shared app chooser and the real Wireless and Virtual drive windows."""

import os
import sys
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import quote, urlsplit

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog

from borrowspace import open_with, viewer_env, viewers
from borrowspace.journal import Journal
from borrowspace.pool import dialog as drive
from borrowspace.viewers import Options, Viewer
from borrowspace.window import Window
from borrowspace.wireless import dialog as wireless
from borrowspace.wireless.access import Access
from borrowspace.wireless.peer import Host, Peer

VIEWER = Viewer("desktop", "test-reader", "Example reader")
PLAYER = Viewer("stream", "test-player", "Example player")


@pytest.fixture
def window(tmp_path, qtbot, monkeypatch):
    win = Window(Journal(tmp_path / "private" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(win)
    win.errors = []
    monkeypatch.setattr(win, "warn", lambda error: win.errors.append(str(error)))
    monkeypatch.setattr(wireless, "interfaces", lambda: {})
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [(VIEWER.key, VIEWER.label)])
    monkeypatch.setattr(viewers.desktop, "default_handler", lambda name: VIEWER.key)
    monkeypatch.setattr(viewers, "_known", lambda suffix: ())
    monkeypatch.setattr(open_with, "_driver_detected", lambda: True)
    return win


@pytest.fixture(params=["drives", "wireless"])
def library(window, qtbot, monkeypatch, tmp_path, request):
    root = tmp_path.resolve()
    source = root / "Packing & receipts #2.zip"
    data = b"large" * 310000 + b"end"
    source.write_bytes(data)
    if request.param == "drives":
        panel = drive.VirtualDrive(window)
    else:
        panel = wireless.Wireless(window)
    qtbot.addWidget(panel)
    panel.show()

    def finish():
        qtbot.waitUntil(lambda: panel.job is None, timeout=12000)

    finish()
    if request.param == "drives":
        panel.pool.add_drive(root)
        file = panel.pool.store(source)
        panel.refresh(select_id=file.id)
        finish()
    else:
        host = Host(root, "127.0.0.1", loopback=True).start()
        panel.connected(Peer.connect(host.invite, loopback=True))
        panel.library.store(panel.peer, source)
        panel.refresh("")
    source.unlink()
    try:
        yield SimpleNamespace(
            panel=panel,
            finish=finish,
            source=source,
            data=data,
            wireless=request.param == "wireless",
        )
    finally:
        finish()
        panel.reject()
        finish()
        if request.param == "wireless":
            host.close()


class Mount:
    running = True

    def __init__(self, access):
        self.access = access
        self.path = Path.cwd() / "Test file"

    def start(self):
        return self

    def close(self):
        self.running = False


def test_dialog_cancel_and_open_from_file_list(library, monkeypatch, window):
    panel = library.panel
    monkeypatch.setattr(open_with, "FileMount", Mount)
    launch = Mock()
    monkeypatch.setattr(viewers.desktop, "launch", launch)
    monkeypatch.setattr(open_with.AppPicker, "exec", lambda picker: picker.reject())
    panel.open_with_button.click()
    assert not panel.reader and not panel.job and not panel.bridge
    launch.assert_not_called()

    def select(picker):
        assert picker.list.count() == 1
        assert picker.always.isChecked() == bool(launch.call_count)
        picker.always.setChecked(True)
        picker.open.click()
        return picker.result()

    monkeypatch.setattr(open_with.AppPicker, "exec", select)
    panel.open_with_button.click()
    library.finish()
    mount = panel.mount
    assert mount.running and mount.access._server is None
    assert mount.access.read(len(library.data) - 3, 3) == b"end"
    launch.assert_called_once_with(VIEWER.key, mount.path / library.source.name)
    assert not window.errors and not library.source.exists()
    assert viewers.options(window.db, "Different.ZIP").preferred == VIEWER
    assert viewers.options(window.db, "Different.pdf").preferred is None
    if library.wireless:
        panel.reader_with_button.click()
        panel.close_file()
    else:
        panel.stop.click()
    library.finish()
    assert not mount.running and not panel.reader and not panel.mount and not panel.bridge
    assert not window.errors


def test_failed_app_does_not_leave_mount_or_preference(library, window, monkeypatch):
    panel = library.panel
    monkeypatch.setattr(open_with, "FileMount", Mount)
    monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(VIEWER, True))
    monkeypatch.setattr(viewers.desktop, "launch", Mock(side_effect=OSError("private name")))
    panel.open_with_button.click()
    library.finish()
    assert not panel.mount and not panel.reader and not panel.bridge
    assert len(window.errors) == 1 and "private name" not in window.errors[0]
    assert not viewers.options(window.db, library.source.name).preferred
    assert not library.source.exists()


def test_driver_error_releases_reader_and_allows_retry(library, window, monkeypatch):
    panel = library.panel
    monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(VIEWER))
    monkeypatch.setattr(open_with.FileMount, "start", Mock(side_effect=OSError("Check driver")))
    panel.open_with_button.click()
    library.finish()
    assert window.errors == ["Check driver"]
    assert not panel.mount and not panel.reader and not panel.bridge
    assert panel.open_with_button.isEnabled()


def test_windows_chooser_discloses_cache_before_remembering(library, monkeypatch, window):
    panel = library.panel
    monkeypatch.setattr(open_with, "_driver_detected", lambda: False)
    monkeypatch.setattr(open_with, "_windows_available", lambda: True)
    monkeypatch.setattr(open_with, "WindowsView", Mount)
    launch = Mock()
    monkeypatch.setattr(viewers.desktop, "launch", launch)

    def pick(dialog):
        assert "cache part or all" in dialog.hint.text()
        assert not dialog.copy.isChecked()
        dialog.always.setChecked(True)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(open_with.AppPicker, "exec", pick)
    panel.open_with_button.click()
    library.finish()
    assert panel.mount.access.read(3, 8) == library.data[3:11]
    assert not library.source.exists() and not window.errors
    launch.assert_called_once_with(VIEWER.key, panel.mount.path / library.source.name)
    monkeypatch.setattr(open_with.AppPicker, "exec", lambda self: pytest.fail("Unexpected picker"))
    assert open_with.choose(panel, "new.zip", automatic=True) == open_with.Choice(
        VIEWER, method=open_with.FileMethod.WINDOWS
    )
    panel.close_file() if library.wireless else panel.stop.click()
    library.finish()


@pytest.mark.parametrize("native", [True, False])
def test_explicit_copy_is_verified_and_stays_separate(library, window, monkeypatch, native):
    panel = library.panel
    folder = library.source.parent / "My copies"
    folder.mkdir()
    target = folder / library.source.name
    method = open_with.FileMethod.WINDOWS if native else None
    monkeypatch.setattr(open_with, "file_method", lambda: method)
    launch = Mock()
    monkeypatch.setattr(viewers.desktop, "launch", launch)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", Mock(side_effect=["", str(folder)]))

    def pick(dialog):
        assert dialog.copy.isChecked() is not native
        dialog.copy.setChecked(True)
        assert not dialog.always.isEnabled()
        assert dialog.open.text() == "Save and open…"
        assert "unencrypted" in dialog.hint.text()
        dialog.accept()
        assert dialog.choice is None
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(open_with.AppPicker, "exec", pick)
    panel.open_with_button.click()
    library.finish()
    assert not window.errors and target.read_bytes() == library.data
    launch.assert_called_once_with(VIEWER.key, target)
    assert not panel.mount and not panel.reader and not panel.bridge
    assert not library.source.exists() and not viewers.options(window.db, target.name).preferred
    target.write_bytes(b"keep this")
    monkeypatch.setattr(
        open_with, "choose", lambda *a, **kw: open_with.Choice(VIEWER, copy_to=folder)
    )
    panel.open_with_button.click()
    library.finish()
    assert window.errors and target.read_bytes() == b"keep this" and launch.call_count == 1
    assert list(folder.iterdir()) == [target]


def test_copy_rejects_corruption_stops_and_checks_space(tmp_path, monkeypatch):
    choice = open_with.Choice(VIEWER, copy_to=tmp_path)
    access = Access("test.txt", 5, lambda off, n: b"hello")
    with pytest.raises(open_with.transfer.Conflict):
        choice.save(access, lambda *a: None, expected="a" * 64)
    with pytest.raises(InterruptedError):
        choice.save(access, Mock(side_effect=InterruptedError))
    with pytest.raises(OSError, match="Incomplete"):
        choice.save(Access("test.zip", 5, lambda off, n: b"bad"), lambda *a: None)
    monkeypatch.setattr(open_with.storage, "volume", lambda path: SimpleNamespace(free=1))
    with pytest.raises(ValueError, match="64 MiB"):
        choice.save(access, lambda *a: None)
    assert not list(tmp_path.iterdir())


def test_terminated_worker_reports_cache_without_removing_files(tmp_path):
    view = open_with.WindowsView(Access("sample.txt", 1, lambda off, n: b"A"))
    view.path = tmp_path / "session" / "Borrow Space"
    view.path.mkdir(parents=True)
    target = view.path / "sample.txt"
    target.write_bytes(b"keep")
    view.close()
    assert target.read_bytes() == b"keep"
    assert "readable copy" in view.cleanup_warning
    assert str(view.path) in view.cleanup_warning


def test_stop_after_publish_keeps_verified_copy_and_skips_launch(library, monkeypatch, window):
    panel = library.panel
    target = library.source
    choice = open_with.Choice(VIEWER, copy_to=target.parent)
    monkeypatch.setattr(open_with, "choose", lambda *a, **kw: choice)
    launch = Mock()
    monkeypatch.setattr(viewers, "launch_copy", launch)
    verify = open_with.transfer.inspect_copy

    def cancel_during_readback(path, *args):
        if path == target:
            panel.job.stop.set()
        return verify(path, *args)

    monkeypatch.setattr(open_with.transfer, "inspect_copy", cancel_during_readback)
    panel.open_with_button.click()
    library.finish()
    assert not window.errors
    assert target.read_bytes() == library.data and str(target) in panel.note.text()
    launch.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows built-in file service")
@pytest.mark.parametrize("folder", [False, True], ids=["viewer", "folder"])
def test_native_windows_process_with_real_reader(library, window, monkeypatch, folder):
    if not open_with._windows_available():
        pytest.skip("Cloud Files or a private local NTFS temp directory unavailable")
    panel = library.panel
    monkeypatch.setattr(open_with, "_driver_detected", lambda: False)
    launch = Mock()
    monkeypatch.setattr(viewers.desktop, "launch", launch)
    opened = Mock(return_value=True)
    confirm = Mock(return_value=True)
    monkeypatch.setattr(drive.QDesktopServices, "openUrl", opened)
    monkeypatch.setattr(wireless if library.wireless else drive, "confirm", confirm)
    if folder:
        if library.wireless:
            panel.open_reader()
            library.finish()
            panel.folder_button.click()
        else:
            panel.folder.click()
    else:
        monkeypatch.setattr(
            open_with,
            "choose",
            lambda *a, **kw: open_with.Choice(VIEWER, method=open_with.FileMethod.WINDOWS),
        )
        panel.open_with_button.click()
    library.finish()
    assert not window.errors
    path = panel.mount.path / library.source.name
    assert not panel.bridge or panel.bridge._server is None
    if folder:
        assert "cache part or all" in confirm.call_args.args[-1]
        assert Path(opened.call_args.args[0].toLocalFile()) == path.parent
        launch.assert_not_called()
    else:
        launch.assert_called_once_with(VIEWER.key, path)
    try:
        assert path.read_bytes() == library.data
        assert not library.source.exists()
    finally:
        panel.close_file() if library.wireless else panel.stop.click()
        library.finish()
    assert not window.errors and not path.parent.exists() and not panel.reader


def test_webdav_picker_explains_local_access_before_opening(window, qtbot):
    options = Options([VIEWER], VIEWER, None)
    picker = open_with.AppPicker(window, "travel.pdf", options, open_with.FileMethod.WEBDAV)
    qtbot.addWidget(picker)
    assert "local WebDAV link" in picker.hint.text()
    assert "system mount information" in picker.hint.text()
    assert "cache the entire file" in picker.hint.text()
    assert "fill the disk" in picker.hint.text()
    assert not picker.copy.isChecked() and picker.copy.isEnabled()
    picker.open.click()
    assert picker.choice.method is open_with.FileMethod.WEBDAV


def test_folder_and_viewer_use_the_same_private_webdav_file(library, monkeypatch, window):
    from borrowspace import native_access

    panel = library.panel
    client = Mock(path=library.source.parent / "Mounted", running=True)
    client.start.return_value = client
    native = Mock(return_value=client)
    monkeypatch.setattr(native_access, "NativeMount", native)
    monkeypatch.setattr(open_with, "file_method", lambda: open_with.FileMethod.WEBDAV)
    monkeypatch.setattr(Access, "start", lambda *_: pytest.fail("Unexpected browser link"))
    opened = Mock(return_value=True)
    confirm = Mock(side_effect=[False, True])
    monkeypatch.setattr(drive.QDesktopServices, "openUrl", opened)
    monkeypatch.setattr(wireless if library.wireless else drive, "confirm", confirm)
    if library.wireless:
        panel.open_reader()
        library.finish()
    panel.open_folder()
    assert not panel.job and not panel.mount
    native.assert_not_called()
    panel.open_folder()
    library.finish()
    assert not window.errors and panel.mount.running
    assert "WebDAV" in confirm.call_args.args[-1]
    assert Path(opened.call_args.args[0].toLocalFile()) == client.path
    assert native.call_args.kwargs["read_only"]
    url = urlsplit(native.call_args.args[0])
    assert url.hostname == "127.0.0.1" and url.path not in panel.note.text()
    with closing(HTTPConnection(url.hostname, url.port, timeout=5)) as conn:
        conn.request("GET", url.path + quote(library.source.name), headers={"Range": "bytes=-3"})
        response = conn.getresponse()
        assert response.status == 206 and response.read() == b"end"

    if not library.wireless:
        panel.stop.click()
        library.finish()
    launch = Mock()
    monkeypatch.setattr(viewers.desktop, "launch", launch)
    choice = open_with.Choice(VIEWER, method=open_with.FileMethod.WEBDAV)
    monkeypatch.setattr(open_with, "choose", lambda *args, **kwargs: choice)
    panel.choose_app()
    library.finish()
    assert not window.errors
    launch.assert_called_once_with(VIEWER.key, client.path / library.source.name)
    panel.close_file() if library.wireless else panel.stop.click()
    library.finish()
    # Wireless reuses its existing folder. Virtual drive closes one session first.
    assert client.close.call_count == native.call_count == (1 if library.wireless else 2)
    assert not panel.mount and not panel.reader and not panel.bridge


def test_direct_stream_needs_no_mount_or_export(library, monkeypatch, window):
    panel = library.panel
    monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(PLAYER))
    links = []
    monkeypatch.setattr(viewers, "launch", lambda app, access, mount: links.append(access))
    panel.open_with_button.click()
    library.finish()
    assert not panel.mount and len(links) == 1
    address = urlsplit(links[0].url)
    assert address.hostname == "127.0.0.1"
    with closing(HTTPConnection(address.hostname, address.port, timeout=5)) as conn:
        conn.request("GET", address.path, headers={"Range": "bytes=-3"})
        response = conn.getresponse()
        assert response.status == 206 and response.read() == b"end"
    if library.wireless:
        panel.close_file()
    else:
        panel.stop.click()
    library.finish()
    assert links[0]._server is None and not panel.reader and not panel.bridge
    assert not library.source.exists() and not window.errors


def test_wireless_disconnect_during_selection_cannot_open_stale_file(library, monkeypatch):
    panel = library.panel
    if not library.wireless:
        panel.files.clearSelection()
        assert not panel.open_with_button.isEnabled()
        return

    def disconnect(*a, **kw):
        panel.disconnect_peer()
        return open_with.Choice(VIEWER)

    monkeypatch.setattr(open_with, "choose", disconnect)
    panel.open_with_button.click()
    assert not panel.mount and not panel.reader and not panel.job and not panel.bridge


def test_double_click_and_context_menu_choose_expected_row(library, monkeypatch):
    panel = library.panel
    table = panel.table if library.wireless else panel.files
    asked = []
    monkeypatch.setattr(
        open_with, "choose", lambda p, name, automatic: asked.append((name, automatic))
    )
    index = table.model().index(0, 0)
    table.doubleClicked.emit(index)
    assert asked == [(library.source.name, True)]
    table.clearSelection()
    assert not panel.open_with_button.isEnabled()
    table.customContextMenuRequested.emit(table.visualRect(index).center())
    menu = table.findChild(open_with.QMenu)
    assert menu
    menu.actions()[1].trigger()
    menu.close()
    assert asked[-1] == (library.source.name, False)
    assert not panel.job


def test_preference_is_local_opt_in_and_stale_app_does_not_auto_open(window, monkeypatch):
    journal = window.db
    assert viewers.options(journal, "first.pdf").automatic(".pdf") == VIEWER
    other = Viewer("desktop", "gone", "Missing app")
    viewers.remember(journal, ".pdf", other)
    assert viewers.options(journal, "first.PDF").automatic(".pdf") is None
    viewers.remember(journal, ".pdf", None)
    assert viewers.options(journal, "first.PDF").automatic(".pdf") == VIEWER
    for suffix in ("", ".py", ".js", ".jar", ".iso", ".ts", ".unknown", ".zip"):
        assert viewers.options(journal, "x" + suffix).automatic(suffix) is None
    viewers.remember(journal, ".py", VIEWER)
    assert not viewers.options(journal, "x.py").automatic(".py")
    viewers.remember(journal, ".zip", VIEWER)
    assert viewers.options(journal, "docs.zip").automatic(".zip") == VIEWER


def test_chooser_keyboard_and_manual_viewer_fallback(window, qtbot, monkeypatch):
    d = open_with.AppPicker(window, "README", Options([], None, None), open_with.FileMethod.DRIVER)
    qtbot.addWidget(d)
    d.show()
    assert not d.always.isVisible() and not d.open.isEnabled()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (sys.executable, ""))
    d.browse.click()
    assert d.open.isEnabled()
    qtbot.keyClick(d.list, Qt.Key_Return)
    assert d.choice.viewer.key == sys.executable and d.choice.remember is None


def test_choose_preferred_app_once_and_clear_for_next_use(window, qtbot):
    d = open_with.AppPicker(
        window, "docs.zip", Options([VIEWER], VIEWER, None), open_with.FileMethod.DRIVER
    )
    qtbot.addWidget(d)
    assert d.always.isChecked()
    d.always.setChecked(False)
    QTimer.singleShot(0, d.open.click)
    assert d.exec()
    assert d.choice.remember is False


def test_direct_player_receives_only_one_url(monkeypatch, tmp_path):
    player = tmp_path / "VLC.exe"
    player.touch(mode=0o700)
    viewer = viewers.program(player, ".mp4")
    assert viewer.streams
    process = Mock()
    process.startDetached.return_value = True
    monkeypatch.setattr(viewers, "QProcess", lambda: process)
    with closing(Access("Test #1.mp4", 3, lambda a, b: b"abc"[a : a + b]).start()) as file:
        viewers.launch(viewer, file, None)
        process.setProgram.assert_called_once_with(str(player))
        process.setArguments.assert_called_once_with([file.url])
        process.startDetached.return_value = False
        with pytest.raises(OSError):
            viewers.launch(viewer, file, None)
    assert not viewers.program(player, ".zip").streams
    with pytest.raises(ValueError):
        viewers.program(Path("VLC.exe"), ".mp4")


def test_launch_env_removes_bundle_paths(monkeypatch):
    monkeypatch.setattr(viewer_env, "sys", SimpleNamespace(platform="linux", _MEIPASS="/bun"))
    monkeypatch.setenv("PATH", os.pathsep.join(("/bun/qt", "/bin")))
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bun")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/normal")
    monkeypatch.setenv("_PYI_TEMP", "internal")
    env = viewer_env.launch_env()
    assert env["LD_LIBRARY_PATH"] == "/normal" and env["PATH"] == "/bin"
    assert "_PYI_TEMP" not in env
    assert os.environ["LD_LIBRARY_PATH"] == "/bun"


def test_registered_player_outside_typical_folders_remains_a_stream(window, monkeypatch, tmp_path):
    player = tmp_path / "vlc.exe"
    player.touch(mode=0o700)
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [(str(player), "VLC")])
    monkeypatch.setattr(viewers.desktop, "default_handler", lambda name: str(player))
    chosen = viewers.program(player, ".mp4")
    viewers.remember(window.db, ".mp4", chosen)
    options = viewers.options(window.db, "Presentation.MP4")
    assert options.apps == [chosen] and options.preferred == options.default == chosen
    assert options.automatic(".mp4").streams


@pytest.mark.parametrize("existing", [False, True], ids=["library", "active-stream"])
@pytest.mark.parametrize("busy", [False, True], ids=["closed", "retry"])
def test_wireless_cancelled_mount_cleanup(window, monkeypatch, qtbot, existing, busy):
    panel = wireless.Wireless(window)
    qtbot.addWidget(panel)
    panel.peer = Mock(closed=False, vault_id="host", free=1024)
    item = SimpleNamespace(
        name="notes.txt", size=1, oid="12345678", vault="host", key=bytes(32), source=None
    )
    panel.library = Mock()
    panel.library.items.return_value = [item]
    panel.refresh("")
    mount = Mock()
    mount.close.side_effect = [OSError("busy"), None] if busy else None
    launch = Mock()
    monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(VIEWER))
    monkeypatch.setattr(open_with.FileMount, "start", lambda self: mount)
    monkeypatch.setattr(viewers, "launch", launch)
    if existing:
        panel.prepare_reader(item)
        panel.show_bytes(b"x")
        bridge = panel.bridge = Mock()
        panel.reader_with_button.click()
    else:
        panel.open_with_button.click()
    reader = panel.reader
    panel.stop.click()
    qtbot.waitUntil(lambda: panel.job is None)
    launch.assert_not_called()
    mount.close.assert_called_once()
    if busy:
        panel.poll()
        assert panel.mount is mount and not panel.reader and reader.closed
        assert not panel.pages.isEnabled() and panel.stop.text() == "Retry unmount"
        if existing:
            bridge.close.assert_called_once()
        panel.stop.click()
        assert mount.close.call_count == 2
    if existing and not busy:
        assert panel.reader is reader and not reader.closed and panel.data == b"x"
        assert panel.bridge is bridge and panel.pages.currentIndex() == 3
        bridge.close.assert_not_called()
    else:
        assert not panel.reader and reader.closed and not panel.bridge
        assert panel.pages.currentIndex() == 2 and not panel.body.toPlainText()
    assert panel.pages.isEnabled() and panel.stop.text() == "Disconnect"
    assert not panel.mount and not window.errors
    panel.reject()


@pytest.mark.parametrize("disconnect", [True, False])
def test_wireless_existing_stream_survives_a_failed_second_open(
    window, monkeypatch, qtbot, tmp_path, disconnect
):
    root = tmp_path.resolve()
    panel = wireless.Wireless(window)
    qtbot.addWidget(panel)
    with closing(Host(root, "127.0.0.1", loopback=True).start()) as host:
        panel.connected(Peer.connect(host.invite, loopback=True))
        source = root / "session.mp4"
        source.write_bytes(b"example")
        panel.library.store(panel.peer, source)
        panel.refresh("")
        monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(PLAYER))
        monkeypatch.setattr(viewers, "launch", Mock())
        panel.open_with_button.click()
        bridge = panel.bridge
        assert bridge._server and not panel.data
        if disconnect:
            monkeypatch.setattr(window, "warn", lambda error: panel.disconnect_peer())
            viewers.launch.side_effect = OSError("viewer error")
            panel.reader_with_button.click()
            assert not panel.reader and not panel.bridge and not bridge._server
            assert panel.pages.currentIndex() == 0
        else:
            monkeypatch.setattr(open_with, "choose", lambda *a, **kw: open_with.Choice(VIEWER))
            monkeypatch.setattr(open_with.FileMount, "start", Mock(side_effect=OSError("driver")))
            panel.reader_with_button.click()
            qtbot.waitUntil(lambda: not panel.job)
            assert window.errors == ["driver"]
            assert panel.bridge is bridge and bridge._server and panel.reader
            assert bridge.read(0, 7) == b"example"
            assert panel.pages.currentIndex() == 3
            panel.close_file()
        panel.reject()
