"""Compatibility and explicit approval for durable virtual-drive sharing on loopback."""

import time
from contextlib import closing
from dataclasses import replace

import pytest

from borrowspace.wireless import peer
from borrowspace.wireless.peer import Host, PoolPeer
from borrowspace.wireless.trust import BORROWER, HOST, Pairing, TrustStore

LOCAL = "127.0.0.1"
OWNER_PASSWORD = "host password test only"
GUEST_PASSWORD = "borrower password test only"
OBJECT = "1a" * 16


def _wait(check):
    deadline = time.monotonic() + 5
    while not check():
        if time.monotonic() >= deadline:
            pytest.fail("Trusted host failed to reach expected state")
        time.sleep(0.02)


def _enroll(root):
    with closing(Host(root, LOCAL, loopback=True).start()) as host:
        with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
            borrower = Pairing.request(link)
            owner = host.pending
            assert owner.code == borrower.code
            return owner, borrower


def _connect(host, identity):
    return PoolPeer.connect_trusted(identity, loopback=True, port=host.port)


def test_trusted_round_trip_across_app_restart(tmp_path):
    root = tmp_path.resolve()
    owner, borrower = _enroll(root)
    vault = owner.vault_id
    store = TrustStore(root)
    # Offering a public certificate never implicitly enables a listener or saves a key.
    assert not store.saved(HOST) and not store.saved(BORROWER)
    assert "127.0.0.1" not in repr(borrower)
    store.save(borrower, GUEST_PASSWORD)
    assert not store.saved(HOST)
    store.save(owner, OWNER_PASSWORD)
    with pytest.raises(ValueError, match="Forget"):
        store.save(owner, OWNER_PASSWORD)
    for path in store.root.iterdir():
        data = path.read_bytes()
        for value in (owner.own, borrower.own, LOCAL.encode(), GUEST_PASSWORD.encode()):
            assert value not in data and value.hex().encode() not in data
    # Simulate reopening both programs with only the encrypted records on disk.
    store = TrustStore(root)
    assert store.saved(HOST) == store.saved(BORROWER) == [vault]
    with pytest.raises(ValueError, match="unlock"):
        store.load(HOST, vault, GUEST_PASSWORD)
    server = Host(root, LOCAL, pairing=store.load(HOST, vault, OWNER_PASSWORD), loopback=True)
    identity = store.load(BORROWER, vault, GUEST_PASSWORD)
    with closing(server.start()) as host:
        assert host.trusted and not host.invite and host.status == "Waiting"
        with closing(_connect(host, identity)) as peer:
            assert peer.vault_id == vault
            assert peer._peer._sock.version() == "TLSv1.3"
            assert peer._peer._sock.selected_alpn_protocol() == "borrowspace-trusted/1"
            digest = peer.put(OBJECT, 12, [b"hello world!"])
            assert peer.read(OBJECT, 6, 5) == b"world"
        _wait(lambda: host.status == "Waiting")
        with closing(_connect(host, identity)) as peer:
            peer.remove(OBJECT, digest)
    store.forget(HOST, vault)
    store.forget(BORROWER, vault)
    assert not store.saved(HOST) and not store.saved(BORROWER)
    with pytest.raises(FileNotFoundError):
        store.load(BORROWER, vault, GUEST_PASSWORD)


def test_approved_identity_bound_to_one_host_and_one_folder(tmp_path):
    root = tmp_path.resolve()
    owner, borrower = _enroll(root)
    other_owner, other_borrower = _enroll(root)
    other = root / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="original"):
        Host(other, LOCAL, loopback=True, pairing=owner).start()
    with pytest.raises(ValueError, match="unavailable"):
        Host(root, LOCAL, loopback=True, pairing=borrower).start()
    with closing(Host(root, LOCAL, loopback=True, pairing=owner).start()) as host:
        # A different connection for the same vault does not inherit trust.
        with pytest.raises(OSError):
            _connect(host, other_borrower)
        with pytest.raises(OSError):
            _connect(host, replace(other_borrower, other=owner.own))
        with pytest.raises(OSError, match="original"):
            _connect(host, replace(borrower, vault_id="f" * 32))
        with closing(_connect(host, borrower)) as connection:
            assert connection.vault_id == other_owner.vault_id
            peer._interrupt(connection._peer._sock)
            _wait(lambda: host.status == "Waiting")
            assert connection.refresh() > 0
            host.close()
            with pytest.raises(OSError):
                connection.refresh()


def test_tampered_record_cannot_change_storage_or_role(tmp_path):
    root = tmp_path.resolve()
    owner, _ = _enroll(root)
    store = TrustStore(root)
    store.save(owner, OWNER_PASSWORD)
    path = next(store.root.iterdir())
    (store.root / f"{BORROWER}-{owner.vault_id}.bst").write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="unlock"):
        store.load(BORROWER, owner.vault_id, OWNER_PASSWORD)
    path.write_bytes(path.read_bytes()[:-3])
    with pytest.raises(ValueError, match="unlock"):
        store.load(HOST, owner.vault_id, OWNER_PASSWORD)


def test_lender_request_is_a_session_cap_and_never_deletes_data(tmp_path):
    root = tmp_path.resolve()
    with closing(Host(root, LOCAL, loopback=True, limit=500).start()) as host:
        with pytest.raises(ValueError, match="updated"):
            host.request_return(100)
        with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
            key = link.put(OBJECT, 100, [bytes(100)])
            link.put("2b" * 16, 200, [bytes(200)])
            for invalid in (-1, True, 301):
                with pytest.raises(ValueError):
                    host.request_return(invalid)
            host.request_return(130)
            assert link.refresh() == 0 and link.requested_bytes == 130
            with pytest.raises(OSError, match="refused"):
                link.put("3c" * 16, 1, [b"x"])
            assert link.read(OBJECT, 0, 100) == bytes(100)
            link.remove(OBJECT, key)
            assert link.refresh() == 0 and link.requested_bytes == 30
            assert host.requested_bytes == 30
            host.request_return(0)
            assert link.refresh() == 300 and link.requested_bytes == 0
            assert host.used == 200
            host.request_return(50)
    with closing(Host(root, LOCAL, loopback=True, limit=500).start()) as host:
        with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
            assert link.free == 300 and link.requested_bytes == 0
            assert link.read("2b" * 16, 0, 200) == bytes(200)


@pytest.mark.parametrize("older_host", [True, False])
def test_pool_v1_fallback_keeps_existing_invitations_and_frames(tmp_path, monkeypatch, older_host):
    with monkeypatch.context() as patch:
        if older_host:
            patch.setattr(peer, "_POOLS", (peer._POOL_ALPN,))
        host = Host(tmp_path.resolve(), LOCAL, loopback=True, limit=200).start()
    with closing(host):
        if not older_host:
            monkeypatch.setattr(peer, "_POOLS", (peer._POOL_ALPN,))
        with closing(PoolPeer.connect(host.invite, loopback=True)) as link:
            assert not host.extended and not link.requested_bytes
            with pytest.raises(ValueError, match="updated"):
                Pairing.request(link)
            with pytest.raises(ValueError, match="updated"):
                host.request_return(10)
            link.put(OBJECT, 2, [b"ok"])
            assert link.refresh() == 198 and link.read(OBJECT, 0, 2) == b"ok"
