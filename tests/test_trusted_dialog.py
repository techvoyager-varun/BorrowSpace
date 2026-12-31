"""Drive the trust controls across a real private loopback connection."""

from pathlib import Path

from borrowspace.journal import Journal
from borrowspace.pool.dialog import VirtualDrive
from borrowspace.window import Window
from borrowspace.wireless import dialog, trust_ui
from borrowspace.wireless.peer import Host, PoolPeer
from borrowspace.wireless.trust import BORROWER, HOST, TrustStore


def test_explicit_pair_both_sides_share_reconnect_request_and_revoke(qtbot, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    laptop = Window(Journal(root / "laptop" / "sessions.sqlite"), animate=False)
    desktop = Window(Journal(root / "desktop" / "sessions.sqlite"), animate=False)
    errors, codes = [], []
    for window in (laptop, desktop):
        qtbot.addWidget(window)
        monkeypatch.setattr(window, "warn", errors.append)
    monkeypatch.setattr(dialog, "interfaces", lambda: {"127.0.0.1": "Test"})
    monkeypatch.setattr(dialog, "confirm", lambda *args: True)
    monkeypatch.setattr(trust_ui.QMessageBox, "information", lambda *args: codes.append(args[-1]))
    owner = dialog.Wireless(desktop)
    borrower = VirtualDrive(laptop)
    for panel in (owner, borrower):
        qtbot.addWidget(panel)
        panel.show()
    host_store = TrustStore(desktop.db.path.parent)
    guest_store = TrustStore(laptop.db.path.parent)
    folder = root / "store"
    folder.mkdir()

    def finish():
        qtbot.waitUntil(lambda: owner.job is None and borrower.job is None, timeout=25000)
        assert not errors

    finish()
    try:
        host = Host(folder, "127.0.0.1", limit=10**9, loopback=True).start()
        owner.host_started(host)
        peer = PoolPeer.connect(host.invite, loopback=True)
        drive = borrower.pool.add_wireless(peer)
        borrower.refresh(drive_id=drive.id)
        finish()
        vault = drive.vault_id
        owner.poll()
        assert not owner.approve.isVisible()
        assert not host_store.saved(HOST) and not guest_store.saved(BORROWER)

        def choose(widget):
            assert widget.device.currentData() == vault
            widget.choose(widget.mode)
            return widget.result()

        monkeypatch.setattr(trust_ui._Chooser, "exec", choose)
        monkeypatch.setattr(trust_ui, "_unlock", lambda *a: None)
        trust_ui.manage_computer(borrower)
        assert owner.host.pending is None and not borrower.job
        monkeypatch.setattr(
            trust_ui,
            "_unlock",
            lambda panel, _: "host test only!" if panel is owner else "guest test only!",
        )
        trust_ui.manage_computer(borrower)
        finish()
        owner.poll()
        assert len(codes) == 1 and owner.host.pending.code in codes[0]
        assert guest_store.saved(BORROWER) == [vault] and not host_store.saved(HOST)
        assert owner.approve.isVisible()
        monkeypatch.setattr(dialog, "confirm", lambda *args: False)
        owner.approve.click()
        assert not owner.job and not host_store.saved(HOST)
        monkeypatch.setattr(dialog, "confirm", lambda *args: True)
        owner.approve.click()
        finish()
        assert host_store.saved(HOST) == [vault]
        assert owner.forget_host.isVisible() and not owner.approve.isVisible()
        borrower.pool.disconnect(drive.id)
        borrower.refresh(drive_id=drive.id)
        finish()
        owner.stop.click()
        assert owner.host is None

        monkeypatch.setattr(trust_ui, "Host", lambda *a, **kw: Host(*a, loopback=True, **kw))
        monkeypatch.setattr(
            trust_ui.QFileDialog, "getExistingDirectory", lambda *a, **kw: str(folder)
        )
        owner.trusted.click()
        finish()
        assert owner.host.trusted and owner.host.status == "Waiting" and not owner.invite.text()
        trusted = PoolPeer.connect_trusted
        monkeypatch.setattr(
            PoolPeer,
            "connect_trusted",
            lambda p, address: trusted(p, address, loopback=True, port=owner.host.port),
        )
        trust_ui.manage_computer(borrower)
        finish()
        assert borrower.drives[0].online
        source = root / "picture.dat"
        source.write_bytes(b"photo archive")
        item = borrower.pool.store(source)
        assert borrower.pool.read(item, 0, item.size) == source.read_bytes()
        owner.poll()
        assert owner.return_space.isVisible()
        monkeypatch.setattr(trust_ui.QInputDialog, "getDouble", lambda *a: (0.001, True))
        owner.return_space.click()
        borrower.check_storage()
        finish()
        assert owner.host.requested_bytes == owner.host.used > 0
        assert "Host requests" in trust_ui.request_hint(borrower.drives[0])
        owner.return_space.click()
        assert owner.host.return_target is None
        owner.poll()
        assert owner.return_all.isVisible()
        owner.return_all.click()
        owner.poll()
        assert owner.host.return_target == 0 and not owner.return_all.isVisible()
        borrower.check_storage()
        finish()
        assert borrower.drives[0].free == 0 and owner.host.requested_bytes == owner.host.used
        assert borrower.pool.read(item, 0, item.size) == source.read_bytes()
        owner.return_space.click()
        assert owner.host.return_target is None
        # Revoking must end a live connection even before the borrower forgets it.
        owner.forget_host.click()
        finish()
        assert not host_store.saved(HOST) and owner.host is None
        borrower.check_storage()
        finish()
        assert not borrower.drives[0].online and guest_store.saved(BORROWER) == [vault]

        def forget(widget):
            widget.choose("forget")
            return widget.result()

        monkeypatch.setattr(trust_ui._Chooser, "exec", forget)
        trust_ui.manage_computer(borrower)
        finish()
        assert not borrower.drives[0].online and not guest_store.saved(BORROWER)
        assert source.read_bytes() == b"photo archive"
        assert len(list(Path(folder).rglob("*.bsw"))) == 1
    finally:
        finish()
        borrower.pool.close()
        owner.disconnect_peer()
