"""A private, read-only view of a single verified reader for desktop applications."""

import errno
import os
import stat
import time
import unicodedata
from threading import Lock

from .file_view import FileView
from .pool import relay
from .pool.blocks import BLOCK
from .pool.mount import _MAC, _WINDOWS, _callback, _MountProcess, _WorkerControl


class FileMount(_MountProcess):
    """The app owns the reader. No URL, disk cache or writable library is required."""

    _request_code = b"F"

    def __init__(self, bridge: FileView):
        super().__init__()
        self._file = bridge

    def _startup(self):
        return None, [self._file.name, self._file.size], self._source

    def _answer(self, read):
        return relay.answer_range(self._file, read)

    def close(self):
        # No write can be outstanding. Closing stdin wakes a worker waiting on
        # a slow remote read and revokes access even if the viewer kept a handle.
        with self._lock:
            if not self._closed:
                self._cleanup()


class WindowsView(_MountProcess):
    """Expose one file through the Windows provider in a separate process."""

    _request_code = b"F"
    _worker_owns_path = True
    cleanup_warning = ""

    def __init__(self, file: FileView):
        super().__init__()
        self._file = file

    def _startup(self):
        return None, [self._file.name, self._file.size, "windows"], self._source

    def _answer(self, read):
        return relay.answer_range(self._file, read)

    def start(self):
        try:
            return super().start()
        except OSError:
            if self.cleanup_warning:
                raise OSError(self.cleanup_warning) from None
            raise OSError(
                "Windows could not provide a temporary file. Check that the temporary "
                "folder is local NTFS and has free space. Try Direct stream or choose "
                "Save and open for a separate copy."
            ) from None

    def _cleanup(self):
        super()._cleanup()
        # A worker crash can leave cached plaintext behind. Never remove a
        # directory or file here, only the provider can verify its identity.
        if hasattr(self, "path"):
            try:
                self.path.lstat()
            except FileNotFoundError:
                return
            except OSError:
                pass
            self.cleanup_warning = (
                "Windows could not confirm removal of the temporary file. "
                "A readable copy may remain. Check this private folder after closing the app.\n"
                + str(self.path)
            )


class _OneFile(_WorkerControl):
    """Only the root and one file exist. No operation can select a different reader."""

    use_ns = True

    def __init__(self, path, channel, name, size):
        self.path = path
        self._channel = channel
        # Revalidate the portable leaf name and length inside the worker.
        self._file = FileView(name, size, channel.read_range)
        self._modified = time.time_ns()
        self._lock = Lock()
        self._stopping = False

    def stop(self, *, force=False):
        with self._lock:
            self._stopping = True
            return True

    def _check(self, path):
        if not isinstance(path, str):
            raise OSError(errno.EBADF, "Missing file name.")
        expected = "/" + self._file.name
        if _MAC:
            path = unicodedata.normalize("NFC", path)
            expected = unicodedata.normalize("NFC", expected)
        if _WINDOWS:
            path, expected = path.casefold(), expected.casefold()
        if path != expected:
            raise OSError(errno.ENOENT, "File unavailable.")

    @_callback
    def getattr(self, path, fh=None):
        root = path == "/"
        if not root and not (path is None and fh == 1):
            self._check(path)
        size = 0 if root else self._file.size
        return {
            "st_mode": stat.S_IFDIR | 0o500 if root else stat.S_IFREG | 0o400,
            "st_uid": 0 if _WINDOWS else os.getuid(),
            "st_gid": 0 if _WINDOWS else os.getgid(),
            "st_nlink": 2 if root else 1,
            "st_size": size,
            "st_blocks": (size + 511) // 512,
            "st_atime": self._modified,
            "st_mtime": self._modified,
            "st_ctime": self._modified,
            "st_birthtime": self._modified,
        }

    @_callback
    def statfs(self, path):
        return {
            "f_bsize": 4096,
            "f_frsize": 4096,
            "f_blocks": max(1, (self._file.size + 4095) // 4096),
            "f_bfree": 0,
            "f_bavail": 0,
            "f_namemax": 255,
        }

    @_callback
    def readdir(self, path, fh):
        if path != "/":
            raise OSError(errno.ENOTDIR, "Expected the root folder.")
        return [".", "..", self._file.name]

    @_callback
    def open(self, path, flags):
        self._check(path)
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise OSError(errno.EROFS, "This file is read only.")
        return 1

    @_callback
    def read(self, path, size, offset, fh):
        if fh != 1:
            raise OSError(errno.EBADF, "Invalid file handle.")
        if path is not None:
            self._check(path)
        if offset < 0 or size < 0:
            raise ValueError
        end = min(self._file.size, offset + size)
        return b"".join(
            self._file.read(pos, min(BLOCK, end - pos)) for pos in range(offset, end, BLOCK)
        )
