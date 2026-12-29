"""Exercise a generated single-file stream exclusively through numeric IPv4 loopback."""

from contextlib import closing
from email.utils import parsedate_to_datetime
from http.client import HTTPConnection, IncompleteRead, RemoteDisconnected
from threading import Event
from urllib.parse import quote, urlsplit

import pytest

from borrowspace.wireless import access
from borrowspace.wireless.access import Access

MIB = 1024**2
SIZE = 9 * 1024**4 + 713


def connection(url):
    address = urlsplit(url)
    assert address.scheme == "http" and address.hostname == "127.0.0.1" and address.port
    # No proxy, redirects or hostname resolution outside the loopback address.
    return HTTPConnection("127.0.0.1", address.port, timeout=3)


def request(url, method="GET", **headers):
    with closing(connection(url)) as client:
        client.request(method, urlsplit(url).path, headers=headers)
        with client.getresponse() as response:
            return response.status, response.headers, response.read()


@pytest.fixture
def video():
    reads = []

    def read(offset, count):
        reads.append((offset, count))
        assert 0 <= offset < offset + count <= SIZE and count <= MIB
        return bytes([offset % 251]) * count

    with closing(Access("Movie & 'café' #1.mp4", SIZE, read).start()) as bridge:
        yield bridge, reads


def test_large_media_seeks_read_only_requested_bytes(video):
    bridge, reads = video
    middle = SIZE // 2
    for span, start, count in [
        ("0-0", 0, 1),
        ("0-1023", 0, 1024),
        (f"{middle}-{middle + 10}", middle, 11),
        (f"{SIZE - 8}-", SIZE - 8, 8),
        (f"{SIZE - 3}-{SIZE + 90}", SIZE - 3, 3),
        ("-100", SIZE - 100, 100),
    ]:
        reads.clear()
        status, headers, body = request(bridge.url, Range=f"bytes={span}")
        assert status == 206
        assert headers["Content-Length"] == str(count)
        assert headers["Content-Range"] == f"bytes {start}-{start + count - 1}/{SIZE}"
        assert reads == [(start, count)]
        assert body == bytes([start % 251]) * count


def test_head_and_rclone_listing_are_metadata_only(video):
    bridge, reads = video
    assert bridge.root_url.endswith("/")
    name = quote(bridge.name, safe="")
    assert bridge.url == bridge.root_url + name
    status, headers, body = request(bridge.root_url)
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    assert body.count(b"<a ") == 1 and f'href="{name}"' in body.decode()
    assert "Movie &amp; &#x27;café&#x27; #1.mp4" in body.decode()
    assert urlsplit(bridge.root_url).path.encode() not in body
    assert request(bridge.root_url, "HEAD")[2] == b""
    status, headers, body = request(bridge.url, "HEAD")
    assert status == 200 and body == b""
    assert headers["Content-Length"] == str(SIZE)
    assert headers["Accept-Ranges"] == "bytes"
    assert parsedate_to_datetime(headers["Last-Modified"])
    assert headers["Content-Type"] == "video/mp4"
    assert headers["Content-Disposition"] == f"inline; filename*=UTF-8''{name}"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert headers["Cache-Control"] == "no-store"
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    status, headers, body = request(bridge.url, "HEAD", Range="bytes=6-12")
    assert status == 206 and headers["Content-Length"] == "7" and body == b""
    assert not reads


def test_unsatisfiable_or_multipart_ranges_never_read(video):
    bridge, reads = video
    for invalid in ("bytes=-0", "bytes=-", "bytes=9-2", f"bytes={SIZE}-", "bytes=0-5,7-9", "bad"):
        status, headers, body = request(bridge.url, Range=invalid)
        assert status == 416 and body == b""
        assert headers["Content-Range"] == f"bytes */{SIZE}"
    assert not reads


def test_large_read_chunks_and_no_file_cache():
    reads = []
    data = bytes(range(256)) * 8193

    def read(offset, count):
        reads.append((offset, count))
        return data[offset : offset + count]

    with closing(Access("test.mp3", len(data), read).start()) as bridge:
        status, _, body = request(bridge.url)
        assert status == 200 and body == data
        assert reads == [(0, MIB), (MIB, MIB), (2 * MIB, 256)]
        assert request(bridge.url, Range="bytes=2-6")[2] == data[2:7]
        assert reads[-1] == (2, 5)


