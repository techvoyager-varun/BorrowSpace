"""Local filesystem client contract using ephemeral, disposable loopback views."""

import http.client
import socket
from contextlib import closing
from io import BytesIO
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest

from borrowspace.file_view import FileView
from borrowspace.pool.dav_store import DavStore
from borrowspace.pool.store import Pool
from borrowspace.wireless.dav import _DAV, LocalDrive


def request(server, method, name="", data=None, *, headers=None, root=None):
    prefix = server.root if root is None else root
    with closing(http.client.HTTPConnection(server.host, timeout=10)) as http_client:
        http_client.request(method, prefix + name, body=data, headers=headers or {})
        response = http_client.getresponse()
        return response.status, response.headers, response.read()


@pytest.fixture
def drive(tmp_path):
    with closing(Pool(tmp_path / "db.sqlite")) as pool:
        pool.add_drive(tmp_path, limit=32 * 1024**2)
        with closing(LocalDrive(DavStore(pool)).start()) as server:
            yield server


def test_directory_and_metadata(drive):
    assert drive.server_address[0] == "127.0.0.1"
    status, headers, _ = request(drive, "OPTIONS", root="/")
    assert status == 200 and headers["DAV"] == "1, 2" and headers["MS-Author-Via"] == "DAV"
    assert request(drive, "MKCOL", "Folder")[0] == 201
    assert request(drive, "PUT", "Folder/A%26B.txt", b"bytes")[0] == 201
    status, _, metadata = request(drive, "PROPFIND", "Folder/", headers={"Depth": "1"})
    assert status == 207
    assert b"A&amp;B.txt" in metadata
    assert [x.text for x in ElementTree.fromstring(metadata).iter("{DAV:}href")] == [
        drive.root + "Folder/",
        drive.root + "Folder/A%26B.txt",
    ]
    status, _, top = request(drive, "PROPFIND", root="/", headers={"Depth": "1"})
    assert status == 207 and drive.root.encode() not in top and b"Folder" not in top
    assert request(drive, "DELETE", "Folder")[0] == 409


def test_read_only_view_and_byte_ranges():
    calls = []

    def read(offset, n):
        calls.append((offset, n))
        return b"abcdef"[offset : offset + n]

    with closing(LocalDrive(FileView("a.pdf", 6, read), read_only=True).start()) as server:
        assert request(server, "PUT", "a.pdf", b"new")[0] == 403
        assert request(server, "DELETE", "a.pdf")[0] == 403
        assert request(server, "GET", "else.pdf")[0] == 404
        assert request(server, "GET", "a.pdf", headers={"Range": "bytes=10-"})[0] == 416
        assert request(server, "HEAD", "a.pdf")[0] == 200
        assert not calls
        status, h, body = request(server, "GET", "a.pdf", headers={"Range": "bytes=2-4"})
        assert (status, h["Content-Range"], body) == (206, "bytes 2-4/6", b"cde")
        assert h["Cache-Control"] == "no-store" and calls == [(2, 3)]


def test_apple_partial_cache_seek_never_returns_an_undersized_range():
    data = b"end with two real zeroes\0\0"
    view = FileView("a.txt", len(data), lambda off, n: data[off : off + n])
    with closing(LocalDrive(view, read_only=True).start()) as server:
        server.apple_client = True

        def get(span):
            return request(server, "GET", "a.txt", headers={"Range": "bytes=" + span})

        assert get(f"2-{len(data)}")[0] == 403
        assert get(f"{len(data)}-")[0] == 416
        assert get(f"2-{len(data) - 1}")[2] == data[2:]
        assert get("2-")[2] == data[2:]
        assert request(server, "GET", "a.txt")[2] == data
        server.apple_client = False
        assert get("2-999")[2] == data[2:]


