"""Exercise real NTFS placeholders where available, with no existing sync roots."""

import ctypes as c
import errno
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack, closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from borrowspace import windows_file as win
from borrowspace import windows_worker
from borrowspace.file_view import FileView
from borrowspace.pool.blocks import BLOCK
from borrowspace.windows_file import WindowsFile

native = pytest.mark.skipif(
    not win.available(), reason="Needs Windows Cloud Files and local NTFS TEMP."
)


def test_sync_policy_layout_matches_cfapi_header():
    assert c.sizeof(win._Policies) == 24
    assert [getattr(win._Policies, key).offset for key, _ in win._Policies._fields_] == [
        0,
        4,
        6,
        8,
        10,
        12,
        16,
        20,
    ]


def test_temporary_file_preserves_disk_reserve_on_every_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(win.shutil, "disk_usage", lambda _: SimpleNamespace(free=win._RESERVE))
    with pytest.raises(OSError) as exc:
        win._space(tmp_path)
    assert exc.value.errno == errno.ENOSPC


def test_registration_failure_retries_interrupted_cleanup(monkeypatch):
    monkeypatch.setattr(win, "available", lambda: True)
    monkeypatch.setattr(win, "_libraries", lambda: (Mock(), Mock()))
    view = WindowsFile(FileView("secret.txt", 8, Mock()))
    monkeypatch.setattr(view, "_create", Mock(side_effect=OSError("secret")))
    monkeypatch.setattr(view, "_cleanup", Mock(side_effect=[OSError("secret"), None]))
    with pytest.raises(OSError) as exc:
        view.start()
    assert view._cleanup.call_count == 2 and exc.value.errno == errno.EIO
    assert "secret" not in str(exc.value)


def test_no_provider_off_windows_or_with_no_disk_space(monkeypatch):
    if sys.platform != "win32":
        assert not win.available()
    monkeypatch.setattr(win.shutil, "disk_usage", lambda _: SimpleNamespace(free=win._RESERVE))
    assert not win.available()
    view = WindowsFile(FileView("private.pdf", 0, Mock()))
    with pytest.raises(OSError) as error:
        view.start()
    assert view.path is None and not view.running
    assert "private" not in str(error.value)
    view.close()


def test_orphaned_worker_retries_only_verified_locks(monkeypatch):
    delay = Mock()
    monkeypatch.setattr(windows_worker, "time", SimpleNamespace(sleep=delay))
    view = Mock()
    view.close.side_effect = [win.ViewerBusy()] * 65 + [OSError(errno.EBUSY, "replacement")]
    with pytest.raises(OSError, match="replacement"):
        windows_worker._close_after_eof(view)
    assert delay.call_count == 65
    assert {call.args[0] for call in delay.call_args_list} == {1, 2, 4, 8, 10}


def test_worker_only_requests_retry_for_a_real_viewer_lock(tmp_path, monkeypatch):
    view = Mock()
    view.close.side_effect = [win.ViewerBusy(), OSError("changed"), OSError("changed")]
    monkeypatch.setattr(windows_worker, "WindowsFile", Mock(return_value=Mock(start=lambda: view)))
    channel = Mock()
    channel.wait_close.side_effect = [True, True]
    with pytest.raises(OSError, match="changed"):
        windows_worker.serve(tmp_path / "Borrow Space", channel, "one.txt", 6)
    assert [call.args[0] for call in channel.send.call_args_list] == [b"R", b"B"]


