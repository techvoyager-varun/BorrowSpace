"""One read-only Windows Cloud Files placeholder, served by the private worker.

Windows decides how much to hydrate. Opening a file can fetch and cache all
of it, even with streaming allowed. The worker owns only its new session root.
"""

import ctypes as c
import errno
import os
import secrets
import shutil
import stat
import sys
import tempfile
import time
from contextlib import suppress
from functools import cache
from pathlib import Path
from threading import Lock
from typing import Self

from .file_view import FileView
from .pool.blocks import BLOCK

_RESERVE = 128 * 1024**2
_UNAVAILABLE = "Windows could not create a temporary read-only file on a local NTFS drive."
_BUSY = "Close the viewer and move any other files out of the temporary folder, then retry."
_FAILED = 0xC000CF12  # STATUS_CLOUD_FILE_UNSUCCESSFUL
_CONNECTED = set()  # Native callbacks must outlive even an interrupted disconnect.

# cfapi.h. Only the FETCH_DATA and TRANSFER_DATA arms of the two unions are
# needed. Their first member starts at offset 8, after the aligned size field.
_DWORD, _WORD, _LONG = c.c_uint32, c.c_uint16, c.c_int32
_KEY, _PTR, _WIDE = c.c_int64, c.c_void_p, c.c_wchar_p


class ViewerBusy(OSError):
    """Only a sharing conflict on this session's unchanged file warrants waiting."""


class _Registration(c.Structure):
    _fields_ = [
        ("size", _DWORD),
        ("name", _WIDE),
        ("version", _WIDE),
        ("root", _PTR),
        ("root_length", _DWORD),
        ("identity", _PTR),
        ("identity_length", _DWORD),
        ("provider", _DWORD * 4),
    ]


class _Policies(c.Structure):
    # In cfapi.h both CF_HYDRATION_POLICY and CF_POPULATION_POLICY are
    # pairs of USHORT fields. The final three policies use 32-bit enums.
    _fields_ = [
        ("size", _DWORD),
        ("hydration", _WORD),
        ("modifier", _WORD),
        ("population", _WORD),
        ("options", _WORD),
        ("in_sync", _DWORD),
        ("hardlink", _DWORD),
        ("management", _DWORD),
    ]


class _Placeholder(c.Structure):
    _fields_ = [
        ("name", _WIDE),
        ("times", _KEY * 4),
        ("attributes", _DWORD),
        ("length", _KEY),
        ("identity", _PTR),
        ("identity_length", _DWORD),
        ("flags", _DWORD),
        ("result", _LONG),
        ("usn", _KEY),
    ]


class _CallbackInfo(c.Structure):
    _fields_ = [
        ("size", _DWORD),
        ("connection", _KEY),
        ("context", _PTR),
        ("guid", _WIDE),
        ("drive", _WIDE),
        ("serial", _DWORD),
        ("root_id", _KEY),
        ("root", _PTR),
        ("root_length", _DWORD),
        ("file_id", _KEY),
        ("length", _KEY),
        ("identity", _PTR),
        ("identity_length", _DWORD),
        ("path", _WIDE),
        ("transfer", _KEY),
        ("priority", c.c_ubyte),
        ("correlation", _PTR),
        ("process", _PTR),
        ("request", _KEY),
    ]


class _Fetch(c.Structure):
    _fields_ = [
        ("size", _DWORD),
        ("padding", _DWORD),
        ("flags", _DWORD),
        ("offset", _KEY),
        ("length", _KEY),
    ]


_Callback = getattr(c, "WINFUNCTYPE", c.CFUNCTYPE)(
    None, c.POINTER(_CallbackInfo), c.POINTER(_Fetch)
)


class _Entry(c.Structure):
    _fields_ = [("kind", _DWORD), ("callback", _Callback)]


class _Operation(c.Structure):
    _fields_ = [
        ("size", _DWORD),
        ("kind", _DWORD),
        ("connection", _KEY),
        ("transfer", _KEY),
        ("correlation", _PTR),
        ("sync", _PTR),
        ("request", _KEY),
    ]


class _Transfer(c.Structure):
    _fields_ = [
        ("size", _DWORD),
        ("padding", _DWORD),
        ("flags", _DWORD),
        ("status", _LONG),
        ("data", _PTR),
        ("offset", _KEY),
        ("length", _KEY),
    ]


