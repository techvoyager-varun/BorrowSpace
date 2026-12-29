"""Local volume discovery and conservative, read-only candidate selection."""

from __future__ import annotations

import os
import re
import shutil
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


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
    import ctypes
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
    if not _WINDOWS:
        return volume(path).key
    _check_spelling(path)
    return _windows_identity(path)[1]


def _windows_volume(path: Path) -> tuple[Path, str, str, str]:
    mount, guid = _windows_identity(path)
    label, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    if not _kernel.GetVolumeInformationW(mount, label, len(label), None, None, None, fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    root = Path(mount)
    return root, guid, label.value or root.drive, fs.value


def _posix_volume(path: Path) -> tuple[Path, str, str, str]:
    root = path
    while root != root.parent and not root.is_mount():
        root = root.parent
    label = root.name or "/"
    key = f"device:{root.stat().st_dev}"
    fs = "unknown"
    if sys.platform == "darwin":
        import plistlib
        import subprocess

        try:
            data = subprocess.check_output(
                ["/usr/sbin/diskutil", "info", "-plist", str(root)],
                stderr=subprocess.DEVNULL,
                timeout=4,
            )
            info = plistlib.loads(data)
            key = info.get("VolumeUUID") or key
            label = info.get("VolumeName") or label
            fs = info.get("FilesystemType") or fs
        except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
            pass
    elif sys.platform.startswith("linux"):
        try:
            with Path("/proc/self/mountinfo").open(encoding="utf-8", errors="replace") as f:
                for line in f:
                    entry, _, details = line.partition(" - ")
                    if entry.split()[4].replace(r"\040", " ") == str(root):
                        fs, device = details.split()[:2]
                        if device.startswith("/dev/"):
                            for link in Path("/dev/disk/by-uuid").iterdir():
                                if link.resolve() == Path(device).resolve():
                                    key = link.name
                                    break
                        break
        except OSError:
            pass
    return root, key, label, fs


def _check_spelling(path: Path) -> None:
    if not path.is_absolute() or ".." in path.parts or str(path).startswith(("//", "\\\\")):
        raise ValueError(f"Choose an absolute local path without parent references: {path}")
    if _WINDOWS and not re.fullmatch(r"[A-Za-z]:", path.drive):
        raise ValueError("Network and device paths are unsupported.")
    for name in path.parts[1:]:
        if any(ord(c) < 32 for c in name):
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
    usage = shutil.disk_usage(root)
    limit = 2**32 - 1 if fs.casefold() in {"fat", "fat32", "vfat", "msdos"} else 0
    return Volume(root, key, label, usage.free, usage.total, fs, limit)


def list_volumes() -> list[Volume]:
    """List available local disks, omitting inaccessible or disconnected drives."""
    if _WINDOWS:
        paths = [Path(root) for root in os.listdrives()]
    else:
        paths = [Path("/")]
        bases = (
            [Path("/Volumes")]
            if sys.platform == "darwin"
            else [Path("/mnt"), Path("/media"), Path("/run/media")]
        )
        for base in bases:
            try:
                for child in base.iterdir():
                    if child.is_symlink():
                        continue
                    if child.is_mount():
                        paths.append(child)
                    elif child.is_dir():
                        paths.extend(
                            p for p in child.iterdir() if p.is_mount() and not p.is_symlink()
                        )
            except OSError:
                continue
    disks = {}
    for path in paths:
        try:
            disk = volume(path)
            if disk.fs not in {"nfs", "nfs4", "smbfs", "cifs", "sshfs", "fuse.sshfs"}:
                disks.setdefault(disk.key, disk)
        except (OSError, ValueError):
            continue
    return list(disks.values())


def _unsafe_name(name: str) -> bool:
    lower = name.casefold()
    return (
        lower in _UNSAFE_DIRS
        or (sys.platform == "darwin" and lower == "library")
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
    elif len(path.parts) > 1 and path.parts[1].casefold() in {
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
        if info.st_mode & 0o111 or getattr(info, "st_flags", 0) & blocked:
            raise ValueError(f"Executable, compressed, immutable or offline: {path}")
        if info.st_blocks * 512 < info.st_size:
            raise ValueError(f"Sparse or compressed file: {path}")
        if hasattr(os, "listxattr") and os.listxattr(path, follow_symlinks=False):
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
    if any(p.casefold().startswith(("borrowspace-", ".borrowspace")) for p in folder.parts):
        raise ValueError("Choose a folder outside BorrowSpace storage.")
    root_info = _entry_info(folder)
    if folder.name.startswith(".") or getattr(root_info, "st_file_attributes", 0) & (
        stat.FILE_ATTRIBUTE_HIDDEN
    ):
        raise ValueError("Choose a visible folder.")
    root_device = root_info.st_dev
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
                    if item.name.startswith(".") or _unsafe_name(item.name):
                        result.skipped += 1
                        continue
                    info = _entry_info(path)
                    if info.st_dev != root_device or (
                        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN
                    ):
                        result.skipped += 1
                    elif stat.S_ISDIR(info.st_mode):
                        if item.name.casefold().startswith("borrowspace-") or path.is_mount():
                            result.skipped += 1
                        else:
                            pending.append(path)
                    else:
                        _check_file(path, info)
                        if info.st_size:
                            result.files.append(path)
                        else:
                            result.skipped += 1
                except (OSError, ValueError):
                    result.skipped += 1
    return result
