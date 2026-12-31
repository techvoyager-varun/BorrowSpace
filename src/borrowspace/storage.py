"""Local volume discovery and conservative, read-only candidate selection."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import stat
import struct
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from uuid import UUID


@dataclass(frozen=True)
class Volume:
    root: Path
    key: str
    label: str
    free: int
    total: int
    fs: str
    max_file: int = 0


@dataclass
class ScanResult:
    files: list[Path]
    skipped: int = 0
    truncated: bool = False


MAX_FILES = 50_000
MAX_ENTRIES = 200_000
_WINDOWS = os.name == "nt"
_UNSAFE_DIRS = {
    "windows",
    "windows.old",
    "program files",
    "program files (x86)",
    "programdata",
    "recovery",
    "boot",
    "efi",
    "system volume information",
    "$recycle.bin",
    "$windows.~bt",
    "$windows.~ws",
    "msocache",
    "windowsapps",
    "wpsystem",
    "dropbox",
    "google drive",
    "googledrive",
    "my drive",
    "icloud drive",
    "iclouddrive",
    "onedrive",
    "cloudstorage",
    "mobile documents",
    "box sync",
    ".git",
    ".svn",
    ".venv",
    "node_modules",
    "__pycache__",
    ".cache",
    ".config",
    ".local",
    ".ssh",
    "steamapps",
}
_APP_EXTENSIONS = frozenset(
    ".exe .com .dll .sys .drv .msi .msp .msix .appx .scr .cpl .mui .ocx .efi .lnk .url "
    ".pif .scf .website .bat .cmd .ps1 .vbs .wsf .sh .desktop .webloc .dylib .so "
    ".part .crdownload .partial .download".split()
)
_BAD_PATH_ATTRS = (
    stat.FILE_ATTRIBUTE_REPARSE_POINT
    | stat.FILE_ATTRIBUTE_SYSTEM
    | stat.FILE_ATTRIBUTE_OFFLINE
    | 0x40000  # FILE_ATTRIBUTE_RECALL_ON_OPEN
    | 0x400000  # FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)
_BAD_FILE_ATTRS = (
    _BAD_PATH_ATTRS
    | stat.FILE_ATTRIBUTE_HIDDEN
    | stat.FILE_ATTRIBUTE_DEVICE
    | stat.FILE_ATTRIBUTE_READONLY
    | stat.FILE_ATTRIBUTE_TEMPORARY
    | stat.FILE_ATTRIBUTE_COMPRESSED
    | stat.FILE_ATTRIBUTE_ENCRYPTED
    | stat.FILE_ATTRIBUTE_SPARSE_FILE
)


if _WINDOWS:
    from ctypes import wintypes as wt

    class _Stream(ctypes.Structure):
        _fields_ = [("size", ctypes.c_longlong), ("name", wt.WCHAR * 296)]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.GetVolumePathNameW.argtypes = (wt.LPCWSTR, wt.LPWSTR, wt.DWORD)
    _kernel.GetVolumeNameForVolumeMountPointW.argtypes = (wt.LPCWSTR, wt.LPWSTR, wt.DWORD)
    _kernel.GetVolumeInformationW.argtypes = (
        wt.LPCWSTR,
        wt.LPWSTR,
        wt.DWORD,
        wt.LPDWORD,
        wt.LPDWORD,
        wt.LPDWORD,
        wt.LPWSTR,
        wt.DWORD,
    )
    _kernel.GetDriveTypeW.argtypes = (wt.LPCWSTR,)
    _kernel.GetFileAttributesW.argtypes = (wt.LPCWSTR,)
    _kernel.GetFileAttributesW.restype = wt.DWORD
    _kernel.FindFirstStreamW.argtypes = (wt.LPCWSTR, wt.DWORD, ctypes.POINTER(_Stream), wt.DWORD)
    _kernel.FindFirstStreamW.restype = wt.HANDLE
    _kernel.FindNextStreamW.argtypes = (wt.HANDLE, ctypes.POINTER(_Stream))
    _kernel.FindClose.argtypes = (wt.HANDLE,)


def _local_drive(root: str) -> None:
    if _kernel.GetDriveTypeW(root) not in (2, 3):  # DRIVE_REMOVABLE / DRIVE_FIXED
        raise ValueError(f"Choose a local fixed or removable drive: {root}")


def _windows_identity(path: Path) -> tuple[str, str]:
    _local_drive(path.anchor)
    name = path.anchor
    if str(path) != name:
        mount = ctypes.create_unicode_buffer(32768)
        if not _kernel.GetVolumePathNameW(str(path), mount, len(mount)):
            raise ctypes.WinError(ctypes.get_last_error())
        if mount.value != name:
            _local_drive(mount.value)
        name = mount.value
    guid = ctypes.create_unicode_buffer(64)
    if not _kernel.GetVolumeNameForVolumeMountPointW(name, guid, len(guid)):
        raise ctypes.WinError(ctypes.get_last_error())
    return name, guid.value


def volume_key(path: Path) -> str:
    """Get a fresh identity without querying the label, filesystem and capacity."""
    _check_spelling(path)
    return _windows_identity(path)[1] if _WINDOWS else _posix_volume(path)[1]


def _windows_volume(path: Path) -> tuple[Path, str, str, str]:
    mount, guid = _windows_identity(path)
    label, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    if not _kernel.GetVolumeInformationW(mount, label, len(label), None, None, None, fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    root = Path(mount)
    return root, guid, label.value or root.drive, fs.value


@dataclass(frozen=True)
class _Mount:
    device: str
    fs: str
    source: str
    writable: bool

    @property
    def supported(self):
        return self.writable and self.fs in {"ext4", "xfs", "btrfs"}


@lru_cache(maxsize=1)
def _parse_mounts(data: bytes) -> dict[str, _Mount]:
    """Reuse parsing only when the complete live mount table still matches."""
    mounts = {}
    for line in data.splitlines():
        fields, _, options = line.partition(b" - ")
        left, right = fields.split(), options.split()
        if len(left) < 6 or len(right) < 3:
            raise ValueError("Unable to identify the mounted filesystems.")
        # mountinfo escapes space, tab, newline and backslash as octal.
        root = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), left[4])
        mounts[os.fsdecode(root)] = _Mount(
            os.fsdecode(left[2]),
            os.fsdecode(right[0]),
            os.fsdecode(right[1]),
            b"rw" in left[5].split(b",") and b"rw" in right[2].split(b","),
        )
    return mounts


def _linux_mounts() -> dict[str, _Mount]:
    return _parse_mounts(Path("/proc/self/mountinfo").read_bytes())


def _linux_mount(path: PurePosixPath) -> tuple[PurePosixPath, _Mount]:
    # Look up the deepest mount before touching a potentially remote directory.
    mounts = _linux_mounts()
    root = path
    while str(root) not in mounts and root != root.parent:
        root = root.parent
    mount = mounts.get(str(root))
    if not mount or not mount.supported:
        raise ValueError("Choose a writable local ext4, XFS or Btrfs volume.")
    return root, mount


_SYS_BLOCK = Path("/sys/dev/block")


def _mounted_uuid(root: Path, fs: str) -> str:
    """Read the UUID of the mounted filesystem without opening a raw disk."""
    import fcntl

    # Linux UAPI for x86-64 and arm64. XFS statvfs.f_fsid can be just
    # the reusable device number. Btrfs subvolumes share a filesystem UUID.
    if fs == "xfs":
        request, size, offset = 0x80705864, 112, 64  # XFS_IOC_FSGEOMETRY_V1
    else:
        request, size, offset = 0x8400941F, 1024, 16  # BTRFS_IOC_FS_INFO
    buf = bytearray(size)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.ioctl(fd, request, buf)
    finally:
        os.close(fd)
    identifier = UUID(bytes=bytes(buf[offset : offset + 16]))
    if not identifier.int:
        raise ValueError(f"Cannot identify the local filesystem at {root}.")
    return str(identifier)


def _linux_identity(root: Path, mount: _Mount) -> str:
    device = root.stat().st_dev
    if mount.fs == "btrfs":
        # mountinfo and stat can report different synthetic devices for
        # the same subvolume. Check the backing block device for removal.
        block = Path(mount.source).stat().st_rdev
        if not block:
            raise ValueError(f"Cannot identify the backing device at {root}.")
    elif f"{os.major(device)}:{os.minor(device)}" != mount.device:
        raise ValueError("The mounted drive changed. Refresh the drive list.")
    else:
        block = device
    # A removed USB disk can still appear in mountinfo. The old filesystem
    # and even a recently verified file may be readable from the page cache.
    # Require the live block device where Linux exposes its device table.
    if block and os.major(block) and _SYS_BLOCK.is_dir():
        device_path = _SYS_BLOCK / f"{os.major(block)}:{os.minor(block)}"
        if not device_path.exists():
            raise OSError("Storage disconnected. Reconnect the original drive and retry.")
    if mount.fs in {"xfs", "btrfs"}:
        return _mounted_uuid(root, mount.fs)
    try:
        for link in Path("/dev/disk/by-uuid").iterdir():
            try:
                if link.stat().st_rdev == block and block:
                    return link.name
            except FileNotFoundError:
                continue
    except FileNotFoundError:
        pass
    # Some minimal systems lack udev links. Never identify a disk by its
    # reassignable device number alone after a disconnect.
    fsid = os.statvfs(root).f_fsid
    if not fsid:
        raise ValueError(f"Cannot identify the local filesystem at {root}.")
    return f"{mount.fs}:{fsid}"


@lru_cache(maxsize=1)
def _darwin_libc():
    libc = ctypes.CDLL(None, use_errno=True)
    path, ptr, size = ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t
    libc.getattrlist.argtypes = (path, ptr, ptr, size, ctypes.c_ulong)
    libc.listxattr.argtypes = (path, ptr, size, ctypes.c_int)
    libc.listxattr.restype = ctypes.c_ssize_t
    return libc


def _mac_info(path: Path) -> bytes:
    # Darwin sys/attr.h: ATTR_VOL_INFO, MOUNTPOINT, MOUNTFLAGS, UUID, FSTYPENAME.
    mask = 0x80000000 | 0x1000 | 0x4000 | 0x40000 | 0x100000
    attrs = struct.pack("=HHIIIII", 5, 0, 0, mask, 0, 0, 0)
    buf = ctypes.create_string_buffer(2048)
    if _darwin_libc().getattrlist(os.fsencode(path), attrs, buf, len(buf), 1):  # FSOPT_NOFOLLOW
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(path))
    return buf.raw


def _mac_mount(data: bytes) -> tuple[PurePosixPath, str]:
    # Each variable-length string is relative to its own attrreference.
    length, off, size, flags, identifier, fs_off, fs_size = struct.unpack_from("=IiII16siI", data)
    root = PurePosixPath(os.fsdecode(data[4 + off : 4 + off + size - 1]))
    fs = data[32 + fs_off : 32 + fs_off + fs_size - 1]
    if (
        length > len(data)
        or not root.is_absolute()
        or not flags & 0x1000  # MNT_LOCAL
        or flags & 1  # MNT_RDONLY
        or fs != b"apfs"
        or not any(identifier)
    ):
        raise ValueError("Choose a writable local APFS volume.")
    if root == PurePosixPath("/System/Volumes/Data"):
        root = PurePosixPath("/")  # /Users and /private are visible through firmlinks.
    return root, str(UUID(bytes=identifier)).upper()


def _mac_probe(path: Path) -> Path:
    # The sealed system root is read-only. Its writable Data volume owns user files.
    return Path("/System/Volumes/Data") if path == Path("/") else path


def _posix_volume(path: Path) -> tuple[Path, str, str, str]:
    if sys.platform.startswith("linux"):
        root, mount = _linux_mount(path)
        return root, _linux_identity(root, mount), root.name or "System drive", mount.fs
    if sys.platform != "darwin":
        raise ValueError("Unsupported operating system.")
    probe = path
    while True:
        try:
            root, key = _mac_mount(_mac_info(_mac_probe(probe)))
            break
        except FileNotFoundError:
            if probe == probe.parent:
                raise
            probe = probe.parent
    if not path.is_relative_to(root) or (
        path.is_relative_to("/Volumes") and root == PurePosixPath("/")
    ):
        raise ValueError("Spare volume unavailable. Reconnect the drive and try again.")
    return Path(root), key, root.name or "Startup disk", "apfs"


def _check_spelling(path: Path) -> None:
    if not path.is_absolute() or ".." in path.parts or str(path).startswith(("//", "\\\\")):
        raise ValueError(f"Choose an absolute local path without parent references: {path}")
    if _WINDOWS and not re.fullmatch(r"[A-Za-z]:", path.drive):
        raise ValueError("Network and device paths are unsupported.")
    for name in path.parts[1:]:
        if any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in name):
            raise ValueError(f"Unsupported path: {path}")
        if _WINDOWS and (
            name.endswith((" ", "."))
            or any(c in '<>:"|?*' for c in name)
            or re.fullmatch(
                r"(CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])",
                name.split(".")[0].rstrip(),
                re.I,
            )
        ):
            raise ValueError(f"Unsupported Windows path: {path}")


def volume(path: Path) -> Volume:
    """Identify the mounted volume containing path, even for an uncreated child."""
    _check_spelling(path)
    root, key, label, fs = _windows_volume(path) if _WINDOWS else _posix_volume(path)
    usage = shutil.disk_usage(_mac_probe(root) if sys.platform == "darwin" else root)
    limit = 2**32 - 1 if fs.casefold() in {"fat", "fat32", "vfat", "msdos"} else 0
    return Volume(root, key, label, usage.free, usage.total, fs, limit)


def list_volumes() -> list[Volume]:
    """List available local disks, omitting inaccessible or disconnected drives."""
    if _WINDOWS:
        paths = [Path(root) for root in os.listdrives()]
    elif sys.platform.startswith("linux"):
        try:
            paths = [Path(root) for root, m in _linux_mounts().items() if m.supported]
        except (OSError, ValueError):
            return []
    elif sys.platform == "darwin":
        paths = [Path("/")]
        try:
            paths.extend(Path("/Volumes").iterdir())
        except OSError:
            pass
    else:
        return []
    disks = {}
    for path in paths:
        try:
            if not _WINDOWS:
                validate_path(path)
            disk = volume(path)
            if _WINDOWS or disk.root == path:
                disks.setdefault(disk.key, disk)
        except (OSError, ValueError):
            continue
    return list(disks.values())


def _unsafe_name(name: str) -> bool:
    lower = name.casefold()
    return (
        lower in _UNSAFE_DIRS
        or (sys.platform == "darwin" and lower == "library")
        or (not _WINDOWS and lower in {"nextcloud", "owncloud", "pcloud drive", "megasync"})
        or lower.startswith(("onedrive - ", "dropbox (", "googledrive-"))
        or lower.endswith((".app", ".bundle", ".photoslibrary", ".photolibrary"))
    )


_ROOT_KEYS = (
    "OneDrive",
    "OneDriveCommercial",
    "OneDriveConsumer",
    "SystemRoot",
    "ProgramData",
    "ProgramFiles",
    "ProgramFiles(x86)",
    "APPDATA",
    "LOCALAPPDATA",
)


@lru_cache(maxsize=1)
def _environment_roots(values):
    """Only normalize environment configuration. Never cache selected paths or disk state."""
    return [
        (key, tuple(part.lower() for part in Path(value).parts))
        for key, value in zip(_ROOT_KEYS, values, strict=True)
        if value
    ]


def _check_roots(path: Path) -> None:
    if _WINDOWS:
        temp = os.getenv("TEMP") or os.getenv("TMP")
        parts = tuple(part.lower() for part in path.parts)
        for key, root in _environment_roots(tuple(map(os.getenv, _ROOT_KEYS))):
            if parts[: len(root)] == root:
                if key == "LOCALAPPDATA" and parts[len(root) : len(root) + 1] == ("temp",):
                    # TEMP can use an 8.3 alias while the selected path uses long names.
                    temp = str(Path(*path.parts[: len(root) + 1]))
                    continue
                raise ValueError(f"System or synced folder: {path}")
        # Keep ordinary temp directories usable, including sandboxed Windows temp paths.
        for i, part in enumerate(parts):
            if part != "appdata":
                continue
            appdata = Path(*path.parts[: i + 1])
            if not temp or not Path(temp).is_relative_to(appdata) or not path.is_relative_to(temp):
                raise ValueError(f"Application data folder: {path}")
        return
    parts = tuple(p.casefold() for p in path.parts[1:])
    if not parts:
        return
    if (
        parts[0] == "private"
        and parts[1:2] != ("tmp",)
        and parts[1:3]
        not in {
            ("var", "folders"),
            ("var", "tmp"),
        }
    ):
        raise ValueError(f"System folder: {path}")
    if (parts[0] == "run" and parts[1:2] != ("media",)) or parts[0] in {
        "bin",
        "dev",
        "etc",
        "proc",
        "sys",
        "sbin",
        "usr",
        "lib",
        "lib64",
        "boot",
        "system",
        "library",
        "applications",
        "opt",
        "root",
        "var",
    }:
        raise ValueError(f"System folder: {path}")


def _windows_attributes(path: Path | str) -> int:
    # lstat can follow non-name-surrogate reparse tags on Windows.
    attrs = _kernel.GetFileAttributesW(str(path))
    if attrs == 0xFFFFFFFF:
        raise ctypes.WinError(ctypes.get_last_error())
    if attrs & _BAD_PATH_ATTRS:
        raise ValueError(f"Reparse point, system or offline path: {path}")
    return attrs


def _entry_info(path: Path) -> os.stat_result:
    if _WINDOWS:
        _windows_attributes(path)
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _BAD_PATH_ATTRS:
        raise ValueError(f"Link, system or offline path: {path}")
    return info


def validate_path(path: Path) -> None:
    """Validate a planned path without resolving links or creating anything."""
    _check_spelling(path)
    _check_roots(path)
    if _WINDOWS:
        _local_drive(path.anchor)
    elif sys.platform.startswith("linux"):
        _linux_mount(path)
    current = path.anchor
    missing = False
    for depth, name in enumerate(path.parts[1:], start=1):
        current += name
        if _unsafe_name(name):
            raise ValueError(f"System, application or synced folder: {current}")
        if not missing:
            try:
                if _WINDOWS:
                    is_dir = _windows_attributes(current) & stat.FILE_ATTRIBUTE_DIRECTORY
                else:
                    is_dir = stat.S_ISDIR(_entry_info(Path(current)).st_mode)
            except FileNotFoundError:
                missing = True
            else:
                if depth + 1 < len(path.parts) and not is_dir:
                    raise NotADirectoryError(current)
        current += os.sep
    if sys.platform == "darwin" and not _WINDOWS:
        _posix_volume(path)


def _check_streams(path: Path) -> None:
    stream = _Stream()
    handle = _kernel.FindFirstStreamW(str(path), 0, ctypes.byref(stream), 0)
    if handle == wt.HANDLE(-1).value:
        code = ctypes.get_last_error()
        if code in (38, 87):  # ERROR_HANDLE_EOF / streams unsupported on this filesystem
            return
        raise ctypes.WinError(code)
    try:
        while True:
            if stream.name != "::$DATA":
                raise ValueError(f"Extra data streams: {path}")
            if not _kernel.FindNextStreamW(handle, ctypes.byref(stream)):
                code = ctypes.get_last_error()
                if code != 38:
                    raise ctypes.WinError(code)
                return
    finally:
        _kernel.FindClose(handle)


def _check_file(path: Path, info: os.stat_result) -> None:
    partial = re.fullmatch(r"\.bs-[a-zA-Z0-9_-]+\.partial", path.name)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or (
            not partial
            and (path.name.startswith((".", "~$")) or path.suffix.casefold() in _APP_EXTENSIONS)
        )
        or getattr(info, "st_file_attributes", 0) & _BAD_FILE_ATTRS
    ):
        raise ValueError(f"Not an ordinary, single-link user file: {path}")
    if _WINDOWS:
        _check_streams(path)
    else:
        blocked = (
            stat.UF_IMMUTABLE
            | stat.UF_APPEND
            | stat.UF_COMPRESSED
            | stat.UF_HIDDEN
            | stat.SF_IMMUTABLE
            | stat.SF_APPEND
            | 0x40000000
        )  # SF_DATALESS
        if (
            info.st_mode & 0o7111
            or info.st_mode & 0o600 != 0o600
            or info.st_uid != os.geteuid()
            or getattr(info, "st_flags", 0) & blocked
        ):
            raise ValueError(f"Choose an ordinary readable and writable file you own: {path}")
        if info.st_blocks * 512 < info.st_size:
            raise ValueError(f"Sparse or compressed file: {path}")
        if sys.platform == "darwin":
            # Python has no os.listxattr on macOS. Include resource forks, tags
            # and quarantine metadata, all of which a byte-only copy would lose.
            attrs = _darwin_libc().listxattr(os.fsencode(path), None, 0, 1)  # XATTR_NOFOLLOW
            if attrs < 0:
                code = ctypes.get_errno()
                raise OSError(code, os.strerror(code), str(path))
        else:
            attrs = os.listxattr(path, follow_symlinks=False)
        if attrs:
            raise ValueError(f"Extended attributes: {path}")


def validate_file(path: Path) -> os.stat_result:
    """Recheck at transfer time. A scan is not evidence that a file is still safe."""
    validate_path(path)
    info = _entry_info(path)
    _check_file(path, info)
    return info


def scan(folder: Path, cancel: Callable[[], bool] | None = None) -> ScanResult:
    """Inspect a bounded subtree. The skipped count includes pruned directories."""

    def checkpoint() -> None:
        if cancel and cancel():
            raise InterruptedError("Scan cancelled")

    checkpoint()
    validate_path(folder)
    if folder.is_mount() or folder == Path(folder.anchor):
        raise ValueError("Select a folder inside a drive, not the entire drive.")
    if not folder.is_dir():
        raise NotADirectoryError(str(folder))
    if in_storage(folder):
        raise ValueError("Choose a folder outside Borrow Space storage.")
    root_info = _entry_info(folder)
    if folder.name.startswith(".") or getattr(root_info, "st_file_attributes", 0) & (
        stat.FILE_ATTRIBUTE_HIDDEN
    ):
        raise ValueError("Choose a visible folder.")
    root_device = root_info.st_dev
    mounts = _linux_mounts() if sys.platform.startswith("linux") and not _WINDOWS else {}
    if str(folder) in mounts:
        raise ValueError("Select a folder inside a drive, not the entire drive.")
    result = ScanResult([])
    pending = [folder]
    visited = 0
    while pending:
        checkpoint()
        directory = pending.pop()
        try:
            validate_path(directory)
            entries = os.scandir(directory)
        except (OSError, ValueError):
            if directory == folder:
                raise
            result.skipped += 1
            continue
        with entries:
            for item in entries:
                checkpoint()
                visited += 1
                if visited > MAX_ENTRIES or len(result.files) >= MAX_FILES:
                    result.truncated = True
                    return result
                path = Path(item.path)
                try:
                    if item.name.startswith(".") or _unsafe_name(item.name) or item.path in mounts:
                        result.skipped += 1
                        continue
                    if not _WINDOWS and re.search(r"[\x00-\x1f\ud800-\udfff]", item.name):
                        raise ValueError("Unsupported file name.")
                    info = _entry_info(path)
                    if info.st_dev != root_device or (
                        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN
                    ):
                        result.skipped += 1
                    elif stat.S_ISDIR(info.st_mode):
                        if _storage_name(item.name) or path.is_mount():
                            result.skipped += 1
                        else:
                            pending.append(path)
                    else:
                        _check_file(path, info)
                        if info.st_size and path.suffix.casefold() not in {
                            ".bsw",
                            ".bskeys",
                            ".bspool",
                            ".bsc",
                        }:
                            result.files.append(path)
                        else:
                            result.skipped += 1
                except (OSError, ValueError):
                    result.skipped += 1
    return result


def _storage_name(name):
    folded = name.casefold()
    return folded == "borrowspace wireless" or folded.startswith(("borrowspace-", ".borrowspace"))


def in_storage(path):
    return any(_storage_name(part) for part in path.parts)
