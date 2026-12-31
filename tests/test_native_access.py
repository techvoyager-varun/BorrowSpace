"""Check the native OS clients with a disposable encrypted library."""

import os
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

from borrowspace.file_view import FileView
from borrowspace.native_access import NativeDriveMount, NativeFileMount
from borrowspace.pool.store import Pool

live = pytest.mark.skipif(
    sys.platform not in ("darwin", "win32") or os.getenv("BORROWSPACE_TEST_NATIVE_MOUNT") != "1",
    reason="Opt in to temporary Windows or macOS system WebDAV mounts.",
)


def _close_after_io(mount):
    for _ in range(10):
        try:
            mount.close()
            return
        except OSError:
            time.sleep(0.3)
    mount.close()


@live
def test_single_read_only_system_folder(tmp_path):
    data = os.urandom(1_100_000)
    view = FileView("sample space.txt", len(data), lambda offset, n: data[offset : offset + n])
    mount = NativeFileMount(view).start()
    try:
        assert mount.running
        assert view.name in [p.name for p in mount.path.iterdir()]
        with (mount.path / view.name).open("rb") as stream:
            stream.seek(-91, os.SEEK_END)
            assert stream.read() == data[-91:]
            assert stream.read(1) == b""
            stream.seek(0)
            assert stream.read() == data
        with pytest.raises(OSError):
            (mount.path / "cannot.txt").write_bytes(b"not writable")
    finally:
        _close_after_io(mount)
    assert not mount.running
    assert not mount.path.exists()


@live
def test_writable_system_drive_round_trip(tmp_path):
    pool = Pool(tmp_path / "pool.sqlite")
    pool.add_drive(tmp_path, limit=32 * 1024 * 1024)
    source = tmp_path / "a sample.bin"
    data = os.urandom(2**20 + 133)
    source.write_bytes(data)
    pool.store(source)
    source.unlink()
    drive = NativeDriveMount(pool).start()
    try:
        assert drive.running
        assert (drive.path / source.name).read_bytes() == data
        folder = drive.path / "New folder"
        folder.mkdir()
        small = folder / "small.bin.part"
        small.write_bytes(data)
        final = small.rename(folder / "stored.bin")
        assert final.read_bytes() == data
        final.write_bytes(data[::-1])
        assert final.read_bytes() == data[::-1]
        (drive.path / source.name).unlink()
        assert not (drive.path / source.name).exists()
    finally:
        _close_after_io(drive)
    assert not drive.running
    assert not drive.path.exists()
    item = pool.lookup("New folder/stored.bin")
    with closing(pool.reader(item)) as reader:
        assert reader.read(0, item.size) == data[::-1]
    with pytest.raises(FileNotFoundError):
        pool.lookup(source.name)
    with closing(NativeDriveMount(pool).start()) as again:
        assert (again.path / "New folder" / "stored.bin").read_bytes() == data[::-1]
    pool.close()


def test_busy_unmount_keeps_server_until_retry(monkeypatch):
    from borrowspace import native_access
    from borrowspace.wireless.dav import LocalDrive

    calls = []

    class Client:
        def __init__(self, url, **kwargs):
            self.running = True
            self.path = Path("demo")

        def start(self):
            return self

        def close(self):
            calls.append("close")
            if len(calls) == 1:
                raise OSError("busy")
            self.running = False

    monkeypatch.setattr(native_access, "NativeMount", Client)
    view = FileView("sample.txt", 2, lambda o, n: b"ok"[o : o + n])
    drive = NativeFileMount(view).start()
    assert isinstance(drive._service, LocalDrive)
    with pytest.raises(OSError, match="busy"):
        drive.close()
    assert drive.running and not drive._service.stopped
    drive.close()
    drive.close()
    assert not drive.running and drive._service.stopped
    assert calls == ["close", "close"]


def test_external_eject_retires_local_address(monkeypatch):
    from unittest.mock import Mock

    from borrowspace import native_access

    client = Mock(running=True, path=Path("test"))
    client.start.return_value = client
    monkeypatch.setattr(native_access, "NativeMount", lambda *args, **kwargs: client)
    with closing(NativeFileMount(FileView("sample.txt", 0, lambda *a: b"")).start()) as drive:
        client.running = False
        drive._service.thread.join(timeout=5)
        assert drive._service.stopped and not drive.running
    client.close.assert_called_once()


def test_legacy_auto_mount_requires_explicit_native_opt_in(tmp_path, monkeypatch):
    from borrowspace.pool import mount_preferences as prefs

    with closing(Pool(tmp_path / "pool.sqlite")) as pool:
        monkeypatch.setattr(prefs, "native_client", lambda: False)
        prefs.save_mode(pool, "auto")
        assert prefs.reopening(pool.path)
        monkeypatch.setattr(prefs, "native_client", lambda: True)
        assert not prefs.reopening(pool.path)
        prefs.save_mode(pool, "auto")
        assert prefs.reopening(pool.path)
        prefs.save_mode(pool, "")
        assert not prefs.reopening(pool.path)
