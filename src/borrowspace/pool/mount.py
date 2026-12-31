"""A private FUSE filesystem backed directly by the encrypted pool.

Run the native driver in a separate process. Two anonymous pipes carry the
startup parameters, readiness, shutdown signals and either encrypted
wireless blocks or verified ranges from one read-only file. The GUI keeps
each authenticated connection. No network listener or plaintext working
directory is necessary.
"""

from __future__ import annotations

import errno
import json
import os
import re
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from collections import OrderedDict
from contextlib import suppress
from functools import wraps
from pathlib import Path
from queue import Empty, Queue
from threading import Condition, Event, Lock, RLock, Thread
from typing import TYPE_CHECKING, Self

from .. import _mount_cleanup
from . import relay, tree

if TYPE_CHECKING:
    from .store import Item, Pool

_WINDOWS = sys.platform == "win32"
_MAC = sys.platform == "darwin"
_DRIVER = (
    "WinFsp 2.2 or newer"
    if _WINDOWS
    else "macFUSE"
    if _MAC
    else "FUSE 3 (libfuse3 and fusermount3)"
)
_RELEASE_GRACE = 2.5
_MAX_STARTUP = 65536
_HELP = (
    "Could not mount the drive. Check filesystem access on this computer. "
    "You can still use Files to import, download or save a copy."
)
_BUSY = "Close files and downloads on the virtual drive, then try again."


def _name(path: str) -> str:
    if path == "/":
        raise IsADirectoryError(errno.EISDIR, "Expected a file.")
    if not path or not path.startswith("/") or "\\" in path:
        raise NotADirectoryError(errno.ENOTDIR, "Expected a drive path.")
    if any(p in ("", ".", "..") for p in path[1:].split("/")) or "\0" in path:
        raise ValueError
    return path[1:]


def _callback(method):
    """Serialise each complete lookup + operation with other requests and stop."""

    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            if self._stopping:
                raise OSError(errno.EIO, "Drive is closing.")
            try:
                return method(self, *args, **kwargs)
            except (ValueError, OverflowError):
                raise OSError(errno.EINVAL, "Invalid file name, size or offset.") from None
            except sqlite3.Error:
                raise OSError(errno.EIO, "Could not access the drive catalog.") from None
            except OSError as exc:
                if exc.errno:
                    raise
                code = errno.EIO
                if isinstance(exc, FileExistsError):
                    code = errno.EEXIST
                elif isinstance(exc, FileNotFoundError):
                    code = errno.ENOENT
                raise OSError(code, "Could not access the stored file.") from None

    return call


