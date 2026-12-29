"""Desktop bundle. Run through packaging/build.py on the target operating system."""

import os
import sys
from pathlib import Path

from borrowspace import APP_ID, APP_NAME, __version__

here = Path(SPECPATH)
assets = here.parent / "src" / "borrowspace" / "assets"
datas = [(str(assets), "borrowspace/assets")]
exe_options = {}
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    version = (*map(int, __version__.split(".")), 0)
    file_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=version, prodvers=version, fileType=1),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("CompanyName", f"{APP_NAME} contributors"),
                            StringStruct("FileDescription", APP_NAME),
                            StringStruct("FileVersion", __version__),
                            StringStruct("InternalName", "BorrowSpace"),
                            StringStruct("OriginalFilename", f"{APP_NAME}.exe"),
                            StringStruct("ProductName", APP_NAME),
                            StringStruct("ProductVersion", __version__),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )
    exe_options.update(icon=os.environ["BORROWSPACE_BUILD_ICON"], version=file_info)
elif sys.platform == "darwin":
    exe_options["target_arch"] = "universal2"
    datas.append((os.environ["BORROWSPACE_NOTICES"], "."))

analysis = Analysis(
    [str(here / "launch.py")],
    pathex=[str(here.parent / "src")],
    datas=datas,
    # Include the wireless dependencies even when their imports are deferred until use.
    hiddenimports=["PySide6.QtNetwork", "cryptography.x509", "_cffi_backend"],
    excludes=["PIL", "pytest", "tkinter", "PySide6.QtQml", "PySide6.QtQuick"],
    # Keep the Python bindings replaceable alongside the Qt libraries.
    module_collection_mode={"PySide6": "py", "shiboken6": "py"},
)

if sys.platform == "darwin":
    # Replace only the analysed extensions before COLLECT signs the universal binaries.
    for variable in ("BORROWSPACE_CFFI_BACKEND", "BORROWSPACE_CRYPTO_BACKEND"):
        backend = Path(os.environ[variable])
        matches = [
            i
            for i, (_, source, kind) in enumerate(analysis.binaries)
            if kind == "EXTENSION" and Path(source).name == backend.name
        ]
        if len(matches) != 1:
            raise RuntimeError(f"Expected one {backend.name} in the PyInstaller analysis.")
        dest, _, kind = analysis.binaries[matches[0]]
        analysis.binaries[matches[0]] = (dest, str(backend), kind)


def keep_binary(entry):
    # QtWidgets uses the raster backend. PNG support is built into QtGui.
    path = Path(entry[0])
    if sys.platform != "win32":
        # Keep native platform integrations and their dependencies (including Wayland).
        if path.parent.name == "imageformats":
            return path.name.startswith(("libqico.", "libqicns.", "libqsvg."))
        return not path.name.startswith("libqtuiotouchplugin.")
    if path.name.lower() in {"opengl32sw.dll", "qtuiotouchplugin.dll"}:
        return False
    if path.parent.name == "platforms":
        return path.name in {"qwindows.dll", "qoffscreen.dll"}
    if path.parent.name == "imageformats":
        return path.name in {"qico.dll", "qsvg.dll"}
    return True


exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    [],
    name=APP_NAME,
    console=False,
    exclude_binaries=True,
    upx=False,
    **exe_options,
)
bundle = COLLECT(
    exe,
    [entry for entry in analysis.binaries if keep_binary(entry)],
    analysis.datas,
    name=APP_NAME,
    upx=False,
)

if sys.platform == "darwin":
    app = BUNDLE(
        bundle,
        name=f"{APP_NAME}.app",
        icon=os.environ["BORROWSPACE_BUILD_ICON"],
        bundle_identifier=APP_ID,
        version=__version__,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,
        },
    )
