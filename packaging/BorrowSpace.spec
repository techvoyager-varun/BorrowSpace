"""Windows desktop bundle. Run through packaging/build.py."""

import os
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

from borrowspace import __version__

here = Path(SPECPATH)
assets = here.parent / "src" / "borrowspace" / "assets"
version = (*map(int, __version__.split(".")), 0)
file_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version, prodvers=version, fileType=1),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "BorrowSpace contributors"),
                        StringStruct("FileDescription", "BorrowSpace"),
                        StringStruct("FileVersion", __version__),
                        StringStruct("InternalName", "BorrowSpace"),
                        StringStruct("OriginalFilename", "BorrowSpace.exe"),
                        StringStruct("ProductName", "BorrowSpace"),
                        StringStruct("ProductVersion", __version__),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

analysis = Analysis(
    [str(here / "launch.py")],
    pathex=[str(here.parent / "src")],
    datas=[(str(assets), "borrowspace/assets")],
    # PySide's optional QtNetwork import can pick up unrelated DLLs from PATH.
    excludes=["PIL", "pytest", "tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick"],
    # Keep the Python bindings replaceable alongside the Qt DLLs.
    module_collection_mode={"PySide6": "py", "shiboken6": "py"},
)


def keep_binary(entry):
    # QtWidgets uses the raster backend. PNG support is built into QtGui.
    path = Path(entry[0])
    if path.name.lower() in {"opengl32sw.dll", "qtuiotouchplugin.dll", "qt6network.dll"}:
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
    name="BorrowSpace",
    console=False,
    exclude_binaries=True,
    upx=False,
    icon=os.environ["BORROWSPACE_BUILD_ICON"],
    version=file_info,
)
bundle = COLLECT(
    exe,
    [entry for entry in analysis.binaries if keep_binary(entry)],
    analysis.datas,
    name="BorrowSpace",
    upx=False,
)
