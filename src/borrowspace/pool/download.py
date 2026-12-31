"""A user-requested HTTPS stream. No proxy, cookies, staging file or redirect history."""

import hashlib
import ipaddress
import re
import socket
import ssl
import sys
from contextlib import ExitStack, closing, contextmanager
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from pathlib import Path
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit

_TIMEOUT = 15
_MAX_REDIRECTS = 5
_MAX_READ = 4 * 1024**2
_BAD_LINK = "Use a public HTTPS file link without a username or password."
_INTERRUPTED = "The download stopped before the entire file arrived. Check the link and try again."


class ResumeUnavailable(ValueError):
    """A message safe to show without revealing any private URL or response details."""


def _public_socket(host: str, port: int) -> socket.socket:
    """Use the checked numeric address without a second hostname lookup."""
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    deadline = monotonic() + _TIMEOUT
    for index, (family, kind, proto, _, address) in enumerate(addresses):
        ip = ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            continue
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        try:
            sock = socket.socket(family, kind, proto)
        except OSError:
            continue
        try:
            # Leave time to fall back to IPv4 when a network advertises unreachable IPv6.
            sock.settimeout(min(3, remaining) if index + 1 < len(addresses) else remaining)
            sock.connect(address)
            sock.settimeout(_TIMEOUT)
            return sock
        except OSError:
            sock.close()
    raise OSError("Cannot connect to a public download server.")


class _Connection(HTTPSConnection):
    def connect(self):
        # TLS and the Host header still use the original hostname, including on redirects.
        with _public_socket(self.host, self.port) as raw:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _tls() -> ssl.SSLContext:
    # PROTOCOL_TLS_CLIENT requires a trusted certificate and checks the server name.
    # Construct explicitly so SSLKEYLOGFILE cannot opt this app into writing session keys.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    # A bundled Python.org interpreter may have no working OpenSSL certificate symlink.
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    context.set_alpn_protocols(["http/1.1"])
    return context


def _link(value: str, base: str = "") -> str:
    """Validate even relative redirect values before the parser normalizes them."""
    try:
        if (
            not isinstance(value, str)
            or not 0 < len(value) <= 16_384
            or not value.isprintable()
            or "\\" in value
            or any(char.isspace() for char in value)
        ):
            raise ValueError
        parsed = urlsplit(value)
        if parsed.scheme and (parsed.scheme != "https" or not parsed.netloc):
            raise ValueError
        link = urljoin(base, value) if base else value
        parsed = urlsplit(link)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or "%" in parsed.netloc
            or parsed.port == 0
            or parsed.netloc.endswith(":")
            or len(link) > 16_384
        ):
            raise ValueError
        return link
    except ValueError:
        raise ValueError(_BAD_LINK) from None


def _request(stack: ExitStack, link: str, *, resume=None) -> HTTPResponse:
    try:
        parts = urlsplit(link)
        host = parts.hostname.encode("idna").decode("ascii")
        target = quote(parts.path or "/", safe="/%:@!$&'()*+,;=")
        if parts.query:
            target += "?" + quote(parts.query, safe="/%?:@!$&'()*+,;=")
        client = _Connection(host, parts.port or 443, context=_tls(), timeout=_TIMEOUT)
        stack.enter_context(closing(client))
        headers = {"Accept-Encoding": "identity", "Connection": "close"}
        if resume is not None:
            offset, validator = resume
            headers.update({"Range": f"bytes={offset}-", "If-Range": validator})
        client.request("GET", target, headers=headers)
        return stack.enter_context(client.getresponse())
    except ssl.SSLCertVerificationError:
        raise OSError("Cannot verify the download server’s certificate.") from None
    except (OSError, ValueError, HTTPException, OverflowError):
        # HTTP parser errors and signed URL query strings can contain private information.
        raise OSError("Cannot open the file. Check the HTTPS link and connection.") from None


class _Source:
    def __init__(self, response: HTTPResponse, link: str, *, offset=0, total=None):
        headers = response.headers
        if offset:
            ranges = headers.get_all("Content-Range", [])
            if response.status != 206 or ranges != [f"bytes {offset}-{total - 1}/{total}"]:
                raise ResumeUnavailable("The download changed or the server refused to resume it.")
        elif response.status != 200 or "Content-Range" in headers:
            raise ValueError("The server did not offer a complete file. Check the direct link.")
        lengths = [value.strip(" \t") for value in headers.get_all("Content-Length", [])]
        if (
            len(lengths) != 1
            or not re.fullmatch("[0-9]{1,19}", lengths[0])
            or not 0 < int(lengths[0]) < 2**63
            or "Transfer-Encoding" in headers
        ):
            raise ValueError("The server must provide a single, positive file size.")
        encodings = headers.get_all("Content-Encoding", [])
        if encodings and (len(encodings) != 1 or encodings[0].strip(" \t").lower() != "identity"):
            raise ValueError("The server must send the file without content encoding.")
        self._remaining = int(lengths[0])
        self.size = self._remaining + offset
        if offset and self.size != total:
            raise ResumeUnavailable("The server returned a different file size.")
        self._link = link
        self._response = response

    def _validator(self):
        values = self._response.headers.get_all("ETag", [])
        if len(values) != 1 or not re.fullmatch(r'"[!#-~]{1,1024}"', values[0]):
            raise ResumeUnavailable(
                "This server does not provide a strong version tag. "
                "Use Download in Files for a one-time transfer."
            )
        return values[0]

    def identity(self):
        # Validators are scoped to the resource. Never persist the URL or the raw tag.
        resource = self._link.partition("#")[0]
        return hashlib.sha256((resource + "\n" + self._validator()).encode()).digest()

    @contextmanager
    def remaining(self, offset):
        """Issue a conditional range request only to the just-verified final URL."""
        if not 0 <= offset < self.size:
            raise ValueError("Invalid download position.")
        if not offset:
            yield self
            return
        # The caller supplied the link anew. Get the current validator over HTTPS
        # and close the full response before requesting just the remaining bytes.
        tag = self._validator()
        self._response.close()
        with ExitStack() as stack:
            reply = _request(stack, self._link, resume=(offset, tag))
            source = _Source(reply, self._link, offset=offset, total=self.size)
            if source._validator() != tag:
                raise ResumeUnavailable("The download changed. Keep the original transfer paused.")
            yield source

    def read(self, n: int) -> bytes:
        """Read at most one block, rejecting a short body before it can be published."""
        if not isinstance(n, int) or n < 0:
            raise ValueError("Provide a non-negative byte count.")
        count = min(n, self._remaining, _MAX_READ)
        if not count:
            return b""
        try:
            block = self._response.read(count)
        except (OSError, ValueError, HTTPException):
            raise OSError(_INTERRUPTED) from None
        if len(block) != count:
            raise OSError(_INTERRUPTED)
        self._remaining -= len(block)
        return block


@contextmanager
def download(url: str):
    """Yield a known-size, sequential source and close every response, including redirects."""
    link = _link(url)
    for hop in range(_MAX_REDIRECTS + 1):
        with ExitStack() as stack:
            response = _request(stack, link)
            if response.status in (301, 302, 303, 307, 308):
                locations = response.headers.get_all("Location", [])
                if len(locations) != 1 or hop == _MAX_REDIRECTS:
                    raise ValueError("Cannot follow the redirects. Try a direct HTTPS file link.")
                link = _link(locations[0], link)
                continue
            yield _Source(response, link)
            return