class _Files:
    """Handles hold IDs, so a browser can rename a live .part file safely."""

    use_ns = True

    def __init__(self, pool: Pool):
        self.pool = pool
        self._lock = RLock()
        self._stopping = False
        self._handles: dict[int, tuple[str, int, str]] = {}
        self._read_cache = OrderedDict()
        self._cached_revision = None
        self._next = 0
        self._started = time.time_ns()

    def _lookup(self, path: str) -> Item:
        name = _name(path)
        try:
            return self.pool.lookup(name)
        except FileNotFoundError:
            if tree.directory(self.pool, name):
                raise IsADirectoryError(errno.EISDIR, "Expected a file.") from None
            raise

    def _open(self, item: Item, flags: int, path: str) -> int:
        if not item.online:
            raise OSError(errno.EIO, "Reconnect all drives holding this file.")
        self._next += 1
        self._handles[self._next] = item.id, flags, path
        return self._next

    def _handle(self, fh: int, *, writing=False) -> Item:
        handle = self._handles.get(fh)
        if not handle or (writing and not handle[1] & (os.O_WRONLY | os.O_RDWR)):
            raise OSError(errno.EBADF, "Invalid file handle.")
        return self.pool.get(handle[0])

    @_callback
    def getattr(self, path, fh=None):
        directory = False
        if not fh:
            directory = (
                ("/", self._started) if path == "/" else tree.directory(self.pool, _name(path))
            )
        if directory:
            size, modified = 0, directory[1]
        else:
            item = self._handle(fh) if fh else self._lookup(path)
            size, modified = item.size, item.mtime_ns
        return {
            "st_mode": stat.S_IFDIR | 0o700 if directory else stat.S_IFREG | 0o600,
            "st_uid": 0 if _WINDOWS else os.getuid(),
            "st_gid": 0 if _WINDOWS else os.getgid(),
            "st_nlink": 2 if directory else 1,
            "st_size": size,
            "st_blocks": (size + 511) // 512,
            "st_atime": modified,
            "st_mtime": modified,
            "st_ctime": modified,
            "st_birthtime": modified,
        }

    @_callback
    def readdir(self, path, fh):
        return [".", "..", *tree.children(self.pool, "" if path == "/" else _name(path))]

    @_callback
    def statfs(self, path):
        online = [drive for drive in self.pool.drives() if drive.online]
        free = sum(drive.free for drive in online) // 4096
        return {
            "f_bsize": 4096,
            "f_frsize": 4096,
            "f_blocks": sum(drive.used + drive.free for drive in online) // 4096,
            "f_bfree": free,
            "f_bavail": free,
            "f_namemax": 255,
        }

    @_callback
    def create(self, path, mode, flags=os.O_RDWR):
        from .folders import EXTENSION

        name = _name(path)
        # Snapshot bytes become immutable. Reject raw copies before the first
        # write, or a multi-request copy leaves only its first block behind.
        if name.casefold().endswith(EXTENSION):
            raise OSError(errno.EROFS, "Import folder snapshots through Tools → Folders.")
        return self._open(self.pool.create(name, nested=True), flags, path)

    @_callback
    def open(self, path, flags):
        item = self._lookup(path)
        if flags & os.O_TRUNC and flags & (os.O_WRONLY | os.O_RDWR):
            if not item.online:
                raise OSError(errno.EIO, "Reconnect all drives holding this file.")
            item = self.pool.truncate(item, 0)
        return self._open(item, flags, path)

    @_callback
    def read(self, path, size, offset, fh):
        item = self._handle(fh)
        if offset < 0 or size < 0:
            raise ValueError
        if offset >= item.size or size == 0:
            return b""
        if self.pool.peers:
            # A single 1 MiB wireless block often arrives as several smaller
            # kernel requests. Reuse only verified bytes of this open revision.
            revision = (item.id, item.revision)
            if self._cached_revision != revision:
                self._read_cache.clear()
                self._cached_revision = revision
            return self.pool._read_range(item, offset, size, self._read_cache)
        return self.pool.read(item, offset, min(size, item.size - offset))

    @_callback
    def write(self, path, data, offset, fh):
        item = self._handle(fh, writing=True)
        if self._handles[fh][1] & os.O_APPEND:
            offset = item.size
        self.pool.write(item, offset, data)
        return len(data)

    @_callback
    def truncate(self, path, length, fh=None):
        item = self._handle(fh, writing=True) if fh else self._lookup(path)
        self.pool.truncate(item, length)
        return 0

    @_callback
    def flush(self, path, fh):
        # Pool.write/truncate return only after committing the new file version.
        if not self._handle(fh).online:
            raise OSError(errno.EIO, "Reconnect all drives holding this file.")
        return 0

    def fsync(self, path, datasync, fh):
        # An explicit fsync is never a WinFsp handle cleanup.
        return _Files.flush(self, path, fh)

    @_callback
    def release(self, path, fh):
        self._handles.pop(fh, None)
        self._read_cache.clear()
        return 0

    @_callback
    def rename(self, old, new):
        if tree.directory(self.pool, _name(old)):
            tree.move_directory(self.pool, _name(old), _name(new))
        else:
            self.pool.rename(self._lookup(old), _name(new), nested=True)
        return 0

    def _can_unlink(self, handles: set[int]) -> bool:
        return not handles

    @_callback
    def unlink(self, path):
        item = self._lookup(path)
        handles = {fh for fh, (key, _, _) in self._handles.items() if key == item.id}
        if not self._can_unlink(handles):
            raise OSError(errno.EBUSY, _BUSY)
        self.pool.delete(item)
        return 0

    @_callback
    def mkdir(self, path, mode):
        tree.mkdir(self.pool, _name(path))
        return 0

    @_callback
    def rmdir(self, path):
        tree.rmdir(self.pool, _name(path))
        return 0

    @_callback
    def chmod(self, path, mode):
        # Like a fixed private mount mask, never make a file executable or
        # share data. Accept copy tools preserving a normal owner's access.
        expected = stat.S_IMODE(self.getattr(path)["st_mode"])
        if mode & expected != expected or mode & 0o7000:
            raise OSError(errno.ENOTSUP, "The drive uses fixed owner-only permissions.")
        return 0

    @_callback
    def utimens(self, path, times=None):
        # File managers and recursive copies often set the source mtime last.
        mtime = time.time_ns() if times is None else times[1]
        tree.touch(self.pool, _name(path), mtime)
        return 0

    def link(self, *args):
        raise OSError(errno.ENOTSUP, "Links and special files are unsupported.")

    symlink = mknod = link

    def stop(self, *, force=False):
        with self._lock:
            if self._handles and not force:
                return False
            self._read_cache.clear()
            self._stopping = True
            return True


