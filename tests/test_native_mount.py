"""OS client contracts. No live drives, system helpers or network are needed."""

import ctypes as c
import errno
import os
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from borrowspace import native_mount as native
from borrowspace.native_mount import NativeMount

TOKEN = "Generated_Test-Root"
URL = f"http://127.0.0.1:49152/{TOKEN}/"
UNC = rf"\\127.0.0.1@49152\DavWWWRoot\{TOKEN}"


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:49152/test/",
        "http://localhost:49152/test/",
        "http://127.0.0.1:65536/test/",
        "http://127.0.0.1:0/test/",
        "http://user@127.0.0.1:80/test/",
        "http://127.0.0.1:80//",
        "http://127.0.0.1:80/%2e%2e/",
        URL + "child/",
        URL + "?data",
        URL + "#fragment",
        URL.rstrip("/"),
        None,
    ],
)
def test_rejects_nonlocal_or_ambiguous_urls_without_echoing_them(url):
    with pytest.raises(ValueError) as error:
        NativeMount(url)
    assert TOKEN not in str(error.value)


def test_lifecycle_refuses_unavailable_platform_and_restart(monkeypatch):
    monkeypatch.setattr(native, "_WINDOWS", False)
    monkeypatch.setattr(native, "_MAC", False)
    mount = NativeMount(URL)
    assert not mount.running and TOKEN not in repr(mount)
    with pytest.raises(OSError) as error:
        mount.start()
    assert error.value.errno == errno.ENOTSUP
    mount.close()
    mount.close()
    with pytest.raises(RuntimeError):
        mount.start()


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(native, "_WINDOWS", True)
    monkeypatch.setattr(native, "_MAC", False)
    monkeypatch.setattr(native, "time", SimpleNamespace(sleep=Mock()))
    state = SimpleNamespace(
        mapped={},
        attempts=[],
        add_status=[],
        query_error=0,
        cancel_error=0,
        mask=(1 << 2) | (1 << 25),
        visible=True,
    )

    def add(resource, password, user, flags):
        item = c.cast(resource, c.POINTER(native._Resource)).contents
        assert (item.type, item.remote, password, user, flags) == (1, UNC, "", None, 4)
        state.attempts.append(item.local)
        status = state.add_status.pop(0) if state.add_status else 0
        if not status:
            state.mapped[item.local] = item.remote
        return status

    def query(letter, buffer, size):
        if state.query_error:
            return state.query_error
        if letter not in state.mapped:
            return 2250
        buffer.value = state.mapped[letter]
        return 0

    def cancel(letter, flags, force):
        assert flags == 0 and not force
        if state.cancel_error:
            return state.cancel_error
        del state.mapped[letter]
        return 0

    state.cancel = Mock(side_effect=cancel)
    fake = SimpleNamespace(
        WNetAddConnection2W=Mock(side_effect=add),
        WNetGetConnectionW=Mock(side_effect=query),
        WNetCancelConnection2W=state.cancel,
        GetLogicalDrives=Mock(side_effect=lambda: state.mask),
    )
    monkeypatch.setattr(native.c, "WinDLL", lambda name: fake, raising=False)
    original = Path.is_dir
    monkeypatch.setattr(
        Path, "is_dir", lambda path: state.visible if str(path)[1:] == ":\\" else original(path)
    )
    return state


def test_windows_skips_occupied_and_just_claimed_letters_and_closes_only_its_own(windows):
    windows.add_status = [85, 1202]
    mount = NativeMount(URL, read_only=True).start()
    assert windows.attempts == ["Y:", "X:", "W:"]
    assert mount.path == Path("W:\\") and mount.running
    windows.mapped["W:"] = UNC.replace("DavWWWRoot", "DAVWWWROOT") + "\\"
    assert mount.running
    mount.close()
    mount.close()
    assert not mount.running
    windows.cancel.assert_called_once_with("W:", 0, False)
    with pytest.raises(RuntimeError):
        mount.start()