@pytest.mark.parametrize("problem", [None, "identity", "space", "short", "offline"])
def test_fetch_bounds_identity_disk_reserve_and_failure_status(monkeypatch, problem):
    free = SimpleNamespace(free=win._RESERVE + 4 * BLOCK)
    monkeypatch.setattr(win.shutil, "disk_usage", lambda _: free)
    calls, transfers = [], []
    offset = 2**35
    length = BLOCK + 123

    def read(pos, count):
        calls.append((pos, count))
        if problem == "space":
            free.free = win._RESERVE
        if problem == "offline":
            raise OSError("secret")
        return b"x" * (count - 1 if problem == "short" else count)

    def execute(operation, params):
        op = c.cast(operation, c.POINTER(win._Operation)).contents
        data = c.cast(params, c.POINTER(win._Transfer)).contents
        transfers.append((op.request, data.offset, data.length, data.status, bool(data.data)))
        return 0

    view = WindowsFile(FileView("private.pdf", offset + length, read))
    view._cloud = SimpleNamespace(CfExecute=execute)
    view.running = True
    token = c.create_string_buffer(b"wrong" if problem == "identity" else view._token)
    info = win._CallbackInfo(
        size=c.sizeof(win._CallbackInfo),
        length=offset + length,
        identity=c.addressof(token),
        identity_length=c.sizeof(token) - 1,
        request=42,
    )
    request = win._Fetch(offset=offset, length=length)
    view._callbacks[0].callback(c.byref(info), c.byref(request))
    if problem is None:
        assert calls == [(offset, BLOCK), (offset + BLOCK, 123)]
        assert transfers == [(42, offset, BLOCK, 0, True), (42, offset + BLOCK, 123, 0, True)]
    else:
        assert calls == ([] if problem == "identity" else [(offset, BLOCK)])
        assert transfers == [(42, offset, length, c.c_int32(win._FAILED).value, False)]


