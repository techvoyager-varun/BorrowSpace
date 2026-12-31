"""Real encrypted storage through the mount callbacks and an opt-in kernel mount."""

import errno
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from borrowspace import storage
from borrowspace.pool import mount
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool
from borrowspace.wireless.peer import Host, PoolPeer


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Two synthetic volumes backed by ordinary files on the test filesystem."""
    root = tmp_path.resolve()
    disks = root / "one", root / "two"

    def volume(path):
        disk = next((d for d in disks if path.is_relative_to(d)), root)
        return storage.Volume(disk, disk.name, disk.name, 10**9, 10**10, "test")

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    pool = Pool(root / "pool.sqlite")
    for disk in disks:
        disk.mkdir()
        pool.add_drive(disk, limit=2 * BLOCK)
    return mount._Files(pool)


def test_download_rename_while_open_and_random_access(files):
    data = os.urandom(BLOCK + 256)
    temp, final = "/Trip.mp4.crdownload", "/Trip.mp4"
    writer = files.create(temp, 0o600, os.O_WRONLY)
    assert files.write(temp, data, 0, writer) == len(data)
    assert files.fsync(temp, 0, writer) == 0
    assert files.pool.lookup("Trip.mp4.crdownload").drives == 2
    assert files.rename(temp, final) == 0
    assert files.readdir("/", 0) == [".", "..", "Trip.mp4"]
    with pytest.raises(FileNotFoundError):
        files.getattr(temp)
    assert files.getattr(temp, writer)["st_size"] == len(data)
    assert stat.S_IMODE(files.getattr("/")["st_mode"]) == 0o700
    assert stat.S_IMODE(files.getattr(final)["st_mode"]) == 0o600

    reader = files.open(final, os.O_RDONLY)
    files.write(temp, b"test", BLOCK - 2, writer)
    assert (
        files.read(final, 6, BLOCK - 3, reader)
        == data[BLOCK - 3 : BLOCK - 2] + b"test" + data[BLOCK + 2 : BLOCK + 3]
    )
    assert files.read(final, 256, len(data) - 2, reader) == data[-2:]
    assert files.read(final, 10, len(data), reader) == b""
    assert files.truncate(temp, BLOCK + 1, writer) == 0
    assert files.read(final, 8, BLOCK - 2, reader) == b"tes"
    files.release(temp, writer)
    with pytest.raises(OSError) as exc:
        files.write(final, b"x", 0, reader)
    assert exc.value.errno == errno.EBADF
    with pytest.raises(OSError) as exc:
        files.unlink(final)
    assert exc.value.errno == errno.EBUSY
    assert not files.stop()
    files.release(final, reader)
    assert files.unlink(final) == 0
    assert files.pool.items() == []
    assert files.stop()
    with pytest.raises(OSError):
        files.create("/too late.txt", 0o600)


def test_parallel_append_and_no_overwrite_on_rename(files):
    path = "/Report.txt"
    handle = files.create(path, 0o600)
    files.release(path, handle)
    appender = files.open(path, os.O_WRONLY | os.O_APPEND)
    with ThreadPoolExecutor(max_workers=3) as workers:
        lengths = list(workers.map(lambda n: files.write(path, bytes([n]), 0, appender), range(8)))
    assert lengths == [1] * 8
    files.release(path, appender)
    incoming = files.create("/New.txt.part", 0o600)
    with pytest.raises(FileExistsError):
        files.rename("/New.txt.part", "/REPORT.txt")
    files.release("/New.txt.part", incoming)
    handle = files.open(path, os.O_RDONLY)
    assert sorted(files.read(path, 10, 0, handle)) == list(range(8))
    files.release(path, handle)
    handle = files.open(path, os.O_RDWR | os.O_TRUNC)
    assert files.getattr(path)["st_size"] == 0
    files.write(path, b"after", 3, handle)
    assert files.read(path, 8, 0, handle) == b"\0\0\0after"
    files.release(path, handle)


def test_offline_drive_and_quota_failure_keep_prior_revision(files):
    path = "/Notes.txt"
    handle = files.create(path, 0o600)
    files.write(path, b"preserve", 0, handle)
    assert files.statfs("/")["f_blocks"] == 4 * BLOCK // 4096
    with pytest.raises(OSError) as exc:
        files.write(path, b"x" * (4 * BLOCK + 1), 0, handle)
    assert exc.value.errno == errno.ENOSPC
    assert files.read(path, 32, 0, handle) == b"preserve"
    disk = next(d for d in files.pool.drives() if d.used)
    marker = disk.root / "member.id"
    moved = marker.rename(disk.root / "disconnected")
    assert files.statfs("/")["f_bavail"] == 2 * BLOCK // 4096
    for operation in (
        lambda: files.open(path, os.O_RDWR | os.O_TRUNC),
        lambda: files.read(path, 3, 0, handle),
        lambda: files.flush(path, handle),
    ):
        with pytest.raises(OSError) as exc:
            operation()
        assert exc.value.errno == errno.EIO
    moved.rename(marker)
    assert files.read(path, 32, 0, handle) == b"preserve"
    files.release(path, handle)


def test_namespace_refuses_invalid_names_missing_parents_and_links(files):
    for name in ("/", ".", "/..", "/../data", "/a/b", "/a\\b", "/CON", "/installer.exe.part"):
        with pytest.raises(OSError):
            files.create(name, 0o600)
    for operation in (files.link, files.symlink, files.mknod):
        with pytest.raises(OSError) as exc:
            operation("/invalid", 0o700)
        assert exc.value.errno == errno.ENOTSUP
    assert not files.pool.items()


def test_winfsp_delete_waits_for_cleanup_but_precedes_release(files, tmp_path, monkeypatch):
    monkeypatch.setattr(mount, "_RELEASE_GRACE", 0.01)
    # WinFsp calls the refuse.high adapter by operation name. DeleteFile opens
    # the file, then issues Cleanup with a delete flag before its own Close.
    fs = mount._WinFspFiles(files.pool, tmp_path)
    name = "/Notes.txt"
    writer = fs("create", name, 0o600)
    fs("write", name, b"keep", 0, writer)
    fs("fsync", name, 0, writer)
    with pytest.raises(OSError) as busy:
        fs("unlink", name)
    assert busy.value.errno == errno.EBUSY
    delete = fs("open", name, os.O_RDONLY)
    assert fs("flush", name, delete) == 0
    with pytest.raises(OSError) as busy:
        fs("unlink", name)
    assert busy.value.errno == errno.EBUSY
    assert fs("read", name, 4, 0, writer) == b"keep"
    fs("flush", name, writer)
    fs("release", name, writer)
    assert fs("unlink", name) == 0
    assert not files.pool.items()
    assert not fs.stop()
    fs("release", name, delete)
    assert fs.stop()


@pytest.mark.parametrize("driver", [mount._WorkerFiles, mount._WinFspFiles])
def test_worker_waits_for_deferred_release_and_rejects_live_writer(
    files, tmp_path, monkeypatch, driver
):
    fs = driver(files.pool, tmp_path)
    fh = fs.create("/save.txt", 0o600)
    with monkeypatch.context() as patch:
        patch.setattr(mount, "_RELEASE_GRACE", 0.01)
        assert not fs.stop()
    assert fs.write("/save.txt", b"finished", 0, fh) == 8
    fs.flush("/save.txt", fh)
    waiting = Event()
    original = fs._released.wait_for

    def observe(*args, **kwargs):
        waiting.set()
        return original(*args, **kwargs)

    monkeypatch.setattr(fs._released, "wait_for", observe)
    with ThreadPoolExecutor(max_workers=1) as worker:
        close = worker.submit(fs.stop)
        assert waiting.wait(timeout=2)
        fs.release("/save.txt", fh)
        assert close.result(timeout=3)
    assert files.pool.read(files.pool.lookup("save.txt"), 0, 8) == b"finished"


def test_winfsp_cleanup_cannot_delete_a_new_file_at_the_old_path(files, tmp_path):
    fs = mount._WinFspFiles(files.pool, tmp_path)
    delete = fs.create("/old.txt", 0o600)
    fs.flush("/old.txt", delete)
    fs.rename("/old.txt", "/renamed.txt")
    new = fs.create("/old.txt", 0o600)
    fs.write("/old.txt", b"new", 0, new)
    fs.release("/old.txt", new)
    with pytest.raises(OSError) as busy:
        fs.unlink("/old.txt")
    assert busy.value.errno == errno.EBUSY
    fs.release("/old.txt", delete)
    assert files.pool.read(files.pool.lookup("old.txt"), 0, 3) == b"new"


def test_worker_failure_does_not_expose_database_or_delete_unexpected_files(tmp_path, monkeypatch):
    monkeypatch.setattr(mount, "native_client", lambda: False)
    pool = SimpleNamespace(path=tmp_path / "private.sqlite")
    monkeypatch.setattr(mount.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("FUSE_LIBRARY_PATH", "ignored")
    drive = mount.DriveMount(pool)

    def fail(command, **kwargs):
        assert str(pool.path) not in repr(command)
        assert "FUSE_LIBRARY_PATH" not in kwargs["env"]
        assert kwargs["stdin"] == kwargs["stdout"] == mount.subprocess.PIPE
        assert kwargs["close_fds"] and kwargs["bufsize"] == 0
        assert kwargs["stderr"] == mount.subprocess.DEVNULL
        drive.path.mkdir(exist_ok=True)
        (drive.path / "unrelated.txt").write_bytes(b"keep")
        raise OSError(str(pool.path))

    monkeypatch.setattr(mount.subprocess, "Popen", fail)
    with pytest.raises(OSError) as exc:
        drive.start()
    assert str(pool.path) not in str(exc.value)
    drive.close()
    assert not drive.running
    assert (drive.path / "unrelated.txt").read_bytes() == b"keep"


@pytest.mark.skipif(
    os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires an installed FUSE driver and a supported writable test volume.",
)
def test_native_encrypted_mount_and_remount(tmp_path):
    root = Path(tmp_path).resolve()
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(root, limit=16 * BLOCK)
    payload = os.urandom(BLOCK * 2 + 81)
    drive = mount.DriveMount(pool).start()
    try:
        download = drive.path / "Trip.mp4.part"
        with download.open("wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            with pytest.raises(OSError) as exc:
                drive.close()
            assert exc.value.errno == errno.EBUSY and drive.running
        movie = download.rename(drive.path / "Trip.mp4")
        with movie.open("r+b") as stream:
            stream.seek(BLOCK - 4)
            assert stream.read(8) == payload[BLOCK - 4 : BLOCK + 4]
            stream.seek(13)
            stream.write(b"modified")
            stream.truncate(len(payload) - 50)
        assert movie.stat().st_size == len(payload) - 50
    finally:
        drive.close()
    assert not drive.running and not drive.path.parent.exists()
    assert pool.lookup("Trip.mp4").parts == 3
    second = mount.DriveMount(pool).start()
    try:
        movie = second.path / "Trip.mp4"
        assert movie.read_bytes() == payload[:13] + b"modified" + payload[21:-50]
        movie.unlink()
    finally:
        second.close()
    assert not pool.items()


@pytest.mark.skipif(
    os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires a writable test volume and a native mount driver.",
)
def test_native_mixed_mount_over_parent_owned_tls(tmp_path):
    root = tmp_path.resolve()
    local = root / "laptop"
    remote = root / "other-computer"
    local.mkdir()
    remote.mkdir()
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(local, limit=3 * BLOCK)
    note = pool.write(pool.create("Note.txt"), 0, b"available offline")
    data = os.urandom(2 * BLOCK + 137)
    host = Host(remote, "127.0.0.1", loopback=True, limit=12 * BLOCK).start()
    try:
        peer = PoolPeer.connect(host.invite, loopback=True)
        try:
            computer = pool.add_wireless(peer)
            mountpoint = mount.DriveMount(pool).start()
            try:
                partial = mountpoint.path / "Coast.mp4.part"
                partial.write_bytes(data)
                movie = partial.rename(mountpoint.path / "Coast.mp4")
                with movie.open("r+b") as stream:
                    stream.seek(BLOCK - 2)
                    assert stream.read(16) == data[BLOCK - 2 : BLOCK + 14]
                    stream.seek(BLOCK - 5)
                    stream.write(b"both sides")
                    stream.flush()
                    os.fsync(stream.fileno())
                data = data[: BLOCK - 5] + b"both sides" + data[BLOCK + 5 :]
            finally:
                mountpoint.close()
            assert not peer.closed
            item = pool.lookup("Coast.mp4")
            assert item.drives == 2 and pool.read(item, 0, item.size) == data
            assert any(remote.rglob("*.bsw"))
            again = mount.DriveMount(pool).start()
            try:
                assert (again.path / item.name).read_bytes() == data
            finally:
                again.close()
            assert not peer.closed
            pool.disconnect(computer.id)
            offline = mount.DriveMount(pool).start()
            try:
                assert (offline.path / note.name).read_bytes() == b"available offline"
                with pytest.raises(OSError):
                    (offline.path / item.name).read_bytes()
            finally:
                offline.close()
            assert pool.get(item.id).size == len(data)
        finally:
            peer.close()
    finally:
        host.close()
