"""One-file worker callbacks, actual pipe traffic and optional native driver tests."""

import errno
import io
import os
import stat
import struct
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from borrowspace.file_mount import FileMount, _OneFile
from borrowspace.pool import mount, relay
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.wireless.access import Access
from borrowspace.wireless.library import Library, Reader
from borrowspace.wireless.peer import Host, Peer, PoolPeer


@contextmanager
def pipes(bridge, drive=None):
    """Connect the real parent dispatcher to the worker without a kernel driver."""
    request, output = os.pipe()
    reply, command = os.pipe()
    drive = drive or FileMount(bridge)
    drive._process = SimpleNamespace(
        stdout=os.fdopen(request, "rb", buffering=0),
        stdin=os.fdopen(command, "wb", buffering=0),
        wait=lambda timeout: 0,
    )
    monitor = Thread(target=drive._read_status, daemon=True)
    monitor.start()
    channel = relay.Channel(lambda n: os.read(reply, min(n, 4093)), lambda b: os.write(output, b))
    channel.start({})
    try:
        yield _OneFile(None, channel, bridge.name, bridge.size)
    finally:
        os.close(output)
        monitor.join(timeout=5)
        assert not monitor.is_alive()
        assert channel._close.wait(timeout=3)
        os.close(reply)


def test_one_file_is_private_seekable_and_read_only():
    size = 2**36 + 1234
    read = Mock(side_effect=lambda offset, length: b"v" * length)
    view = Access("Travel #1.pdf", size, read)
    path = "/" + view.name
    with pipes(view) as fs:
        assert fs("readdir", "/", 0) == [".", "..", view.name]
        assert stat.S_IMODE(fs.getattr("/")["st_mode"]) == 0o500
        assert stat.S_IMODE(fs.getattr(path)["st_mode"]) == 0o400
        assert fs.getattr(path)["st_size"] == size
        assert fs.statfs("/")["f_bfree"] == 0
        for name in ("/other.pdf", "/../Travel #1.pdf", "/private/new"):
            with pytest.raises(FileNotFoundError):
                fs.getattr(name)
        for flags in (os.O_RDWR, os.O_WRONLY, os.O_TRUNC, os.O_CREAT, os.O_APPEND):
            with pytest.raises(OSError) as exc:
                fs.open(path, flags)
            assert exc.value.errno == errno.EROFS
        for operation in ("write", "create", "truncate", "unlink", "rename", "link"):
            assert not hasattr(fs, operation)
        fh = fs.open(path, os.O_RDONLY)
        with pytest.raises(OSError):
            fs.read(path, 1, -1, fh)
        with pytest.raises(OSError):
            fs.read(path, 1, 0, 99)
        assert fs.read(path, 12, size, fh) == b""
        read.assert_not_called()
        assert fs.read(path, 100, size - 3, fh) == b"vvv"
        read.assert_called_once_with(size - 3, 3)
        assert fs.read(None, BLOCK + 1, 0, fh) == b"v" * (BLOCK + 1)
        assert [call.args for call in read.call_args_list[1:]] == [(0, BLOCK), (BLOCK, 1)]
        assert fs.stop()
        with pytest.raises(OSError):
            fs.read(path, 1, 0, fh)
    assert view._server is None


def test_incomplete_and_failed_reads_are_never_zero_filled_and_can_retry():
    read = Mock(side_effect=[b"a", OSError("private details"), b"ok"])
    with pipes(Access("paper.pdf", 2, read)) as fs:
        fh = fs.open("/paper.pdf", os.O_RDONLY)
        for _ in range(2):
            with pytest.raises(OSError) as exc:
                fs.read("/paper.pdf", 2, 0, fh)
            assert exc.value.errno == errno.EIO and "private" not in str(exc.value)
        assert fs.read("/paper.pdf", 2, 0, fh) == b"ok"


