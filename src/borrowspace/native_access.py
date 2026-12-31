"""Pair one private loopback service with exactly one OS mount."""

import errno
from threading import Lock

from .native_mount import NativeMount
from .wireless.dav import LocalDrive


class _Access:
    def __init__(self, source, *, read_only, location=None):
        self._lock = Lock()
        self._source = source
        self._read_only = read_only
        self._location = location
        self._client = self._service = None
        self._closed = False

    def start(self):
        with self._lock:
            if self._service or self._closed:
                raise RuntimeError("This mount already started or closed.")
            service = LocalDrive(self._source, read_only=self._read_only).start()
            try:
                client = NativeMount(
                    service.url, read_only=self._read_only, location=self._location
                )
                self._client = client.start()
                self.path = client.path
                self._service = service
                return self
            except BaseException:
                service.close()
                raise

    @property
    def running(self):
        client = self._client
        return bool(client and not self._closed and client.running)

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._service:
                # Keep serving the drive if the OS refuses to detach an open file.
                # A client may need to flush data during a successful unmount.
                if not self._service.operation.acquire(blocking=False):
                    raise OSError(errno.EBUSY, "Wait for the current transfer, then try again.")
                self._service.operation.release()
                self._client.close()
                self._service.close()
            self._closed = True


class NativeFileMount(_Access):
    def __init__(self, file):
        super().__init__(file, read_only=True)


class NativeDriveMount(_Access):
    def __init__(self, pool, *, location=None):
        from .pool.dav_store import DavStore

        super().__init__(DavStore(pool), read_only=False, location=location)
