"""Drive nearby pairing and both background surfaces with temporary host folders."""

import socket
from contextlib import closing

import pytest
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog

from borrowspace.journal import Journal
from borrowspace.pool.dialog import Invitation
from borrowspace.window import Window
from borrowspace.wireless import background, dialog, nearby, nearby_ui
from borrowspace.wireless.peer import Host, PoolPeer

ADDRESS = "127.0.0.1"
ADAPTER = nearby.Adapter(ADDRESS, 8, loopback=True)


@pytest.fixture
def share(qtbot, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(dialog, "interfaces", lambda: {ADDRESS: "Synthetic adapter"})
    monkeypatch.setattr(dialog, "confirm", lambda *_: True)
    monkeypatch.setattr(nearby_ui, "adapters", lambda: [(ADAPTER, "Test only")])
    window = Window(Journal(root / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    window.show()
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.show()
    with closing(Host(root, ADDRESS, loopback=True).start()) as host:
        panel.host_started(host)
        try:
            yield window, panel, host
        finally:
            session = getattr(window, "background_sharing", None)
            if session and session.host:
                session.stop()
            panel.disconnect_peer()


def test_pick_request_approve_and_connect_without_copying(qtbot, share, monkeypatch):
    window, panel, host = share
    packets = []
    monkeypatch.setattr(socket.socket, "sendto", lambda s, data, addr: packets.append(data))
    monkeypatch.setattr(nearby.Roster, "start", lambda self: self)
    assert not panel.background.isVisible() and panel.nearby.toggle.isVisible()
    assert panel.nearby.offer is None
    panel.nearby.toggle.click()
    qtbot.waitUntil(lambda: bool(packets))
    offer = panel.nearby.offer
    picker = nearby_ui.Picker(window, False)
    qtbot.addWidget(picker)
    picker.show()
    picker.roster.record(packets[0], ADDRESS, nearby.time.monotonic())
    picker.poll()
    assert picker.devices.count() == 1
    assert nearby_ui.display_name(offer.label) in picker.devices.item(0).text()
    picker.devices.setCurrentRow(0)
    picker.next.click()
    qtbot.waitUntil(lambda: picker.code.isVisible() and panel.nearby.controls.isVisible())
    assert picker.code.text() == panel.nearby.code.text()
    picker.next.click()
    assert not picker.result_value
    panel.nearby.approve.click()
    qtbot.waitUntil(lambda: picker.result_value is not None)
    assert not picker.timer.isActive() and picker.result_value == host.invite
    # The virtual-drive invitation control uses exactly the same private flow.
    monkeypatch.setattr(
        nearby_ui.Picker,
        "exec",
        lambda form: (setattr(form, "result_value", picker.result_value), QDialog.Accepted)[1],
    )
    form = Invitation(window)
    qtbot.addWidget(form)
    form.find.click()
    assert form.code.text() == host.invite and form.result() == QDialog.Accepted
    with closing(PoolPeer.connect(form.code.text(), loopback=True)):
        qtbot.waitUntil(lambda: panel.background.isVisible() and not panel.nearby.offer)
        assert not panel.nearby.toggle.isVisible()
        assert not panel.invite.text()


def test_discovery_is_optional_and_stops_with_share(share, monkeypatch):
    _, panel, host = share
    packets = []
    monkeypatch.setattr(socket.socket, "sendto", lambda s, data, addr: packets.append(data))
    monkeypatch.setattr(dialog, "confirm", lambda *_: False)
    panel.nearby.toggle.click()
    assert panel.nearby.offer is None
    monkeypatch.setattr(dialog, "confirm", lambda *_: True)
    panel.nearby.toggle.click()
    offer = panel.nearby.offer
    assert offer and host.invite
    panel.close()
    assert offer.stopped.wait(1)
    assert not host.invite and host.status == "Stopped"


def test_trusted_picker_only_supplies_an_address(qtbot, share, monkeypatch):
    window, _, _ = share
    monkeypatch.setattr(nearby.Roster, "start", lambda self: self)
    dialog = nearby_ui.Picker(window, True)
    qtbot.addWidget(dialog)
    packet = nearby._PACKET.pack(nearby._MAGIC, b"trusted!", 1, nearby.PORT)
    dialog.roster.record(packet, ADDRESS, nearby.time.monotonic())
    dialog.poll()
    dialog.devices.setCurrentRow(0)
    dialog.next.click()
    assert dialog.result_value == ADDRESS and not dialog.request


class _Tray(QObject):
    activated = Signal(object)
    available = True

    def __init__(self, icon, parent):
        super().__init__(parent)
        self.visible = False

    @classmethod
    def isSystemTrayAvailable(cls):
        return cls.available

    def setToolTip(self, label):
        self.tooltip = label

    def setContextMenu(self, menu):
        self.menu = menu

    def isVisible(self):
        return self.visible

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False


@pytest.mark.parametrize("tray", [False, True])
def test_opt_in_hide_lend_and_stop(share, monkeypatch, tray):
    window, panel, host = share
    monkeypatch.setattr(background, "QSystemTrayIcon", _Tray)
    monkeypatch.setattr(_Tray, "available", tray)
    with closing(PoolPeer.connect(host.invite, loopback=True)) as peer:
        panel.poll()
        monkeypatch.setattr(dialog, "confirm", lambda *_: False)
        panel.background.click()
        assert panel.host is host and not getattr(window, "background_sharing", None)
        monkeypatch.setattr(dialog, "confirm", lambda *_: True)
        panel.background.click()
        saved = window.background_sharing
        assert saved.host is host and not panel.isVisible()
        assert not panel.host and not panel.invite.text()
        assert not window.close()  # A live tray or fallback window takes over.
        assert not window.isVisible()
        assert peer.refresh() > 0
        if tray:
            assert saved.tray.isVisible() and not saved.status
            assert host.vault_id not in saved.tray.tooltip
            next(a for a in saved.menu.actions() if a.text() == "Stop sharing").trigger()
        else:
            assert not saved.tray and saved.status.isVisible()
            saved.status.close()
        assert window.isVisible() and not window.background_sharing
        assert host.status == "Stopped"
        with pytest.raises(OSError):
            peer.refresh()


def test_bring_background_host_back_to_wireless(share, monkeypatch):
    window, panel, host = share
    monkeypatch.setattr(background, "QSystemTrayIcon", _Tray)
    with closing(PoolPeer.connect(host.invite, loopback=True)):
        panel.poll()
        panel.background.click()
        saved = window.background_sharing
        assert saved.tray and saved.tray.isVisible()
        monkeypatch.setattr(_Tray, "available", False)
        saved.update()
        assert not saved.tray and saved.status.isVisible()
        seen = []

        def restored():
            view = QApplication.activeModalWidget()
            seen.append((view.host is host, view.approved, window.background_sharing))
            view.reject()

        QTimer.singleShot(0, restored)
        dialog.show_wireless(window)
        assert seen == [(True, False, None)] and host.status == "Stopped"
        assert not saved.host and not panel.host


def test_return_to_main_window_if_background_host_stops(share, monkeypatch):
    window, panel, host = share
    monkeypatch.setattr(background, "QSystemTrayIcon", _Tray)
    with closing(PoolPeer.connect(host.invite, loopback=True)):
        panel.poll()
        panel.background.click()
        saved = window.background_sharing
        assert not window.close() and not window.isVisible()
        host.close()
        saved.update()
        assert not saved.timer.isActive() and not saved.tray.isVisible()
        assert window.isVisible() and not window.background_sharing
        assert window.close()
