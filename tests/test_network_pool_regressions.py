"""Publishing and exporting files when wireless storage disappears mid-transfer."""

from contextlib import ExitStack

import pytest

from borrowspace.pool import jobs
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.transfer import Halt
from borrowspace.wireless import peer
from borrowspace.wireless.peer import Host, PoolPeer


@pytest.fixture
def network(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    shared = root / "shared"
    shared.mkdir()
    pool = Pool(root / "pool.sqlite")
    # A stopped listener cannot return during these operations.
    monkeypatch.setattr(peer, "_DIAL_DELAYS", ())
    with ExitStack() as stack:

        def connect():
            host = Host(shared, "127.0.0.1", loopback=True).start()
            stack.callback(host.close)
            link = PoolPeer.connect(host.invite, loopback=True)
            stack.callback(link.close)
            return host, link

        host, link = connect()
        drive = pool.add_wireless(link)
        pool.add_drive(root)
        stack.callback(pool.close)

        def reconnect():
            _, again = connect()
            pool.reconnect(drive.id, again)

        yield root, pool, host, link, reconnect


def test_lost_host_while_finishing_locally_keeps_checkpoint(network):
    root, pool, host, _, reconnect = network
    data = b"a" * BLOCK + b"local tail"
    source = root / "example.bin"
    source.write_bytes(data)

    def stop_after_remote(done, total):
        if done == BLOCK:
            host.close()

    with pytest.raises(OSError):
        jobs.start_file(pool, source, stop_after_remote)
    assert not pool.items()
    (paused,) = jobs.pending(pool)
    assert paused.done == len(data) and len(paused.locations) == 2
    assert source.read_bytes() == data
    reconnect()
    item = jobs.resume(pool, paused.id, source)
    assert not jobs.pending(pool)
    assert pool.read(item, 0, len(data)) == data


def test_disconnect_after_ack_keeps_original_editable(network, monkeypatch):
    _, pool, host, link, reconnect = network
    original = pool.write(pool.create("notes.txt"), 0, b"original")
    put = link.put

    def stop_after_write(*args):
        digest = put(*args)
        host.close()
        return digest

    monkeypatch.setattr(link, "put", stop_after_write)
    with pytest.raises(OSError):
        pool.write(original, 0, b"replacement")
    assert pool.pending_cleanup() == 1
    reconnect()
    assert pool.cleanup() == 0
    assert pool.get(original.id) == original
    assert pool.read(original, 0, 64) == b"original"
    updated = pool.write(original, 0, b"replacement")
    assert pool.read(updated, 0, 64) == b"replacement"


def test_edit_of_local_tail_requires_the_original_wireless_location(network):
    _, pool, host, _, reconnect = network
    data = b"x" * BLOCK + b"local tail"
    original = pool.write(pool.create("spread.bin"), 0, data)
    host.close()
    with pytest.raises(OSError):
        pool.write(original, BLOCK, b"new tail")
    reconnect()
    assert pool.get(original.id) == original
    assert pool.read(original, 0, len(data)) == data
    assert not pool.pending_cleanup()


@pytest.mark.parametrize("damage", ["missing", "truncated"])
def test_earlier_wireless_block_is_checked_before_publication(network, damage):
    root, pool, _, _, _ = network
    data = b"a" * BLOCK + b"b" * BLOCK + b"remote tail"
    source = root / "spread.bin"
    source.write_bytes(data)
    shared = root / "shared"
    first = None

    def damage_after_ack(done, total):
        nonlocal first
        if done == BLOCK:
            (first,) = shared.rglob("*.bsw")
        if done == total:
            assert len(list(shared.rglob("*.bsw"))) == 2
            if damage == "missing":
                first.unlink()
            else:
                with first.open("r+b") as stream:
                    stream.truncate(BLOCK + OVERHEAD - 1)

    with pytest.raises(OSError, match="unavailable or incomplete"):
        jobs.start_file(pool, source, damage_after_ack)
    assert not pool.items()
    (paused,) = jobs.pending(pool)
    assert paused.done == len(data) and source.read_bytes() == data


def test_publication_checks_each_staged_wireless_block_once_without_payload(network, monkeypatch):
    _, pool, _, link, _ = network
    read = link.read
    requests = []

    def record(oid, offset, length):
        requests.append((oid, offset, length))
        return read(oid, offset, length)

    monkeypatch.setattr(link, "read", record)
    item = pool.create("spread.bin")
    assert not requests
    item = pool.write(item, 0, bytes(4 * BLOCK + 7))
    assert len({oid for oid, _, _ in requests}) == 3
    assert [(offset, length) for _, offset, length in requests] == [
        (BLOCK + OVERHEAD, 0),
        (BLOCK + OVERHEAD, 0),
        (7 + OVERHEAD, 0),
    ]
    requests.clear()
    pool.write(item, BLOCK, b"local edit")
    assert len(requests) == 1 and requests[0][2] == 0


def test_pause_during_final_wireless_checks_keeps_the_complete_checkpoint(network, monkeypatch):
    root, pool, _, link, _ = network
    source = root / "spread.bin"
    data = b"a" * BLOCK + b"b" * BLOCK + b"remote tail"
    source.write_bytes(data)
    read = link.read
    checks = []

    def pause_after_first_probe(oid, offset, length):
        if not length:
            checks.append(oid)
        return read(oid, offset, length)

    def interrupt(done, total):
        if checks:
            raise Halt

    with monkeypatch.context() as patch:
        patch.setattr(link, "read", pause_after_first_probe)
        with pytest.raises(Halt):
            jobs.start_file(pool, source, interrupt)
    assert len(checks) == 1 and not pool.items()
    (paused,) = jobs.pending(pool)
    assert paused.done == len(data)
    item = jobs.resume(pool, paused.id, source)
    assert pool.read(item, 0, len(data)) == data


def test_failed_export_publishes_nothing_until_reconnected(network):
    root, pool, host, _, reconnect = network
    data = b"a" * BLOCK + b"b" * BLOCK + b"remote tail"
    item = pool.write(pool.create("archive.bin"), 0, data)
    output = root / "export"
    output.mkdir()

    def stop_after_first_part(done, total):
        if done == BLOCK:
            host.close()

    with pytest.raises(OSError):
        pool.save(item, output, stop_after_first_part)
    assert not list(output.iterdir())
    reconnect()
    assert pool.save(item, output).read_bytes() == data
