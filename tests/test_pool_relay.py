"""Exercise the same anonymous pipes used by a mounted mixed drive, without a driver."""

import errno
import hashlib
import io
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from borrowspace.pool import mount, relay
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.wireless.peer import Host, Peer


@contextmanager
def _pipes(pool):
    """Join an in-process worker to the actual parent dispatcher with two OS pipes."""
    request, output = os.pipe()
    reply, command = os.pipe()
    drive = mount.DriveMount(pool)
    drive._process = SimpleNamespace(
        stdout=os.fdopen(request, "rb", buffering=0),
        stdin=os.fdopen(command, "wb", buffering=0),
        poll=lambda: None,
    )
    transcript = bytearray()

    def write(data):
        # Force a short-write path for larger frames and record what crosses.
        n = os.write(output, data[:4093])
        transcript.extend(data[:n])
        return n

    channel = relay.Channel(lambda n: os.read(reply, min(n, 4093)), write)
    peers = channel.start({k: p.free for k, p in drive._peers.items()})
    monitor = Thread(target=drive._read_status, daemon=True)
    monitor.start()
    try:
        channel.send(b"R")
        assert drive._status.get(timeout=3) == b"R"
        yield drive, channel, peers, transcript
    finally:
        os.close(output)
        monitor.join(timeout=5)
        assert not monitor.is_alive()
        assert channel._close.wait(timeout=3)
        os.close(reply)


@pytest.fixture
def connected(tmp_path):
    local, remote = tmp_path.resolve() / "local", tmp_path.resolve() / "remote"
    local.mkdir()
    remote.mkdir()
    pool = Pool(tmp_path / "pool.sqlite")
    pool.add_drive(local, limit=4 * BLOCK)
    host = Host(remote, "127.0.0.1", loopback=True, limit=12 * BLOCK).start()
    try:
        invite = host.invite
        peer = Peer.connect(invite, loopback=True)
        try:
            drive = pool.add_wireless(peer, limit=6 * BLOCK)
            yield pool, peer, drive, invite
        finally:
            peer.close()
    finally:
        host.close()


def test_real_peer_sees_only_sealed_blocks_and_survives_mount_close(connected):
    pool, peer, drive, invite = connected
    data = os.urandom(4 * BLOCK + 37)
    item = pool.create("Unpublished holiday video.mp4")
    before = peer.free
    with _pipes(pool) as (_, channel, peers, transcript):
        worker = Pool(pool.path, peers=peers)
        mounted = peers[peer.vault_id]
        current = worker.write(item, 0, data)
        assert current.drives == 2
        assert peer.free == mounted.free == before - 2 * (BLOCK + OVERHEAD)
        assert worker.read(current, BLOCK - 7, 23) == data[BLOCK - 7 : BLOCK + 16]
        assert pool.read(current, 0, len(data)) == data
        assert data[BLOCK : BLOCK + 32] not in transcript
        assert item.name.encode() not in transcript
        assert invite.encode() not in transcript
        assert str(pool.path).encode() not in transcript
        assert drive.vault_id == mounted.vault_id and not mounted.closed
        worker.delete(current)
        assert worker.pending_cleanup() == 0 and peer.free == mounted.free == before
        channel.send(b"S")
    assert mounted.closed and not peer.closed


def test_rejection_does_not_close_a_live_vault(connected):
    pool, peer, _, _ = connected
    oid = "34" * 16
    payload = bytes(range(256)) * 4096 + os.urandom(OVERHEAD)
    with _pipes(pool) as (_, _, peers, _):
        remote = peers[peer.vault_id]
        digest = remote.put(oid, len(payload), [payload[:123], payload[123:]])
        assert digest == hashlib.sha256(payload).hexdigest()
        with pytest.raises(OSError):
            remote.remove(oid, "aa" * 32)
        assert not remote.closed
        assert remote.read(oid, 1234, 456) == payload[1234:1690]
        remote.remove(oid, digest)


def test_small_kernel_reads_reuse_one_verified_wireless_block(connected, monkeypatch):
    pool, peer, _, _ = connected
    content = os.urandom(2 * BLOCK)
    item = pool.write(pool.create("Clip.mp4"), 0, content)
    path = "/" + item.name
    reads = []
    original = peer.read

    def count(oid, offset, length):
        reads.append(length)
        return original(oid, offset, length)

    monkeypatch.setattr(peer, "read", count)
    with _pipes(pool) as (_, _, peers, _):
        fs = mount._Files(Pool(pool.path, peers=peers))
        handle = fs.open(path, os.O_RDWR)
        amount = BLOCK // 16
        for offset in range(BLOCK, 2 * BLOCK, amount):
            assert fs.read(path, amount, offset, handle) == content[offset : offset + amount]
        assert reads == [BLOCK + OVERHEAD]
        assert fs.write(path, b"updated", BLOCK, handle) == 7
        assert fs.read(path, 7, BLOCK, handle) == b"updated"
        assert fs._read_cache
        fs.release(path, handle)
        assert not fs._read_cache
        before = len(reads)
        other = fs.open(path, os.O_RDONLY)
        assert fs.read(path, 7, BLOCK, other) == b"updated"
        assert len(reads) == before + 1
        fs.release(path, other)


