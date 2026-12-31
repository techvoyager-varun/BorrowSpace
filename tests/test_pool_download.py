"""Exercise the direct downloader with a private test CA and loopback-only fixtures."""

import io
import socket
import ssl
from datetime import UTC, datetime, timedelta
from itertools import takewhile
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Thread
from unittest.mock import Mock

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from borrowspace.pool import download as direct
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool

URL = "https://files.example/collection/file?ticket=private-value#local"
OK = b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\nexample"


def certificate(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "files.example")])
    hosts = [x509.DNSName("files.example"), x509.DNSName("cdn.example")]
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName(hosts), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    path = tmp_path / "fixture.pem"
    path.write_bytes(
        pem
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(b"local-test-key"),
        )
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(path, password=b"local-test-key")
    return tls, pem.decode()


def test_https_redirects_verify_hostname_and_never_forward_secrets(tmp_path, monkeypatch, capsys):
    server_tls, pem = certificate(tmp_path)
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "keylog"))
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    client_tls = direct._tls()
    assert client_tls.check_hostname and client_tls.verify_mode == ssl.CERT_REQUIRED
    client_tls.load_verify_locations(cadata=pem)
    monkeypatch.setattr(direct, "_tls", lambda: client_tls)
    requests = []
    responses = [
        b"HTTP/1.1 302 Found\r\nLocation: ../first\r\nSet-Cookie: token=private\r\n\r\n",
        b"HTTP/1.1 307 Redirect\r\nLocation: https://cdn.example/a%20b?q=%26\r\n\r\n",
        OK,
    ]

    class Origin(StreamRequestHandler):
        def handle(self):
            requests.append(b"".join(takewhile(lambda line: line != b"\r\n", self.rfile)))
            self.wfile.write(responses.pop(0))

    with ThreadingTCPServer(("127.0.0.1", 0), Origin) as server:
        server.socket = server_tls.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        monkeypatch.setattr(
            direct, "_public_socket", lambda *_: socket.create_connection(server.server_address, 3)
        )
        try:
            with direct.download(URL) as source:
                assert source.size == 7
                assert source.read(0) == b""
                assert source.read(3) == b"exa"
                assert source.read(20) == b"mple"
                assert source.read(1) == b""
            with pytest.raises(OSError, match="certificate"):
                with direct.download("https://wrong.example/file"):
                    pytest.fail("unexpected TLS success")
        finally:
            server.shutdown()
            thread.join(3)

    assert len(requests) == 3
    assert requests[0].startswith(b"GET /collection/file?ticket=private-value HTTP/1.1\r\n")
    assert requests[1].startswith(b"GET /first HTTP/1.1\r\n")
    assert requests[2].startswith(b"GET /a%20b?q=%26 HTTP/1.1\r\nHost: cdn.example\r\n")
    assert all(b"Accept-Encoding: identity" in r for r in requests)
    assert all(b"private" not in r and b"Referer:" not in r for r in requests[1:])
    assert not (tmp_path / "keylog").exists()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(
    "link",
    [
        "http://files.example/file",
        "https://name:private-value@files.example/file",
        "https://@files.example/",
        "https://files.example:65536/",
        "https://files.example:0/",
        "https://[invalid/",
        "https://files.example\\private-value",
        "https://files.example/\r\n",
        "https:relative",
        "file:///private-value",
    ],
)
def test_invalid_urls_and_redirects_before_connect(monkeypatch, link):
    monkeypatch.setattr(direct, "_request", lambda *_: pytest.fail("Unexpected request"))
    with pytest.raises(ValueError, match="public HTTPS"):
        with direct.download(link):
            pytest.fail("Invalid link accepted")
    with pytest.raises(ValueError, match="public HTTPS"):
        direct._link(link, URL)


def test_only_connect_to_the_public_address_already_checked(monkeypatch):
    sock = Mock()
    monkeypatch.setattr(socket, "socket", lambda *_: sock)
    results = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))
        for ip in ("127.0.0.1", "10.1.2.3", "169.254.1.1", "224.0.0.1", "::1", "fc00::1")
    ]
    resolver = Mock(return_value=results)
    monkeypatch.setattr(socket, "getaddrinfo", resolver)
    with pytest.raises(OSError, match="public"):
        direct._public_socket("files.example", 443)
    sock.connect.assert_not_called()
    results.append((socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)))
    assert direct._public_socket("files.example", 443) is sock
    assert resolver.call_count == 2
    sock.connect.assert_called_once_with(("93.184.216.34", 443))


def test_ipv4_fallback_when_ipv6_is_unavailable(monkeypatch):
    addresses = [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700:4700::1111", 443, 0, 0)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700:4700::1001", 443, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
    ]
    timeout, success = Mock(), Mock()
    timeout.connect.side_effect = TimeoutError
    monkeypatch.setattr(socket, "getaddrinfo", Mock(return_value=addresses))
    monkeypatch.setattr(socket, "socket", Mock(side_effect=[OSError, timeout, success]))
    assert direct._public_socket("files.example", 443) is success
    timeout.close.assert_called_once()
    success.connect.assert_called_once_with(("93.184.216.34", 443))


