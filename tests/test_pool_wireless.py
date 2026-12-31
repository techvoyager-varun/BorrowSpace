"""Real TLS sessions for mixed libraries, including failure and recovery paths."""

import errno
import io
import os
import threading
from contextlib import ExitStack, nullcontext

import pytest

from borrowspace.pool import availability, download, mobility, recovery
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool, file_capacity
from borrowspace.wireless.peer import Host, PoolPeer

STORED = BLOCK + OVERHEAD
PASSWORD = "mixed library recovery test only"


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve()
    pool = Pool(root / "index.sqlite")
    with ExitStack() as stack:

        def connect(folder, limit=None):
            folder.mkdir(exist_ok=True)
            host = Host(folder, "127.0.0.1", loopback=True, limit=limit).start()
            stack.callback(host.close)
            invitation = host.invite
            peer = PoolPeer.connect(invitation, loopback=True)
            stack.callback(peer.close)
            return peer, invitation

        yield root, pool, connect


def version(pool):
    with pool._db() as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


def test_file_capacity_accounts_for_block_rounding_and_one_tail(library, monkeypatch):
    # Almost two full blocks of space, but neither leftover can hold a second block.
    root, pool, connect = library
    peer, _ = connect(root / "other")
    pool.add_drive(root, STORED + BLOCK // 2)
    pool.add_wireless(peer, BLOCK // 2 + OVERHEAD)
    maximum = file_capacity(d.free for d in pool.drives())
    assert maximum == BLOCK + BLOCK // 2
    assert file_capacity([0, OVERHEAD]) == 0
    assert file_capacity([STORED, 3 * STORED]) == 4 * BLOCK
    source = io.BytesIO(bytes(maximum + 1))
    source.size = maximum + 1
    monkeypatch.setattr(download, "download", lambda url: nullcontext(source))
    with pytest.raises(OSError) as exc:
        pool.download("https://example.org/nonexistent", "oversize.bin")
    assert exc.value.errno == errno.ENOSPC and source.tell() == 0
    assert not pool.pending_cleanup() and not pool.items()
    source.truncate(maximum)
    source.size = maximum
    assert pool.download("https://example.org/nonexistent", "fits.bin").drives == 2


def test_uneven_download_seek_export_and_reconnect(library, monkeypatch):
    root, pool, connect = library
    laptop = pool.add_drive(root, STORED)
    peer, invitation = connect(root / "other", 3 * STORED)
    other = pool.add_wireless(peer)
    assert version(pool) == 2
    assert other.folder is None and other.free == 3 * STORED
    with pytest.raises(ValueError, match="already registered"):
        pool.add_wireless(peer)
    data = b"".join(bytes([i]) * BLOCK for i in range(4))
    source = io.BytesIO(data)
    source.size = len(data)
    monkeypatch.setattr(download, "download", lambda url: nullcontext(source))
    item = pool.download("https://example.org/nonexistent", "holiday.mp4")
    assert not (root / item.name).exists()
    assert [d.used for d in pool.drives()] == [STORED, 3 * STORED]
    assert pool.affected(other.id) == pool.affected(laptop.id) == [item]
    assert pool.read(item, BLOCK - 43, 114) == data[BLOCK - 43 : BLOCK + 71]
    assert pool.read(item, 3 * BLOCK, BLOCK) == data[3 * BLOCK :]
    assert invitation.encode() not in pool.path.read_bytes()
    objects = list((root / "other").rglob("*.bsw"))
    assert len(objects) == 3
    for obj in objects:
        raw = obj.read_bytes()
        assert len(raw) == STORED
        assert item.name.encode() not in raw and invitation.encode() not in raw
        assert all(bytes([i]) * 256 not in raw for i in range(4))
    with pytest.raises(ValueError, match="Remove all data"):
        pool.remove_drive(other.id)
    pool.disconnect(other.id)
    assert peer.closed and not pool.get(item.id).online
    reopened = Pool(pool.path)
    assert not reopened.get(item.id).online and not reopened.peers
    with pytest.raises(OSError, match="Reconnect"):
        reopened.save(item, root)
    assert not (root / item.name).exists()
    wrong, _ = connect(root / "unrelated")
    with pytest.raises(ValueError, match="different"):
        reopened.reconnect(other.id, wrong)
    fresh, _ = connect(root / "other")
    assert reopened.reconnect(other.id, fresh).online
    assert reopened.save(reopened.get(item.id), root).read_bytes() == data
    reopened.delete(item)
    reopened.remove_drive(other.id)
    assert fresh.closed and not any(obj.exists() for obj in objects)
    assert version(reopened) == 1


def test_prepare_for_travel_across_three_lenders_and_restart(library):
    root, pool, connect = library
    local = pool.add_drive(root, 2 * STORED)
    hosts = []
    for name, blocks in (("office", 1), ("desktop", 2), ("spare", 3)):
        peer, _ = connect(root / name, blocks * STORED)
        hosts.append(pool.add_wireless(peer))

    # Fill each location to its own limit. A seek must read across locations.
    content = b"".join(bytes([n]) * BLOCK for n in range(8))
    original = root / "journey.bin"
    original.write_bytes(content)
    item = pool.store(original)
    assert item.drives == 4
    assert [d.used for d in pool.drives()] == [n * STORED for n in (2, 1, 2, 3)]
    assert pool.read(item, BLOCK - 17, 6 * BLOCK) == content[BLOCK - 17 : 7 * BLOCK - 17]
    _, (file,) = availability.snapshot(pool, lambda *_: None)
    ids = {local.id, *(d.id for d in hosts)}
    for d, n in zip(hosts, (1, 2, 3), strict=True):
        assert file.predict(ids - {d.id}).missing == n * BLOCK
    assert file.predict({local.id}).missing == 6 * BLOCK

    pool.set_limit(local.id, 8 * STORED)
    mobility.prepare(pool, item, {local.id})
    for host in hosts:
        assert not pool.affected(host.id)
        pool.disconnect(host.id)
    pool.close()
    reopened = Pool(pool.path)
    try:
        offline = reopened.get(item.id)
        assert offline.online
        mobility.verify_set(reopened, offline, {local.id})
        assert reopened.read(offline, 0, len(content)) == content
    finally:
        reopened.close()


def test_multiple_peers_and_backup_are_all_or_nothing(library):
    root, pool, connect = library
    pool.add_drive(root)
    local = pool.write(pool.create("offline.txt"), 0, b"local")
    a, invite = connect(root / "first")
    b, _ = connect(root / "second")
    ids = [pool.add_wireless(p).id for p in (a, b)]
    expected = os.urandom(3 * BLOCK)
    item = pool.write(pool.create("shared.pdf"), 0, expected)
    assert item.drives == 3
    assert all(pool.affected(disk) == [item] for disk in ids)
    path = root / "drive.bspool"
    pool.backup(path, PASSWORD)
    raw = path.read_bytes()
    assert raw.startswith(recovery.MIXED_MAGIC)
    assert all(text.encode() not in raw for text in (invite, item.name, a.vault_id, b.vault_id))
    assert pool.recovery_vaults(path, PASSWORD) == [a.vault_id, b.vault_id]
    with pytest.raises(ValueError):
        pool.recovery_vaults(path, "incorrect recovery password")
    pool.close()
    assert pool.read(local, 0, 5) == b"local"
    with pytest.raises(OSError, match="Reconnect"):
        pool.read(item, 0, 1)
    new = Pool(root / "recovered.sqlite")
    first, _ = connect(root / "first")
    second, _ = connect(root / "second")
    good = {p.vault_id: p for p in (first, second)}
    with pytest.raises(ValueError, match="each original"):
        new.recover(path, PASSWORD, peers={first.vault_id: first})
    with pytest.raises(OSError, match="Reconnect"):
        new.recover(path, PASSWORD, peers={first.vault_id: second, second.vault_id: first})
    block = next((root / "second").rglob("*.bsw"))
    original = block.read_bytes()
    block.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    with pytest.raises(OSError, match="damaged"):
        new.recover(path, PASSWORD, peers=good)
    assert not new.items() and not new.drives() and not new.peers and version(new) == 1
    block.write_bytes(original)
    assert new.recover(path, PASSWORD, peers=good) == 2 and version(new) == 2
    assert new.read(item, 0, item.size) == expected
    new.delete(item)
    new.remove_drive(ids[0])
    assert version(new) == 2
    new.remove_drive(ids[1])
    assert version(new) == 1 and new.items() == [local]


@pytest.mark.parametrize("delivered", [False, True])
def test_interrupted_edit_keeps_previous_revision_and_reclaims_staged_blocks(
    library, monkeypatch, delivered
):
    root, pool, connect = library
    peer, _ = connect(root / "other")
    drive = pool.add_wireless(peer)
    item = pool.write(pool.create("notes.txt"), 0, b"original")
    put = peer.put

    def disconnect(*args):
        if delivered:
            put(*args)
        peer.close()
        raise OSError("interrupted upload")

    monkeypatch.setattr(peer, "put", disconnect)
    with pytest.raises(OSError, match="interrupted"):
        pool.write(item, 0, b"replacement")
    assert pool.pending_cleanup() == 1 and not pool.get(item.id).online
    assert pool.cleanup() == 1
    again, _ = connect(root / "other")
    pool.reconnect(drive.id, again)
    assert pool.cleanup() == 0
    assert len(list((root / "other").rglob("*.bsw"))) == 1
    assert pool.get(item.id) == item
    assert pool.read(item, 0, 64) == b"original"
    result = pool.write(item, 0, b"replacement")
    assert pool.read(result, 0, 64) == b"replacement"


def test_stream_window_grows_on_contiguous_reads_and_resets_after_a_seek(library):
    root, pool, connect = library
    peer, _ = connect(root / "remote")
    pool.add_wireless(peer)
    data = b"".join(bytes([n]) * BLOCK for n in range(16))
    item = pool.write(pool.create("film.bin"), 0, data)
    reader = pool.reader(item)
    try:
        for n in range(10):
            assert reader.read(n * BLOCK, BLOCK) == data[n * BLOCK : (n + 1) * BLOCK]
            assert len(reader.cache) <= 8
        assert reader.ahead == 6
        assert reader.read(71, 50) == data[71:121]
        assert reader.ahead == 0
    finally:
        reader.close()
    assert not reader.cache and not reader._worker.is_alive()


def test_reader_prefetch_is_bounded_and_rechecks_revision(library, monkeypatch):
    root, pool, connect = library
    peer, _ = connect(root / "other")
    drive = pool.add_wireless(peer)
    item = pool.write(pool.create("video.mp4"), 0, bytes(10 * BLOCK))
    calls = []
    ready = threading.Event()
    read = peer.read

    def record(*args):
        data = read(*args)
        calls.append(args)
        if len(calls) == 2:
            ready.set()
        return data

    monkeypatch.setattr(peer, "read", record)
    reader = pool.reader(item)
    try:
        assert reader.read(0, BLOCK) == bytes(BLOCK)
        assert ready.wait(10)
        assert reader.read(BLOCK + 50, 128) == bytes(128)
        assert len(calls) == 2
        assert reader.read(2 * BLOCK, 8 * BLOCK) == bytes(8 * BLOCK)
        assert len(reader.cache) == 8
        before = len(calls)
        pool.verify(item)
        assert len(calls) == before + 10
        pool.rename(item, "renamed.mp4")
        with pytest.raises(OSError, match="changed"):
            reader.read(9 * BLOCK, 1)
        pool.disconnect(drive.id)
    finally:
        reader.close()
    assert not reader.cache and not reader._worker.is_alive()
    with pytest.raises(ValueError, match="closed"):
        reader.read(0, 1)


def test_cache_never_hides_disconnect_or_storage_damage_from_verification(library):
    root, pool, connect = library
    peer, _ = connect(root / "other")
    drive = pool.add_wireless(peer)
    item = pool.write(pool.create("paper.pdf"), 0, b"test document")
    reader = pool.reader(item)
    try:
        assert reader.read(0, 4) == b"test"
        block = next((root / "other").rglob("*.bsw"))
        changed = bytes(block.stat().st_size)
        block.write_bytes(changed)
        with pytest.raises(OSError, match="damaged"):
            pool.verify(item)
        with pytest.raises(OSError, match="damaged"):
            pool.delete(item)
        assert block.read_bytes() == changed
        pool.disconnect(drive.id)
        with pytest.raises(OSError, match="Reconnect"):
            reader.read(0, 4)
    finally:
        reader.close()
