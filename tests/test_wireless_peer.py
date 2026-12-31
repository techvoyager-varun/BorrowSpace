"""Real loopback TLS with synthetic data. Never contact the LAN."""

import hashlib
import ipaddress
import os
import re
import stat
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest

from borrowspace.wireless import peer
from borrowspace.wireless.peer import Host, Peer, PoolPeer
from borrowspace.wireless.trust import Pairing

LOCAL = "127.0.0.1"
OID = "ab" * 16
FOLDER = "BorrowSpace Wireless"


def test_limit_includes_existing_wireless_files_and_shrinks_on_return(tmp_path):
    for current in range(2):
        with closing(Host(tmp_path, LOCAL, loopback=True, limit=100).start()) as server:
            with closing(Peer.connect(server.invite, loopback=True)) as link:
                if not current:
                    assert link.free == 100
                    digest = link.put(OID, 85, [bytes(85)])
                assert link.free == 15
                with pytest.raises(OSError):
                    link.put("bc" * 16, 16, [bytes(16)])
                assert link.read(OID, 3, 7) == bytes(7)
                if current:
                    link.remove(OID, digest)
                    assert link.free == 100


def wait_for(test):
    deadline = time.monotonic() + 4
    while not test():
        if time.monotonic() > deadline:
            pytest.fail("Wireless host did not reach the expected state")
        time.sleep(0.01)


@pytest.fixture
def host(tmp_path):
    server = Host(tmp_path, LOCAL, loopback=True).start()
    try:
        yield server
    finally:
        server.close()


@pytest.fixture
def client(host):
    conn = Peer.connect(host.invite, loopback=True)
    try:
        yield conn
    finally:
        conn.close()


