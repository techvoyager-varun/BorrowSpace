"""Short-lived WebDAV transport for the built-in desktop filesystem clients.

Only loopback, a fresh capability per mount, no authentication challenges,
no browser origins, and no network-facing filesystem path resolution. The
single-file adapter has no reference to a writable store.
"""

from __future__ import annotations

import errno
import re
import socket
import sys
import time
import uuid
from contextlib import closing, nullcontext
from datetime import UTC, datetime
from email.utils import formatdate
from threading import RLock, Thread
from types import SimpleNamespace
from urllib.parse import quote, unquote, urlsplit
from xml.sax.saxutils import escape

from .access import _CHUNK, _Handler, _range, _Server

_MAX = 2**63 - 1
_XML = b'<?xml version="1.0" encoding="utf-8"?>'
_READ = "OPTIONS, PROPFIND, GET, HEAD"
_WRITE = _READ + ", PUT, MKCOL, DELETE, MOVE, LOCK, UNLOCK, PROPPATCH"
_EXCLUSIVE = "<D:lockscope><D:exclusive/></D:lockscope><D:locktype><D:write/></D:locktype>"


class _Status(Exception):
    def __init__(self, code):
        self.code = code


def _require(ok, code=400):
    if not ok:
        raise _Status(code)


def _item(name="", size=0):
    return SimpleNamespace(
        name=name,
        size=size,
        directory=not name,
        online=True,
        mtime_ns=time.time_ns(),
        revision=0,
        id="local",
    )


def _etag(item):
    return f'"{item.id}-{item.revision}-{item.mtime_ns}-{item.size}"'


class _Body:
    """Bounded input. Accept EOF only at the declared end or the final chunk."""

    def __init__(self, handler):
        self.handler = handler
        headers = handler.headers
        enc = headers.get_all("Transfer-Encoding", [])
        lengths = headers.get_all("Content-Length", [])
        _require(not headers.get("Content-Encoding") and len(lengths) <= 1)
        if enc:
            _require(len(enc) == 1 and enc[0].lower() == "chunked" and not lengths)
            self.size = None
        else:
            _require(lengths or handler.command != "PUT", 411)
            raw = lengths[0] if lengths else "0"
            _require(re.fullmatch(r"[0-9]{1,19}", raw) and int(raw) <= _MAX)
            self.size = int(raw)
        self.left = self.size or 0
        self.done = False

    def _exact(self, size):
        _require(self.handler.server.active(self.handler.connection), 408)
        value = self.handler.rfile.read(size)
        _require(len(value) == size)
        return value

    def read(self, count):
        if self.done:
            return b""
        if self.size is not None:
            count = min(count, self.left)
            self.left -= count
            return self._exact(count)
        buf = bytearray()
        while len(buf) < count:
            if not self.left:
                line = self.handler.rfile.readline(128)
                _require(re.fullmatch(rb"[a-fA-F0-9]{1,16}\r\n", line))
                self.left = int(line, 16)
                if not self.left:
                    _require(self._exact(2) == b"\r\n")
                    self.done = True
                    break
            take = min(count - len(buf), self.left)
            buf.extend(self._exact(take))
            self.left -= take
            if not self.left:
                _require(self._exact(2) == b"\r\n")
        return bytes(buf)

    def small(self):
        _require(self.size is None or self.size <= 65536, 413)
        data = self.read(65537)
        _require(len(data) <= 65536, 413)
        return data


