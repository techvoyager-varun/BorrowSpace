"""Publishing and exporting files when wireless storage disappears mid-transfer."""

from contextlib import ExitStack

import pytest

from borrowspace.pool import jobs
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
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


def test_publication_checks_each_used_computer_once_without_payload(network, monkeypatch):
    _, pool, _, link, _ = network
    read = link.read
    requests = []

    def record(oid, offset, length):
        requests.append((offset, length))
        return read(oid, offset, length)

    monkeypatch.setattr(link, "read", record)
    item = pool.create("spread.bin")
    assert not requests
    pool.write(item, 0, bytes(4 * BLOCK + 7))
    assert requests == [(7 + OVERHEAD, 0)]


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
