"""Automatic trusted reconnect is opt-in per storage ID, never implicit on launch."""

import threading
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest

from borrowspace import storage
from borrowspace.journal import Journal
from borrowspace.pool import dialog as pool_dialog
from borrowspace.pool.dialog import VirtualDrive
from borrowspace.window import Window
from borrowspace.wireless import dialog, reconnect, trust_ui
from borrowspace.wireless.peer import Host, PoolPeer
from borrowspace.wireless.trust import BORROWER, Pairing, TrustStore

LOCAL = "127.0.0.1"
ADDRESS = "192.168.1.54"
PASSWORD = "test pairing password"


@pytest.fixture
def session(qtbot, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    host_dir = root / "store"
    host_dir.mkdir()
    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    monkeypatch.setattr(dialog, "confirm", lambda *a: True)
    monkeypatch.setattr(pool_dialog, "confirm", lambda *a: True)
    parent = Window(Journal(root / "laptop" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(parent)
    errors = []
    parent.warn = errors.append
    store = TrustStore(parent.db.path.parent)
    prompts = []
    attempts = []
    answers = []

    def unlock(*args):
        prompts.append(args[2])
        return answers.pop(0)

    monkeypatch.setattr(reconnect.QInputDialog, "getText", unlock)

    def open_drive():
        panel = VirtualDrive(parent)
        qtbot.addWidget(panel)
        # Drive the retry timer explicitly rather than sleeping through network backoff.
        panel.reconnect.timer.setInterval(60000)
        panel.show()
        qtbot.waitUntil(lambda: not panel.job, timeout=15000)
        return panel

    panel = open_drive()
    with closing(Host(host_dir, LOCAL, loopback=True).start()) as host:
        peer = PoolPeer.connect(host.invite, loopback=True)
        drive = panel.pool.add_wireless(peer, 100000)
        identity = replace(Pairing.request(peer), address=ADDRESS)
        owner = host.pending
        store.save(identity, PASSWORD)
        file = root / "demo.dat"
        file.write_bytes(b"Read after reconnect")
        item = panel.pool.store(file)
        panel.pool.disconnect(drive.id)
    vault = identity.vault_id
    panel.refresh()
    qtbot.waitUntil(lambda: not panel.job, timeout=15000)
    assert not panel.reconnect.pending and not store.asks(vault)
    assert not panel.reconnect.timer.isActive()

    def restart():
        return Host(host_dir, LOCAL, pairing=owner, loopback=True).start()

    s = SimpleNamespace(
        panel=panel,
        restart=restart,
        open_drive=open_drive,
        vault=vault,
        store=store,
        prompts=prompts,
        attempts=attempts,
        answers=answers,
        errors=errors,
        host=restart(),
        item=item,
        file=file,
    )
    connect = PoolPeer.connect_trusted

    def local_dial(pairing, address, *, watch=None):
        attempts.append(address)
        return connect(pairing, LOCAL, loopback=True, port=s.host.port, watch=watch)

    monkeypatch.setattr(PoolPeer, "connect_trusted", local_dial)
    try:
        yield s
    finally:
        qtbot.waitUntil(lambda: not s.panel.job, timeout=15000)
        s.panel.reconnect.stop()
        s.panel.pool.close()
        s.host.close()


def _choose(panel, action, qtbot, monkeypatch):
    def select(form):
        button = getattr(form, action)
        assert not button.isHidden()
        button.click()
        return form.result()

    monkeypatch.setattr(trust_ui._Chooser, "exec", select)
    trust_ui.manage_computer(panel)
    qtbot.waitUntil(lambda: not panel.job, timeout=15000)


def _tick(panel, qtbot):
    controller = panel.reconnect
    controller.tick()
    if controller.attempt:
        qtbot.waitUntil(lambda: controller.attempt.done.is_set(), timeout=15000)
        controller.tick()
    qtbot.waitUntil(lambda: not panel.job, timeout=15000)


def test_automatic_restart_cancel_sleep_recovery_and_stop(session, qtbot, monkeypatch):
    s = session
    panel = s.panel
    s.answers.append((PASSWORD, True))
    _choose(panel, "automatic", qtbot, monkeypatch)
    assert s.vault in panel.reconnect.active and s.store.asks(s.vault)
    assert not s.attempts and not s.errors
    marker = next(s.store.root.glob("*.ask"))
    assert marker.read_bytes() == b"Ask before reconnecting\n"
    assert s.vault[:8] in s.prompts[0]
    _tick(panel, qtbot)
    assert s.attempts == [ADDRESS] and panel.drives[0].online
    assert panel.drives[0].limit == 100000
    assert panel.pool.read(s.item, 0, s.item.size) == s.file.read_bytes()

    # A vanished host first appears as a broken idle connection, then a failed dial.
    s.host.close()
    panel.reconnect.active[s.vault].due = 0
    _tick(panel, qtbot)
    assert not panel.drives[0].online
    _tick(panel, qtbot)
    assert len(s.attempts) == 2 and panel.reconnect.active[s.vault].delay == 4
    _tick(panel, qtbot)
    assert len(s.attempts) == 2
    s.host = s.restart()
    panel.reconnect.active[s.vault].due = 0
    _tick(panel, qtbot)
    assert panel.drives[0].online and panel.reconnect.active[s.vault].delay == 2
    assert panel.pool.read(s.item, 0, s.item.size) == s.file.read_bytes()

    panel.connection_action()
    qtbot.waitUntil(lambda: not panel.job, timeout=15000)
    assert not panel.drives[0].online and not panel.reconnect.active
    assert not panel.reconnect.timer.isActive() and s.store.asks(s.vault)
    panel.close()
    qtbot.waitUntil(lambda: not panel.isVisible(), timeout=15000)
    assert panel.reconnect.stopped
    panel = s.panel = s.open_drive()
    assert panel.reconnect.pending == [s.vault]
    assert len(s.attempts) == 3
    s.answers.append(("", False))
    _tick(panel, qtbot)
    assert len(s.attempts) == 3 and not panel.reconnect.timer.isActive()
    panel.refresh()
    qtbot.waitUntil(lambda: not panel.job, timeout=15000)
    assert not panel.reconnect.pending
    s.answers.append((PASSWORD, True))
    _choose(panel, "resume", qtbot, monkeypatch)
    _tick(panel, qtbot)
    assert panel.drives[0].online and not s.errors
    _choose(panel, "disable", qtbot, monkeypatch)
    assert not panel.reconnect.active and not panel.drives[0].online
    assert not marker.exists() and s.store.saved(BORROWER) == [s.vault]


def test_skip_bad_unlock_and_forget_during_retry(session, qtbot, monkeypatch):
    s = session
    panel = s.panel
    s.answers.append(("incorrect password", True))
    _choose(panel, "automatic", qtbot, monkeypatch)
    assert s.errors and not s.attempts and not s.store.asks(s.vault)
    assert not panel.reconnect.active
    s.answers.append((PASSWORD, True))
    _choose(panel, "automatic", qtbot, monkeypatch)
    gate = threading.Event()
    released = threading.Event()

    def pending(*args, watch):
        gate.set()
        assert released.wait(10)
        watch(None)
        pytest.fail("a cancelled dial continued")

    monkeypatch.setattr(PoolPeer, "connect_trusted", pending)
    panel.reconnect.tick()
    attempt = panel.reconnect.attempt
    assert gate.wait(3)
    try:
        _choose(panel, "forget", qtbot, monkeypatch)
        assert not panel.reconnect.active and not panel.reconnect.attempt
        assert not s.store.saved(BORROWER) and not s.store.asks(s.vault)
    finally:
        released.set()
    assert attempt.done.wait(3)
    assert attempt.cancelled and not panel.drives[0].online
    assert not list(s.store.root.iterdir())
    assert s.file.exists()


def test_after_restart_unlock_is_explicit_and_never_persisted(session, qtbot):
    s = session
    s.store.set_prompt(s.vault, True)
    panel = s.panel
    panel.close()
    qtbot.waitUntil(lambda: not panel.isVisible(), timeout=15000)
    panel = s.panel = s.open_drive()
    assert not s.attempts and not s.prompts
    s.answers.append((PASSWORD, True))
    _tick(panel, qtbot)
    assert len(s.prompts) == 1 and not s.attempts
    _tick(panel, qtbot)
    assert panel.drives[0].online and s.attempts == [ADDRESS]
    for path in s.store.root.iterdir():
        assert PASSWORD.encode() not in path.read_bytes()
        assert ADDRESS.encode() not in path.read_bytes()
    panel.close()
    qtbot.waitUntil(lambda: not panel.isVisible(), timeout=15000)
    assert not panel.reconnect.active and not panel.reconnect.timer.isActive()
    assert not panel.pool.peers
