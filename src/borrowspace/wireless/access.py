"""A short-lived, read-only loopback URL for one seekable file."""

import re
import secrets
import socket
from collections.abc import Callable
from email.utils import formatdate
from html import escape
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer
from threading import Lock, Thread
from time import monotonic
from urllib.parse import quote, unquote

_CHUNK = 1024 * 1024
_CLIENTS = 6
_TIMEOUT = 30
_INLINE = {
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
    "ogv": "video/ogg",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "avif": "image/avif",
    "bmp": "image/bmp",
    "txt": "text/plain; charset=utf-8",
    "log": "text/plain; charset=utf-8",
    "pdf": "application/pdf",
}


def _range(value: str, size: int) -> tuple[int, int]:
    """Return a half-open interval for a single HTTP byte range."""
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", value, re.IGNORECASE)
    if not match:
        raise ValueError
    first, last = match.groups()
    if first:
        start = int(first)
        stop = min(int(last) + 1, size) if last else size
    else:
        start, stop = max(0, size - int(last)), size
    if start >= stop:
        raise ValueError
    return start, stop


def _disconnect(client: socket.socket) -> None:
    try:
        client.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    client.close()


class _Server(ThreadingTCPServer):
    # TCPServer binds the numeric address directly without a hostname lookup.
    daemon_threads = True
    request_queue_size = _CLIENTS

    def __init__(self, access):
        self.access = access
        self.lock = Lock()
        self.clients: dict[socket.socket, float] = {}
        self.stopped = False
        self.root = f"/{secrets.token_urlsafe(32)}/"
        self.modified = formatdate(usegmt=True)
        super().__init__(("127.0.0.1", 0), _Handler)
        self.host = f"127.0.0.1:{self.server_address[1]}"

    def process_request(self, request, client_address):
        with self.lock:
            if self.stopped or len(self.clients) >= _CLIENTS:
                _disconnect(request)
                return
            request.settimeout(_TIMEOUT)
            self.clients[request] = monotonic() + _TIMEOUT
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        with self.lock:
            self.clients.pop(request, None)
        super().shutdown_request(request)

    def handle_error(self, request, client_address):
        # Tracebacks can include a private URL or a remote file name.
        pass

    def service_actions(self):
        # Socket timeouts alone cannot close a client waiting on a stalled reader.
        with self.lock:
            now = monotonic()
            for client, deadline in self.clients.items():
                if 0 < deadline <= now:
                    # A buffered reader may keep the descriptor open after shutdown.
                    self.clients[client] = 0
                    _disconnect(client)

    def active(self, client):
        with self.lock:
            now = monotonic()
            if self.stopped or self.clients.get(client, 0) <= now:
                return False
            self.clients[client] = now + _TIMEOUT
            return True

    def stop(self):
        with self.lock:
            self.stopped = True
            for client in self.clients:
                _disconnect(client)
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def log_message(self, *args):
        pass

    def _headers(self, status, length, **headers):
        self.send_response_only(status)
        self.send_header("Date", self.date_time_string())
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'none'; img-src 'self'; media-src 'self'",
        )
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()

    def send_error(self, code, message=None, explain=None):
        # Do not echo the request, the access token or backend errors.
        if code == 501:
            self._headers(405, 0, Allow="GET, HEAD")
        else:
            self._headers(code, 0)

    def _local_request(self):
        origin = f"http://{self.server.host}"
        return (
            self.headers.get_all("Host") == [self.server.host]
            and self.headers.get_all("Origin", []) in ([], [origin])
            and self.headers.get_all("Sec-Fetch-Site", []) in ([], ["none"], ["same-origin"])
            and all(ref.startswith(origin + "/") for ref in self.headers.get_all("Referer", []))
        )

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._local_request():
            return self.send_error(403)
        server = self.server
        file = server.access
        # BaseHTTPRequestHandler normalizes leading double slashes. Accept only
        # the original scoped path, without queries, fragments or extra segments.
        if self.requestline.split()[1] != self.path or not self.path.startswith(server.root):
            return self.send_error(404)
        tail = self.path[len(server.root) :]
        if not tail:
            body = f'<!doctype html><a href="{file.encoded}">{escape(file.name)}</a>'.encode()
            self._headers(200, len(body), **{"Content-Type": "text/html; charset=utf-8"})
            if self.command == "GET":
                self.wfile.write(body)
            return
        if "?" in tail or "#" in tail or unquote(tail) != file.name:
            return self.send_error(404)

        size = file.size
        start, stop = 0, size
        headers = {"Accept-Ranges": "bytes", "Last-Modified": server.modified}
        ranges = self.headers.get_all("Range", [])
        if ranges:
            try:
                (value,) = ranges
                start, stop = _range(value, size)
            except ValueError:
                headers["Content-Range"] = f"bytes */{size}"
                return self._headers(416, 0, **headers)
            headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
        mime = _INLINE.get(file.name.rpartition(".")[2].lower()) if "." in file.name else None
        mode = "inline" if mime else "attachment"
        headers["Content-Type"] = mime or "application/octet-stream"
        headers["Content-Disposition"] = f"{mode}; filename*=UTF-8''{file.encoded}"
        status = 206 if ranges else 200
        if self.command == "HEAD" or start == stop:
            return self._headers(status, stop - start, **headers)

        # Read the first chunk before announcing success. A later error ends the
        # connection early so the client receives an incomplete response.
        offset = start
        while offset < stop and server.active(self.connection):
            # A seek can land just before a virtual-drive block boundary.
            # Send verified bytes and renew the timeout before waiting for
            # the next block, which may need a different host to reconnect.
            count = min(_CHUNK - offset % _CHUNK, stop - offset)
            try:
                chunk = file.read(offset, count)
                if not isinstance(chunk, bytes) or len(chunk) != count:
                    raise OSError
            except Exception:
                if offset == start:
                    self.send_error(502)
                return
            if not server.active(self.connection):
                return
            if offset == start:
                self._headers(status, stop - start, **headers)
            self.wfile.write(chunk)
            offset += count


class Access:
    """Expose exactly one file until close(). Reads must return the requested bytes.

    The transport must bound its own I/O and support concurrent reads. Closing
    the bridge disconnects clients immediately and prevents further chunks.
    """

    def __init__(self, name: str, size: int, read: Callable[[int, int], bytes]):
        if (
            not isinstance(name, str)
            or not name
            or name in {".", ".."}
            or name.endswith((" ", "."))
            or re.search(r'[\x00-\x1f\x7f/\\:*?"<>|\u202a-\u202e\u2066-\u2069]', name)
            or re.fullmatch(
                r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0].rstrip(), re.I
            )
            or len(name.encode()) > 255
        ):
            raise ValueError("Expected a single portable file name.")
        if type(size) is not int or not 0 <= size < 2**63:
            raise ValueError("Invalid file size.")
        self.name = name
        self.encoded = quote(name, safe="")
        self.size = size
        self.read = read
        self._server = None
        self._lock = Lock()

    def start(self) -> "Access":
        with self._lock:
            if self._server is None:
                server = _Server(self)
                self.root_url = f"http://{server.host}{server.root}"
                self.url = self.root_url + self.encoded
                try:
                    Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
                except RuntimeError:
                    server.server_close()
                    raise
                self._server = server
        return self

    def close(self) -> None:
        with self._lock:
            if self._server is not None:
                self._server.stop()
                self._server = None