class _WorkerControl:
    """Driver handshake and shutdown shared by both filesystems."""

    def __call__(self, operation, *args):
        # refuse.high dispatches by name. mfusepy calls the methods directly.
        if _WINDOWS and operation == "getattr" and self._stopping:
            from refuse.high import fuse_exit

            fuse_exit()
        return getattr(self, operation)(*args)

    def _signal(self, code):
        if self._channel:
            self._channel.send(code)
        else:
            os.write(1, code)

    def init(self, path):
        Thread(target=self._watch, daemon=True).start()
        self._signal(b"R")

    def _watch(self):
        while True:
            try:
                command = self._channel.wait_close() if self._channel else os.read(0, 1)
            except OSError:
                command = b""
            # EOF means the parent is gone. Finish any in-flight transaction
            # before stopping the filesystem, even on this path.
            if self.stop(force=not command):
                break
            with suppress(OSError):
                self._signal(b"B")
        # No handles or in-flight transactions remain on a normal close. The
        # parent can now wait for the driver without interrupting a save.
        with suppress(OSError):
            self._signal(b"S")
        self._exit()

    def _exit(self):
        if _WINDOWS:
            # WinFsp's fuse_exit needs a callback context. Trigger a fresh lookup.
            with suppress(OSError):
                (self.path / ".shutdown").stat()
        else:
            # libfuse installs its clean shutdown handler for SIGTERM.
            os.kill(os.getpid(), signal.SIGTERM)


class _WorkerFiles(_Files, _WorkerControl):
    def __init__(self, pool: Pool, path: Path, channel=None):
        super().__init__(pool)
        self.path = path
        self._channel = channel
        self._released = Condition(self._lock)

    @_callback
    def rename(self, old, new):
        # libfuse tracks open names by spelling, whereas the catalog folds
        # Unicode and case. A rename via a different spelling can leave the
        # kernel sending path-only operations to a replacement at the old name.
        # Allow matching live renames, including those of a parent directory.
        before = tree.key(_name(old))
        changed = {}
        for fh, (ident, flags, path) in self._handles.items():
            if path == old or path.startswith(old + "/"):
                changed[fh] = ident, flags, new + path[len(old) :]
            else:
                opened = tree.key(_name(path))
                if opened == before or opened.startswith(before + "/"):
                    raise OSError(errno.EBUSY, _BUSY)
        super().rename(old, new)
        self._handles.update(changed)
        return 0

    @_callback
    def release(self, path, fh):
        super().release(path, fh)
        if not self._handles:
            self._released.notify_all()
        return 0

    def stop(self, *, force=False):
        # FUSE and WinFsp may deliver release after close() returned to the app.
        # Drop the lock while waiting and keep refusing an actual live handle.
        with self._released:
            if not force:
                self._released.wait_for(lambda: not self._handles, timeout=_RELEASE_GRACE)
            return super().stop(force=force)


