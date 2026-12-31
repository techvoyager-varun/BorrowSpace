"""Disconnect a live TLS host without taking down the other storage locations."""

from contextlib import ExitStack, closing
from http.client import HTTPConnection
from threading import Event
from urllib.parse import urlsplit

import pytest

from borrowspace.pool import mobility
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool
from borrowspace.wireless import access, peer, reconnect
from borrowspace.wireless.peer import Host, PoolPeer
from borrowspace.wireless.trust import Pairing

LOCAL = "127.0.0.1"


def _read(bridge, raw, offset, length=100):
    url = urlsplit(bridge.url)
    with closing(HTTPConnection(url.hostname, url.port, timeout=10)) as client:
        interval = f"bytes={offset}-{offset + length - 1}"
        client.request("GET", url.path, headers={"Range": interval})
        with client.getresponse() as response:
            assert response.status == 206
            assert response.read() == raw[offset : offset + length]


@pytest.mark.parametrize("straddle", [False, True], ids=["one-host", "two-host-boundary"])
def test_silent_host_leaves_time_to_use_wireless_copy(tmp_path, monkeypatch, straddle):
    root = tmp_path.resolve()
    with ExitStack() as stack:
        pool = Pool(root / "drive.sqlite")
        stack.callback(pool.close)

        def add(name):
            folder = root / name
            folder.mkdir()
            host = stack.enter_context(closing(Host(folder, LOCAL, loopback=True).start()))
            link = stack.enter_context(closing(PoolPeer.connect(host.invite, loopback=True)))
            return host, pool.add_wireless(link), link

        primaries = [add("first")]
        if straddle:
            primaries.append(add("second"))
        sample = root / "movie.mp4"
        raw = bytes(range(256)) * 8300
        sample.write_bytes(raw)
        item = pool.store(sample)
        _, backup, spare = add("backup")
        mobility.prepare(pool, item, {backup.id}, protect=True)
        reader = stack.enter_context(closing(pool.reader(item)))
        spans = []

        def fetch(offset, length):
            spans.append((offset, length))
            return reader.read(offset, length)

        bridge = stack.enter_context(closing(access.Access(item.name, item.size, fetch).start()))
        _read(bridge, raw, 2 * BLOCK + 29)
        spans.clear()
        # The original socket stays open and the host stops responding to
        # both the request and the reconnect handshake, as during sleep.
        release = Event()

        def sleeping():
            release.wait(8)
            raise OSError("Storage unavailable")

        for host, _, _ in primaries:
            monkeypatch.setattr(host._vault, "free", sleeping)
        with monkeypatch.context() as timing:
            timing.setattr(peer, "_READ_IDLE", 0.3, raising=False)
            timing.setattr(peer, "_PAIR_TIMEOUT", 0.6, raising=False)
            timing.setattr(access, "_TIMEOUT", 3)
            try:
                _read(bridge, raw, BLOCK - 27 if straddle else BLOCK + 17)
                assert all(link.closed for _, _, link in primaries)
                if straddle:
                    assert spans == [(BLOCK - 27, 27), (BLOCK, 73)]
                assert not spare.closed and spare._peer._sock.gettimeout() == peer._TIMEOUT
                _read(bridge, raw, 0)
            finally:
                release.set()
        # The production settings also need headroom after a read retry.
        assert 2 * peer._READ_IDLE + peer._PAIR_TIMEOUT < access._TIMEOUT


def test_crossing_a_boundary_only_prefetches_after_sustained_reading(tmp_path):
    root = tmp_path.resolve()
    with ExitStack() as stack:
        pool = Pool(root / "drive.sqlite")
        stack.callback(pool.close)
        host = stack.enter_context(closing(Host(root, LOCAL, loopback=True).start()))
        link = stack.enter_context(closing(PoolPeer.connect(host.invite, loopback=True)))
        pool.add_wireless(link)
        raw = b"".join(bytes([n]) * BLOCK for n in range(6))
        item = pool.write(pool.create("film.mp4"), 0, raw)
        reader = stack.enter_context(closing(pool.reader(item)))
        bridge = stack.enter_context(
            closing(access.Access(item.name, item.size, reader.read).start())
        )
        # A small seek split into two backend reads is still one tiny request.
        _read(bridge, raw, BLOCK - 27)
        assert reader.ahead == 0 and len(reader.cache) == 2
        _read(bridge, raw, BLOCK + 73, BLOCK - 100)
        assert reader.ahead > 0
        _read(bridge, raw, 2 * BLOCK - 27, 2 * BLOCK)
        assert 2 <= reader.ahead <= 6
        _read(bridge, raw, BLOCK - 1)
        assert reader.ahead == 0 and len(reader.cache) <= 8
    assert not reader.cache


def test_trusted_poll_marks_ejected_storage_offline_but_keeps_busy_host(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    with closing(Host(root, LOCAL, loopback=True).start()) as host:
        with closing(PoolPeer.connect(host.invite, loopback=True)) as connection:
            identity = Pairing.request(connection)
            owner = host.pending
    with closing(Host(root, LOCAL, loopback=True, pairing=owner).start()) as host:
        with closing(
            PoolPeer.connect_trusted(identity, LOCAL, loopback=True, port=host.port)
        ) as link:
            grant = reconnect._Grant(identity, LOCAL)
            monkeypatch.setattr(peer, "_REFRESH_TIMEOUT", 0.3)
            with link._operation:
                busy = reconnect._Attempt(link.vault_id, grant, link)
                assert busy.done.wait(3)
            assert not busy.invalid and not link.closed
            assert link.refresh() > 0

            def missing():
                raise OSError("Storage unplugged")

            monkeypatch.setattr(host._vault, "free", missing)
            rejected = reconnect._Attempt(link.vault_id, grant, link)
            assert rejected.done.wait(3)
            assert link.closed and not rejected.invalid
