"""Exercise the native workflow with synthetic local files and a real loopback peer."""

from contextlib import closing
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QFileDialog

from borrowspace.journal import Journal
from borrowspace.window import Window
from borrowspace.wireless import dialog
from borrowspace.wireless.peer import Host, Peer


@pytest.mark.parametrize("disconnect", [False, True])
def test_dead_folder_stops_serving_data_while_waiting_for_retry(
    qtbot, tmp_path, monkeypatch, disconnect
):
    window = Window(Journal(tmp_path / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(dialog, "interfaces", lambda: {})
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.show()
    panel.pages.setCurrentIndex(3)
    panel.peer = Mock(closed=False, free=1024)
    panel.library = Mock()
    panel.library.items.return_value = []
    panel.body.setPlainText("private")
    folder = panel.mount = Mock(running=False)
    folder.close.side_effect = [OSError("busy"), None]
    reader = panel.reader = Mock()
    bridge = panel.bridge = Mock()
    panel.poll()
    assert "Folder disconnected" in panel.note.text()
    opened = Mock()
    monkeypatch.setattr(dialog.QDesktopServices, "openUrl", opened)
    panel.open_folder()
    opened.assert_not_called()
    if disconnect:
        panel.peer.closed = True
        panel.poll()
    else:
        panel.close_file()
    panel.poll()
    folder.close.assert_called_once()
    reader.close.assert_called_once()
    bridge.close.assert_called_once()
    assert not panel.body.toPlainText() and not panel.pages.isEnabled()
    assert panel.stop.text() == "Retry unmount" and panel.mount is folder
    panel.stop.click()
    assert not panel.mount and folder.close.call_count == 2
    assert panel.pages.isEnabled() and panel.pages.currentIndex() == (0 if disconnect else 2)
    assert panel.stop.text() == ("Close" if disconnect else "Disconnect")
    panel.reject()


def test_wireless_read_and_release_flow(qtbot, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    window = Window(Journal(root / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    errors = []
    monkeypatch.setattr(window, "warn", lambda error: errors.append(str(error)))
    monkeypatch.setattr(dialog, "interfaces", lambda: {"127.0.0.1": "Test only"})
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.show()
    assert not panel.join.isEnabled()
    assert panel.limit.value() == 10
    assert not (root / "profile" / "wireless.sqlite").exists()
    with closing(Host(root, "127.0.0.1", loopback=True).start()) as host:
        connect = Peer.connect
        monkeypatch.setattr(dialog.Peer, "connect", lambda code: connect(code, loopback=True))

        def finished():
            qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
            assert not errors

        panel.code.setText(host.invite)
        panel.join.click()
        finished()
        assert panel.peer and not panel.code.text()
        assert panel.pages.currentIndex() == 2
        data = b"test first line\n" + b"a" * 9000 + b"the end"
        path = root / "reading.txt"
        path.write_bytes(data)
        monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(path)], ""))
        panel.choose_files()
        finished()
        assert path.exists() and not panel.free_button.isEnabled()
        assert panel.open_button.isEnabled()
        panel.open_button.click()
        finished()
        assert panel.body.toPlainText() == data[:4096].decode()
        panel.position.setText(str(len(data) - 7))
        panel.go()
        finished()
        assert panel.body.toPlainText() == "the end"
        panel.close_file()
        assert not panel.reader and not panel.body.toPlainText()
        monkeypatch.setattr(dialog, "password", lambda *args: "testing recovery only")
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *a, **k: (str(root / "keys.bskeys"), "")
        )
        panel.export_keys()
        finished()
        assert panel.free_button.isEnabled()
        monkeypatch.setattr(dialog, "confirm", lambda *a: False)
        panel.free_button.click()
        assert path.exists() and panel.job is None
        monkeypatch.setattr(dialog, "confirm", lambda *a: True)
        panel.free_button.click()
        finished()
        assert not path.exists() and not panel.free_button.isEnabled()
        panel.open_button.click()
        finished()
        assert panel.body.toPlainText() == data[:4096].decode()
        panel.close_file()
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(root))
        panel.finish_button.click()
        finished()
        assert path.read_bytes() == data and not panel.items
        panel.stop.click()
        assert panel.peer is None and panel.pages.currentIndex() == 0
        panel.reject()
        assert not window.db.has_active()


def test_end_host_from_titlebar_clears_private_code(qtbot, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    window = Window(Journal(root / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(dialog, "interfaces", lambda: {})
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    assert not panel.share.isEnabled()
    panel.show()
    server = Host(root, "127.0.0.1", loopback=True).start()
    panel.host_started(server)
    assert panel.invite.text()
    panel.close()
    assert not panel.invite.text() and not server.invite and server.status == "Stopped"
