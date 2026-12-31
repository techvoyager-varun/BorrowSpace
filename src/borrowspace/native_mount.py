"""Temporary OS WebDAV clients. Keep the loopback server alive through close().

Windows needs the WebClient redirector. Enforce read-only access on the server
because WNet has no read-only switch. macOS needs DAV LOCK for writable mounts.
Both systems can cache files and expose the mount source to local inspection.
"""

import ctypes as c
import errno
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from threading import Lock
from typing import NamedTuple, Self

_WINDOWS = sys.platform == "win32"
_MAC = sys.platform == "darwin"
_BUSY = "Close files and downloads on the virtual drive, then retry unmounting."
_UNKNOWN = "Could not verify the virtual drive. Retry unmounting."
_WIN_HELP = "Windows could not map the drive. Check that Windows WebClient is available."
_MAC_HELP = "macOS could not mount this local WebDAV folder. Check the mount location."
_OCCUPIED = "No available drive letter. Choose a different mount location."
_LINK = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/([A-Za-z0-9_-]{1,200})/")


class _Resource(c.Structure):
    # NETRESOURCEW from winnetwk.h
    _fields_ = [
        ("scope", c.c_uint32),
        ("type", c.c_uint32),
        ("display", c.c_uint32),
        ("usage", c.c_uint32),
        ("local", c.c_wchar_p),
        ("remote", c.c_wchar_p),
        ("comment", c.c_wchar_p),
        ("provider", c.c_wchar_p),
    ]


class _Windows:
    def __init__(self):
        self._drives = c.WinDLL("kernel32").GetLogicalDrives
        self._drives.argtypes = ()
        self._drives.restype = c.c_uint32
        mpr = c.WinDLL("mpr")
        self._add = mpr.WNetAddConnection2W
        self._add.argtypes = (c.POINTER(_Resource), c.c_wchar_p, c.c_wchar_p, c.c_uint32)
        self._query = mpr.WNetGetConnectionW
        self._query.argtypes = (c.c_wchar_p, c.c_wchar_p, c.POINTER(c.c_uint32))
        self._cancel = mpr.WNetCancelConnection2W
        self._cancel.argtypes = (c.c_wchar_p, c.c_uint32, c.c_int)

    def connect(self, remote, location):
        mask = self._drives()
        if not mask:
            raise OSError(errno.EIO, _WIN_HELP)
        letters = "ZYXWVUTSRQPONMLKJIHGFED" if location is None else str(location)[0].upper()
        for letter in letters:
            if mask & (1 << (ord(letter) - ord("A"))):
                continue
            local = letter + ":"
            resource = _Resource(type=1, local=local, remote=remote)  # RESOURCETYPE_DISK
            # Empty password, CONNECT_TEMPORARY, no prompt or profile update.
            status = self._add(c.byref(resource), "", None, 4)
            if status == 0:
                return local
            if status not in (85, 1202):  # Already assigned or remembered.
                raise OSError(errno.EIO, _WIN_HELP)
        raise OSError(errno.EBUSY, _OCCUPIED)

    def matches(self, local, remote):
        size = c.c_uint32(1024)
        buf = c.create_unicode_buffer(size.value)
        status = self._query(local, buf, c.byref(size))
        if status == 2250:  # ERROR_NOT_CONNECTED
            return False
        if status:
            raise OSError(errno.EBUSY, _UNKNOWN)
        # The provider may vary the casing of DavWWWRoot. The path token is exact.
        prefix, _, token = buf.value.rstrip("\\").rpartition("\\")
        expected, _, secret = remote.rpartition("\\")
        return prefix.casefold() == expected.casefold() and token == secret

    def disconnect(self, local, remote):
        # Cancel the verified letter only, never all connections to a UNC share.
        if self.matches(local, remote):
            status = self._cancel(local, 0, False)
            if status not in (0, 2250):
                raise OSError(errno.EBUSY, _BUSY)

    def verify(self, local, remote, path):
        # MPR may finish its request just before the redirector exposes the root.
        for delay in (0, 0.05, 0.15):
            if delay:
                time.sleep(delay)
            with suppress(OSError):
                if self.matches(local, remote) and path.is_dir():
                    return
        # Never cancel by letter alone, even after our own successful add.
        self.disconnect(local, remote)
        raise OSError(errno.EIO, _WIN_HELP)


class _StatFS(c.Structure):
    # Darwin's 64-bit statfs layout in <sys/mount.h>.
    _fields_ = [
        ("sizes", c.c_uint32 * 2),
        ("counts", c.c_uint64 * 5),
        ("fsid", c.c_int32 * 2),
        ("owner", c.c_uint32),
        ("kind", c.c_uint32),
        ("flags", c.c_uint32),
        ("subtype", c.c_uint32),
        ("filesystem", c.c_char * 16),
        ("target", c.c_char * 1024),
        ("source", c.c_char * 1024),
        ("reserved", c.c_uint32 * 8),
    ]


class _Volume(NamedTuple):
    fsid: tuple[int, int]
    source: bytes
    read_only: bool


