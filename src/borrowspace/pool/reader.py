"""Adaptive read-ahead for one virtual file. Authenticated blocks stay in RAM."""

from collections import OrderedDict
from sqlite3 import Error
from threading import Condition, Thread
from time import monotonic

from .blocks import BLOCK


class Reader:
    """Prioritize the requested range. Never serve cached bytes without a revision check."""

    def __init__(self, pool, item):
        self.pool = pool
        self.item = item
        # A snapshot reader can restrict speculation to one embedded file.
        self.prefetch_window = (0, item.size)
        self.cache = OrderedDict()
        self._condition = Condition()
        self._closed = False
        self._worker = None
        self._next = self._limit = 0
        self._last_end = None
        self._generation = self._waiting = self._run = 0
        self._latency = 0.0
        self.ahead = 0

    def read(self, offset, length):
        with self._condition:
            if self._closed:
                raise ValueError("This file is closed.")
            # Drop speculative work immediately on a seek. An already-started
            # fetch may finish, but cannot schedule more of the old range.
            self._generation += 1
            generation = self._generation
            self._waiting += 1
            sequential = self._last_end == offset
            if not sequential:
                self._run = self.ahead = 0
                self._next = self._limit = 0
            self._last_end = None
        try:
            with self.pool._guard:
                with self._condition:
                    if self._closed:
                        raise ValueError("This file is closed.")
                started = monotonic()
                result = self.pool._read_range(self.item, offset, length, self.cache)
                elapsed = monotonic() - started
        finally:
            with self._condition:
                self._waiting -= 1
                self._condition.notify_all()
        with self._condition:
            if self._closed:
                raise ValueError("This file is closed.")
            if generation != self._generation:
                return result
            end = offset + len(result)
            self._last_end = end
            # A tiny HTTP seek can arrive in two contiguous calls when it
            # crosses a block boundary. Count requested bytes, not calls.
            self._run += len(result)
            start, stop = self.prefetch_window
            if result and self.pool.peers and start <= offset and end < stop and self._run >= BLOCK:
                # Grow only after sustained reads. Slow block fetches get a
                # deeper cushion. Leave at least two of eight slots for seeks.
                self._latency = max(elapsed, self._latency * 0.85)
                depth = 1 + self._run // (2 * BLOCK)
                if sequential and self._latency >= 0.075:
                    depth += 2
                self.ahead = min(6, depth)
                first = ((end + BLOCK - 1) // BLOCK) * BLOCK
                self._next = max(self._next, first)
                self._limit = min(stop, first + self.ahead * BLOCK)
                if self._next < self._limit:
                    if self._worker is None:
                        self._worker = Thread(target=self._prefetch, daemon=True, name="playback")
                        self._worker.start()
                    self._condition.notify_all()
        return result

    def _prefetch(self):
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: self._closed or (not self._waiting and self._next < self._limit)
                )
                if self._closed:
                    return
                start, generation = self._next, self._generation
            with self.pool._guard:
                with self._condition:
                    if self._closed:
                        return
                    if self._waiting or self._generation != generation:
                        continue
                    length = min(BLOCK, self._limit - start)
                    self._next += BLOCK
                try:
                    started = monotonic()
                    self.pool._read_range(self.item, start, length, self.cache)
                    with self._condition:
                        self._latency = max(self._latency, monotonic() - started)
                except (OSError, ValueError, Error):
                    with self._condition:
                        if generation == self._generation:
                            self._next = self._limit = 0
                            self._run = self.ahead = 0

    def close(self):
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        if self._worker:
            self._worker.join()
        with self.pool._guard:
            self.cache.clear()
