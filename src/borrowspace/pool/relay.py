"""Relay blocks or a single read-only file over the mount worker's anonymous pipes.

The parent retains each authenticated Peer. No invitation, connection handle,
filename or key is part of the block protocol. One request may be outstanding
at a time, including when several threads stage a write. A dedicated reader
delivers the reply even when the shutdown watcher is waiting on a file lock.
"""

from __future__ import annotations

import errno
import os
import struct
from concurrent.futures import Future
from threading import Event, Lock, Thread

from .blocks import BLOCK, OVERHEAD, check_id

# Worker -> parent: Q, operation, vault id, object id, offset, length, optional body.
# Parent -> worker: A, status, free bytes, length, optional body.
# R/B/S and C are the existing readiness, busy, stop and close control bytes.
_REQUEST = struct.Struct("!c16s16sII")
# A one-file mount has no vault or object operations, only an offset and byte count.
_RANGE = struct.Struct("!QI")
_REPLY = struct.Struct("!cQI")
_MAX = BLOCK + OVERHEAD
_OFFLINE = "Reconnect the wireless computer before accessing this file."


def _broken():
    return OSError(errno.EIO, "Virtual drive connection interrupted.")


def _exact(read, count):
    data = bytearray()
    while len(data) < count:
        chunk = read(count - len(data))
        if not chunk:
            raise _broken()
        data.extend(chunk)
    return bytes(data)


def write_all(write, data):
    view = memoryview(data)
    while view:
        sent = write(view)
        if not sent:
            raise _broken()
        view = view[sent:]


def _check(op, offset, length):
    if (
        type(offset) is not int
        or type(length) is not int
        or min(offset, length) < 0
        or offset + length > _MAX
        or op not in (b"P", b"R", b"D")
        or (op != b"R" and offset)
        or (op == b"D" and length != 32)
        or (op == b"P" and length <= OVERHEAD)
    ):
        raise _broken()


def answer(peers, read):
    """Parent side. Consume a complete, bounded request before touching the peer."""
    op, vault, oid, offset, length = _REQUEST.unpack(_exact(read, _REQUEST.size))
    _check(op, offset, length)
    body = b"" if op == b"R" else _exact(read, length)
    peer = peers.get(vault.hex())
    if peer is None or peer.vault_id != vault.hex() or peer.closed:
        return b"A" + _REPLY.pack(b"!", 0, 0)
    try:
        if op == b"P":
            data = bytes.fromhex(peer.put(oid.hex(), length, [body]))
            if len(data) != 32:
                raise _broken()
        elif op == b"R":
            data = peer.read(oid.hex(), offset, length)
            if len(data) != length:
                raise _broken()
        else:
            peer.remove(oid.hex(), body.hex())
            data = b""
    except (OSError, ValueError):
        # A rejected operation can leave the authenticated connection alive.
        # No exception details or user data cross back on an error.
        return b"A" + _REPLY.pack(b"!" if peer.closed else b"-", peer.free, 0)
    return b"A" + _REPLY.pack(b"+", peer.free, len(data)) + data


def answer_range(file, read):
    """The parent alone selects the reader. Never expose exceptions or partial data."""
    offset, length = _RANGE.unpack(_exact(read, _RANGE.size))
    if not 0 < length <= BLOCK or offset + length > file.size:
        raise _broken()
    try:
        data = file.read(offset, length)
        if not isinstance(data, bytes) or len(data) != length:
            raise _broken()
    except Exception:
        return b"A" + _REPLY.pack(b"-", 0, 0)
    return b"A" + _REPLY.pack(b"+", 0, length) + data


class Channel:
    """Worker side. Exactly one thread consumes stdin after the initial handshake."""

    def __init__(self, read, write):
        self._read = read
        self._write = write
        self._write_lock = Lock()
        self._request_lock = Lock()
        self._state = Lock()
        self._reply = None
        self._close = Event()
        self.closed = False

    def start(self, capacities):
        peers = {vault: RemotePeer(self, vault, free) for vault, free in capacities.items()}
        Thread(target=self._receive, name="mount-replies", daemon=True).start()
        return peers

    def send(self, data):
        with self._write_lock:
            write_all(self._write, data)

    def wait_close(self):
        self._close.wait()
        self._close.clear()
        return not self.closed

    def _finish(self):
        with self._state:
            self.closed = True
            if self._reply is not None and not self._reply.done():
                self._reply.set_exception(_broken())
        self._close.set()

    def _receive(self):
        try:
            while True:
                code = _exact(self._read, 1)
                if code == b"C":
                    self._close.set()
                    continue
                if code != b"A":
                    break
                status, free, length = _REPLY.unpack(_exact(self._read, _REPLY.size))
                if status not in (b"+", b"-", b"!") or length > _MAX or (status != b"+" and length):
                    break
                data = _exact(self._read, length)
                with self._state:
                    if self._reply is None or self._reply.done():
                        break
                    self._reply.set_result((status, free, data))
        except OSError:
            pass
        finally:
            self._finish()

    def _exchange(self, frame):
        reply = Future()
        with self._state:
            if self.closed:
                raise _broken()
            self._reply = reply
        try:
            self.send(frame)
            return reply.result()
        except OSError:
            self._finish()
            raise _broken() from None
        finally:
            with self._state:
                self._reply = None

    def read_range(self, offset, length):
        with self._request_lock:
            status, _, data = self._exchange(b"F" + _RANGE.pack(offset, length))
            if status != b"+" or len(data) != length:
                raise _broken()
            return data

    def request(self, peer, op, oid, offset, length, body=b""):
        _check(op, offset, length)
        frame = (
            b"Q"
            + _REQUEST.pack(
                op, bytes.fromhex(peer.vault_id), bytes.fromhex(check_id(oid)), offset, length
            )
            + body
        )
        with self._request_lock:
            if peer.closed:
                raise OSError(errno.EIO, _OFFLINE)
            status, peer.free, data = self._exchange(frame)
            if status != b"+":
                if status == b"!":
                    peer.close()
                raise OSError(
                    errno.EIO,
                    _OFFLINE if peer.closed else "Wireless storage rejected this operation.",
                )
            expected = {b"R": length, b"P": 32, b"D": 0}[op]
            if len(data) != expected:
                self._finish()
                raise _broken()
            return data


class RemotePeer:
    """Only the object operations needed by a mounted pool are available."""

    def __init__(self, channel, vault_id, free):
        self._channel = channel
        self._closed = False
        self.vault_id = check_id(vault_id)
        if type(free) is not int or not 0 <= free < 2**64:
            raise _broken()
        self.free = free

    @property
    def closed(self):
        return self._closed or self._channel.closed

    def put(self, oid, size, chunks):
        _check(b"P", 0, size)
        body = bytearray()
        for chunk in chunks:
            if not isinstance(chunk, bytes) or len(chunk) > size - len(body):
                raise _broken()
            body.extend(chunk)
        if len(body) != size:
            raise _broken()
        return self._channel.request(self, b"P", oid, 0, size, body).hex()

    def read(self, oid, offset, length):
        return self._channel.request(self, b"R", oid, offset, length)

    def remove(self, oid, digest):
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("Invalid block checksum.")
        data = bytes.fromhex(digest)
        self._channel.request(self, b"D", oid, 0, len(data), data)

    def close(self):
        # Only the parent owns and closes the TLS connection.
        self._closed = True


def stdio_channel():
    # Use raw descriptors: in a frozen GUI interpreter sys.stdin can be None,
    # and a blocked buffered reader can deadlock during interpreter shutdown.
    return Channel(lambda n: os.read(0, n), lambda data: os.write(1, data))
