"""Build and test the desktop downloads on their target operating system."""

import argparse
import hashlib
import os
import platform
import plistlib
import re
import shutil
import ssl
import struct
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import tomllib
import zipfile
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"
ICON = ROOT / "src/borrowspace/assets/icon.png"
FUSE_BINDING = "refuse" if sys.platform == "win32" else "mfusepy"
WHEEL_LICENSES = {
    FUSE_BINDING: ("LICENSE",),
    "cryptography": ("LICENSE", "LICENSE.APACHE", "LICENSE.BSD"),
    "cffi": ("LICENSE",),
    "pycparser": ("LICENSE",),
}


def target() -> tuple[str, str]:
    """Name the target of the packaged desktop app."""
    if sys.platform == "win32" and sysconfig.get_platform() == "win-amd64":
        return "windows", "x64"
    machine = platform.machine().lower()
    if sys.platform == "linux" and machine == "x86_64" and sys.maxsize > 2**32:
        return "linux", "x64"
    if sys.platform == "darwin" and machine in {"x86_64", "arm64"}:
        return "macos", "universal2"
    raise SystemExit("Build on Windows x64, Linux x64, macOS x64 or macOS arm64.")


def write_icon(path: Path) -> None:
    """Build a multi-resolution ICO from the app PNG using Qt's PNG encoder."""
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage

    image = QImage(str(ICON))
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