class _WinFspFiles(_WorkerFiles):
    """WinFsp runs DeleteFile cleanup before releasing its internal handle."""

    # WinFsp has its own name tracking and handle cleanup.
    rename = _Files.rename

    def __init__(self, pool: Pool, path: Path, channel=None):
        super().__init__(pool, path, channel)
        self._cleaned: set[int] = set()

    def _handle(self, fh: int, *, writing=False) -> Item:
        # A write or resize after a flush proves the handle is still active.
        # Require a new cleanup before allowing DeleteFile to remove it.
        if writing:
            self._cleaned.discard(fh)
        return super()._handle(fh, writing=writing)

    @_callback
    def flush(self, path, fh):
        # With FlushOnCleanup WinFsp sends flush when the user handle is
        # closed, then unlink (if deleting), then release. Keep the handle
        # until release so the parent cannot unmount midway through delete.
        super().flush(path, fh)
        self._cleaned.add(fh)
        return 0

    def _can_unlink(self, handles: set[int]) -> bool:
        return bool(handles) and handles <= self._cleaned

    @_callback
    def release(self, path, fh):
        self._cleaned.discard(fh)
        return super().release(path, fh)


def _binding():
    if _WINDOWS:
        import winreg

        # Load the matching DLL from the machine-wide installation, never the
        # working directory or an inherited FUSE_LIBRARY_PATH.
        flags = winreg.KEY_READ | winreg.KEY_WOW64_32KEY
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WinFsp", 0, flags) as key:
            install = Path(winreg.QueryValueEx(key, "InstallDir")[0])
        dll = install / "bin" / ("winfsp-x64.dll" if sys.maxsize > 2**32 else "winfsp-x86.dll")
        if not dll.is_absolute() or not dll.is_file():
            raise OSError(_HELP)
        os.environ["FUSE_LIBRARY_PATH"] = str(dll)
        from refuse.high import FUSE

        # Preserve the distinct 0700/0600 modes from getattr. A global
        # WinFsp umask would also set the executable bit on ordinary files.
        return FUSE, dict(
            uid=-1,
            gid=-1,
            volname="Borrow Space",
            attr_timeout=0,
            LegacyUnlinkRename=1,
            FlushOnCleanup=1,
        )

    from mfusepy import FUSE

    class HandleFuse(FUSE):
        # mfusepy 3.2 drops the handle from FUSE 3 truncate calls. Its FUSE 2
        # ftruncate adapter already handles both a file handle and a null one.
        truncate_fuse_3 = FUSE.ftruncate

    options = dict(
        default_permissions=True,
        nosuid=True,
        nodev=True,
        noexec=True,
        attr_timeout=0,
        entry_timeout=0,
        negative_timeout=0,
        hard_remove=True,
    )
    if _MAC:
        options.update(volname="Borrow Space", noappledouble=True)
    return HandleFuse, options


def worker() -> int:
    """Private entry point shared by the frozen app and the source distribution."""
    from .store import Pool

    try:
        if _WINDOWS:
            import msvcrt

            # The CRT's text mode can change line endings and treat 0x1a as EOF.
            msvcrt.setmode(0, os.O_BINARY)
            msvcrt.setmode(1, os.O_BINARY)
        with os.fdopen(0, "rb", buffering=0, closefd=False) as pipe:
            start = pipe.readline(_MAX_STARTUP)
            if not start.endswith(b"\n"):
                return 1
            path, config, source = json.loads(start)
            if not re.fullmatch(r"BorrowSpace(?:-[0-9a-f]{24})?", source):
                return 1
        mountpoint = Path.cwd() / "Borrow Space"
        if path is None:
            if _WINDOWS and len(config) == 3 and config[2] == "windows":
                from ..windows_worker import serve

                return serve(mountpoint, relay.stdio_channel(), *config[:2])
            from ..file_mount import _OneFile

            # No database path or peer credentials cross to this worker.
            name, size = config
            fuse, options = _binding()
            if not _WINDOWS:
                options["ro"] = True
            channel = relay.stdio_channel()
            fs = _OneFile(mountpoint, channel, name, size)
            channel.start({})
        else:
            database = Path(path)
            if not database.is_absolute() or not database.is_file():
                return 1
            fuse, options = _binding()
            channel = relay.stdio_channel() if config else None
            pool = Pool(database, peers=channel.start(config)) if channel else Pool(database)
            fs = (_WinFspFiles if _WINDOWS else _WorkerFiles)(pool, mountpoint, channel)
        try:
            fuse(
                fs,
                str(mountpoint),
                fsname=source,
                foreground=True,
                nothreads=True,
                **options,
            )
        except RuntimeError as exc:
            # libfuse3 reports loop interruption (8) on signal-based shutdown.
            if _WINDOWS or not fs._stopping or exc.args != (8,):
                raise
        return 0
    except Exception:
        # Do not print database paths or expose driver diagnostics to other apps.
        return 1


