"""End-to-end transfers over real TLS with a disposable host and two user libraries."""

import hashlib
import os
import stat
from contextlib import closing
from dataclasses import replace

import pytest

from borrowspace import storage
from borrowspace.wireless.library import BLOCK, Library, Reader, wire_size
from borrowspace.wireless.peer import Host, Peer

PASSWORD = "test-only recovery password"


@pytest.fixture
def share(tmp_path):
    root = tmp_path.resolve()
    host = root / "spare"
    host.mkdir()
    with closing(Host(host, "127.0.0.1", loopback=True).start()) as server:
        with closing(Peer.connect(server.invite, loopback=True)) as peer:
            yield root, Library(root / "profile" / "wireless.sqlite"), peer


def test_sequential_reads_are_coalesced_and_seeks_reset_prefetch(share, monkeypatch):
    root, library, peer = share
    source = root / "audio.bin"
    data = os.urandom(32 * BLOCK + 123)
    source.write_bytes(data)
    item = library.store(peer, source)
    calls = []
    original = peer.read

    def fetch(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(peer, "read", fetch)
    with closing(Reader(peer, item)) as reader:
        for n in range(16):
            assert reader.read(n * BLOCK, BLOCK) == data[n * BLOCK : (n + 1) * BLOCK]
        assert len(calls) < 10
        assert reader.read(31 * BLOCK, 20) == data[31 * BLOCK : 31 * BLOCK + 20]
        assert calls[-1][-1] == BLOCK + 16
        assert len(reader.cache) <= 32


def test_seek_bounded_encrypted_and_fresh_user_recovery(share, monkeypatch):
    root, library, peer = share
    source = root / "Vacation 旅行.txt"
    data = os.urandom(10 * 1024**2 + 777)
    source.write_bytes(data)
    item = library.store(peer, source)
    assert source.read_bytes() == data
    files = list((root / "spare").rglob("*.bsw"))
    assert len(files) == 1
    stored = files[0].read_bytes()
    assert len(stored) == wire_size(len(data))
    assert source.name.encode() not in stored and data[:64] not in stored
    assert item.key not in stored and item.digest == hashlib.sha256(data).hexdigest()
    assert source.name not in str(files[0])
    if os.name != "nt":
        for f in (library.path, files[0]):
            assert stat.S_IMODE(f.stat().st_mode) == 0o600
    calls = []
    original = peer.read

    def track(*args):
        calls.append(args[-1])
        return original(*args)

    monkeypatch.setattr(peer, "read", track)
    reader = Reader(peer, item)
    assert reader.read(0, 0) == b""
    assert reader.read(len(data) - 20, 20) == data[-20:]
    assert calls == [777 + 16]
    assert reader.read(len(data) - 20, 20) == data[-20:]
    assert len(calls) == 1
    assert reader.read(BLOCK - 2, 5) == data[BLOCK - 2 : BLOCK + 3]
    assert calls[-1] == 2 * (BLOCK + 16)
    for offset, count in [(-1, 1), (0, -1), (len(data), 1), (0, 5 * 1024**2)]:
        with pytest.raises(ValueError):
            reader.read(offset, count)
    reader.close()
    with pytest.raises(ValueError):
        reader.read(0, 1)
    with pytest.raises(ValueError, match="Back up"):
        library.free_local(peer, item)
    keys = root / "Keys.bskeys"
    library.backup(peer.vault_id, keys, PASSWORD)
    assert item.key not in keys.read_bytes() and source.name.encode() not in keys.read_bytes()
    with pytest.raises(ValueError):
        library.backup(peer.vault_id, keys, PASSWORD)
    (item,) = library.items(peer.vault_id)
    assert item.backed_up
    library.free_local(peer, item)
    # Even for objects over the 8 MiB protocol limit, the final availability
    # check probes the end offset without requesting the whole object.
    assert calls[-1] == 0
    assert not source.exists()
    restored = Library(root / "another" / "wireless.sqlite")
    with pytest.raises(ValueError):
        restored.recover(peer.vault_id, keys, "incorrect password")
    with pytest.raises(ValueError):
        restored.recover("0" * 32, keys, PASSWORD)
    assert restored.items(peer.vault_id) == []
    assert restored.recover(peer.vault_id, keys, PASSWORD) == 1
    assert restored.recover(peer.vault_id, keys, PASSWORD) == 0
    (recovered,) = restored.items(peer.vault_id)
    assert not recovered.source and recovered.key == item.key
    folder = root / "saved"
    folder.mkdir()
    path = restored.save(peer, recovered, folder)
    assert path.read_bytes() == data
    path.write_bytes(b"new data")
    with pytest.raises(ValueError):
        restored.save(peer, recovered, folder, finish=True)
    with pytest.raises(ValueError):
        restored.release(peer, recovered, path)
    assert path.read_bytes() == b"new data" and files[0].exists()
    assert restored.save(peer, recovered, root, finish=True) == source
    assert source.read_bytes() == data
    assert not files[0].exists()
    assert restored.items(peer.vault_id) == []


def test_changed_block_prevents_restore_and_removal(share):
    root, library, peer = share
    source = root / "Data.bin"
    source.write_bytes(os.urandom(3 * BLOCK))
    library.store(peer, source)
    library.backup(peer.vault_id, root / "key.bskeys", PASSWORD)
    (item,) = library.items(peer.vault_id)
    raw = next((root / "spare").rglob("*.bsw"))
    with raw.open("r+b") as f:
        block = f.read(BLOCK + 16)
        f.write(block)
    with pytest.raises(ValueError):
        library.free_local(peer, item)
    assert source.exists()
    dest = root / "dest"
    dest.mkdir()
    with pytest.raises(ValueError):
        library.save(peer, item, dest, finish=True)
    assert not list(dest.iterdir())
    assert raw.exists() and library.items(peer.vault_id) == [item]


def test_disconnect_and_changed_source_never_release_original(share):
    root, library, peer = share
    file = root / "notes.txt"
    file.write_bytes(b"report")
    library.store(peer, file)
    library.backup(peer.vault_id, root / "keys.bskeys", PASSWORD)
    (item,) = library.items(peer.vault_id)
    with pytest.raises(ValueError):
        library.free_local(peer, replace(item, source=str(root / "other.txt")))
    with pytest.raises(ValueError):
        Reader(peer, replace(item, vault="0" * 32))
    file.write_bytes(b"edited")
    os.utime(file, ns=(item.mtime, item.mtime))
    with pytest.raises(ValueError):
        library.free_local(peer, item)
    assert file.read_bytes() == b"edited"
    file.write_bytes(b"report")
    os.utime(file, ns=(item.mtime, item.mtime))
    peer.close()
    with pytest.raises((OSError, ValueError)):
        library.free_local(peer, item)
    assert file.read_bytes() == b"report"


def test_each_new_record_needs_its_own_backup(share):
    root, library, peer = share
    source = root / "test.jpg"
    source.write_bytes(os.urandom(512))
    first = library.store(peer, source)
    library.backup(peer.vault_id, root / "first.bskeys", PASSWORD)
    second = library.store(peer, source)
    assert second.key != first.key and first.oid != second.oid
    with pytest.raises(ValueError):
        library.free_local(peer, second)
    assert source.exists()
    assert library.items(peer.vault_id)[1].backed_up


def test_storage_exclusions_and_cancelled_transfer(share):
    root, library, peer = share
    source = root / "test.dat"
    source.write_bytes(os.urandom(2 * BLOCK))
    (root / "backup.bskeys").write_bytes(b"skip")
    assert source in storage.scan(root).files
    assert not any(p.name in ("vault-id", "backup.bskeys") for p in storage.scan(root).files)
    with pytest.raises(ValueError):
        storage.scan(root / "spare" / "BorrowSpace Wireless")
    for path in [root / "backup.bskeys", root / "spare" / "BorrowSpace Wireless" / "vault-id"]:
        with pytest.raises(ValueError):
            library.store(peer, path)

    def cancel(*args):
        raise InterruptedError

    with pytest.raises(InterruptedError):
        library.store(peer, source, cancel)
    assert source.exists() and not library.items(peer.vault_id)