@pytest.fixture
def wire(monkeypatch):
    """Feed synthetic responses through the real HTTP parser without any network."""
    sockets = []

    def configure(raw):
        def connect(client):
            sock = Mock()
            sock.makefile.return_value = io.BytesIO(raw)
            sockets.append(sock)
            client.sock = sock

        monkeypatch.setattr(direct._Connection, "connect", connect)
        monkeypatch.setattr(direct, "_tls", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
        return sockets

    return configure


@pytest.mark.parametrize(
    "reply",
    [
        b"200 OK",
        b"200 OK\r\nContent-Length: 0",
        b"200 OK\r\nContent-Length: -1",
        b"200 OK\r\nContent-Length: 9223372036854775808",
        b"200 OK\r\nContent-Length: 7\r\nContent-Length: 7",
        b"200 OK\r\nContent-Length: 7\r\nTransfer-Encoding: chunked",
        b"200 OK\r\nContent-Length: 7\r\nContent-Encoding: gzip",
        b"200 OK\r\nContent-Length: 7\r\nContent-Range: bytes 0-6/10",
        b"206 Partial Content\r\nContent-Length: 7",
        b"404 private-value\r\nContent-Length: 7",
        b"302 Found\r\nLocation: http://files.example/private-value",
        b"302 Found\r\nLocation: https://other.example\r\nLocation: /private-value",
    ],
)
def test_reject_incompatible_responses_before_writing(wire, reply):
    sockets = wire(b"HTTP/1.1 " + reply + b"\r\n\r\nexample")
    with pytest.raises(ValueError) as caught:
        with direct.download(URL):
            pytest.fail("invalid response opened")
    assert "private-value" not in str(caught.value)
    assert sockets[0].makefile.return_value.closed


def test_redirect_limit_closes_every_response(wire):
    sockets = wire(b"HTTP/1.1 308 Redirect\r\nLocation: /again\r\n\r\n")
    with pytest.raises(ValueError, match="redirects"):
        with direct.download(URL):
            pytest.fail("redirect loop")
    assert len(sockets) == direct._MAX_REDIRECTS + 1
    assert all(s.makefile.return_value.closed for s in sockets)


def test_incomplete_stream_and_cancel_close_response(wire):
    sockets = wire(OK[:-1])
    with pytest.raises(OSError, match="entire file"):
        with direct.download(URL) as source:
            source.read(7)
    assert sockets[-1].makefile.return_value.closed
    with pytest.raises(OSError, match="user cancelled"):
        with direct.download(URL) as source:
            assert source.read(2) == b"ex"
            raise OSError("user cancelled")
    assert sockets[-1].makefile.return_value.closed


def test_large_reads_are_bounded_and_preserve_bytes(wire):
    block = bytes(range(256)) * (direct._MAX_READ // 256)
    size = len(block) + 13
    headers = f"HTTP/1.1 200 OK\r\nContent-Length: {size} \r\nContent-Encoding: Identity\r\n\r\n"
    wire(headers.encode() + block + block[:13])
    with direct.download(URL) as source:
        assert source.size == size
        assert source.read(size) == block
        assert source.read(size) == block[:13]
        assert source.read(size) == b""


def test_read_timeout_does_not_echo_private_details(wire, monkeypatch):
    sockets = wire(OK)
    with direct.download(URL) as source:
        stream = sockets[0].makefile.return_value
        monkeypatch.setattr(stream, "read", Mock(side_effect=TimeoutError("private-value")))
        with pytest.raises(OSError, match="entire file") as caught:
            source.read(2)
        assert "private-value" not in str(caught.value)
    assert stream.closed


def test_parser_error_does_not_echo_server_response(wire):
    wire(b"private-value\r\n")
    with pytest.raises(OSError, match="Cannot open") as caught:
        with direct.download(URL):
            pytest.fail("Invalid response opened")
    assert "private-value" not in str(caught.value)


def test_late_interruption_discards_staged_blocks_then_allows_retry(wire, tmp_path):
    root = tmp_path.resolve()
    pool = Pool(root / "library.sqlite")
    drive = pool.add_drive(root)
    payload = b"abcdefgh" * (4 * BLOCK // 8) + b"final"
    header = f"HTTP/1.1 200 OK\r\nContent-Length: {len(payload)}\r\n\r\n".encode()
    wire(header + payload[:-1])
    progress = []
    with pytest.raises(OSError, match="entire file"):
        pool.download(URL, "movie.mp4", tick=lambda done, total: progress.append(done))
    assert progress[-1] == 4 * BLOCK
    assert pool.items() == [] and pool.pending_cleanup() == 0
    assert not list(drive.root.glob("*.bsc"))

    wire(header + payload)
    item = pool.download(URL, "movie.mp4")
    assert pool.read(item, 4 * BLOCK - 3, 8) == payload[-8:]
    assert b"private-value" not in pool.path.read_bytes()
    assert not (root / item.name).exists()
