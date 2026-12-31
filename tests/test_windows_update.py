"""Check Setup selection and detached launch with synthetic paths and a fake registry."""

import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from borrowspace import APP_ID, APP_NAME, DATA_NAME, __version__, windows_update


@pytest.fixture
def registration(tmp_path, monkeypatch):
    base = tmp_path.resolve() / "Local App Data"
    folder = base / "Programs" / DATA_NAME
    folder.mkdir(parents=True)
    executable = folder / f"{APP_NAME}.exe"
    executable.write_bytes(b"fixture")
    values = {
        "DisplayName": (APP_NAME, 1),
        "DisplayVersion": (__version__, 1),
        "InstallLocation": (str(folder) + "/", 1),
    }

    def open_key(hive, path, reserved, flags):
        assert hive == "HKCU" and reserved == 0 and flags == 9
        assert path == rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
        return nullcontext(values)

    def read_value(key, name):
        if name not in key:
            raise FileNotFoundError
        return key[name]

    registry = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_READ=1,
        KEY_WOW64_64KEY=8,
        REG_SZ=1,
        OpenKey=open_key,
        QueryValueEx=read_value,
    )
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setenv("LOCALAPPDATA", str(base))
    monkeypatch.setattr(
        windows_update,
        "sys",
        SimpleNamespace(platform="win32", executable=str(executable), frozen=True),
    )
    return values


@pytest.mark.parametrize(
    "changed",
    ["missing", "name", "version", "location", "kind", "portable", "source", "other", "no-root"],
)
def test_setup_requires_the_registered_running_copy(registration, monkeypatch, tmp_path, changed):
    assert windows_update.installed()
    if changed == "missing":
        registration.clear()
    elif changed == "name":
        registration["DisplayName"] = ("Other", 1)
    elif changed == "version":
        registration["DisplayVersion"] = ("0.0.0", 1)
    elif changed == "location":
        registration["InstallLocation"] = (str(tmp_path), 1)
    elif changed == "kind":
        registration["InstallLocation"] = (registration["InstallLocation"][0], 2)
    elif changed == "portable":
        windows_update.sys.executable = str(tmp_path / f"{APP_NAME}.exe")
    elif changed == "source":
        windows_update.sys.frozen = False
    elif changed == "other":
        windows_update.sys.platform = "linux"
    else:
        monkeypatch.delenv("LOCALAPPDATA")
    assert not windows_update.installed()


@pytest.mark.parametrize("portable", [False, True])
def test_detached_setup_shows_progress_or_a_portable_wizard(
    registration, monkeypatch, tmp_path, portable
):
    installer = tmp_path.resolve() / "Setup Folder" / "BorrowSpace-11.10.9-windows-x64-setup.exe"
    installer.parent.mkdir()
    installer.write_bytes(b"fixture")
    if portable:
        windows_update.sys.executable = str(tmp_path / f"{APP_NAME}.exe")
    calls = []

    def detached(program, args, directory):
        calls.append((program, args, directory))
        return True, 1234

    monkeypatch.setattr(windows_update, "QProcess", SimpleNamespace(startDetached=detached))
    assert windows_update.launch(installer)
    expected = (
        []
        if portable
        else ["/SILENT", "/SP-", "/NORESTART", "/NOCLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS"]
    )
    assert calls == [(str(installer), expected, str(installer.parent))]


def test_failed_or_missing_setup_keeps_the_app_open(registration, tmp_path, monkeypatch):
    installer = tmp_path.resolve() / "BorrowSpace-11.10.9-windows-x64-setup.exe"
    calls = []

    def fail(*args):
        calls.append(args)
        return False, 0

    monkeypatch.setattr(windows_update, "QProcess", SimpleNamespace(startDetached=fail))
    assert not windows_update.launch(installer)
    assert not calls
    installer.touch()
    assert not windows_update.launch(installer)
    assert len(calls) == 1
    windows_update.sys.frozen = False
    assert not windows_update.launch(installer)
    assert len(calls) == 1