def _volume(path: Path) -> _Volume | None:
    # MNT_NOWAIT returns cached mount metadata without waiting for server I/O.
    # Intel macOS uses the INODE64 symbol. Apple silicon defaults to this ABI.
    libc = c.CDLL(None)
    query = getattr(libc, "getfsstat$INODE64", None) or libc.getfsstat
    query.argtypes = (c.POINTER(_StatFS), c.c_int, c.c_int)
    count = query(None, 0, 2)
    if count <= 0:
        raise OSError(errno.EBUSY, _UNKNOWN)
    entries = (_StatFS * (count + 8))()
    actual = query(entries, c.sizeof(entries), 2)
    if not 0 < actual < len(entries):
        raise OSError(errno.EBUSY, _UNKNOWN)
    target = os.fsencode(path)
    found = None
    for index in range(actual):
        entry = entries[index]
        if entry.target != target:
            continue
        if found is not None:
            raise OSError(errno.EBUSY, _UNKNOWN)
        # An unrelated filesystem still occupies this path. Never cover it.
        own_type = entry.filesystem == b"webdav" and entry.owner == os.getuid()
        source = entry.source.rstrip(b"/") if own_type else b""
        found = _Volume(tuple(entry.fsid), source, bool(entry.flags & 1))
    return found


def _command(args):
    # mount_webdav needs the URL in argv. Never propagate the command, helper
    # output, inherited proxy settings or a TimeoutExpired containing the URL.
    try:
        return subprocess.run(
            args,
            cwd="/",
            env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            timeout=15,
            check=False,
        ).returncode
    except (OSError, subprocess.SubprocessError):
        return -1


def _private(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OSError(_MAC_HELP)
    return info


class _Mac:
    def __init__(self):
        self._created = []
        self._volume = None

    def _directory(self, location):
        if location is None:
            parent = Path(tempfile.mkdtemp(prefix="BorrowSpace-")).resolve(strict=True)
            self._created.append((parent, parent.lstat()))
            path = parent / "Borrow Space"
        else:
            if not location.is_absolute() or not location.name or ".." in location.parts:
                raise OSError(_MAC_HELP)
            parent = location.parent
            if not os.path.lexists(parent):
                parent.mkdir(mode=0o700)
                self._created.append((parent, parent.lstat()))
            # Resolve system aliases such as /var -> /private/var before mounting.
            path = parent.resolve(strict=True) / location.name
        _private(parent)
        if _volume(path) is not None:
            raise OSError(_MAC_HELP)
        if not os.path.lexists(path):
            path.mkdir(mode=0o700)
            self._created.append((path, path.lstat()))
        _private(path)
        if any(path.iterdir()):
            raise OSError(_MAC_HELP)
        return path

    def connect(self, url, location, read_only):
        try:
            self.path = self._directory(location)
            options = "nobrowse,nodev,nosuid,noexec" + (",rdonly" if read_only else "")
            code = _command(
                [
                    "/sbin/mount_webdav",
                    "-S",
                    "-s",
                    "-o",
                    options,
                    "-v",
                    "Borrow Space",
                    url,
                    str(self.path),
                ]
            )
            for delay in (0, 0.05, 0.15):
                if delay:
                    time.sleep(delay)
                try:
                    current = _volume(self.path)
                except OSError:
                    continue
                if current is not None:
                    if current.source == url.rstrip("/").encode("ascii"):
                        self._volume = current
                        if code == 0 and current.read_only == read_only:
                            return self.path
                    break
        except (OSError, RuntimeError):
            pass
        # A timed-out helper can have finished the mount before exiting.
        self.disconnect()
        raise OSError(errno.EIO, _MAC_HELP)

    def matches(self):
        return self._volume is not None and _volume(self.path) == self._volume

    def disconnect(self):
        if self.matches():
            _command(["/sbin/umount", str(self.path)])
            if self.matches():
                raise OSError(errno.EBUSY, _BUSY)
        self._volume = None
        # Leave existing directories, replacements and non-empty folders alone.
        for path, info in reversed(self._created):
            with suppress(OSError):
                if _volume(path) is None and os.path.samestat(info, path.lstat()):
                    path.rmdir()
        self._created.clear()


class NativeMount:
    """One local DAV endpoint. Start and stop it off the GUI thread."""

    path: Path

    def __init__(self, url: str, *, read_only: bool = False, location: Path | None = None):
        match = _LINK.fullmatch(url) if isinstance(url, str) else None
        if not match or int(match[1]) > 65535:
            raise ValueError("Expected a local Borrow Space folder link.")
        if (
            _WINDOWS
            and location is not None
            and not re.fullmatch(r"[A-Za-z]:[\\/]?", str(location))
        ):
            raise ValueError("Choose a Windows drive letter.")
        self._url = url
        self._remote = rf"\\127.0.0.1@{match[1]}\DavWWWRoot\{match[2]}"
        self._location = Path(location) if location is not None else None
        self._read_only = read_only
        self._lock = Lock()
        self._started = False
        self._closed = False
        self._letter = None
        self._mac = None

    def start(self) -> Self:
        with self._lock:
            if self._started or self._closed:
                raise RuntimeError("This mount already started or closed.")
            self._started = True
            if _WINDOWS:
                try:
                    self._win = _Windows()
                except (AttributeError, OSError):
                    raise OSError(errno.ENOTSUP, _WIN_HELP) from None
                self._letter = self._win.connect(self._remote, self._location)
                self.path = Path(self._letter + "\\")
                self._win.verify(self._letter, self._remote, self.path)
            elif _MAC:
                self._mac = _Mac()
                self.path = self._mac.connect(self._url, self._location, self._read_only)
            else:
                raise OSError(errno.ENOTSUP, "Built-in mounting requires Windows or macOS.")
            return self

    @property
    def running(self) -> bool:
        with self._lock:
            if self._closed:
                return False
            try:
                if self._letter:
                    if self._win.matches(self._letter, self._remote):
                        return True
                    # A confirmed disappearance ends ownership of that letter.
                    self._letter = None
                return bool(self._mac and self._mac.matches())
            except OSError:
                return False

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._letter:
                self._win.disconnect(self._letter, self._remote)
            elif self._mac:
                self._mac.disconnect()
            self._closed = True
