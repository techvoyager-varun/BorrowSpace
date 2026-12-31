"""Install a verified package on request. The app profile is never a destination."""

import ctypes
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from . import APP_ID, APP_NAME, __version__
from .release_check import _version, verify_file


def _bundle(root, version):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Missing app folder.")
    if sys.platform == "darwin":
        meta = plistlib.loads((root / "Contents/Info.plist").read_bytes())
        if (
            meta["CFBundleIdentifier"] != APP_ID
            or meta["CFBundleVersion"] != version
            or meta["CFBundleExecutable"] != APP_NAME
        ):
            raise ValueError("Different Mac app.")
        exe = root / "Contents/MacOS" / APP_NAME
        data = root / "Contents/Resources"
    else:
        exe = root / APP_NAME
        data = root
        if not (root / "_internal/borrowspace/assets/icon.png").is_file():
            raise ValueError("Missing app resources.")
    if (
        not exe.is_file()
        or exe.is_symlink()
        or not os.access(exe, os.X_OK)
        or not (data / "LICENSE.txt").is_file()
        or not (data / "THIRD-PARTY-NOTICES.txt").is_file()
    ):
        raise ValueError("Incomplete app bundle.")
    return exe


def _unpack(package, work, name):
    mac = sys.platform == "darwin"
    with zipfile.ZipFile(package) if mac else tarfile.open(package, "r:gz") as archive:
        entries = archive.infolist() if mac else archive.getmembers()
        total = 0
        for entry in entries:
            path = PurePosixPath(entry.filename if mac else entry.name)
            total += entry.file_size if mac else entry.size
            if (
                not path.parts
                or ".." in path.parts
                or total > 1024**3
                or path.parts[0] != name
                and not (mac and path.parts[0] == "__MACOSX")
            ):
                raise ValueError("Unexpected package contents.")
        if not mac:
            archive.extractall(work, filter="data")
            return
    subprocess.run(["/usr/bin/ditto", "-x", "-k", package, work], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", work / name], check=True)


def _exchange(current, replacement):
    """No point at which the installed path is empty. Fail closed on older filesystems."""
    libc = ctypes.CDLL(None, use_errno=True)
    a, b = os.fsencode(current), os.fsencode(replacement)
    if sys.platform == "darwin":
        result = libc.renamex_np(a, b, 2)  # RENAME_SWAP
    else:
        result = libc.renameat2(-100, a, -100, b, 2)  # AT_FDCWD, RENAME_EXCHANGE
    if result:
        raise OSError(ctypes.get_errno(), "Could not switch app folders.")


def install(release, path):
    """Return the Windows installer or the previous app folder for rollback."""
    if not getattr(sys, "frozen", False) or _version(release.version) <= _version(__version__):
        raise ValueError("An installed app and a newer release are required.")
    verify_file(release, path)
    if sys.platform == "win32":
        # Keep Setup outside temporary storage so it survives the current app exiting.
        from PySide6.QtCore import QStandardPaths

        directory = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        if not directory or not Path(directory).is_dir():
            raise OSError("No Downloads folder.")
        folder = Path(tempfile.mkdtemp(prefix="Borrow Space Setup ", dir=directory))
        target = folder / path.name
        try:
            with path.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            verify_file(release, target)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return target

    exe = Path(sys.executable)
    mac = sys.platform == "darwin"
    current = exe.parents[2] if mac else exe.parent
    name = APP_NAME + (".app" if mac else "")
    if (
        current.name != name
        or current.resolve() != current
        or _bundle(current, __version__) != exe
        or "AppTranslocation" in current.parts
    ):
        raise ValueError("Open the original installed copy.")
    # Only clean up the new files on failure. After a swap the directory holds
    # the user's entire old installation, including any files they added.
    work = Path(
        tempfile.mkdtemp(prefix=f"Previous Borrow Space {__version__} ", dir=current.parent)
    )
    original_inode = current.stat().st_ino
    replacement = work / name
    try:
        _unpack(path, work, name)
        _bundle(replacement, release.version)
        _exchange(current, replacement)
    except Exception:
        if current.stat().st_ino == original_inode:
            shutil.rmtree(work, ignore_errors=True)
        raise
    return replacement