class _FileInfo(c.Structure):
    _fields_ = [
        ("on_disk", _KEY),
        ("validated", _KEY),
        ("modified", _KEY),
        ("properties", _KEY),
        ("pin", _DWORD),
        ("in_sync", _DWORD),
        ("file_id", _KEY),
        ("root_id", _KEY),
        ("length", _DWORD),
        ("identity", c.c_ubyte * 16),
    ]


class _RootInfo(c.Structure):
    _fields_ = [
        ("root_id", _KEY),
        ("policies", _DWORD * 4),
        ("status", _DWORD),
        ("provider", c.c_wchar * 256),
        ("version", c.c_wchar * 256),
        ("length", _DWORD),
        ("identity", c.c_ubyte * 16),
    ]


def _check(status):
    if status < 0:
        raise OSError(errno.EIO, _UNAVAILABLE)


@cache
def _libraries():
    cloud = c.WinDLL("cldapi", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    cloud.CfGetPlatformInfo.argtypes = (_PTR,)
    cloud.CfGetSyncRootInfoByPath.argtypes = (_WIDE, _DWORD, _PTR, _DWORD, _PTR)
    cloud.CfRegisterSyncRoot.argtypes = (_WIDE, _PTR, _PTR, _DWORD)
    cloud.CfConnectSyncRoot.argtypes = (_WIDE, _PTR, _PTR, _DWORD, _PTR)
    cloud.CfCreatePlaceholders.argtypes = (_WIDE, _PTR, _DWORD, _DWORD, _PTR)
    cloud.CfExecute.argtypes = (_PTR, _PTR)
    cloud.CfGetPlaceholderInfo.argtypes = (_PTR, _DWORD, _PTR, _DWORD, _PTR)
    cloud.CfDisconnectSyncRoot.argtypes = (_KEY,)
    cloud.CfUnregisterSyncRoot.argtypes = (_WIDE,)
    kernel.GetDriveTypeW.argtypes = (_WIDE,)
    kernel.GetVolumePathNameW.argtypes = (_WIDE, _WIDE, _DWORD)
    kernel.GetVolumeInformationW.argtypes = (_WIDE, _WIDE, _DWORD, _PTR, _PTR, _PTR, _WIDE, _DWORD)
    kernel.CreateFileW.argtypes = (_WIDE, _DWORD, _DWORD, _PTR, _DWORD, _DWORD, _PTR)
    kernel.CreateFileW.restype = _PTR
    kernel.SetFileInformationByHandle.argtypes = (_PTR, _DWORD, _PTR, _DWORD)
    kernel.CloseHandle.argtypes = (_PTR,)
    return cloud, kernel


def _space(path):
    # Allow for NTFS allocation rounding even for a small transfer.
    if shutil.disk_usage(path).free < _RESERVE + BLOCK + 65536:
        raise OSError(errno.ENOSPC, "Free some temporary disk space and try again.")


def available() -> bool:
    """Check the actual worker volume and Cloud Files platform without registering a root."""
    # Windows mkdir(0o700) enforces user-only access starting in 3.12.4.
    if sys.platform != "win32" or c.sizeof(_PTR) != 8 or sys.version_info < (3, 12, 4):
        return False
    try:
        cloud, kernel = _libraries()
        temp = Path(tempfile.gettempdir()).resolve(strict=True)
        if len(temp.drive) != 2:
            return False
        volume, filesystem = c.create_unicode_buffer(1024), c.create_unicode_buffer(32)
        _space(temp)
        return (
            bool(kernel.GetVolumePathNameW(str(temp), volume, len(volume)))
            and kernel.GetDriveTypeW(volume) == 3  # DRIVE_FIXED
            and bool(
                kernel.GetVolumeInformationW(
                    volume, None, 0, None, None, None, filesystem, len(filesystem)
                )
            )
            and filesystem.value == "NTFS"
            and cloud.CfGetPlatformInfo((_DWORD * 3)()) == 0
            # ERROR_CLOUD_FILE_NOT_UNDER_SYNC_ROOT. Never nest a session in another provider.
            and cloud.CfGetSyncRootInfoByPath(str(temp), 0, c.byref(_KEY()), 8, None) & 0xFFFFFFFF
            == 0x80070186
        )
    except (AttributeError, OSError, ValueError):
        return False


class WindowsFile:
    """Serve a single validated leaf in a fresh directory under the user's TEMP."""

    def __init__(self, bridge: FileView, *, path=None):
        self._file = FileView(bridge.name, bridge.size, bridge.read)
        self.path = Path(path) if path is not None else None
        self._parent = None
        self._root = None
        self._directory = None
        self._registered = False
        self._connection = _KEY()
        self._token = secrets.token_bytes(16)
        self._callbacks = (_Entry * 2)(_Entry(0, _Callback(self._fetch)), _Entry(0xFFFFFFFF))
        self._lifecycle = Lock()
        self._io = Lock()
        self._used = False
        self.running = False

    def start(self) -> Self:
        with self._lifecycle:
            if self._used:
                raise RuntimeError("This file already started or closed.")
            self._used = True
            if not available():
                raise OSError(errno.ENOTSUP, _UNAVAILABLE)
            try:
                self._cloud, self._kernel = _libraries()
                self._create()
            except Exception:
                # Roll registration back even if a transient Windows error
                # interrupts the first disconnect. Each step is idempotent.
                for delay in (0, 0.05, 0.2):
                    if delay:
                        time.sleep(delay)
                    try:
                        self._cleanup()
                        break
                    except OSError:
                        continue
                raise OSError(errno.EIO, _UNAVAILABLE) from None
            return self

    def _create(self):
        if self.path is None:
            parent = Path(tempfile.mkdtemp(prefix="BorrowSpace-"))
            self._parent = parent.lstat()
            self.path = parent / "Borrow Space"
        parent = self.path.parent
        if (
            not self.path.is_absolute()
            or self.path.name != "Borrow Space"
            or parent.parent.resolve(strict=True)
            != Path(tempfile.gettempdir()).resolve(strict=True)
            or parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or any(parent.iterdir())
        ):
            raise OSError(_UNAVAILABLE)
        self.path.mkdir(mode=0o700)
        self._root = self.path.lstat()
        root = str(self.path)
        # Pin this directory until unregistration. FILE_LIST_DIRECTORY,
        # OPEN_EXISTING, BACKUP_SEMANTICS, no FILE_SHARE_DELETE.
        handle = self._kernel.CreateFileW(root, 1, 3, None, 3, 0x02000000, None)
        if handle == _PTR(-1).value:
            raise OSError(_UNAVAILABLE)
        self._directory = handle
        if not os.path.samestat(self._root, self.path.lstat()) or any(self.path.iterdir()):
            raise OSError(_UNAVAILABLE)
        token = c.create_string_buffer(self._token)
        registration = _Registration(
            c.sizeof(_Registration), "BorrowSpace", "1", c.addressof(token), len(self._token)
        )
        # PROGRESSIVE + STREAMING_ALLOWED, ALWAYS_FULL directory listing.
        policies = _Policies(c.sizeof(_Policies), 1, 2, 3)
        _check(self._cloud.CfRegisterSyncRoot(root, c.byref(registration), c.byref(policies), 4))
        self._registered = True
        _check(
            self._cloud.CfConnectSyncRoot(root, self._callbacks, None, 0, c.byref(self._connection))
        )
        _CONNECTED.add(self)
        self.running = True
        now = time.time_ns() // 100 + 116444736000000000
        file = _Placeholder(
            self._file.name,
            (_KEY * 4)(*[now] * 4),
            stat.FILE_ATTRIBUTE_READONLY,
            self._file.size,
            c.addressof(token),
            len(self._token),
            2,  # MARK_IN_SYNC
        )
        done = _DWORD()
        _check(self._cloud.CfCreatePlaceholders(root, c.byref(file), 1, 1, c.byref(done)))
        if done.value != 1 or file.result:
            raise OSError(_UNAVAILABLE)

    def _fetch(self, info, params):
        # Respond only to the mandatory range. Ignore the potentially enormous
        # optional prefetch. Never let reader exceptions escape a ctypes callback.
        cb, request = info.contents, params.contents
        key = cb.request if cb.size >= c.sizeof(_CallbackInfo) else 0
        op = _Operation(
            c.sizeof(_Operation), 0, cb.connection, cb.transfer, cb.correlation, None, key
        )
        offset, end = request.offset, min(self._file.size, request.offset + request.length)
        try:
            if (
                cb.connection != self._connection.value
                or cb.length != self._file.size
                or cb.identity_length != len(self._token)
                or not cb.identity
                or c.string_at(cb.identity, cb.identity_length) != self._token
                or not 0 <= offset < end
            ):
                raise OSError
            while offset < end:
                length = min(BLOCK, end - offset)
                with self._io:
                    if not self.running:
                        raise OSError
                    _space(self.path)
                    data = self._file.read(offset, length)
                    if not isinstance(data, bytes) or len(data) != length:
                        raise OSError
                    _space(self.path)
                    transfer = _Transfer(
                        c.sizeof(_Transfer), 0, 0, 0, c.cast(c.c_char_p(data), _PTR), offset, length
                    )
                    _check(self._cloud.CfExecute(c.byref(op), c.byref(transfer)))
                offset += length
        except Exception:
            failure = _Transfer(c.sizeof(_Transfer), 0, 0, _FAILED, None, offset, end - offset)
            with suppress(Exception):
                self._cloud.CfExecute(c.byref(op), c.byref(failure))

    def _verify(self, handle):
        info = _FileInfo()
        _check(self._cloud.CfGetPlaceholderInfo(handle, 1, c.byref(info), c.sizeof(info), None))
        if (
            info.length != len(self._token)
            or bytes(info.identity) != self._token
            or info.modified
            or info.in_sync != 1
        ):
            raise OSError(_BUSY)

    def _remove_file(self, path):
        # DELETE | FILE_READ_ATTRIBUTES, share none, OPEN_EXISTING and
        # OPEN_REPARSE_POINT. Do not recall data to check or remove a placeholder.
        handle = self._kernel.CreateFileW(str(path), 0x10080, 0, None, 3, 0x200000, None)
        if handle == _PTR(-1).value:
            if c.get_last_error() in (32, 33):  # Sharing or lock violation.
                # A replacement can also be busy. Inspect the metadata without
                # asking for DELETE access before committing to another retry.
                shared = self._kernel.CreateFileW(str(path), 0x80, 7, None, 3, 0x200000, None)
                if shared != _PTR(-1).value:
                    try:
                        self._verify(shared)
                    finally:
                        self._kernel.CloseHandle(shared)
                    raise ViewerBusy(errno.EBUSY, _BUSY)
            raise OSError(_BUSY)
        try:
            self._verify(handle)
            # FileDispositionInfoEx, DELETE | IGNORE_READONLY_ATTRIBUTE.
            # Delete only the checked handle. Never chmod or unlink a pathname.
            flags = _DWORD(0x11)
            if not self._kernel.SetFileInformationByHandle(
                handle, 21, c.byref(flags), c.sizeof(flags)
            ):
                raise OSError(_BUSY)
        finally:
            self._kernel.CloseHandle(handle)

    def _unregister(self):
        info = _RootInfo()
        root = str(self.path)
        _check(self._cloud.CfGetSyncRootInfoByPath(root, 1, c.byref(info), c.sizeof(info), None))
        if info.length != len(self._token) or bytes(info.identity) != self._token:
            raise OSError(_BUSY)
        names = [child.name for child in self.path.iterdir()]
        if names:
            if names != [self._file.name]:
                raise OSError(_BUSY)
            self._remove_file(self.path / self._file.name)
        if self.running:
            _check(self._cloud.CfDisconnectSyncRoot(self._connection))
            self.running = False
            _CONNECTED.discard(self)
        # Unregister walks the entire tree. Require an empty, unchanged root.
        if any(self.path.iterdir()) or not os.path.samestat(self._root, self.path.lstat()):
            raise OSError(_BUSY)
        _check(self._cloud.CfUnregisterSyncRoot(root))
        self._registered = False

    def _cleanup(self):
        try:
            if self._root is not None:
                if not os.path.samestat(self._root, self.path.lstat()):
                    raise OSError(_BUSY)
                if self._registered:
                    self._unregister()
                if self._directory is not None:
                    self._kernel.CloseHandle(self._directory)
                    self._directory = None
                if not os.path.samestat(self._root, self.path.lstat()):
                    raise OSError(_BUSY)
                self.path.rmdir()
                self._root = None
            if self._parent is not None:
                if not os.path.samestat(self._parent, self.path.parent.lstat()):
                    raise OSError(_BUSY)
                self.path.parent.rmdir()
                self._parent = None
        except ViewerBusy:
            raise
        except OSError:
            raise OSError(errno.EBUSY, _BUSY) from None

    def close(self):
        with self._lifecycle:
            self._used = True
            self._cleanup()
