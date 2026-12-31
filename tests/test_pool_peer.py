"""Wireless virtual-drive pairing, recovery and interruption over real loopback TLS."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest

from borrowspace.wireless import peer
from borrowspace.wireless.peer import Host, Peer, PoolPeer

LOCAL = "127.0.0.1"
OID = "ab" * 16
DATA = bytes(range(256))
LIMIT = 1024


def wait_for(test):
    deadline = time.monotonic() + 5
    while not test():
        if time.monotonic() > deadline:
            pytest.fail("Pool transport did not reach the expected state.")
        time.sleep(0.01)


@pytest.fixture
def host(tmp_path):
    with closing(Host(tmp_path.resolve(), LOCAL, loopback=True, limit=LIMIT).start()) as server:
        yield server


@pytest.fixture
def client(host):
    with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
        yield link


def disconnect(host, client):
    peer._interrupt(client._peer._sock)
    wait_for(lambda: host.status == "Reconnecting")


def test_repeat_cleanup_still_requires_directory_sync(host, client, monkeypatch):
    from borrowspace import transfer

    digest = client.put(OID, len(DATA), [DATA])

    def fail(path):
        raise OSError("storage offline")

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", fail)
        for _ in range(2):
            with pytest.raises(OSError):
                client.remove(OID, digest)
    client.remove(OID, digest)
    assert client.refresh() == LIMIT


def test_read_recovers_after_a_short_network_outage(client, host, monkeypatch):
    client.put(OID, len(DATA), [DATA])
    disconnect(host, client)
    connect = peer.socket.socket.connect
    attempts = []

    def interrupted(sock, endpoint):
        attempts.append(endpoint)
        if len(attempts) < 3:
            raise ConnectionRefusedError
        return connect(sock, endpoint)

    monkeypatch.setattr(peer.socket.socket, "connect", interrupted)
    monkeypatch.setattr(peer, "_DIAL_DELAYS", (0.01, 0.02))
    assert client.read(OID, 33, 12) == DATA[33:45]
    assert attempts == [(LOCAL, host.port)] * 3 and client.vault_id == host.vault_id


def test_close_interrupts_backoff_without_another_attempt(client, host, monkeypatch):
    disconnect(host, client)
    waiting = threading.Event()

    def unavailable(sock, endpoint):
        waiting.set()
        raise ConnectionRefusedError

    monkeypatch.setattr(peer.socket.socket, "connect", unavailable)
    monkeypatch.setattr(peer, "_DIAL_DELAYS", (5,))
    with ThreadPoolExecutor(1) as worker:
        future = worker.submit(client.read, OID, 0, 1)
        assert waiting.wait(4)
        client.close()
        with pytest.raises(OSError):
            future.result(timeout=2)
    assert client.closed and client._resume is None


def test_invitation_spent_and_reads_recover_on_same_storage(host, tmp_path):
    invitation = host.invite
    with pytest.raises(ValueError):
        PoolPeer.connect(invitation)
    with closing(PoolPeer.connect(invitation, loopback=True)) as link:
        assert link._peer._sock.version() == "TLSv1.3"
        assert host.status == "Connected" and not host.invite
        assert link.vault_id == host.vault_id
        link.put(OID, len(DATA), [DATA])
        for _ in range(2):
            original = link._peer
            disconnect(host, link)
            with pytest.raises(OSError):
                PoolPeer.connect(invitation, loopback=True)
            with pytest.raises(OSError):
                Peer.connect(invitation, loopback=True)
            with ThreadPoolExecutor(4) as workers:
                offsets = range(0, 220, 11)
                result = list(workers.map(lambda i: link.read(OID, i, 30), offsets))
            assert result == [DATA[i : i + 30] for i in offsets]
            assert original.closed and link._peer is not original
            assert host.status == "Connected" and not host.invite
            assert link.free == LIMIT - len(DATA) and link.vault_id == host.vault_id
    assert link.closed and link._resume is None
    wait_for(lambda: host.status == "Disconnected")
    assert {p.name for p in (tmp_path / peer._FOLDER).iterdir()} == {"vault-id", OID + ".bsw"}


def test_refresh_is_explicit_and_reflects_host_capacity(client, host, tmp_path, monkeypatch):
    disk = peer.storage.volume(tmp_path)
    original = client._peer
    monkeypatch.setattr(peer.storage, "volume", lambda _: disk)
    disk = replace(disk, free=peer._RESERVE + 27)
    assert client.free == LIMIT and client.refresh() == 27
    assert client.free == 27 and client._peer._sock.gettimeout() == peer._TIMEOUT
    disconnect(host, client)
    disk = replace(disk, free=peer._RESERVE + 4096)
    assert not client.closed and client.free == 27 and host.status == "Reconnecting"
    assert client.refresh() == LIMIT
    assert client._peer is not original and host.status == "Connected"
    disk = replace(disk, key="different")
    with pytest.raises(OSError, match="refused"):
        client.refresh()
    assert not client.closed and client._peer._sock.gettimeout() == peer._TIMEOUT
    assert [p.name for p in (tmp_path / peer._FOLDER).iterdir()] == ["vault-id"]


def test_refresh_times_out_behind_busy_transfer_without_disrupting_it(client, monkeypatch):
    monkeypatch.setattr(peer, "_REFRESH_TIMEOUT", 0.15)
    with client._operation, pytest.raises(TimeoutError, match="still running"):
        client.refresh()
    assert not client.closed and client.refresh() == LIMIT


def test_stalled_refresh_does_not_start_another_timeout(client, monkeypatch):
    proceed = threading.Event()
    free = peer._Vault.free

    def paused(vault):
        assert proceed.wait(5)
        return free(vault)

    monkeypatch.setattr(peer, "_REFRESH_TIMEOUT", 0.2)
    monkeypatch.setattr(peer._Vault, "free", paused)
    try:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            client.refresh()
        assert time.monotonic() - start < 3
        assert client.closed and client._resume is None
    finally:
        proceed.set()


def test_partial_range_is_discarded_and_retried_from_the_start(client, monkeypatch):
    client.put(OID, len(DATA), [DATA])
    original = client._peer
    recv = peer._recv

    def interrupted(sock, size, **kwargs):
        if sock is original._sock and size == 93:
            assert recv(sock, 17, **kwargs) == DATA[12:29]
            peer._interrupt(sock)
            raise OSError("Connection lost mid-range")
        return recv(sock, size, **kwargs)

    monkeypatch.setattr(peer, "_recv", interrupted)
    assert client.read(OID, 12, 93) == DATA[12:105]
    assert original.closed and client._peer is not original


def test_stop_releases_an_idle_host(host, client):
    host.close()
    wait_for(lambda: host._active is None)
    assert host.status == "Stopped"
    assert not host.invite


def test_host_panel_identifies_storage_through_reconnect(qtbot, host, tmp_path, monkeypatch):
    from borrowspace.journal import Journal
    from borrowspace.window import Window
    from borrowspace.wireless import dialog

    window = Window(Journal(tmp_path.resolve() / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(dialog, "interfaces", lambda: {})
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.host_started(host)
    identifier = f"Storage ID {host.vault_id[:8]}"
    assert identifier in panel.note.text() and panel.invite.text()
    with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
        panel.poll()
        assert identifier in panel.note.text() and not panel.invite.text()
        disconnect(host, link)
        panel.poll()
        assert identifier in panel.note.text() and panel.badge.text() == "Reconnecting"
        panel.stop.click()
        assert host.status == "Stopped" and panel.host is None


def test_reconnect_keeps_original_pin(host, client, tmp_path):
    client.put(OID, len(DATA), [DATA])
    disconnect(host, client)
    directory = tmp_path.resolve() / "other"
    directory.mkdir()
    with closing(Host(directory, LOCAL, loopback=True).start()) as other:
        address, _, pin = client._endpoint
        client._endpoint = address, other.port, pin
        with pytest.raises(OSError, match="does not match"):
            client.read(OID, 0, 2)
        assert client.closed and client._resume is None
        with closing(Peer.connect(other.invite, loopback=True)) as ordinary:
            assert ordinary.vault_id == other.vault_id


def test_reconnect_requires_the_original_vault(host, client, monkeypatch):
    client.put(OID, len(DATA), [DATA])
    disconnect(host, client)
    serve = peer._Vault.serve

    def different_vault(vault, sock, resume):
        # Keep the same certificate, but report another storage ID on reconnect.
        monkeypatch.setattr(vault, "free", lambda: LIMIT)
        vault.vault_id = bytes(16)
        return serve(vault, sock, resume)

    monkeypatch.setattr(peer._Vault, "serve", different_vault)
    with pytest.raises(OSError, match="original folder"):
        client.read(OID, 0, 2)
    assert client.closed and client.vault_id == host.vault_id


@pytest.mark.parametrize("stop", [False, True])
def test_host_stop_and_expiry_revoke_reconnect(host, client, monkeypatch, stop):
    if not stop:
        monkeypatch.setattr(peer, "_RECONNECT_GRACE", 0.15)
    client.put(OID, len(DATA), [DATA])
    peer._interrupt(client._peer._sock)
    if stop:
        wait_for(lambda: host.status == "Reconnecting")
        host.close()
        assert host.status == "Stopped"
    else:
        wait_for(lambda: host.status == "Disconnected")
    with pytest.raises(OSError):
        client.read(OID, 0, 3)
    assert client.closed and client._resume is None


def test_old_host_reports_upgrade_and_keeps_ordinary_pairing(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(peer.ssl, "HAS_ALPN", False)
        host = Host(tmp_path.resolve(), LOCAL, loopback=True).start()
    with closing(host):
        invitation = host.invite
        with pytest.raises(OSError, match="Update Borrow Space"):
            PoolPeer.connect(invitation, loopback=True)
        with closing(Peer.connect(invitation, loopback=True)) as ordinary:
            with pytest.raises(OSError, match="refused"):
                ordinary.remove(OID, "0" * 64)
            ordinary.put(OID, len(DATA), [DATA])
            assert ordinary.read(OID, 0, 5) == DATA[:5]


def test_conditional_cleanup_checks_storage_digest_and_quota(host, client, tmp_path):
    digest = client.put(OID, len(DATA), [DATA])
    original = client._peer
    with pytest.raises(OSError, match="refused"):
        client.put("cc" * 16, LIMIT, [bytes(LIMIT)])
    with pytest.raises(OSError, match="refused"):
        client.remove(OID, "0" * 64)
    with pytest.raises(OSError, match="refused"):
        client.read(OID, len(DATA), 1)
    assert original is client._peer and client.read(OID, 0, len(DATA)) == DATA
    client.remove(OID, digest)
    client.remove(OID, digest)
    assert client.free == LIMIT
    marker = tmp_path / peer._FOLDER / "vault-id"
    marker.write_bytes(b"0" * 32)
    with pytest.raises(OSError, match="refused"):
        client.remove(OID, digest)
    assert client._peer is original and host.status == "Connected"


def test_read_retried_only_once(client, monkeypatch):
    attempts = []

    def dropped(conn, *args):
        attempts.append(conn)
        conn.close()
        raise OSError("Interrupted")

    monkeypatch.setattr(Peer, "read", dropped)
    with pytest.raises(OSError, match="Interrupted"):
        client.read(OID, 0, 8)
    assert len(attempts) == 2 and attempts[0] is not attempts[1]
    assert client.closed and client._resume is None


@pytest.mark.parametrize("operation", ["put", "remove"])
def test_lost_ack_does_not_repeat_mutations(host, client, tmp_path, monkeypatch, operation):
    obj = tmp_path / peer._FOLDER / (OID + ".bsw")
    if operation == "remove":
        digest = client.put(OID, len(DATA), [DATA])
    original = getattr(Peer, operation)
    calls = []

    def count(conn, *args):
        calls.append(conn)
        return original(conn, *args)

    monkeypatch.setattr(Peer, operation, count)
    if operation == "put":
        inspect_copy = peer.transfer.inspect_copy

        def lose_ack(*args):
            result = inspect_copy(*args)
            peer._interrupt(host._active)
            return result

        monkeypatch.setattr(peer.transfer, "inspect_copy", lose_ack)
        with pytest.raises(OSError):
            client.put(OID, len(DATA), [DATA])
        assert obj.read_bytes() == DATA
    else:
        remove = peer._Vault._remove

        def lose_ack(vault, sock, *args):
            remove(vault, sock, *args)
            peer._interrupt(sock)

        monkeypatch.setattr(peer._Vault, "_remove", lose_ack)
        with pytest.raises(OSError):
            client.remove(OID, digest)
        assert not obj.exists()
    assert len(calls) == 1 and client.closed and client._resume is None


def test_close_cancels_an_upload_and_cleans_partial(host, client, tmp_path):
    folder = tmp_path / peer._FOLDER
    proceed = threading.Event()

    def chunks():
        yield DATA[:1]
        assert proceed.wait(8)
        yield DATA[1:]

    with ThreadPoolExecutor(1) as worker:
        future = worker.submit(client.put, OID, len(DATA), chunks())
        try:
            wait_for(lambda: any(folder.glob("*.partial")))
            client.close()
        finally:
            proceed.set()
        with pytest.raises(OSError):
            future.result(timeout=5)
    assert client.closed and client._resume is None
    wait_for(lambda: host.status == "Reconnecting")
    assert [p.name for p in folder.iterdir()] == ["vault-id"]


def test_close_cancels_blocked_reconnect(host, client, monkeypatch):
    client.put(OID, len(DATA), [DATA])
    disconnect(host, client)
    waiting = threading.Event()
    proceed = threading.Event()
    serve = peer._Vault.serve

    def blocked(vault, sock, resume):
        waiting.set()
        assert proceed.wait(8)
        return serve(vault, sock, resume)

    monkeypatch.setattr(peer._Vault, "serve", blocked)
    with ThreadPoolExecutor(1) as worker:
        future = worker.submit(client.read, OID, 0, 1)
        try:
            assert waiting.wait(5)
            client.close()
            with pytest.raises(OSError):
                future.result(timeout=3)
            assert future.done() and client.closed
            assert client._resume is None and client._pending is None
        finally:
            proceed.set()
