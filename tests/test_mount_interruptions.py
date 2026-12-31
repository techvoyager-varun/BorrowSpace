"""Handle identity and recovery after a native mount worker stops unexpectedly."""

import errno
import os
import subprocess
import sys
from contextlib import closing, suppress
from unittest.mock import Mock

import pytest

from borrowspace import _mount_cleanup, storage
from borrowspace.pool import mount
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool
from borrowspace.wireless.access import Access
from borrowspace.wireless.mount import Mount


@pytest.fixture
def files(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    volume = storage.Volume(root, "disk", "local", 10**9, 10**10, "test")
    monkeypatch.setattr(storage, "volume", lambda path: volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume.key)
    with closing(Pool(root / "pool.sqlite")) as pool:
        pool.add_drive(root, limit=12 * BLOCK)
        yield mount._WorkerFiles(pool, root)


@pytest.mark.parametrize(
    ("old", "alias"), [("/Trip/Été.txt", "/Trip/E\u0301té.txt"), ("/Trip", "/trip")]
)
def test_fuse_rejects_alias_rename_while_open_then_allows_retry(files, old, alias):
    files.mkdir("/Trip", 0o700)
    path = "/Trip/Été.txt"
    handle = files.create(path, 0o600)
    files.write(path, b"original", 0, handle)
    with pytest.raises(OSError) as error:
        files.rename(alias, "/Other")
    assert error.value.errno == errno.EBUSY
    assert files.read(path, 8, 0, handle) == b"original"
    files.rename(old, "/Other")
    current = "/Other" + path[len(old) :]
    with pytest.raises(OSError) as error:
        files.rename("/OTHER", "/Moved")
    assert error.value.errno == errno.EBUSY
    files.release(current, handle)
    files.rename("/OTHER", "/Moved")
    assert files.pool.lookup("Moved" + path[len(old) :]).size == 8


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux FUSE cleanup")
@pytest.mark.parametrize("found", [[1, 2], [None], [2]])
def test_disconnected_mount_cleanup_does_not_detach_another_mount(monkeypatch, found):
    path = Mock()
    statfs = Mock(side_effect=OSError(errno.ENOTCONN, "Disconnected"))
    monkeypatch.setattr(_mount_cleanup.os, "statvfs", statfs, raising=False)
    ids = Mock(side_effect=found)
    monkeypatch.setattr(_mount_cleanup, "mount_id", ids)
    call = Mock()
    monkeypatch.setattr(_mount_cleanup.subprocess, "run", call)
    with pytest.raises(OSError) as error:
        _mount_cleanup.detach_failed(path, 1, "BorrowSpace-test")
    assert error.value.errno == errno.EBUSY
    call.assert_not_called()


@pytest.mark.skipif(
    os.name != "posix" or os.environ.get("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires the installed POSIX FUSE library.",
)
def test_fuse_binding_truncates_the_handle_even_with_a_stale_name(files):
    import ctypes

    import mfusepy

    # Exercise the actual mfusepy adapter without entering its mount loop.
    fuse, _ = mount._binding()
    binding = fuse.__new__(fuse)
    binding.operations = files
    binding.raw_fi = False
    binding.encoding, binding.errors = "utf-8", "surrogateescape"
    path = "/Notes.txt"
    original = files.create(path, 0o600)
    files.write(path, b"original", 0, original)
    files.rename(path, "/Moved.txt")
    other = files.create(path, 0o600)
    files.write(path, b"replacement", 0, other)
    info = ctypes.pointer(mfusepy.fuse_file_info(fh=original))
    binding.truncate_fuse_3(path.encode(), 2, info)
    assert files.read(path, 32, 0, other) == b"replacement"
    assert files.read(path, 32, 0, original) == b"or"
    binding.truncate_fuse_3(path.encode(), 3, None)
    assert files.read(path, 32, 0, other) == b"rep"
    files.release(path, other)
    files.release("/Moved.txt", original)


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.environ.get("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires Linux FUSE 3.",
)
def test_native_fuse_truncate_cannot_reach_another_file_after_alias_rename(tmp_path):
    root = tmp_path.resolve()
    with closing(Pool(root / "pool.sqlite")) as pool:
        pool.add_drive(root, limit=12 * BLOCK)
        with closing(mount.DriveMount(pool).start()) as drive:
            path = drive.path / "Test.txt"
            alias = drive.path / "test.txt"
            renamed = drive.path / "Other.txt"
            path.write_bytes(b"original")
            with path.open("r+b") as original:
                try:
                    alias.rename(renamed)
                except OSError as exc:
                    assert exc.errno == errno.EBUSY
                    path.rename(renamed)
                path.write_bytes(b"second document")
                os.ftruncate(original.fileno(), 2)
                assert path.read_bytes() == b"second document"
                assert renamed.read_bytes() == b"or"
                assert os.fstat(original.fileno()).st_size == 2
                os.utime(original.fileno(), ns=(123000000000, 123000000000))
                assert renamed.stat().st_mtime_ns == 123000000000
                assert path.stat().st_mtime_ns != 123000000000


def _cleanup_worker(drive):
    # Avoid leaving a disconnected kernel mount behind if a regression is detected.
    try:
        os.statvfs(drive.path)
    except OSError as exc:
        if exc.errno == errno.ENOTCONN:
            subprocess.run(["fusermount3", "-u", str(drive.path)], check=True)
    drive.close()


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.environ.get("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires Linux FUSE 3.",
)
def test_native_fuse_worker_exit_before_startup_finishes(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    with closing(Pool(root / "pool.sqlite")) as pool:
        pool.add_drive(root, limit=12 * BLOCK)
        drive = mount.DriveMount(pool, persistent=True)
        get = drive._status.get

        def interrupt(timeout):
            assert get(timeout=timeout) == b"R"
            assert drive._mount_id is None
            assert _mount_cleanup.mount_id(drive.path, drive._source)
            assert _mount_cleanup.mount_id(drive.path, "unrelated") is None
            drive._process.kill()
            drive._process.wait(timeout=5)
            return b""

        monkeypatch.setattr(drive._status, "get", interrupt)
        try:
            with pytest.raises(OSError, match="Could not mount"):
                drive.start()
            assert drive._closed and not drive.path.exists()
            with closing(mount.DriveMount(pool, persistent=True).start()) as again:
                assert again.path == drive.path
        finally:
            _cleanup_worker(drive)


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.environ.get("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires Linux FUSE 3.",
)
def test_native_fuse_failed_worker_can_be_unmounted_and_remounted(tmp_path):
    root = tmp_path.resolve()
    with closing(Pool(root / "pool.sqlite")) as pool:
        pool.add_drive(root, limit=12 * BLOCK)
        drive = mount.DriveMount(pool, persistent=True).start()
        data = os.urandom(BLOCK + 71)
        try:
            path = drive.path / "Map.pdf"
            with path.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            active = path.open("rb")
            try:
                assert active.read(1) == data[:1]
                drive._process.kill()
                drive._process.wait(timeout=5)
                with pytest.raises(OSError) as error:
                    drive.close()
                assert error.value.errno == errno.EBUSY
            finally:
                with suppress(OSError):
                    active.close()
            drive.close()
            assert not drive.path.exists()
            with closing(mount.DriveMount(pool, persistent=True).start()) as again:
                assert again.path == drive.path
                assert path.read_bytes() == data
        finally:
            _cleanup_worker(drive)


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.environ.get("BORROWSPACE_TEST_MOUNT") != "1",
    reason="Requires Linux FUSE and rclone.",
)
def test_native_read_only_worker_crash_does_not_strand_folder(monkeypatch):
    data = b"exported report"

    def read(offset, count):
        return data[offset : offset + count]

    with closing(Access("Report.pdf", len(data), read).start()) as bridge:
        folder = Mount(bridge.root_url).start()
        try:
            assert folder.running and (folder.path / "Report.pdf").read_bytes() == data
            folder._process.kill()
            folder._process.wait(timeout=5)
            assert not folder.running
            assert folder._mount_id
            with monkeypatch.context() as patch:
                patch.setattr(_mount_cleanup, "mount_id", lambda *_: None)
                with pytest.raises(OSError) as error:
                    folder.close()
                assert error.value.errno == errno.EBUSY
                assert folder._parent is not None
            folder.close()
            assert not folder.path.parent.exists()
        finally:
            _cleanup_worker(folder)