class _DAV(_Handler):
    protocol_version = "HTTP/1.1"

    def handle_expect_100(self):
        # Check the target and preconditions before asking for a large body.
        return True

    def _reply(self, status, data=b"", **headers):
        self.close_connection = True
        self.replied = True
        if data:
            headers["Content-Type"] = "application/xml; charset=utf-8"
        self._headers(status, len(data), **headers)
        if data:
            self.wfile.write(data)

    def _target(self, path):
        _require(path.startswith("/") and not path.startswith("//"), 404)
        _require(not re.search(r"[?#\\]|%(?![0-9A-Fa-f]{2})|%(?:2f|5c)", path, re.I))
        root = self.server.root
        if path == root[:-1]:
            return ""
        _require(path.startswith(root), 404)
        name = unquote(path[len(root) :].removesuffix("/"), errors="strict")
        if name:
            _require(len(name.encode()) <= 4095 and name.count("/") < 64)
            for part in name.split("/"):
                _require(part not in ("", ".", "..") and not re.search(r"[\x00-\x1f\x7f\\]", part))
        return name

    def _href(self, item):
        return (
            self.server.root
            + quote(item.name, safe="/")
            + ("/" if item.directory and item.name else "")
        )

    def _info(self, name):
        if not name:
            return self.server.collection
        if self.server.read_only:
            return self.server.single if name == self.server.single.name else None
        return self.server.access.info(name)

    def _lock_xml(self, name):
        lock = self.server.locks.get(name.casefold())
        if not lock:
            return ""
        token, deadline = lock
        ttl = max(1, int(deadline - time.monotonic()))
        return (
            f"<D:activelock>{_EXCLUSIVE}<D:depth>0</D:depth>"
            f"<D:timeout>Second-{ttl}</D:timeout><D:locktoken><D:href>{token}</D:href>"
            f"</D:locktoken><D:lockroot><D:href>{self.server.root}{quote(name)}</D:href>"
            "</D:lockroot></D:activelock>"
        )

    def _properties(self, item, *, probe=False):
        stamp = item.mtime_ns / 1e9
        iso = datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        modified = formatdate(stamp, usegmt=True)
        href = "/" if probe else self._href(item)
        name = escape(item.name.rsplit("/", 1)[-1] or "Borrow Space")
        if item.directory:
            kind = "<D:collection/>"
            content = "<D:getcontenttype>httpd/unix-directory</D:getcontenttype>"
            if not probe and not item.name and not self.server.read_only:
                total, free = self.server.access.space()
                content += (
                    f"<D:quota-available-bytes>{free}</D:quota-available-bytes>"
                    f"<D:quota-used-bytes>{max(0, total - free)}</D:quota-used-bytes>"
                )
        else:
            kind = ""
            content = (
                f"<D:getcontentlength>{item.size}</D:getcontentlength>"
                "<D:getcontenttype>application/octet-stream</D:getcontenttype>"
            )
        if not self.server.read_only and not probe:
            content += (
                f"<D:supportedlock><D:lockentry>{_EXCLUSIVE}</D:lockentry></D:supportedlock>"
                f"<D:lockdiscovery>{self._lock_xml(item.name)}</D:lockdiscovery>"
            )
        return (
            f"<D:response><D:href>{href}</D:href><D:propstat><D:prop>"
            f"<D:displayname>{name}</D:displayname><D:resourcetype>{kind}</D:resourcetype>"
            f"<D:creationdate>{iso}</D:creationdate><D:getlastmodified>{modified}</D:getlastmodified>"
            f"<D:getetag>{escape(_etag(item))}</D:getetag>{content}</D:prop>"
            "<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"
        )

    def _listing(self, name, item, probe):
        _require(item, 404)
        depth = self.headers.get("Depth", "0")
        _require(depth in ("0", "1") or (depth == "infinity" and not item.directory), 403)
        self.body.small()
        chunks = [self._properties(item, probe=probe)]
        if not probe and item.directory and depth == "1":
            entries = (
                [self.server.single] if self.server.read_only else self.server.access.children(name)
            )
            chunks.extend(self._properties(child) for child in entries)
        xml = '<D:multistatus xmlns:D="DAV:">' + "".join(chunks) + "</D:multistatus>"
        self._reply(207, _XML + xml.encode())

    def _read(self, name, item):
        _require(item and not item.directory, 404)
        _require(item.online, 503)
        start, end = 0, item.size
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Type": "application/octet-stream",
            "Last-Modified": formatdate(item.mtime_ns / 1e9, usegmt=True),
            "ETag": _etag(item),
        }
        if self.headers.get("Range") and self.headers.get("If-Range", _etag(item)) == _etag(item):
            try:
                start, end = _range(self.headers["Range"], end)
            except ValueError:
                return self._reply(416, **{"Content-Range": f"bytes */{end}"})
            # Apple's webdavfs can return the requested byte count rather
            # than the received count for an out-of-band seek while its
            # cache is filling. Decline that optimization if a bounded
            # request extends past EOF. The regular cache read clamps at
            # EOF. Do not trim trailing zeroes from the user's actual data.
            requested = re.fullmatch(r"bytes=[0-9]+-([0-9]+)", self.headers["Range"], re.I)
            if self.server.apple_client and requested and int(requested[1]) >= item.size:
                return self._reply(403)
            headers["Content-Range"] = f"bytes {start}-{end - 1}/{item.size}"
        code = 206 if "Content-Range" in headers else 200
        self.close_connection = True
        if self.command == "HEAD" or end == start:
            self.replied = True
            return self._headers(code, end - start, **headers)
        reader = (
            nullcontext(self.server.access)
            if self.server.read_only
            else closing(self.server.access.open_reader(name, expected=item))
        )
        with reader as source:
            while start < end:
                _require(self.server.active(self.connection), 408)
                size = min(end - start, _CHUNK)
                data = source.read(start, size)
                _require(len(data) == size, 503)
                if not self.replied:
                    self.replied = True
                    self._headers(code, end - start, **headers)
                self.wfile.write(data)
                start += size

    def _check_lock(self, name, descendants=False):
        key = name.casefold()
        for path, (token, _) in self.server.locks.items():
            if path == key or (descendants and path.startswith(key + "/")):
                _require(f"<{token}>" in self.headers.get("If", ""), 423)

    def _lock(self, name, item):
        locks = self.server.locks
        key = name.casefold()
        old = locks.get(key)
        if self.command == "UNLOCK":
            _require(old and self.headers.get("Lock-Token") == f"<{old[0]}>", 409)
            del locks[key]
            return self._reply(204)
        data = self.body.small()
        if old:
            _require(not data and f"<{old[0]}>" in self.headers.get("If", ""), 423)
            token = old[0]
        else:
            _require(data and b"exclusive" in data.lower() and b"write" in data.lower(), 409)
            _require(len(locks) < 512, 507)
            token = "opaquelocktoken:" + str(uuid.uuid4())
        locks[key] = (token, time.monotonic() + 300)
        xml = (
            '<D:prop xmlns:D="DAV:"><D:lockdiscovery>'
            + self._lock_xml(name)
            + "</D:lockdiscovery></D:prop>"
        )
        self._reply(
            200 if item or old else 201, _XML + xml.encode(), **{"Lock-Token": f"<{token}>"}
        )

    def _dispatch(self):
        s = self.server
        h = self.headers
        cmd = self.command
        _require(self.requestline.split()[1] == self.path and self._local_request(), 403)
        _require(
            not any(
                k in h for k in ("Origin", "Referer", "Sec-Fetch-Site", "Authorization", "Cookie")
            ),
            403,
        )
        for field in (
            "Depth",
            "Destination",
            "If-Match",
            "If-None-Match",
            "Overwrite",
            "If",
            "Lock-Token",
            "Range",
        ):
            _require(len(h.get_all(field, [])) <= 1)
        probe = self.path == "/" and cmd in ("OPTIONS", "PROPFIND")
        name = "" if probe else self._target(self.path)
        if cmd == "OPTIONS":
            return self._reply(
                200,
                DAV="1" if s.read_only else "1, 2",
                Allow=_READ if s.read_only else _WRITE,
                **{"MS-Author-Via": "DAV"},
            )
        _require(cmd in ("GET", "HEAD", "PROPFIND") or not s.read_only, 403)
        _require(not s.stopped, 503)
        for key, (_, end) in tuple(s.locks.items()):
            if end <= time.monotonic():
                del s.locks[key]
        item = self._info(name)
        self.body = _Body(self)
        if h.get("If-Match"):
            _require(item and h["If-Match"] in ("*", _etag(item)), 412)
        if item and h.get("If-None-Match") in ("*", _etag(item)):
            raise _Status(304 if cmd in ("HEAD", "GET") else 412)
        if h.get("Expect", "").lower() == "100-continue":
            self.send_response_only(100)
            self.end_headers()
        if cmd == "PROPFIND":
            return self._listing(name, item, probe)
        if cmd in ("GET", "HEAD"):
            return self._read(name, item)
        _require(name, 403)
        if cmd in ("LOCK", "UNLOCK"):
            return self._lock(name, item)
        self._check_lock(name, cmd in ("DELETE", "MOVE"))
        if cmd == "PUT":
            _require(
                "Content-Range" not in h and "Range" not in h and not self.path.endswith("/"), 400
            )
            updated = s.access.put(
                name, self.body, self.body.size, overwrite=bool(item), expected=item
            )
            return self._reply(204 if item else 201, ETag=_etag(updated))
        if cmd == "MKCOL":
            _require(not self.body.small(), 415)
            _require(not item, 405)
            s.access.mkdir(name)
            return self._reply(201)
        if cmd == "DELETE":
            _require(item, 404)
            s.access.delete(name, expected=item)
            s.locks.pop(name.casefold(), None)
            return self._reply(204)
        if cmd == "MOVE":
            _require(item, 404)
            destination = urlsplit(h.get("Destination", ""))
            _require(
                destination.scheme == "http"
                and destination.netloc == s.host
                and not destination.query
                and not destination.fragment,
                403,
            )
            target = self._target(destination.path)
            _require(target, 403)
            self._check_lock(target, True)
            existing = self._info(target)
            _require(h.get("Overwrite", "T") in ("T", "F"))
            overwrite = h.get("Overwrite", "T") == "T"
            _require(overwrite or not existing, 412)
            s.access.move(
                name,
                target,
                overwrite=overwrite and bool(existing),
                expected=item,
                expected_destination=existing,
            )
            s.locks.pop(name.casefold(), None)
            return self._reply(204 if existing else 201)
        # Drive members intentionally do not carry arbitrary system metadata.
        if cmd == "PROPPATCH":
            self.body.small()
            return self._reply(403)
        self._reply(405)

    def _serve(self):
        self.close_connection = True
        self.replied = False
        try:
            with self.server.operation:
                self._dispatch()
            return
        except _Status as exc:
            code = exc.code
        except (UnicodeError, ValueError, OverflowError):
            code = 400
        except FileNotFoundError:
            code = 404 if self.command in ("PROPFIND", "GET", "HEAD", "DELETE") else 409
        except FileExistsError:
            code = 412
        except OSError as exc:
            code = {
                errno.ENOSPC: 507,
                errno.EBUSY: 423,
                errno.EACCES: 403,
                errno.EPERM: 403,
                errno.EROFS: 403,
                errno.EISDIR: 409,
                errno.ENOTDIR: 409,
                errno.ENOTEMPTY: 409,
                getattr(errno, "ESTALE", -1): 412,
            }.get(exc.errno, 503)
        except Exception:
            code = 500
        if not self.replied:
            self._reply(code)
            if "Content-Length" in self.headers or "Transfer-Encoding" in self.headers:
                self._finish_rejection()

    def _finish_rejection(self):
        # A client can send a PUT body just after we reject its headers.
        # Closing with unread bytes can reset TCP and discard the status on
        # Windows. Finish the response first, then discard a bounded amount
        # outside the storage lock. Never parse or commit the rejected body.
        try:
            self.connection.shutdown(socket.SHUT_WR)
            deadline = time.monotonic() + 0.25
            remaining = 1024 * 1024
            while remaining:
                wait = deadline - time.monotonic()
                if wait <= 0:
                    break
                self.connection.settimeout(wait)
                data = self.rfile.read1(min(remaining, 65536))
                if not data:
                    break
                remaining -= len(data)
        except OSError:
            # The peer may have closed as soon as it received the status.
            pass

    do_OPTIONS = do_PROPFIND = do_HEAD = do_GET = _serve
    do_PUT = do_MKCOL = do_MOVE = do_DELETE = _serve
    do_LOCK = do_UNLOCK = do_PROPPATCH = _serve


class LocalDrive(_Server):
    """A private capability for a native filesystem client, never an exported share."""

    def __init__(self, access, *, read_only=False):
        self.operation = RLock()
        self.locks = {}
        self.collection = _item()
        self.apple_client = sys.platform == "darwin"
        self.read_only = read_only
        self.single = _item(access.name, access.size) if read_only else None
        super().__init__(access)
        self.RequestHandlerClass = _DAV
        self.url = "http://" + self.host + self.root

    def start(self):
        self.thread = Thread(target=self.serve_forever, args=(0.05,), daemon=True)
        try:
            self.thread.start()
        except BaseException:
            self.server_close()
            raise
        return self

    def close(self):
        self.stop()
        with self.operation:
            self.locks.clear()
