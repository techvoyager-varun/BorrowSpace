"""Start external desktop programs with their normal library search paths."""

import os
import sys
from contextlib import contextmanager


def launch_env() -> dict[str, str]:
    env = os.environ.copy()
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        if sys.platform.startswith("linux"):
            original = env.pop("LD_LIBRARY_PATH_ORIG", None)
            if original is None:
                env.pop("LD_LIBRARY_PATH", None)
            else:
                env["LD_LIBRARY_PATH"] = original
        for key in ("PATH", "DYLD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
            if key in env:
                env[key] = os.pathsep.join(
                    entry
                    for entry in env[key].split(os.pathsep)
                    if not os.path.normcase(entry).startswith(os.path.normcase(bundle))
                )
        for key in tuple(env):
            if key.startswith("_PYI_"):
                del env[key]
    return env


@contextmanager
def external_libraries():
    """Only around launch on the GUI thread. Restore PyInstaller's directory immediately."""
    if sys.platform != "win32" or not getattr(sys, "_MEIPASS", None):
        yield
        return
    import ctypes

    set_directory = ctypes.windll.kernel32.SetDllDirectoryW
    if not set_directory(None):
        raise OSError("Could not prepare the viewer.")
    try:
        yield
    finally:
        set_directory(sys._MEIPASS)
