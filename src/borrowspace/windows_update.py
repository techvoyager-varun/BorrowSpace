"""Hand a verified Windows update to the per-user Inno Setup installer."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QProcess

from . import APP_ID, APP_NAME, DATA_NAME, __version__

_UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
# /SILENT keeps progress and error dialogs visible. Never force a reboot,
# close other applications or restart them on the user's behalf.
UPDATE_ARGUMENTS = (
    "/SILENT",
    "/SP-",
    "/NORESTART",
    "/NOCLOSEAPPLICATIONS",
    "/NORESTARTAPPLICATIONS",
)


def installed() -> bool:
    """Only an existing, registered Setup installation can skip the wizard."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    folder = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / DATA_NAME
    executable = folder / f"{APP_NAME}.exe"
    if not folder.is_absolute() or Path(sys.executable) != executable:
        return False

    import winreg

    try:
        if not executable.is_file() or executable.resolve(strict=True) != executable:
            return False
        flags = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _UNINSTALL_KEY, 0, flags) as key:
            name = winreg.QueryValueEx(key, "DisplayName")
            version = winreg.QueryValueEx(key, "DisplayVersion")
            location, kind = winreg.QueryValueEx(key, "InstallLocation")
            return (
                name == (APP_NAME, winreg.REG_SZ)
                and version == (__version__, winreg.REG_SZ)
                and kind == winreg.REG_SZ
                and Path(location) == folder
            )
    except (OSError, RuntimeError, ValueError):
        return False


def launch(path: Path) -> bool:
    """Start the verified Setup copy. Portable users choose whether to install."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    try:
        if (
            not path.is_absolute()
            or path.suffix.lower() != ".exe"
            or path.is_symlink()
            or not path.is_file()
        ):
            return False
        options = UPDATE_ARGUMENTS if installed() else ()
        started, _ = QProcess.startDetached(str(path), list(options), str(path.parent))
        return started
    except (OSError, RuntimeError, ValueError):
        return False
