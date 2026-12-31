"""Unix mount-table fixtures also run on Windows, without mounting real disks."""

import os
import struct
import sys
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from uuid import UUID

import pytest

from borrowspace import storage

ROOT = b"23 0 8:2 / / rw,relatime shared:7 - ext4 /dev/sda2 rw\n"
SPARE = rb"30 23 8:17 / /media/A\040B\134C rw - xfs /dev/sdb1 rw" + b"\n"


def test_linux_mount_changes_and_escaped_paths(monkeypatch):
    rows = iter([ROOT + SPARE, ROOT + SPARE.replace(b"8:17", b"8:33"), ROOT])
    monkeypatch.setattr(Path, "read_bytes", lambda p: next(rows))
    drive = PurePosixPath(r"/media/A B\C")
    path = drive / "folder" / "new file"
    root, mount = storage._linux_mount(path)
    assert root == drive and mount.device == "8:17" and mount.fs == "xfs"
    assert storage._linux_mount(path)[1].device == "8:33"
    assert storage._linux_mount(path)[0] == PurePosixPath("/")


@pytest.mark.parametrize(
    "options",
    [
        "rw - tmpfs tmpfs rw",
        "rw - cifs //server/share rw",
        "rw - nfs4 server:/path rw",
        "rw - fuse.sshfs host:/files rw",
        "rw - fuse.rclone cloud: rw",
        "rw - exfat /dev/sdb1 rw",
        "ro - ext4 /dev/sdb1 rw",
        "rw - ext4 /dev/sdb1 ro",
    ],
)
def test_nested_remote_volatile_and_read_only_mounts_are_blocked(monkeypatch, options):
    table = ROOT + b"30 23 0:88 / /home/shared " + options.encode() + b"\n"
    monkeypatch.setattr(storage, "_linux_mounts", lambda: storage._parse_mounts(table))
    with pytest.raises(ValueError, match="writable local"):
        storage._linux_mount(PurePosixPath("/home/shared/documents"))
    assert storage._linux_mount(PurePosixPath("/home/shared-old"))[1].fs == "ext4"


def test_unknown_mount_table_is_not_treated_as_local(monkeypatch):
    with pytest.raises(ValueError):
        storage._parse_mounts(b"truncated")
    monkeypatch.setattr(storage, "_linux_mounts", lambda: {})
    with pytest.raises(ValueError):
        storage._linux_mount(PurePosixPath("/folder"))


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux block device table")
def test_unplugged_disk_with_stale_mount_and_cached_metadata(tmp_path, monkeypatch):
    devices = tmp_path / "block"
    devices.mkdir()
    monkeypatch.setattr(storage, "_SYS_BLOCK", devices)
    root = SimpleNamespace(stat=lambda: SimpleNamespace(st_dev=os.makedev(8, 17)))
    mount = storage._Mount("8:17", "ext4", "/dev/sdb1", True)
    with pytest.raises(OSError, match="disconnected"):
        storage._linux_identity(root, mount)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux filesystem ioctls")
@pytest.mark.parametrize(
    ("fs", "request_id", "size", "offset"),
    [("xfs", 0x80705864, 112, 64), ("btrfs", 0x8400941F, 1024, 16)],
)
def test_reused_device_number_does_not_identify_a_replacement_disk(
    tmp_path, monkeypatch, fs, request_id, size, offset
):
    import fcntl

    block = os.makedev(8, 16)
    devices = tmp_path / "block"
    devices.mkdir()
    (devices / "8:16").touch()
    monkeypatch.setattr(storage, "_SYS_BLOCK", devices)
    mount = storage._Mount("0:24" if fs == "btrfs" else "8:16", fs, "/dev/sdb", True)
    original_stat = Path.stat

    def stat(path, **kwargs):
        if path == tmp_path:
            return SimpleNamespace(st_dev=os.makedev(0, 25) if fs == "btrfs" else block)
        if str(path) == mount.source:
            return SimpleNamespace(st_rdev=block)
        return original_stat(path, **kwargs)

    ids = iter([1, 2, 1, 0])

    def ioctl(fd, op, buf):
        assert op == request_id and len(buf) == size
        buf[offset : offset + 16] = UUID(int=next(ids)).bytes

    monkeypatch.setattr(Path, "stat", stat)
    monkeypatch.setattr(fcntl, "ioctl", ioctl)
    first = storage._linux_identity(tmp_path, mount)
    assert first == str(UUID(int=1))
    assert storage._linux_identity(tmp_path, mount) != first
    assert storage._linux_identity(tmp_path, mount) == first
    with pytest.raises(ValueError, match="Cannot identify"):
        storage._linux_identity(tmp_path, mount)
    (devices / "8:16").unlink()
    with pytest.raises(OSError, match="disconnected"):
        storage._linux_identity(tmp_path, mount)


