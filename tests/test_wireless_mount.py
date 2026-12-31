"""Exercise shared one-file backend selection and real mounted reads over loopback TLS."""

import os
import random
from contextlib import ExitStack, closing
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from borrowspace import open_with
from borrowspace.open_with import FileMethod
from borrowspace.wireless.access import Access


@pytest.mark.parametrize(
    ("platform", "driver", "windows", "expected"),
    [
        ("win32", True, True, FileMethod.DRIVER),
        ("win32", False, True, FileMethod.WINDOWS),
        ("win32", False, False, FileMethod.WEBDAV),
        ("darwin", True, False, FileMethod.DRIVER),
        ("darwin", False, False, FileMethod.WEBDAV),
        ("linux", True, False, FileMethod.DRIVER),
        ("linux", False, False, None),
    ],
)
def test_folder_and_viewer_share_one_read_only_backend(
    platform, driver, windows, expected, monkeypatch
):
    monkeypatch.setattr(open_with, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(open_with, "_driver_detected", lambda: driver)
    monkeypatch.setattr(open_with, "_windows_available", lambda: windows)
    panel = Mock()
    confirm = Mock(return_value=True)
    assert open_with.file_method() is expected
    assert open_with.folder_method(panel, confirm) is expected
    if expected and expected.notice:
        confirm.assert_called_once_with(panel, "Open a read-only folder?", expected.notice)
        confirm.return_value = False
        assert open_with.folder_method(panel, confirm) is None
    else:
        confirm.assert_not_called()
    assert panel.parent().warn.call_count == (expected is None)


@pytest.mark.parametrize("method", list(FileMethod))
def test_only_the_selected_backend_starts_and_no_browser_url_is_created(method, monkeypatch):
    from borrowspace import native_access

    constructors = {
        FileMethod.DRIVER: Mock(),
        FileMethod.WINDOWS: Mock(),
        FileMethod.WEBDAV: Mock(),
    }
    monkeypatch.setattr(open_with, "FileMount", constructors[FileMethod.DRIVER])
    monkeypatch.setattr(open_with, "WindowsView", constructors[FileMethod.WINDOWS])
    monkeypatch.setattr(native_access, "NativeFileMount", constructors[FileMethod.WEBDAV])
    access = Access("Report.pdf", 1, lambda offset, size: b"A")
    assert method.mount(access) is constructors[method].return_value.start.return_value
    assert access._server is None
    constructors[method].assert_called_once_with(access)
    for other in FileMethod:
        if other != method:
            constructors[other].assert_not_called()


@pytest.mark.skipif(
    os.environ.get("BORROWSPACE_TEST_MOUNT") != "1",
    reason="Set BORROWSPACE_TEST_MOUNT=1 to test a real read-only folder.",
)
def test_real_mount_seeks_over_loopback_tls_and_disconnects(tmp_path, monkeypatch):
    from borrowspace.wireless.library import Library, Reader
    from borrowspace.wireless.peer import Host, Peer

    host_folder = tmp_path / "host"
    host_folder.mkdir()
    original = tmp_path / "Generated & shared #1.bin"
    mib = 1024**2
    rng = random.Random(123)
    with original.open("xb") as output:
        for _ in range(48):
            output.write(rng.randbytes(mib))
        output.write(rng.randbytes(173))

    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(host_folder, "127.0.0.1", loopback=True).start()))
        peer = stack.enter_context(closing(Peer.connect(host.invite, loopback=True)))
        assert peer._sock.version() == "TLSv1.3"
        item = Library(tmp_path / "library.sqlite").store(peer, original)
        reads = []
        read = peer.read

        def observe(oid, offset, length):
            reads.append(length)
            return read(oid, offset, length)

        monkeypatch.setattr(peer, "read", observe)
        reader = stack.enter_context(closing(Reader(peer, item)))
        bridge = stack.enter_context(closing(Access(item.name, item.size, reader.read)))
        method = open_with.file_method()
        drive = stack.enter_context(closing(method.mount(bridge)))
        assert drive.running and bridge._server is None
        mounted = drive.path / original.name
        assert list(drive.path.iterdir()) == [mounted]
        assert mounted.stat().st_size == original.stat().st_size
        with mounted.open("rb") as view, original.open("rb") as expected:
            for offset in (0, 19 * mib - 31, item.size - 4096, 5 * mib + 17):
                view.seek(offset)
                expected.seek(offset)
                assert view.read(4096) == expected.read(4096)
        assert sum(reads) > 0
        if method is FileMethod.DRIVER:
            assert sum(reads) < item.size
            with pytest.raises(OSError):
                (drive.path / "write-test.txt").write_bytes(b"must be read-only")
        with pytest.raises(OSError):
            mounted.write_bytes(b"must be read-only")

        # Simulate a user disconnect while the folder is still mounted.
        peer.close()
        assert peer.closed

    assert not drive.running and not drive.path.exists()
    if method is FileMethod.DRIVER:
        assert not drive.path.parent.exists()
    assert reader.closed and not reader.cache


@pytest.mark.skipif(
    os.environ.get("BORROWSPACE_TEST_MOUNT") != "1",
    reason="Set BORROWSPACE_TEST_MOUNT=1 to test a real read-only folder.",
)
def test_read_only_folder_for_one_mixed_virtual_file(tmp_path):
    from borrowspace.pool.blocks import BLOCK, OVERHEAD
    from borrowspace.pool.store import Pool
    from borrowspace.wireless.peer import Host, PoolPeer

    root = tmp_path.resolve()
    pool = Pool(root / "index.sqlite")
    pool.add_drive(root, limit=BLOCK + OVERHEAD)
    data = os.urandom(3 * BLOCK + 27)
    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(root, "127.0.0.1", loopback=True).start()))
        peer = stack.enter_context(closing(PoolPeer.connect(host.invite, loopback=True)))
        pool.add_wireless(peer)
        item = pool.write(pool.create("First trip #1.mp4"), 0, data)
        assert item.drives == 2
        reader = stack.enter_context(closing(pool.reader(item)))
        bridge = stack.enter_context(closing(Access(item.name, item.size, reader.read)))
        folder = stack.enter_context(closing(open_with.file_method().mount(bridge)))
        assert bridge._server is None
        with (folder.path / item.name).open("rb") as file:
            for offset in (item.size - 128, BLOCK - 51, 0, 2 * BLOCK):
                file.seek(offset)
                assert file.read(128) == data[offset : offset + 128]
        with pytest.raises(OSError):
            (folder.path / item.name).write_bytes(b"read only")
        pool.verify(item)
    assert not folder.path.exists() and not reader.cache