def write_mac_icon(path: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    image = QImage(str(ICON))
    if image.width() != image.height() or image.width() < 1024:
        raise ValueError("Expected a square app icon of at least 1024 pixels.")
    icons = path.with_suffix(".iconset")
    icons.mkdir()
    for side in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            png = icons / f"icon_{side}x{side}{suffix}.png"
            if not image.scaledToWidth(side * scale, Qt.SmoothTransformation).save(str(png)):
                raise RuntimeError(f"Failed to encode {png.name}.")
    subprocess.run(["/usr/bin/iconutil", "-c", "icns", "-o", path, icons], check=True)


def locked_wheel(work: Path, package: str, tag: str, arch: str, member: str) -> Path:
    """Extract one extension from the exact macOS wheel recorded in uv.lock."""
    version = metadata.version(package)
    packages = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
    filename = rf"{re.escape(package + '-' + version + '-' + tag)}-macosx_\d+_\d+_{arch}\.whl"
    matches = [
        wheel
        for dep in packages
        if dep["name"] == package and dep["version"] == version
        for wheel in dep["wheels"]
        if wheel["url"].startswith("https://files.pythonhosted.org/packages/")
        and re.fullmatch(filename, wheel["url"].rsplit("/", 1)[-1])
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one locked macOS {arch} {package} wheel for {tag}.")
    wheel = matches[0]
    archive = work / f"{package}-{arch}.whl"
    subprocess.run(
        [
            "/usr/bin/curl",
            "-q",
            "--proto",
            "=https",
            "--fail",
            "--silent",
            "--show-error",
            "--retry",
            "2",
            "--max-time",
            "60",
            "--output",
            archive,
            wheel["url"],
        ],
        check=True,
    )
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if archive.stat().st_size != wheel["size"] or f"sha256:{digest}" != wheel["hash"]:
        raise RuntimeError(f"{package} wheel for {arch} differs from uv.lock.")
    binary = work / f"{package}-{arch}.so"
    with zipfile.ZipFile(archive) as wheel_zip:
        binary.write_bytes(wheel_zip.read(member))
    return binary


def combine_slices(work: Path, name: str, intel: Path, arm: Path) -> Path:
    """Produce a universal extension outside the installed Python environment."""
    for binary, arch in ((intel, "x86_64"), (arm, "arm64")):
        subprocess.run(["/usr/bin/lipo", binary, "-verify_arch", arch], check=True)
    combined = work / name
    subprocess.run(["/usr/bin/lipo", "-create", intel, arm, "-output", combined], check=True)
    subprocess.run(["/usr/bin/lipo", combined, "-verify_arch", "x86_64", "arm64"], check=True)
    return combined


def universal_cffi(work: Path) -> Path:
    backend = "_cffi_backend.cpython-312-darwin.so"
    intel = locked_wheel(work, "cffi", "cp312-cp312", "x86_64", backend)
    arm = locked_wheel(work, "cffi", "cp312-cp312", "arm64", backend)
    return combine_slices(work, backend, intel, arm)


def universal_crypto(work: Path) -> Path:
    """Pair the Intel source build with PyCA's arm64 stable-ABI wheel."""
    from cryptography.hazmat.bindings import _rust

    intel = Path(_rust.__file__)
    if platform.machine() != "x86_64" or intel.name != "_rust.abi3.so":
        raise RuntimeError("Build the universal app with Intel CPython 3.12. See docs/BUILD.md.")
    # PyInstaller analyses the installed extension before the universal one replaces it.
    # A Homebrew dylib would be included as Intel-only and break the Apple silicon app.
    links = subprocess.check_output(["/usr/bin/otool", "-L", intel], text=True)
    for line in links.splitlines()[1:]:
        library = line.strip().split(" (compatibility version")[0]
        if library.endswith(".dylib") and not library.startswith(("/usr/lib/", "/System/Library/")):
            raise RuntimeError(
                f"Unexpected dependency {library}. Rebuild cryptography with OPENSSL_STATIC=1 "
                "as described in docs/BUILD.md."
            )
    arm = locked_wheel(
        work, "cryptography", "cp311-abi3", "arm64", f"cryptography/hazmat/bindings/{intel.name}"
    )
    return combine_slices(work, intel.name, intel, arm)


def freeze(work: Path) -> Path:
    env = {**os.environ, "PYINSTALLER_CONFIG_DIR": str(work / "cache")}
    if sys.platform == "win32":
        icon = work / "BorrowSpace.ico"
        write_icon(icon)
        env["BORROWSPACE_BUILD_ICON"] = str(icon)
    elif sys.platform == "darwin":
        icon = work / "BorrowSpace.icns"
        write_mac_icon(icon)
        env["BORROWSPACE_BUILD_ICON"] = str(icon)
        env["BORROWSPACE_CRYPTO_BACKEND"] = str(universal_crypto(work))
        env["BORROWSPACE_CFFI_BACKEND"] = str(universal_cffi(work))
        # Include the notices in Contents/Resources before PyInstaller signs the bundle.
        notices = work / "notices"
        notices.mkdir()
        add_notices(notices)
        env["BORROWSPACE_NOTICES"] = str(notices)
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
        env=env,
        check=True,
    )
    return work / ("Borrow Space.app" if sys.platform == "darwin" else "Borrow Space")


def add_notices(app: Path) -> None:
    from cryptography.hazmat.backends.openssl.backend import backend
    from PySide6.QtCore import qVersion

    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE.txt")
    licenses = app / "licenses"
    shutil.copytree(HERE / "licenses", licenses)
    # setup-python's Unix installs do not always include the interpreter license.
    candidates = (
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
        HERE / "CPython-3.12.txt",
    )
    python_license = next(path for path in candidates if path.is_file())
    shutil.copyfile(python_license, licenses / "Python.txt")
    pyinstaller = metadata.distribution("pyinstaller")
    copying = next(p for p in pyinstaller.files if p.name == "COPYING.txt")
    shutil.copyfile(copying.locate(), licenses / "PyInstaller.txt")
    for name, filenames in WHEEL_LICENSES.items():
        dist = metadata.distribution(name)
        folder = licenses / name
        folder.mkdir()
        for filename in filenames:
            (source,) = [
                p
                for p in dist.files
                if p.name == filename
                and (
                    p.parent.name == "licenses"
                    or (name == "refuse" and p.parent.name.endswith(".dist-info"))
                )
            ]
            shutil.copyfile(source.locate(), folder / filename)
    system, arch = target()
    notices = (
        (HERE / "THIRD-PARTY-NOTICES.txt")
        .read_text(encoding="utf-8")
        .format(
            system={"windows": "Windows", "linux": "Linux", "macos": "macOS"}[system],
            arch=arch,
            runtime="Contents/Frameworks" if system == "macos" else "_internal",
            platform_note={
                "windows": "Microsoft Visual C++ runtime components\n"
                "Copyright Microsoft Corporation. All rights reserved.",
                "macos": "After replacing a library in a copy, re-sign that local copy with\n"
                'codesign --force --deep --sign - "Borrow Space.app".',
                "linux": "",
            }[system],
            python=sys.version.split()[0],
            fuse_name=FUSE_BINDING,
            fuse_version=metadata.version(FUSE_BINDING),
            qt=qVersion(),
            qt_series=qVersion().rsplit(".", 1)[0],
            pyside=metadata.version("PySide6-Essentials"),
            shiboken=metadata.version("shiboken6"),
            pyinstaller=pyinstaller.version,
            cryptography=metadata.version("cryptography"),
            cffi=metadata.version("cffi"),
            pycparser=metadata.version("pycparser"),
            python_openssl=ssl.OPENSSL_VERSION,
            crypto_openssl=(
                f"Intel: {backend.openssl_version_text()}\n"
                "Apple silicon: statically linked in the PyCA arm64 wheel listed in uv.lock."
                if system == "macos"
                else backend.openssl_version_text()
            ),
        )
    )
    (app / "THIRD-PARTY-NOTICES.txt").write_text(notices.rstrip() + "\n", encoding="utf-8")


def pack(app: Path, archive: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(
            ["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, archive],
            check=True,
        )
    elif sys.platform == "linux":
        # PyInstaller creates relative symlinks to shared libraries. Keep them and +x.
        with tarfile.open(archive, "w:gz", dereference=False) as package:
            package.add(app, arcname=app.name)
    else:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    package.write(path, path.relative_to(app.parent))


def check_mac_bundle(app: Path) -> None:
    """Require both machine types throughout the signed, extracted application."""
    subprocess.run(["codesign", "--verify", "--deep", "--strict", "--verbose", app], check=True)
    # Check Mach-O and fat headers, skipping resources and symbolic aliases.
    headers = {
        bytes.fromhex(value)
        for value in ("cffaedfe", "feedfacf", "cefaedfe", "feedface", "cafebabe", "cafebabf")
    }
    checked = 0
    for path in app.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) not in headers:
                continue
        subprocess.run(["lipo", path, "-verify_arch", "x86_64", "arm64"], check=True)
        checked += 1
    if checked < 2:
        raise RuntimeError("Expected an executable and bundled libraries.")
    print(f"Verified x86_64 and arm64 in {checked} Mach-O binaries.")


def smoke_test(archive: Path, work: Path, *, update_version=None) -> None:
    # Verify the actual release archive in a separate location with spaces in the path.
    destination = work / "unpacked app"
    destination.mkdir()
    app = destination / "Borrow Space"
    runtime = app / "_internal"
    notices = app
    plugins = runtime / "PySide6/Qt/plugins/platforms"
    # The Intel and Linux builders exercise the updater against the final archive.
    # The second Mac runner independently extracts it without installing the project.
    if update_version and sys.platform != "win32":
        from borrowspace.update_install import _bundle, _unpack

        name = "Borrow Space.app" if sys.platform == "darwin" else "Borrow Space"
        _unpack(archive, destination, name)
        _bundle(destination / name, update_version)
    if sys.platform == "darwin":
        if not update_version:
            subprocess.run(["/usr/bin/ditto", "-x", "-k", archive, destination], check=True)
        contents = destination / "Borrow Space.app/Contents"
        check_mac_bundle(contents.parent)
        exe = contents / "MacOS/Borrow Space"
        runtime = contents / "Frameworks"
        notices = contents / "Resources"
        plugins = runtime / "PySide6/Qt/plugins/platforms"
        native, pattern = "cocoa", "libq{}.dylib"
        info = plistlib.loads((contents / "Info.plist").read_bytes())
        if (
            info["CFBundleExecutable"] != exe.name
            or info["CFBundleName"] != "Borrow Space"
            or info["CFBundleDisplayName"] != "Borrow Space"
            or info["CFBundleIdentifier"] != "io.github.techvoyager-varun.BorrowSpace"
            or not (notices / info["CFBundleIconFile"]).is_file()
        ):
            raise RuntimeError("Incorrect application name, identifier, executable or icon.")
    elif sys.platform == "linux":
        if not update_version:
            with tarfile.open(archive, "r:gz") as package:
                package.extractall(destination, filter="data")
        exe = app / "Borrow Space"
        native, pattern = "xcb", "libq{}.so"
    else:
        with zipfile.ZipFile(archive) as package:
            package.extractall(destination)
        exe = app / "Borrow Space.exe"
        plugins = runtime / "PySide6/plugins/platforms"
        native, pattern = "windows", "q{}.dll"
    expected = [
        exe,
        runtime / "borrowspace/assets/icon.png",
        plugins / pattern.format(native),
        plugins / pattern.format("offscreen"),
        notices / "LICENSE.txt",
        notices / "THIRD-PARTY-NOTICES.txt",
        notices / "licenses/LGPL-3.0.txt",
        notices / "licenses/GPL-3.0.txt",
        notices / "licenses/Python.txt",
        notices / "licenses/PyInstaller.txt",
        *(
            notices / "licenses" / package / filename
            for package, files in WHEEL_LICENSES.items()
            for filename in files
        ),
    ]
    for required in expected:
        if not required.is_file():
            raise FileNotFoundError(f"Missing from packaged release: {required}")

    env = os.environ.copy()
    for key in (
        "PYTHONHOME",
        "PYTHONPATH",
        "VIRTUAL_ENV",
        "QT_PLUGIN_PATH",
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        "LD_LIBRARY_PATH",
        "DYLD_LIBRARY_PATH",
        "DYLD_FRAMEWORK_PATH",
    ):
        env.pop(key, None)
    # A development installation of Qt or Python must not mask missing libraries.
    if sys.platform == "win32":
        windows = Path(os.environ["SYSTEMROOT"])
        env["PATH"] = os.pathsep.join([str(windows / "System32"), str(windows)])
    else:
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    checks = [("offscreen", "--smoke-test"), ("offscreen", "--wireless-smoke-test")]
    if env.get("BORROWSPACE_NATIVE_TEST") == "1":
        checks.append((native, "--native-smoke-test"))
    command = [str(exe)]
    if sys.platform == "darwin":
        command = ["/usr/bin/arch", f"-{platform.machine()}", *command]
    for backend, flag in checks:
        print(f"Testing extracted app with Qt {backend} {flag} on {platform.machine()}", flush=True)
        subprocess.run(
            [*command, flag],
            cwd=destination,
            env={**env, "QT_QPA_PLATFORM": backend},
            check=True,
            timeout=60,
        )


def windows_setup(app: Path, version: str) -> Path:
    """Compile the exact files already verified in the portable build."""
    work = app.parent
    compiler = Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6" / "ISCC.exe"
    if not compiler.is_file():
        raise SystemExit("Install Inno Setup 6 in its default location to build Windows Setup.")
    subprocess.run(
        [
            str(compiler),
            "/Q",
            f"/O{work}",
            f"/DPayload={app}",
            f"/DAppIcon={work / 'BorrowSpace.ico'}",
            str(HERE / "BorrowSpace.iss"),
        ],
        check=True,
    )
    setup = work / f"BorrowSpace-{version}-windows-x64-setup.exe"
    if not setup.is_file() or not setup.stat().st_size:
        raise RuntimeError("Missing Windows installer. Check the app version resource.")
    return setup


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--windows-setup", action="store_true", help="Also build the Windows per-user installer."
    )
    args = parser.parse_args()
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use CPython 3.12 to build this release.")
    system, arch = target()
    if args.windows_setup and system != "windows":
        parser.error("--windows-setup requires Windows x64.")

    from borrowspace import __version__

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != __version__:
        raise SystemExit("pyproject.toml and borrowspace.__version__ must match.")

    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage-", dir=DIST) as temp:
        work = Path(temp)
        app = freeze(work)
        if system != "macos":
            add_notices(app)
        suffix = "tar.gz" if system == "linux" else "zip"
        archive = work / f"BorrowSpace-{__version__}-{system}-{arch}.{suffix}"
        pack(app, archive)
        smoke_test(archive, work, update_version=__version__)
        downloads = [archive]
        if args.windows_setup:
            downloads.append(windows_setup(app, __version__))
        records = []
        for file in sorted(downloads, key=lambda path: path.name):
            with file.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            records.append(f"{digest}  {file.name}\n")
        sums = work / "SHA256SUMS.txt"
        sums.write_text("".join(records), encoding="ascii", newline="\n")
        for file in (*downloads, sums):
            print(file.replace(DIST / file.name))


if __name__ == "__main__":
    main()