def mac_info(root="/Volumes/My Disk", flags=0x1000, fs=b"apfs", uid=1):
    # Fixed portion of Darwin getattrlist followed by two 4-byte-aligned strings.
    path = root.encode() + b"\0"
    padded = path + b"\0" * (-len(path) % 4)
    fs += b"\0"
    return (
        struct.pack(
            "=IiII16siI",
            40 + len(padded) + len(fs),
            36,
            len(path),
            flags,
            UUID(int=uid).bytes,
            8 + len(padded),
            len(fs),
        )
        + padded
        + fs
    )


def test_mac_volume_identity_survives_remount_and_normalizes_data_root(monkeypatch):
    monkeypatch.setattr(storage, "Path", PurePosixPath)
    monkeypatch.setattr(storage.sys, "platform", "darwin")
    data = "/System/Volumes/Data"
    drives = iter(
        [
            mac_info(data),
            mac_info(data),
            mac_info(uid=20),
            mac_info("/Volumes/Renamed", uid=20),
            mac_info("/Volumes/Renamed", uid=21),
            mac_info(data),
        ]
    )
    monkeypatch.setattr(storage, "_mac_info", lambda p: next(drives))

    def identify(p):
        return storage._posix_volume(PurePosixPath(p))[:2]

    assert identify("/Users/me/Videos") == identify("/")
    root, key = identify("/Volumes/My Disk/me")
    assert str(root) == "/Volumes/My Disk"
    assert identify("/Volumes/Renamed")[1] == key
    assert identify("/Volumes/Renamed")[1] != key
    with pytest.raises(ValueError, match="unavailable"):
        identify("/Volumes/Missing")


@pytest.mark.parametrize(
    "kwargs", [dict(flags=0), dict(flags=0x1001), dict(fs=b"smbfs"), dict(uid=0)]
)
def test_mac_mount_requires_writable_local_apfs_with_uuid(kwargs):
    with pytest.raises(ValueError, match="APFS"):
        storage._mac_mount(mac_info(**kwargs))


@pytest.mark.skipif(os.name == "nt", reason="Unix paths and permissions")
def test_generated_files_with_unsupported_metadata_are_skipped(tmp_path):
    for name in ("readonly", "with\ttab", "Nextcloud/cloud", "ownCloud/cloud"):
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(b"sample")
        if name == "readonly":
            file.chmod(0o400)
        with pytest.raises(ValueError):
            storage.validate_file(file)
    assert storage.scan(tmp_path).skipped == 4


@pytest.mark.skipif(os.name == "nt", reason="Unix extended attributes")
def test_bytes_only_copy_would_drop_extended_attributes(tmp_path):
    file = tmp_path / "photo.jpg"
    file.write_bytes(b"sample")
    if sys.platform == "darwin":
        import subprocess

        subprocess.run(["/usr/bin/xattr", "-w", "user.test", "marker", file], check=True)
    else:
        os.setxattr(file, "user.test", b"marker")
    with pytest.raises(ValueError, match="Extended attributes"):
        storage.validate_file(file)
    assert not storage.scan(tmp_path).files


@pytest.mark.skipif(os.name == "nt", reason="Unix volume discovery")
def test_native_volume_key_matches_live_drive_list(tmp_path):
    disk = storage.volume(tmp_path)
    assert disk.key == storage.volume_key(tmp_path)
    assert disk.key == storage.volume_key(disk.root)
    assert any(v.key == disk.key for v in storage.list_volumes())
    assert not disk.key.startswith("device:")