def _blank_pdf():
    """A single blank page with its cross-reference table several blocks from the header."""
    doc = io.BytesIO()
    doc.write(b"%PDF-1.4\n")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /Resources <<>> /MediaBox [0 0 612 792] >>",
    ]
    xref = b"xref\n0 4\n0000000000 65535 f \n"
    for index, obj in enumerate(objects, 1):
        xref += b"%010d 00000 n \n" % doc.tell()
        doc.write(b"%d 0 obj\n" % index + obj + b"\nendobj\n")
    doc.write(b"\n" * (BLOCK * 2))
    start = doc.tell()
    doc.write(xref + b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n%d\n" % start + b"%%EOF\n")
    return doc.getvalue()


@native
def test_read_only_pdf_can_retry_busy_close():
    pdf = _blank_pdf()
    reader = Mock(side_effect=lambda pos, length: pdf[pos : pos + length])
    bridge = FileView("Résumé #1.pdf", len(pdf), reader)
    with closing(WindowsFile(bridge).start()) as view:
        path = view.path / bridge.name
        assert view.running and list(view.path.iterdir()) == [path]
        assert path.stat().st_size == bridge.size
        assert path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
        reader.assert_not_called()
        with path.open("rb") as file:
            file.seek(-6, 2)
            assert file.read() == b"%%EOF\n"
            with pytest.raises(win.ViewerBusy) as error:
                view.close()
            assert error.value.errno == errno.EBUSY and view.running
            assert bridge.name not in str(error.value)
            file.seek(0)
            assert file.read() == pdf
        assert all(0 < call.args[1] <= BLOCK for call in reader.call_args_list)
        with pytest.raises(OSError):
            path.write_bytes(b"edited")
        view.close()
        assert not view.running and view not in win._CONNECTED
        assert not view.path.parent.exists()


@native
@pytest.mark.parametrize("size", [0, 12345])
def test_worker_supplied_directory_cleanup_never_hydrates_or_removes_parent(size):
    reader = Mock()
    with tempfile.TemporaryDirectory() as parent:
        root = Path(parent, "Borrow Space")
        bridge = FileView("file.txt", size, reader)
        with closing(WindowsFile(bridge, path=root).start()) as view:
            assert view.path == root
            if size == 0:
                assert (root / bridge.name).read_bytes() == b""
        reader.assert_not_called()
        assert list(root.parent.iterdir()) == []
        root.mkdir()
        with pytest.raises(OSError):
            WindowsFile(bridge, path=root).start()
        assert root.is_dir()


@native
def test_offline_read_fails_and_can_retry_without_zero_fill():
    online = False

    def read(offset, length):
        if not online:
            raise OSError("secret")
        return b"z" * length

    bridge = FileView("test.txt", 4321, read)
    with closing(WindowsFile(bridge).start()) as view:
        path = view.path / bridge.name
        with pytest.raises(OSError) as error:
            path.read_bytes()
        assert "secret" not in str(error.value)
        online = True
        assert path.read_bytes() == b"z" * bridge.size


@native
@pytest.mark.parametrize("change", ["unrelated", "replace", "modify"])
def test_cleanup_preserves_changed_or_unrelated_files(change):
    bridge = FileView("test.txt", 4, lambda *_: b"orig")
    with closing(WindowsFile(bridge).start()) as view:
        path = view.path / bridge.name
        assert path.read_bytes() == b"orig"
        if change == "unrelated":
            path = view.path / "other.txt"
        else:
            path.chmod(stat.S_IWRITE)
            if change == "replace":
                path.unlink()
        try:
            path.write_bytes(b"keep")
            with path.open("rb"), pytest.raises(OSError) as error:
                view.close()
            assert not isinstance(error.value, win.ViewerBusy)
            assert error.value.errno == errno.EBUSY and view.running
            assert path.read_bytes() == b"keep"
        finally:
            path.unlink(missing_ok=True)


@native
def test_orphaned_worker_removes_cache_after_viewer_exits(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="BorrowSpace-") as parent, ExitStack() as stack:
        root = Path(parent, "Borrow Space")
        channel = Mock()
        channel.read_range.side_effect = lambda start, count: b"x" * count
        channel.wait_close.side_effect = [True, False]

        def launch(status):
            if status == b"R":
                file = stack.enter_context((root / "sample.txt").open("rb"))
                assert file.read() == b"x" * 2048

        channel.send.side_effect = launch
        # Simulate an app losing its parent mid-session without changing the
        # test runner's working directory or waiting in wall-clock time.
        monkeypatch.setattr(windows_worker, "time", SimpleNamespace(sleep=lambda _: stack.close()))
        monkeypatch.setattr(windows_worker.os, "chdir", Mock())
        assert windows_worker.serve(root, channel, "sample.txt", 2048) == 0
        assert [call.args[0] for call in channel.send.call_args_list] == [b"R", b"B"]
        assert not root.parent.exists()


@native
def test_create_and_disconnect_failures_preserve_cleanup(monkeypatch):
    bridge = FileView("secret.txt", 8, Mock())
    cloud, _ = win._libraries()
    with monkeypatch.context() as patch:
        patch.setattr(cloud, "CfCreatePlaceholders", Mock(return_value=-1))
        view = WindowsFile(bridge)
        with pytest.raises(OSError) as error:
            view.start()
        assert "secret" not in str(error.value)
        assert not view.running and not view.path.parent.exists()
    with closing(WindowsFile(bridge).start()) as view:
        with monkeypatch.context() as patch:
            patch.setattr(cloud, "CfDisconnectSyncRoot", Mock(return_value=-1))
            with pytest.raises(OSError):
                view.close()
            assert view.running and view in win._CONNECTED
    assert not view.running and not view.path.parent.exists()
    bridge.read.assert_not_called()


@native
def test_7zip_selects_one_member_with_partial_local_allocation():
    executable = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "7-Zip" / "7z.exe"
    if not executable.is_file():
        if not (executable := shutil.which("7z.exe")):
            pytest.skip("Needs the 7-Zip CLI.")
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("one.txt", b"selected")
        archive.writestr("large.bin", b"x" * (32 * BLOCK))
    payload = buf.getvalue()
    reader = Mock(side_effect=lambda start, size: payload[start : start + size])
    bridge = FileView("Travel #1.zip", len(payload), reader)
    with closing(WindowsFile(bridge).start()) as view:
        path = view.path / bridge.name
        result = subprocess.check_output(
            [executable, "x", "-so", path, "one.txt"],
            timeout=25,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert result == b"selected"
        assert 0 < sum(call.args[1] for call in reader.call_args_list) < len(payload)
        assert any(call.args[0] > len(payload) // 2 for call in reader.call_args_list)
        assert 0 <= c.windll.kernel32.GetCompressedFileSizeW(str(path), None) < len(payload)
    assert not view.path.parent.exists()