def test_loopback_and_mount_scope(drive):
    for key, value in [
        ("Origin", "https://example.org"),
        ("Host", "other.example"),
        ("Sec-Fetch-Site", "cross-site"),
    ]:
        assert request(drive, "PUT", "file.txt", b"data", headers={key: value})[0] == 403
    assert request(drive, "PUT", "file.txt", b"data", root="/")[0] == 404
    assert not drive.access.children("")
    assert request(drive, "PUT", "file.txt", b"data")[0] == 201
    assert (
        request(drive, "MOVE", "file.txt", headers={"Destination": "https://example.org/other"})[0]
        == 403
    )
    assert request(drive, "GET", "file.txt")[2] == b"data"


def test_rejected_put_returns_status_before_body_and_releases_store(drive):
    with closing(http.client.HTTPConnection(drive.host, timeout=3)) as client:
        client.putrequest("PUT", drive.root + "unwanted.txt")
        client.putheader("Content-Length", "8000000")
        client.putheader("Origin", "https://example.org")
        client.endheaders()
        # Leave the request body unfinished, as a client waiting for a
        # response can do. Further storage operations must still succeed.
        with client.getresponse() as response:
            assert response.status == 403
            assert request(drive, "PUT", "wanted.txt", b"new")[0] == 201
    assert request(drive, "GET", "unwanted.txt")[0] == 404


def test_early_error_finishes_reply_before_bounded_discard():
    calls = []
    connection = SimpleNamespace(shutdown=calls.append, settimeout=calls.append)
    body = BytesIO(b"x" * (2 * 1024 * 1024))
    _DAV._finish_rejection(SimpleNamespace(connection=connection, rfile=body))
    assert calls[0] == socket.SHUT_WR
    assert all(0 < wait <= 0.25 for wait in calls[1:])
    assert 0 < body.tell() <= 1024 * 1024


def test_chunked_upload_and_failed_write_preserve_published_file(drive):
    chunks = iter([b"A" * 900000, b"B" * 400000])
    status, h, _ = request(drive, "PUT", "x.bin", chunks)
    assert status == 201
    original = h["ETag"]
    assert request(drive, "PUT", "x.bin", b"new", headers={"If-None-Match": "*"})[0] == 412
    assert request(drive, "PUT", "x.bin", b"new", headers={"If-Match": '"stale"'})[0] == 412
    # A connection ended after one complete block but before the closing chunk.
    with closing(http.client.HTTPConnection(drive.host, timeout=10)) as client:
        client.putrequest("PUT", drive.root + "x.bin")
        client.putheader("Transfer-Encoding", "chunked")
        client.endheaders()
        client.send(b"100000\r\n" + b"x" * 1048576 + b"\r\n2\r\nA")
        client.sock.shutdown(socket.SHUT_WR)
        response = client.getresponse()
        assert response.status == 400
    status, headers, data = request(drive, "GET", "x.bin")
    assert headers["ETag"] == original and data == b"A" * 900000 + b"B" * 400000
    assert not drive.access.pool.pending_cleanup()
    assert request(drive, "PUT", "x.bin", b"new", headers={"If-Match": original})[0] == 204
    assert (
        request(drive, "MOVE", "x.bin", headers={"Destination": drive.url + "after.bin"})[0] == 201
    )
    assert request(drive, "GET", "after.bin")[2] == b"new"
    assert request(drive, "DELETE", "after.bin")[0] == 204


def test_file_locks_and_unlock(drive):
    data = b'<D:lockinfo xmlns:D="DAV:"><D:lockscope><D:exclusive/></D:lockscope><D:locktype><D:write/></D:locktype></D:lockinfo>'
    assert request(drive, "PUT", "a.bin", b"old")[0] == 201
    status, h, _ = request(drive, "LOCK", "a.bin", data)
    assert status == 200
    token = h["Lock-Token"]
    assert request(drive, "PUT", "a.bin", b"skipped")[0] == 423
    with_lock = {"If": f"({token})"}
    assert request(drive, "PUT", "a.bin", b"ok", headers=with_lock)[0] == 204
    assert request(drive, "LOCK", "a.bin", headers=with_lock)[0] == 200
    assert request(drive, "UNLOCK", "a.bin", headers={"Lock-Token": token})[0] == 204
    assert request(drive, "GET", "a.bin")[2] == b"ok"