def test_disconnected_host_does_not_break_local_reads(connected):
    pool, peer, _, _ = connected
    small = pool.write(pool.create("local.txt"), 0, b"still available")
    large = pool.write(pool.create("split.bin"), 0, os.urandom(BLOCK + 998))
    with _pipes(pool) as (_, _, peers, _):
        worker = Pool(pool.path, peers=peers)
        assert worker.get(large.id).online
        peer.close()
        with pytest.raises(OSError):
            worker.read(large, BLOCK, 40)
        assert peers[peer.vault_id].closed and not worker.get(large.id).online
        assert worker.read(small, 0, small.size) == b"still available"
        with pytest.raises(OSError):
            worker.truncate(large, 0)
        assert pool.get(large.id).size == large.size


def test_parallel_requests_stay_in_order_for_multiple_peers(tmp_path):
    active = {
        k: SimpleNamespace(vault_id=k, free=10**8, closed=False) for k in ("1" * 32, "2" * 32)
    }
    for index, peer in enumerate(active.values()):
        peer.read = lambda oid, offset, length, i=index: bytes([i, offset]) * (length // 2)
    with _pipes(SimpleNamespace(path=tmp_path / "db", peers=active)) as (_, _, peers, _):

        def read(index):
            vault = list(peers.values())[index % 2]
            assert vault.read("3" * 32, index, 65536) == bytes([index % 2, index]) * 32768

        with ThreadPoolExecutor(max_workers=4) as workers:
            list(workers.map(read, range(20)))


def test_shutdown_signal_does_not_consume_an_inflight_reply(tmp_path):
    entered, release = Event(), Event()

    def read(*args):
        entered.set()
        assert release.wait(timeout=5)
        return b"1234"

    vault = "1" * 32
    peer = SimpleNamespace(vault_id=vault, free=456, closed=False, read=read)
    pool = SimpleNamespace(path=tmp_path / "db", peers={vault: peer})
    with _pipes(pool) as (drive, channel, peers, _), ThreadPoolExecutor(max_workers=1) as workers:
        task = workers.submit(peers[vault].read, "2" * 32, 0, 4)
        try:
            assert entered.wait(timeout=3)
            with pytest.raises(OSError) as error:
                drive.close()
            assert error.value.errno == errno.EBUSY
            # Model a close issued just before the request reached the parent.
            drive._send(b"C")
            assert channel._close.wait(timeout=3)
            assert channel.wait_close()
        finally:
            release.set()
        assert task.result(timeout=3) == b"1234"


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"A",
        b"A" + relay._REPLY.pack(b"!", 0, 1) + b"x",
        b"A" + relay._REPLY.pack(b"+", 0, BLOCK + OVERHEAD + 1),
        b"A" + relay._REPLY.pack(b"+", 0, 6) + b"short",
        b"unknown",
    ],
)
def test_malformed_or_closed_parent_unblocks_a_pending_request(bad):
    written = Event()
    source = io.BytesIO(bad)

    def read(n):
        assert written.wait(timeout=2)
        return source.read(n)

    def write(data):
        written.set()
        return len(data)

    channel = relay.Channel(read, write)
    remote = channel.start({"a" * 32: 123})["a" * 32]
    with pytest.raises(OSError) as error:
        remote.read("2" * 32, 0, 6)
    assert error.value.errno == errno.EIO and remote.closed
    assert channel._close.wait(timeout=1)
    assert not channel.wait_close()


@pytest.mark.parametrize(
    "op,offset,length",
    [
        (b"X", 0, 1),
        (b"P", 1, BLOCK),
        (b"P", 0, BLOCK + OVERHEAD + 1),
        (b"P", 0, OVERHEAD),
        (b"R", BLOCK, OVERHEAD + 1),
        (b"D", 0, 31),
        (b"D", 0, 32),  # truncated digest
    ],
)
def test_invalid_request_does_not_touch_a_peer(op, offset, length):
    header = relay._REQUEST.pack(op, b"a" * 16, b"b" * 16, offset, length)
    with pytest.raises(OSError):
        relay.answer({}, io.BytesIO(header).read)


def test_invalid_upload_never_reaches_the_pipe():
    channel = relay.Channel(None, lambda data: pytest.fail("Unexpected write"))
    remote = relay.RemotePeer(channel, "a" * 32, 0)
    for chunks in ([bytes(45)], [bytes(11)], [b"short", 42]):
        with pytest.raises(OSError):
            remote.put("a" * 32, 44, chunks)
    with pytest.raises(ValueError):
        remote.remove("a" * 32, "abc")
    with pytest.raises(OSError):
        remote.read("a" * 32, -1, 8)