def test_only_explicit_private_addresses(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(peer.socket, "socket", no_network)
    monkeypatch.setattr(peer.socket, "getaddrinfo", no_network)
    for address in [
        "localhost",
        "192.168.0.1:123",
        "::1",
        LOCAL,
        "172.32.0.1",
        "0.0.0.0",
        "169.254.0.1",
        "100.64.0.1",
        "192.0.2.1",
    ]:
        with pytest.raises(ValueError):
            Host(tmp_path, address)
    for address in ["10.0.0.7", "172.31.1.1", "192.168.1.4"]:
        server = Host(tmp_path, address)
        assert not server.port and not server.invite
        server.close()
    assert not (tmp_path / FOLDER).exists()
    for code in [
        "",
        "not an invitation",
        "BS1." * 500,
        peer._invitation(ipaddress.IPv4Address("192.0.2.1"), 1234, bytes(32), bytes(16)),
    ]:
        with pytest.raises(ValueError):
            Peer.connect(code)


def test_pair_once_and_check_pin_before_authentication(host, monkeypatch):
    def no_dns(*args):
        pytest.fail("Hostname lookup")

    monkeypatch.setattr(peer.socket, "getaddrinfo", no_dns)
    invitation = host.invite
    assert host.status == "Waiting"
    with pytest.raises(ValueError):
        Peer.connect(invitation)  # No implicit loopback exception.
    address, port, pin, token = peer._parse(invitation, True)
    ip = ipaddress.IPv4Address(address)
    with pytest.raises(OSError, match="does not match"):
        Peer.connect(peer._invitation(ip, port, bytes(32), token), loopback=True)
    with pytest.raises(OSError):
        Peer.connect(peer._invitation(ip, port, pin, bytes(16)), loopback=True)
    conn = Peer.connect(" \n" + invitation + " ", loopback=True)
    try:
        assert conn._sock.version() == "TLSv1.3"
        assert not conn.closed
        for sock in (conn._sock, host._active):
            assert sock.getsockopt(peer.socket.IPPROTO_TCP, peer.socket.TCP_NODELAY)
        assert host.status == "Connected" and not host.invite
        assert conn.free > 0 and re.fullmatch("[a-f0-9]{32}", conn.vault_id)
        with pytest.raises(OSError):
            Peer.connect(invitation, loopback=True)
    finally:
        conn.close()
    assert conn.closed
    wait_for(lambda: host.status == "Disconnected")
    with pytest.raises(ValueError):
        host.start()


def test_expiry_and_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(peer, "_LIFETIME", 0.05)
    server = Host(tmp_path, LOCAL, loopback=True).start()
    try:
        wait_for(lambda: server.status == "Expired")
        assert not server.invite
    finally:
        server.close()


def test_round_trip_ranges_and_reopen(tmp_path, host, client):
    data = bytes(range(256)) * 32769
    chunks = (data[i : i + 333333] for i in range(0, len(data), 333333))
    digest = client.put(OID, len(data), chunks)
    assert digest == hashlib.sha256(data).hexdigest()
    root = tmp_path / FOLDER
    obj = root / (OID + ".bsw")
    assert obj.read_bytes() == data
    assert (root / "vault-id").read_text() == client.vault_id
    if os.name != "nt":
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        for entry in root.iterdir():
            assert stat.S_IMODE(entry.stat().st_mode) == 0o600
    assert client.read(OID, 256, 8 * 1024**2) == data[256:]
    with ThreadPoolExecutor(4) as workers:
        offsets = range(0, 1200, 53)
        results = workers.map(lambda i: client.read(OID, i, 53), offsets)
        assert list(results) == [data[i : i + 53] for i in offsets]
    host.close()
    with pytest.raises(OSError):
        client.read(OID, 0, 1)
    assert client.closed
    again = Host(tmp_path, LOCAL, loopback=True).start()
    try:
        new = Peer.connect(again.invite, loopback=True)
        try:
            assert new.vault_id == client.vault_id
            assert new.read(OID, 123, 78) == data[123:201]
            new.remove(OID, digest)
            assert not obj.exists()
        finally:
            new.close()
    finally:
        again.close()


def test_strict_bounds_and_no_overwrite(client, tmp_path):
    for oid in ["", "a" * 31, "a" * 33, OID.upper(), "../" * 11, "vault-id"]:
        with pytest.raises(ValueError):
            client.put(oid, 1, [b"x"])
    for offset, length in [(-1, 1), (0, -1), (0, 8 * 1024**2 + 1), (2**63, 1)]:
        with pytest.raises(ValueError):
            client.read(OID, offset, length)
    digest = client.put(OID, 3, [b"abc"])
    with pytest.raises(OSError):
        client.put(OID, 2, [b"xy"])
    with pytest.raises(OSError):
        client.read(OID, 1, 3)
    with pytest.raises(OSError):
        client.remove(OID, "0" * 64)
    assert not client.closed
    assert client.read(OID, 0, 3) == b"abc"
    obj = tmp_path / FOLDER / (OID + ".bsw")
    obj.write_bytes(b"xyz")
    with pytest.raises(OSError):
        client.remove(OID, digest)
    assert obj.read_bytes() == b"xyz"


def test_reserve_and_volume_change(client, tmp_path, monkeypatch):
    original = peer.storage.volume(tmp_path)
    disk = replace(original, free=64 * 1024**2 + 5)
    monkeypatch.setattr(peer.storage, "volume", lambda path: disk)
    with pytest.raises(OSError):
        client.put(OID, 6, [b"123456"])
    digest = client.put(OID, 5, [b"12345"])
    disk = replace(original, key="different")
    with pytest.raises(OSError):
        client.remove(OID, digest)
    with pytest.raises(OSError):
        client.read(OID, 0, 1)
    assert (tmp_path / FOLDER / (OID + ".bsw")).read_bytes() == b"12345"


@pytest.mark.parametrize("chunks", [[b"ab"], [b"abcdef"], [b"abc", b"d"]])
def test_incomplete_upload_never_publishes(host, client, tmp_path, chunks):
    with pytest.raises(ValueError):
        client.put(OID, 3, chunks)
    wait_for(lambda: host.status == "Disconnected")
    assert [p.name for p in (tmp_path / FOLDER).iterdir()] == ["vault-id"]


def test_host_stop_during_upload_removes_only_its_partial(host, client, tmp_path):
    folder = tmp_path / FOLDER
    other = folder / ".bs-other.partial"
    other.write_bytes(b"untouched")
    original = {other, folder / "vault-id"}

    def chunks():
        yield b"ab"
        wait_for(lambda: set(folder.iterdir()) > original)
        host.close()
        yield b"cd"

    with pytest.raises(OSError):
        client.put(OID, 4, chunks())
    assert host.status == "Stopped"
    wait_for(lambda: set(folder.iterdir()) == original)
    assert other.read_bytes() == b"untouched"


def test_server_must_verify_published_bytes(host, client, tmp_path, monkeypatch):
    publish = peer.transfer.publish

    def changed(stage, final):
        publish(stage, final)
        final.write_bytes(b"changed")

    monkeypatch.setattr(peer.transfer, "publish", changed)
    with pytest.raises(OSError):
        client.put(OID, 3, [b"abc"])
    wait_for(lambda: host.status == "Disconnected")
    assert (tmp_path / FOLDER / (OID + ".bsw")).read_bytes() == b"changed"


@pytest.mark.parametrize("after_rename", [True, False])
def test_trusted_reconnect_counts_uncertain_publication_once(tmp_path, monkeypatch, after_rename):
    root = tmp_path.resolve()
    with closing(Host(root, LOCAL, loopback=True).start()) as first:
        with closing(PoolPeer.connect(first.invite, loopback=True)) as link:
            borrower = Pairing.request(link)
            owner = first.pending

    def fail(*args):
        raise OSError("Storage disconnected during publication")

    with closing(Host(root, LOCAL, limit=120, pairing=owner, loopback=True).start()) as host:

        def reconnect():
            return closing(PoolPeer.connect_trusted(borrower, LOCAL, loopback=True, port=host.port))

        with reconnect() as link:
            link.put(OID, 50, [bytes(50)])
            with monkeypatch.context() as fault:
                fault.setattr(peer.transfer, "_sync_dir" if after_rename else "publish", fail)
                with pytest.raises(OSError):
                    link.put("b" * 32, 50, [bytes(50)])
                wait_for(lambda: host.status == "Waiting")
        with reconnect() as link:
            assert link.free == (20 if after_rename else 70)
            link.remove("b" * 32, hashlib.sha256(bytes(50)).hexdigest())
            assert link.refresh() == 70 and host.used == 50
            with pytest.raises(OSError, match="refused"):
                link.put("c" * 32, 71, [bytes(71)])
            link.put("d" * 32, 70, [bytes(70)])
            assert host.used == 120 and link.free == 0
            assert link.read(OID, 0, 50) == bytes(50)


@pytest.mark.parametrize("during_open", [False, True])
def test_replaced_folder_gets_no_payload_after_upload_admission(
    host, client, tmp_path, monkeypatch, during_open
):
    original = tmp_path / FOLDER
    saved = tmp_path / "original"
    vault = host._vault
    target, name = (peer, "_exclusive") if during_open else (vault, "_put")
    operation = getattr(target, name)

    def replace_folder(*args):
        original.rename(saved)
        original.mkdir(mode=0o700)
        (original / "unrelated").write_bytes(b"keep")
        return operation(*args)

    monkeypatch.setattr(target, name, replace_folder)
    with pytest.raises(OSError):
        client.put(OID, 65536, [bytes(65536)])
    wait_for(lambda: host.status == "Disconnected")
    assert (original / "unrelated").read_bytes() == b"keep"
    assert not any(p.stat().st_size for p in original.glob("*.partial"))
    if not during_open:
        assert not list(original.glob("*.partial"))
    assert not list(original.glob("*.bsw"))
    assert {p.name for p in saved.iterdir()} == {"vault-id"}


def test_refuse_an_unmanaged_folder(tmp_path):
    root = tmp_path / FOLDER
    root.mkdir(mode=0o700)
    with pytest.raises((OSError, ValueError)):
        Host(tmp_path, LOCAL, loopback=True).start()
    assert not list(root.iterdir())


def test_refuse_linked_objects(client, tmp_path, monkeypatch):
    original = tmp_path / "ordinary"
    original.write_bytes(b"xyz")
    obj = tmp_path / FOLDER / (OID + ".bsw")
    try:
        obj.hardlink_to(original)
    except PermissionError:
        # Some sandboxed Windows accounts cannot create hard links. Exercise
        # the same refusal with a reported link count of two.
        obj.write_bytes(original.read_bytes())
        entry_info = peer.storage._entry_info

        def linked(path):
            info = entry_info(path)
            if path != obj:
                return info
            fields = list(info)
            fields[stat.ST_NLINK] = 2
            return os.stat_result(fields)

        monkeypatch.setattr(peer.storage, "_entry_info", linked)
    with pytest.raises(OSError):
        client.read(OID, 0, 3)
    with pytest.raises(OSError):
        client.remove(OID, hashlib.sha256(b"xyz").hexdigest())
    assert original.read_bytes() == b"xyz"
    assert obj.exists()


@pytest.mark.skipif(os.name == "nt", reason="Creating a symlink can require Windows privileges.")
def test_refuse_symlinked_vault(tmp_path):
    original = tmp_path / "ordinary"
    original.mkdir()
    (tmp_path / FOLDER).symlink_to(original, target_is_directory=True)
    with pytest.raises(ValueError):
        Host(tmp_path, LOCAL, loopback=True).start()
    assert not list(original.iterdir())
