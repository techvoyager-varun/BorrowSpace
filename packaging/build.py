"""Build and smoke-test the Windows x64 portable release in a fresh directory."""

import hashlib
import os
import shutil
import struct
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
import zipfile
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"


def write_icon(path: Path) -> None:
    """Build a multi-resolution ICO from the app PNG using Qt's PNG encoder."""
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage

    image = QImage(str(ROOT / "src/borrowspace/assets/icon.png"))
    if image.isNull() or image.width() != image.height():
        raise ValueError("Expected a square app icon.")
    sizes = (16, 24, 32, 48, 64, 128, 256)
    directory = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    pixels = bytearray()
    for side in sizes:
        scaled = image.scaledToWidth(side, Qt.SmoothTransformation)
        buffer = QBuffer()
        if not buffer.open(QIODevice.WriteOnly) or not scaled.save(buffer, "PNG"):
            raise RuntimeError("Failed to encode the app icon.")
        data = bytes(buffer.data())
        offset = 6 + 16 * len(sizes) + len(pixels)
        size = side % 256  # ICO encodes a 256-pixel dimension with zero.
        directory.extend(struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), offset))
        pixels.extend(data)
    path.write_bytes(directory + pixels)


def freeze(work: Path) -> Path:
    icon = work / "BorrowSpace.ico"
    write_icon(icon)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--workpath",
            str(work / "build"),
            "--distpath",
            str(work),
            str(HERE / "BorrowSpace.spec"),
        ],
        cwd=ROOT,
        env={
            **os.environ,
            "PYINSTALLER_CONFIG_DIR": str(work / "cache"),
            "BORROWSPACE_BUILD_ICON": str(icon),
        },
        check=True,
    )
    return work / "BorrowSpace"


def add_notices(app: Path) -> None:
    from PySide6.QtCore import qVersion

    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE.txt")
    licenses = app / "licenses"
    shutil.copytree(HERE / "licenses", licenses)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
    pyinstaller = metadata.distribution("pyinstaller")
    copying = next(p for p in pyinstaller.files if p.name == "COPYING.txt")
    shutil.copyfile(copying.locate(), licenses / "PyInstaller.txt")
    notices = (
        (HERE / "THIRD-PARTY-NOTICES.txt")
        .read_text(encoding="utf-8")
        .format(
            python=sys.version.split()[0],
            qt=qVersion(),
            qt_series=qVersion().rsplit(".", 1)[0],
            pyside=metadata.version("PySide6-Essentials"),
            shiboken=metadata.version("shiboken6"),
            pyinstaller=pyinstaller.version,
        )
    )
    (app / "THIRD-PARTY-NOTICES.txt").write_text(notices, encoding="utf-8")


def smoke_test(archive: Path, work: Path) -> None:
    # Verify the delivered ZIP in a different location, with spaces in the path.
    destination = work / "unpacked app"
    with zipfile.ZipFile(archive) as package:
        package.extractall(destination)
    exe = destination / "BorrowSpace" / "BorrowSpace.exe"
    runtime = exe.parent / "_internal"
    expected = [
        runtime / "borrowspace/assets/icon.png",
        runtime / "PySide6/plugins/platforms/qwindows.dll",
        runtime / "PySide6/plugins/platforms/qoffscreen.dll",
        exe.parent / "licenses/LGPL-3.0.txt",
        exe.parent / "licenses/GPL-3.0.txt",
    ]
    for required in expected:
        if not required.is_file():
            raise FileNotFoundError(f"Missing from packaged release: {required}")

    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(key, None)
    # A development installation of Qt or Python must not mask missing DLLs.
    windows = Path(os.environ["SYSTEMROOT"])
    env["PATH"] = os.pathsep.join([str(windows / "System32"), str(windows)])
    env["QT_QPA_PLATFORM"] = "offscreen"
    subprocess.run([str(exe), "--smoke-test"], cwd=destination, env=env, check=True, timeout=60)


def main() -> None:
    if sysconfig.get_platform() != "win-amd64" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use Windows x64 and CPython 3.12 to build this release.")

    from borrowspace import __version__

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != __version__:
        raise SystemExit("pyproject.toml and borrowspace.__version__ must match.")

    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage-", dir=DIST) as temp:
        work = Path(temp)
        app = freeze(work)
        add_notices(app)
        archive = work / f"BorrowSpace-{__version__}-windows-x64.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    package.write(path, path.relative_to(work))
        smoke_test(archive, work)
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        sums = work / "SHA256SUMS.txt"
        sums.write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
        for file in (archive, sums):
            print(file.replace(DIST / file.name))


if __name__ == "__main__":
    main()