@pytest.mark.parametrize("ext", ["html", "svg", "js", "xml", "exe", "unknown"])
def test_untrusted_types_are_downloads(ext):
    data = b"<html>generated example</html>"
    with closing(Access(f"demo.{ext}", len(data), lambda *_: data).start()) as bridge:
        status, headers, body = request(bridge.url, Range="bytes=-100")
        assert status == 206 and body == data
        assert headers["Content-Type"] == "application/octet-stream"
        assert headers["Content-Disposition"].startswith("attachment;")
        assert headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("ext", ["PDF", "txt", "jpg", "png", "webm", "wav"])
def test_empty_inline_files_need_no_read(ext):
    with closing(
        Access(f"test.{ext}", 0, lambda *_: pytest.fail("unexpected read")).start()
    ) as bridge:
        status, headers, body = request(bridge.url)
        assert status == 200 and body == b""
        assert headers["Content-Disposition"].startswith("inline;")
        assert request(bridge.url, Range="bytes=0-")[0] == 416


@pytest.mark.parametrize("name", ["", ".", "..", "../foo", "a/b", r"a\b", "X:bar", "a\nb", "NUL"])
def test_only_portable_file_names(name):
    with pytest.raises(ValueError):
        Access(name, 0, lambda *_: b"")


def test_only_current_scoped_resource_and_local_requests(video, capsys):
    bridge, reads = video
    root = bridge.root_url
    with closing(Access(bridge.name, 0, lambda *_: b"").start()) as other:
        assert urlsplit(root).path != urlsplit(other.root_url).path
        base = root.removesuffix(urlsplit(root).path)
        for url in (
            base + "/",
            base + urlsplit(other.url).path,
            root + "other",
            root + "../",
            root + "%2e%2e/",
        ):
            status, _, body = request(url)
            assert status == 404 and not body
    for headers in (
        {"Host": "localhost"},
        {"Host": "127.0.0.1"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:1"},
        {"Referer": "http://127.0.0.1:1/"},
    ):
        assert request(bridge.url, **headers)[0] == 403
    for method in ("POST", "PUT", "DELETE", "OPTIONS"):
        status, headers, body = request(bridge.url, method)
        assert status == 405 and not body and headers["Allow"] == "GET, HEAD"
    assert not reads
    assert capsys.readouterr() == ("", "")


def test_reader_errors_do_not_leak_or_succeed(capsys):
    def read(offset, count):
        if offset:
            raise OSError("private failure detail")
        return bytes(count)

    with closing(Access("a.txt", MIB + 1, read).start()) as bridge:
        status, _, body = request(bridge.url, Range="bytes=1-5")
        assert status == 502 and not body
        with pytest.raises(IncompleteRead):
            request(bridge.url)
    with closing(Access("a.txt", 5, lambda *_: b"bad").start()) as bridge:
        assert request(bridge.url)[0] == 502
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("stop", [True, False], ids=["close", "timeout"])
def test_bounded_clients_and_disconnection_during_read(monkeypatch, stop):
    monkeypatch.setattr(access, "_CLIENTS", 1)
    if not stop:
        monkeypatch.setattr(access, "_TIMEOUT", 0.4)
    entered, release, finished = Event(), Event(), Event()
    reads = []

    def read(offset, count):
        reads.append((offset, count))
        entered.set()
        release.wait(4)
        finished.set()
        return bytes(count)

    bridge = Access("movie.mp4", SIZE, read).start()
    try:
        with closing(connection(bridge.url)) as client:
            client.request("GET", urlsplit(bridge.url).path)
            assert entered.wait(2)
            with pytest.raises((ConnectionError, RemoteDisconnected)):
                request(bridge.url, "HEAD")
            if stop:
                bridge.close()
            with pytest.raises((ConnectionError, RemoteDisconnected)):
                client.getresponse()
    finally:
        release.set()
        bridge.close()
    assert finished.wait(2)
    assert reads == [(0, MIB)]
    with pytest.raises(ConnectionError):
        request(bridge.url, "HEAD")
