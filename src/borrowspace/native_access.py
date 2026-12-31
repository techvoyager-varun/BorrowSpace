"""Pair one private loopback service with exactly one OS mount."""

import errno
from threading import Event, Lock, Thread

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
        self._ended = Event()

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
                Thread(target=self._observe, daemon=True).start()
                return self
            except BaseException:
                try:
                    if self._client:
                        self._client.close()
                finally:
                    service.close()
                raise

    def _observe(self):
        # A user can eject the volume in Explorer or Finder. Retire the
        # local capability even if they never press Unmount in the app.
        while not self._ended.wait(1):
            if not self._client.running:
                with self._lock:
                    if not self._ended.is_set() and not self._client.running:
                        self._ended.set()
                        self._service.close()
                        return

    @property
    def running(self):
        client = self._client
        return bool(client and not self._ended.is_set() and client.running)

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._service and not self._ended.is_set():
                # Keep serving the drive if the OS refuses to detach an open file.
                # A client may need to flush data during a successful unmount.
                if not self._service.operation.acquire(timeout=0.5):
                    raise OSError(errno.EBUSY, "Wait for the current transfer, then try again.")
                self._service.operation.release()
                self._client.close()
                self._ended.set()
                self._service.close()
            elif self._client:
                self._client.close()
            self._closed = True


class NativeFileMount(_Access):
    def __init__(self, file):
        super().__init__(file, read_only=True)


class NativeDriveMount(_Access):
    def __init__(self, pool, *, location=None):
        from .pool.dav_store import DavStore

        super().__init__(DavStore(pool), read_only=False, location=location)