def stable_path(database: Path):
    return database.absolute().parent / "BorrowSpace-mount" / "Borrow Space"


def native_client():
    """Use a system DAV client when a direct filesystem provider is absent."""
    if not (_WINDOWS or _MAC):
        return False
    from ..open_with import _driver_detected

    return not _driver_detected()


def mount_location(database: Path):
    if _WINDOWS and native_client():
        return Path("Z:/")
    return stable_path(database)


def client_notice():
    if not native_client():
        return ""
    limit = (
        "Windows can limit reads to 50 MB. For large files, use Open with or "
        "Files → Transfers → Download. "
        if _WINDOWS
        else ""
    )
    return (
        "The built-in WebDAV client can cache entire files on this computer. "
        "Other local users or apps that see the mount address can access this "
        "drive while it is mounted. " + limit + "Use only a trusted computer."
    )


def _private_directory(path: Path):
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or not _WINDOWS
        and (info.st_uid != os.getuid() or info.st_mode & 0o077)
        or path.is_mount()
    ):
        raise OSError("Choose a private mount directory.")


def _fixed_location(database: Path):
    """Never cover existing content, follow a link or reuse an active mount."""
    path = stable_path(database)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    _private_directory(path.parent)
    if os.path.lexists(path):
        _private_directory(path)
        if _WINDOWS or any(path.iterdir()):
            raise OSError("The remembered mount location is occupied.")
    return path


