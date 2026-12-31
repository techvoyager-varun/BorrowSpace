"""Windows viewer discovery, file association rules and one-item handoff."""

import ctypes
import os
import sys
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

from borrowspace import viewers_windows as viewers


@pytest.mark.parametrize(
    "name", ["setup.EXE", "redirect.url", "link.lnk", "malformed.txt ", "README"]
)
def test_no_shell_dispatch_for_programs_shortcuts_or_untyped_files(monkeypatch, tmp_path, name):
    lookup = Mock()
    monkeypatch.setattr(viewers, "_registered", lookup)
    assert viewers.handlers(name) == []
    assert viewers.default_handler(name) is None
    with pytest.raises(OSError):
        viewers.launch("app", tmp_path / name)
    lookup.assert_not_called()


def test_script_associations_offer_editors_without_defaulting_to_execution():
    assert viewers._viewer(".py", r"C:\Apps\Code.EXE")
    assert not viewers._viewer(".py", r"C:\Apps\py.exe")
    assert not viewers._viewer(".js", r"C:\Windows\System32\wscript.exe")
    assert not viewers._viewer(".txt", r"C:\Windows\System32\cmd.exe")
    assert not viewers._viewer(".unknown", "%1")
    assert viewers.default_handler("read.py") is None


@pytest.mark.parametrize(
    "executable, friendly, expected",
    [
        (r"C:\Apps\Reader.EXE", "", r"C:\Apps\reader.exe"),
        ("", "Media Player", "Media Player"),
        ("", "Duplicate", None),
        (r"C:\Old\reader.exe", "Reader", None),
    ],
)
def test_default_must_match_an_installed_viewer(monkeypatch, executable, friendly, expected):
    apps = {
        r"C:\Apps\reader.exe": ("Reader", 1),
        "Media Player": ("Media Player", 2),
        "first": ("Duplicate", 3),
        "second": ("Duplicate", 4),
    }
    lookup = Mock(return_value=nullcontext(apps))
    monkeypatch.setattr(viewers, "_registered", lookup)
    monkeypatch.setattr(
        viewers, "_association", lambda ext, field: {2: executable, 4: friendly}[field]
    )
    assert viewers.default_handler("reports/private.MP4") == expected
    lookup.assert_called_once_with(".mp4")


def test_dispatch_never_treats_saved_handler_as_a_command(monkeypatch, tmp_path):
    path = tmp_path / "Bookings & tickets.pdf"
    path.touch()
    registered = {"PDF reader": ("Reader", 123)}
    launch = Mock()
    monkeypatch.setattr(viewers, "_registered", lambda ext: nullcontext(registered))
    monkeypatch.setattr(viewers, "_open", launch)
    for invalid in (Path(path.name), tmp_path, tmp_path / "gone.pdf"):
        with pytest.raises(OSError):
            viewers.launch("PDF reader", invalid)
    with pytest.raises(OSError, match="no longer available"):
        viewers.launch(r"C:\Unregistered.exe", path)
    launch.assert_not_called()
    viewers.launch("PDF reader", path)
    launch.assert_called_once_with(123, path)


def _shell_path(data):
    """Ask Windows for the path the selected app would receive from IDataObject."""
    pidl = ctypes.c_void_p()
    assert viewers._shell.SHGetIDListFromObject(data, ctypes.byref(pidl)) == 0 and pidl
    try:
        value = ctypes.create_unicode_buffer(32768)
        assert viewers._shell.SHGetPathFromIDListEx(pidl, value, len(value), 0)
        return Path(value.value)
    finally:
        viewers._ole.CoTaskMemFree(pidl)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Shell integration")
def test_windows_shell_discovery_and_single_item_binding(tmp_path, monkeypatch):
    # Exercise native COM down to the last call without starting an interactive app.
    apps = viewers.handlers("notes.txt")
    if not apps:
        pytest.skip("No recommended .txt association on this Windows image")
    assert all(key and label for key, label in apps)
    assert len(dict(apps)) == len(apps)
    assert viewers.default_handler("notes.txt") in {None, *dict(apps)}
    received = []
    invoke = Mock(side_effect=lambda handler, data: received.append(_shell_path(data)) or 0)
    monkeypatch.setattr(viewers, "_invoke", invoke)
    path = tmp_path / "Résumé (2) & 50% #1.txt"
    path.write_text("Generated example", encoding="utf-8")
    viewers.launch(apps[0][0], path)
    invoke.assert_called_once()
    assert received == [path]
    invoke.side_effect = None
    invoke.return_value = -1
    with pytest.raises(OSError, match="could not open") as error:
        viewers.launch(apps[0][0], path)
    assert path.name not in str(error.value)
    assert invoke.call_count == 2


@pytest.mark.skipif(
    sys.platform != "win32" or os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Windows Shell integration with WinFsp",
)
def test_windows_shell_hands_off_seekable_mount_path(monkeypatch):
    from borrowspace.file_mount import FileMount
    from borrowspace.wireless.access import Access

    size = 64 * 1024 * 1024
    reads = []

    def read(offset, count):
        reads.append(count)
        return b"x" * count

    def inspect(handler, data):
        path = _shell_path(data)
        # Shell expands the runner's short TEMP path (RUNNER~1) to its long name.
        assert path.name == file.name and path.samefile(mount.path / file.name)
        with path.open("rb") as stream:
            stream.seek(-8, os.SEEK_END)
            assert stream.read() == b"xxxxxxxx"
        return 0

    file = Access("Mounted example.txt", size, read)
    monkeypatch.setattr(viewers, "_invoke", inspect)
    apps = viewers.handlers(file.name)
    assert apps, "Windows should provide a built-in text viewer"
    with closing(FileMount(file).start()) as mount:
        viewers.launch(apps[0][0], mount.path / file.name)
    assert 0 < sum(reads) < size