def test_windows_fixed_drive_rejects_collisions_and_folders(windows):
    with pytest.raises(ValueError):
        NativeMount(URL, location=Path("Q:/existing"))
    with pytest.raises(OSError) as error:
        NativeMount(URL, location=Path("Z:\\")).start()
    assert error.value.errno == errno.EBUSY
    assert windows.attempts == []
    windows.add_status = [1202]
    with pytest.raises(OSError):
        NativeMount(URL, location=Path("P:")).start()
    assert windows.attempts == ["P:"]
    windows.cancel.assert_not_called()


@pytest.mark.parametrize("status", [2401, 2404])
def test_windows_busy_disconnect_keeps_mount_retryable(windows, status):
    mount = NativeMount(URL, location=Path("p:\\")).start()
    windows.cancel_error = status
    with pytest.raises(OSError) as error:
        mount.close()
    assert mount.running and error.value.errno == errno.EBUSY
    assert TOKEN not in str(error.value)
    windows.cancel_error = 0
    mount.close()
    assert not mount.running and not windows.mapped


@pytest.mark.parametrize("replacement", [None, UNC.lower(), r"\\other\share"])
def test_windows_disappeared_or_replaced_drive_is_never_cancelled(windows, replacement):
    mount = NativeMount(URL).start()
    windows.mapped.clear()
    if replacement:
        windows.mapped["Y:"] = replacement
    assert not mount.running
    mount.close()
    windows.cancel.assert_not_called()


def test_windows_ambiguous_query_preserves_the_drive_for_retry(windows):
    mount = NativeMount(URL).start()
    windows.query_error = 1222
    assert not mount.running
    with pytest.raises(OSError) as error:
        mount.close()
    assert error.value.errno == errno.EBUSY
    windows.cancel.assert_not_called()
    windows.query_error = 0
    mount.close()
    assert not windows.mapped


def test_windows_failed_validation_rolls_back_only_confirmed_mappings(windows):
    windows.visible = False
    with pytest.raises(OSError) as error:
        NativeMount(URL).start()
    assert TOKEN not in str(error.value)
    windows.cancel.assert_called_once_with("Y:", 0, False)
    assert not windows.mapped
    windows.add_status = [67]
    with pytest.raises(OSError, match="WebClient"):
        NativeMount(URL).start()
    assert windows.cancel.call_count == 1


def test_windows_replacement_during_startup_is_not_rolled_back(windows, monkeypatch):
    def replaced(path):
        windows.mapped["Y:"] = r"\\elsewhere\docs"
        return False

    monkeypatch.setattr(Path, "is_dir", replaced)
    with pytest.raises(OSError):
        NativeMount(URL).start()
    windows.cancel.assert_not_called()
    assert windows.mapped["Y:"] == r"\\elsewhere\docs"


@pytest.fixture
def mac(monkeypatch, tmp_path):
    monkeypatch.setattr(native, "_WINDOWS", False)
    monkeypatch.setattr(native, "_MAC", True)
    monkeypatch.setattr(native.tempfile, "tempdir", str(tmp_path))
    if sys.platform == "win32":
        monkeypatch.setattr(native, "_private", lambda path: path.lstat())
    state = SimpleNamespace(volumes={}, calls=[], busy=False, read_only=False, timeout=False)
    monkeypatch.setattr(native, "_volume", state.volumes.get)

    def run(args, **kwargs):
        state.calls.append(args)
        path = Path(args[-1])
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
        for stream in ("stdin", "stdout", "stderr"):
            assert kwargs[stream] == subprocess.DEVNULL
        assert kwargs["timeout"] and not kwargs.get("shell")
        if args[0] == "/sbin/mount_webdav":
            assert args[-2] == URL and path.is_dir() and "-S" in args and "-s" in args
            if state.timeout:
                raise subprocess.TimeoutExpired(args, 15)
            state.volumes[path] = native._Volume((1, 2), URL.rstrip("/").encode(), state.read_only)
        else:
            assert args == ["/sbin/umount", str(path)]
            if state.busy:
                return SimpleNamespace(returncode=1)
            del state.volumes[path]
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(native.subprocess, "run", run)
    return state