def test_revocation_interrupts_a_pending_read_before_the_host_replies():
    pending, allow = Event(), Event()

    def delayed(offset, length):
        pending.set()
        allow.wait(timeout=5)
        return b"sensitive"

    bridge = Access("a", 9, delayed)
    mountpoint = FileMount(bridge)
    with pipes(bridge, mountpoint) as fs, ThreadPoolExecutor(1) as worker:
        future = worker.submit(fs.read, "/a", 9, 0, fs.open("/a", os.O_RDONLY))
        try:
            assert pending.wait(timeout=3)
            mountpoint.close()
            with pytest.raises(OSError):
                future.result(timeout=2)
        finally:
            allow.set()


def test_empty_file_and_portable_name_validation():
    channel = Mock()
    with pytest.raises(ValueError):
        _OneFile(None, channel, "../document.pdf", 1)
    fs = _OneFile(None, channel, "notes", 0)
    assert fs.read("/notes", BLOCK, 0, fs.open("/notes", os.O_RDONLY)) == b""
    channel.read_range.assert_not_called()


@pytest.mark.parametrize("offset,length", [(0, 0), (0, BLOCK + 1), (2 * BLOCK, 1), (2**63, 1)])
def test_parent_refuses_excessive_or_out_of_bounds_ranges(offset, length):
    bridge = Access("a", 2 * BLOCK, Mock())
    with pytest.raises(OSError):
        relay.answer_range(bridge, io.BytesIO(struct.pack("!QI", offset, length)).read)
    bridge.read.assert_not_called()


def test_worker_failure_redacts_name_and_link_and_removes_mountpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(mount.tempfile, "tempdir", str(tmp_path))
    with closing(Access("Private plans.pdf", 0, Mock()).start()) as bridge:
        drive = FileMount(bridge)
        assert bridge.url not in repr(drive._startup())

        def fail(command, **options):
            assert bridge.name not in repr(command) and bridge.url not in repr(command)
            assert bridge.url not in repr(options["env"])
            raise OSError(bridge.url)

        monkeypatch.setattr(mount.subprocess, "Popen", fail)
        with pytest.raises(OSError) as exc:
            drive.start()
        assert bridge.url not in str(exc.value) and bridge.name not in str(exc.value)
        assert not drive.running and not drive.path.parent.exists()
        drive.close()
        bridge.read.assert_not_called()


@pytest.mark.skipif(
    os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires an installed native filesystem driver.",
)
@pytest.mark.parametrize("mixed", [False, True], ids=["wireless", "laptop-and-wireless"])
def test_native_archive_opens_one_member_without_restoring_the_file(tmp_path, mixed):
    root = tmp_path.resolve()
    source = root / "Café & travel #1.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("tickets/readme.txt", b"selected")
        archive.writestr("large.bin", b"x" * (16 * BLOCK))
    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(root, "127.0.0.1", loopback=True).start()))
        connection = PoolPeer if mixed else Peer
        peer = stack.enter_context(closing(connection.connect(host.invite, loopback=True)))
        if mixed:
            pool = stack.enter_context(closing(Pool(root / "pool.sqlite")))
            pool.add_drive(root, limit=BLOCK + OVERHEAD)
            pool.add_wireless(peer)
            item = pool.store(source)
            assert item.drives == 2
            reader = stack.enter_context(closing(pool.reader(item)))
        else:
            item = Library(root / "library.sqlite").store(peer, source)
            reader = stack.enter_context(closing(Reader(peer, item)))
        source.unlink()
        reads = []

        def observe(offset, length):
            reads.append(length)
            return reader.read(offset, length)

        bridge = Access(item.name, item.size, observe)
        drive = stack.enter_context(closing(FileMount(bridge).start()))
        assert drive.running and bridge._server is None
        path = drive.path / source.name
        assert list(drive.path.iterdir()) == [path]
        assert path.stat().st_size == item.size
        with ZipFile(path) as archive:
            assert archive.read("tickets/readme.txt") == b"selected"
        assert 0 < sum(reads) < item.size
        with pytest.raises(OSError):
            path.write_bytes(b"must fail")
        with pytest.raises(OSError):
            (drive.path / "another").write_bytes(b"must fail")
        drive.close()
        assert not drive.running and not drive.path.parent.exists()
        assert not peer.closed
        assert not source.exists()