class _MountProcess:
    """A private worker, an isolated mountpoint and bounded pipe requests."""

    path: Path
    _worker_owns_path = False

    def __init__(self, *, persistent=False):
        self._persistent = persistent
        self._lock = Lock()
        self._send_lock = Lock()
        self._relaying = Event()
        self._process = None
        self._mount_id = None
        self._source = _mount_cleanup.source_name()
        self._status = Queue()
        self._closed = False

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _send(self, frame):
        # Never insert a close command into the middle of a block response.
        with self._send_lock:
            pipe = self._process.stdin
            if pipe.closed:
                raise BrokenPipeError
            relay.write_all(pipe.write, frame)

    def _close_input(self):
        with self._send_lock, suppress(OSError):
            self._process.stdin.close()

    def _read_status(self):
        try:
            with self._process.stdout as pipe:
                while code := pipe.read(1):
                    if code in (b"R", b"S", b"B"):
                        self._status.put(code)
                    elif code == self._request_code:
                        self._relaying.set()
                        try:
                            self._send(self._answer(pipe.read))
                        finally:
                            self._relaying.clear()
                    else:
                        break
        except (OSError, ValueError):
            pass
        finally:
            # Wake the child on both EOF and malformed frames.
            self._close_input()
            self._status.put(b"")

    def start(self) -> Self:
        with self._lock:
            if self._closed or self._process:
                raise RuntimeError("This mount already started or closed.")
            start = json.dumps(self._startup()).encode("ascii") + b"\n"
            if len(start) > _MAX_STARTUP:
                raise OSError(_HELP)
            env = os.environ.copy()
            env.pop("FUSE_LIBRARY_PATH", None)
            command = [sys.executable]
            if getattr(sys, "frozen", False):
                command.append("--pool-mount-worker")
            else:
                env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
                command.extend(["-P", "-m", "borrowspace.pool.mount"])
            if self._persistent:
                try:
                    self.path = _fixed_location(self._db)
                except OSError:
                    raise OSError(
                        "The saved location is unavailable or occupied. Close other mounts, "
                        "or disable the fixed location in Mount settings. Keep existing files."
                    ) from None
            else:
                self.path = Path(tempfile.mkdtemp(prefix="BorrowSpace-")) / "Borrow Space"
            try:
                if not _WINDOWS:
                    self.path.mkdir(mode=0o700, exist_ok=self._persistent)
                    if self._persistent:
                        _private_directory(self.path)
                        if any(self.path.iterdir()):
                            raise OSError(_HELP)
                self._process = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=0,
                    close_fds=True,
                    cwd=self.path.parent,
                    env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    start_new_session=not _WINDOWS,
                )
                Thread(target=self._read_status, daemon=True).start()
                self._send(start)
                if self._status.get(timeout=12) != b"R" or not self.running:
                    raise OSError(_HELP)
                # WinFsp can run init before the folder is visible to clients.
                deadline = time.monotonic() + 2
                while _WINDOWS and not self.path.is_dir():
                    if not self.running or time.monotonic() >= deadline:
                        raise OSError(_HELP)
                    time.sleep(0.05)
                self._mount_id = _mount_cleanup.mount_id(self.path, self._source)
                return self
            except (OSError, Empty):
                self._cleanup()
                raise OSError(_HELP) from None

    def _cleanup(self):
        if self._process:
            self._close_input()
            try:
                self._process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=4)
        # Empty directories only. Never recursively clean a mount point.
        if hasattr(self, "path"):
            _mount_cleanup.detach_failed(self.path, self._mount_id, self._source)
            # A remembered parent remains stable for file manager bookmarks.
            folders = (self.path,) if self._persistent else (self.path, self.path.parent)
            if self._worker_owns_path:
                folders = (self.path.parent,)
            for folder in folders:
                with suppress(OSError):
                    folder.rmdir()
        self._closed = True

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self.running:
                if self._relaying.is_set():
                    raise OSError(errno.EBUSY, _BUSY)
                try:
                    self._send(b"C")
                    if self._status.get(timeout=10) not in (b"S", b""):
                        raise OSError(errno.EBUSY, _BUSY)
                except BrokenPipeError:
                    pass
                except Empty:
                    raise OSError(errno.EBUSY, _BUSY) from None
            self._cleanup()


class DriveMount(_MountProcess):
    """Mount once. Keep the worker alive until all file handles have closed."""

    def __init__(self, pool: Pool, *, persistent=False):
        self._pool = pool
        self._native = None
        self._db = pool.path.absolute()
        super().__init__(persistent=persistent)
        self._peers = {
            vault: peer
            for vault, peer in getattr(pool, "peers", {}).items()
            if not peer.closed and peer.vault_id == vault
        }

        self._request_code = b"Q" if self._peers else None

    @property
    def running(self):
        if self._native is not None:
            return self._native.running
        return super().running

    def start(self):
        if not native_client():
            return super().start()
        from ..native_access import NativeDriveMount

        with self._lock:
            if self._native or self._closed or self._process:
                raise RuntimeError("This mount already started or closed.")
            location = None
            if self._persistent:
                # Do not silently redirect an occupied legacy fixed mount.
                try:
                    if os.path.lexists(stable_path(self._db).parent):
                        _fixed_location(self._db)
                    location = mount_location(self._db)
                except OSError:
                    raise OSError("The saved location is unavailable or occupied.") from None
            self._native = NativeDriveMount(self._pool, location=location).start()
            self.path = self._native.path
            return self

    def close(self):
        if self._native is not None:
            with self._lock:
                self._native.close()
                self._closed = True
            return
        super().close()

    def _startup(self):
        capacities = {vault: peer.free for vault, peer in self._peers.items() if not peer.closed}
        return str(self._db), capacities, self._source

    def _answer(self, read):
        return relay.answer(self._peers, read)


if __name__ == "__main__":
    raise SystemExit(worker())
