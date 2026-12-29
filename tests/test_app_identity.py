"""User-facing app names must change without moving journals or keys."""

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QLabel, QPushButton

from borrowspace import APP_ID, APP_NAME, storage
from borrowspace.__main__ import configure_app
from borrowspace.journal import Journal
from borrowspace.launcher import Launcher, desktop_entry
from borrowspace.window import Window


def test_name_and_existing_data_directory(qapp, qtbot, tmp_path, monkeypatch):
    original = qapp.applicationName(), qapp.applicationDisplayName(), qapp.desktopFileName()
    try:
        qapp.setApplicationName("BorrowSpace")
        expected = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        qapp.setApplicationName("another executable")
        assert configure_app(qapp) == Path(expected)
        assert qapp.applicationName() == qapp.applicationDisplayName() == "Borrow Space"
        assert qapp.desktopFileName() == APP_ID == "io.github.techvoyager-varun.BorrowSpace"
        monkeypatch.setattr(storage, "list_volumes", lambda: [])
        window = Window(Journal(tmp_path / "test.db"), animate=False)
        qtbot.addWidget(window)
        assert window.windowTitle() == APP_NAME == "Borrow Space"
        assert any(label.text() == APP_NAME for label in window.findChildren(QLabel))
    finally:
        qapp.setApplicationName(original[0])
        qapp.setApplicationDisplayName(original[1])
        qapp.setDesktopFileName(original[2])


def test_application_menu_clicks(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    window = Window(Journal(tmp_path / "test.db"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    menu = tmp_path / "local applications"
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda kind: str(menu))
    window.guide()
    shortcut = menu / f"{APP_ID}.desktop"

    def click(caption):
        buttons = window.current.findChildren(QPushButton)
        next(button for button in buttons if button.text() == caption).click()

    assert not shortcut.exists()
    click("Add to Applications")
    entry = shortcut.read_text(encoding="utf-8").splitlines()
    assert "Name=Borrow Space" in entry
    assert "Terminal=false" in entry
    click("Remove from Applications")
    assert not shortcut.exists()


def test_protect_existing_entry(tmp_path):
    link = Launcher(tmp_path, tmp_path / APP_NAME, tmp_path / "icon.png")
    link.add()
    assert link.installed()
    link.path.write_bytes(b"local custom shortcut")
    assert not link.installed()
    with pytest.raises(ValueError, match="already exists"):
        link.add()
    with pytest.raises(ValueError, match="changed"):
        link.remove()
    assert link.path.read_bytes() == b"local custom shortcut"


@pytest.mark.parametrize("bad", ["equals=sign", "new\nline", "tab\there"])
def test_reject_unsupported_launcher_paths(tmp_path, bad):
    with pytest.raises(ValueError):
        desktop_entry(tmp_path / bad, tmp_path / "icon.png")
    with pytest.raises(ValueError):
        desktop_entry(Path("filename"), tmp_path / "icon.png")


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX desktop file paths")
def test_launcher_quotes_spaces_and_special_characters():
    entry = desktop_entry(Path('/home/$name/100% "ok"/Borrow Space'), Path("/icons/my icon.png"))
    assert r'Exec=/usr/bin/env -- "/home/\\$name/100%% \\"ok\\"/Borrow Space"' in entry.splitlines()
    simple = desktop_entry(Path("/home/user/Borrow Space"), Path("/icons/my icon.png"))
    assert 'Exec="/home/user/Borrow Space"' in simple.splitlines()
    assert "Icon=/icons/my icon.png" in entry.splitlines()