def test_mac_private_read_only_folder_and_retry_no_force(mac):
    mac.read_only = True
    mount = NativeMount(URL, read_only=True).start()
    assert mount.running and mount.path.is_dir()
    assert "nobrowse,nodev,nosuid,noexec,rdonly" in mac.calls[0]
    mac.busy = True
    with pytest.raises(OSError) as error:
        mount.close()
    assert error.value.errno == errno.EBUSY and mount.running
    mac.busy = False
    mount.close()
    assert not mount.running and not mount.path.parent.exists()


def test_mac_never_covers_existing_files_or_removes_existing_directories(mac, tmp_path):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    path = root / "Borrow Space"
    path.mkdir(mode=0o700)
    other = path / "other"
    other.write_bytes(b"keep")
    with pytest.raises(OSError):
        NativeMount(URL, location=path).start()
    assert other.read_bytes() == b"keep" and not mac.calls
    other.unlink()
    mount = NativeMount(URL, location=path).start()
    mount.close()
    assert path.is_dir()


@pytest.mark.parametrize("change", ["id", "source", "gone"])
def test_mac_does_not_unmount_replacements_or_detached_volumes(mac, change):
    mount = NativeMount(URL).start()
    path = mount.path
    original = mac.volumes.pop(path)
    if change == "id":
        mac.volumes[path] = original._replace(fsid=(9, 10))
    if change == "source":
        mac.volumes[path] = original._replace(source=b"other")
    assert not mount.running
    mount.close()
    assert len(mac.calls) == 1
    assert path.exists() == (change != "gone")


def test_mac_timeout_is_redacted_and_unexpected_readonly_is_unmounted(mac, tmp_path):
    mac.timeout = True
    with pytest.raises(OSError) as error:
        NativeMount(URL).start()
    assert TOKEN not in repr(error.value) and error.value.__context__ is None
    assert not list(tmp_path.iterdir())
    mac.timeout = False
    mac.read_only = True
    with pytest.raises(OSError):
        NativeMount(URL).start()
    assert not mac.volumes and not list(tmp_path.iterdir())


def test_mac_transient_mount_table_failure_can_recover_without_covering_existing_mount(
    mac, monkeypatch
):
    def transient(path):
        if mac.calls and not transient.failed:
            transient.failed = True
            raise OSError(errno.EBUSY, "retry")
        return mac.volumes.get(path)

    transient.failed = False
    monkeypatch.setattr(native, "_volume", transient)
    mount = NativeMount(URL).start()
    assert mount.running and transient.failed
    with pytest.raises(OSError):
        NativeMount(URL, location=mount.path).start()
    assert len(mac.calls) == 1 and mount.running
    mount.close()
    assert not mac.volumes


def test_mac_private_check_refuses_links_public_folders_and_other_users(monkeypatch):
    monkeypatch.setattr(native.os, "getuid", lambda: 99, raising=False)
    path = Mock()
    for mode, user in [
        (stat.S_IFLNK | 0o700, 99),
        (stat.S_IFDIR | 0o755, 99),
        (stat.S_IFDIR | 0o700, 98),
    ]:
        path.lstat.return_value = SimpleNamespace(st_mode=mode, st_uid=user)
        with pytest.raises(OSError):
            native._private(path)


def test_mac_cached_volume_lookup_rejects_stacked_mounts(monkeypatch, tmp_path):
    path = tmp_path / "Borrow Space"
    count = 1

    def getfsstat(entries, size, flags):
        assert flags == 2 and c.sizeof(native._StatFS) == 2168
        if entries is not None:
            for i in range(count):
                entries[i].filesystem = b"webdav"
                entries[i].target = os.fsencode(path)
                entries[i].source = URL.encode()
                entries[i].owner = 99
                entries[i].fsid[:] = [1, 2]
                entries[i].flags = 1
        return count

    fake = SimpleNamespace(getfsstat=Mock(side_effect=getfsstat))
    monkeypatch.setattr(native.c, "CDLL", lambda _: fake)
    monkeypatch.setattr(native.os, "getuid", lambda: 99, raising=False)
    assert native._volume(path) == native._Volume((1, 2), URL.rstrip("/").encode(), True)
    count = 2
    with pytest.raises(OSError):
        native._volume(path)
