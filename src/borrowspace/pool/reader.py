"""One read-only playback session, with a bounded RAM cache and a single lookahead."""

from collections import OrderedDict
from contextlib import suppress
from sqlite3 import Error
from threading import Condition, Thread

from .blocks import BLOCK


class Reader:
    """Keep no files on disk. Recheck the item revision before serving even cached bytes."""

    def __init__(self, pool, item):
        self.pool = pool
        self.item = item
        self.cache = OrderedDict()
        self._condition = Condition()
        self._closed = False
        self._next = None
        self._scheduled = None
        self._last_end = None
        self._worker = None

    def read(self, offset, length):
        with self._condition:
            if self._closed:
                raise ValueError("This file is closed.")
            # There can be one outstanding speculative read. Never enqueue a whole movie.
            sequential = self._last_end == offset
            if not sequential:
                self._next = None
                self._scheduled = None
            self._last_end = None
        with self.pool._guard:
            with self._condition:
                if self._closed:
                    raise ValueError("This file is closed.")
            result = self.pool._read_range(self.item, offset, length, self.cache)
        with self._condition:
            end = offset + len(result)
            self._last_end = end
            if (
                not self._closed
                and result
                and end < self.item.size
                and (sequential or length >= BLOCK)
                and self.pool.peers
            ):
                ahead = ((end + BLOCK - 1) // BLOCK) * BLOCK
                if ahead < self.item.size and ahead != self._scheduled:
                    self._scheduled = ahead
                    self._next = ahead
                    if self._worker is None:
                        self._worker = Thread(target=self._prefetch, daemon=True, name="playback")
                        self._worker.start()
                    self._condition.notify()
        return result

    def _prefetch(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._next is not None)
                if self._closed:
                    return
                start = self._next
                self._next = None
            # A failed speculative read cannot publish bytes or break another range.
            # The next foreground read reports any error for the requested data.
            with suppress(OSError, ValueError, Error):
                self.pool._read_range(self.item, start, BLOCK, self.cache)

    def close(self):
        with self._condition:
            self._closed = True
            self._next = None
            self._condition.notify_all()
        if self._worker:
            self._worker.join()
        with self.pool._guard:
            self.cache.clear()
