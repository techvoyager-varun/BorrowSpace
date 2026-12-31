"""Choose a local viewer without restoring a file or changing system associations."""

from __future__ import annotations

import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment

from .viewer_env import external_libraries, launch_env

if sys.platform == "win32":
    from . import viewers_windows as desktop
else:
    from . import viewers_unix as desktop

_MEDIA = set(
    ".mp4 .m4v .mkv .webm .mov .avi .mpg .mpeg .ts .m2ts .ogv .wmv .flv .3gp .vob "
    ".mp3 .mp2 .m4a .m4b .aac .flac .wav .wma .aiff .aif .ogg .oga .opus .alac .ac3".split()
)
_ARCHIVES = set(".zip .7z .rar .tar .gz .bz2 .xz .tgz .zst .cab .iso .zipx .jar .cbz .cbr".split())
# Only routine viewer types can skip the picker. Never automatically invoke a
# script association, an installer or an archive utility that extracts on launch.
_ORDINARY = (_MEDIA - {".ts"}) | set(
    ".txt .log .csv .md .json .pdf .rtf .docx .xlsx .pptx .odt .ods .odp .epub "
    ".png .jpg .jpeg .gif .bmp .webp .tif .tiff .avif .heic .heif".split()
)
AUTO_TYPES = _ORDINARY | (_ARCHIVES - {".jar", ".iso"})


@dataclass(frozen=True)
class Viewer:
    kind: str  # desktop association, selected program or known streaming player
    key: str
    label: str

    @property
    def streams(self):
        return self.kind == "stream"


def _program(path: Path) -> bool:
    if not path.is_absolute() or str(path).startswith(("//", "\\\\")):
        return False
    if sys.platform == "darwin" and path.suffix.lower() == ".app":
        return path.is_dir()
    if sys.platform == "win32" and path.suffix.lower() != ".exe":
        return False
    return path.is_file() and os.access(path, os.X_OK)


def program(path: Path, suffix: str) -> Viewer:
    if not _program(path):
        raise ValueError("Choose an installed application on this computer.")
    stem = path.stem.lower()
    if suffix in _MEDIA and stem in ("vlc", "mpv"):
        return Viewer("stream", str(path), "VLC media player" if stem == "vlc" else "mpv")
    label = {"7zfm": "7-Zip File Manager", "winrar": "WinRAR"}.get(stem, path.stem)
    return Viewer("program", str(path), label)


def _known(suffix):
    """Look in installation directories only. Never search the file's own folder."""
    if sys.platform == "win32":
        paths = []
        if suffix in _MEDIA:
            paths = ["VideoLAN/VLC/vlc.exe", "mpv/mpv.exe"]
        elif suffix in _ARCHIVES:
            paths = ["7-Zip/7zFM.exe", "WinRAR/WinRAR.exe"]
        for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            root = os.getenv(variable)
            if root:
                folder = Path(root) / "Programs" if variable == "LOCALAPPDATA" else Path(root)
                for path in paths:
                    yield folder / path
    elif sys.platform == "darwin":
        if suffix in _MEDIA:
            for root in (Path("/Applications"), Path.home() / "Applications"):
                yield root / "VLC.app"
                yield root / "mpv.app"
    elif suffix in _MEDIA:
        for root in ("/usr/bin", "/usr/local/bin", "/snap/bin"):
            yield Path(root) / "vlc"
            yield Path(root) / "mpv"


def _identity(key):
    return key.casefold() if sys.platform == "win32" else key


def _preference(journal, suffix):
    if not suffix:
        return None
    try:
        with journal.connect() as db:
            return db.execute(
                "SELECT kind, app FROM viewers WHERE extension=?", (suffix,)
            ).fetchone()
    except sqlite3.Error:
        # Older profiles have no preferences.
        return None


def remember(journal, suffix: str, viewer: Viewer | None):
    if not suffix:
        return
    with journal.connect() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS viewers("
            "extension TEXT PRIMARY KEY, kind TEXT NOT NULL, app TEXT NOT NULL)"
        )
        if viewer:
            db.execute(
                "INSERT OR REPLACE INTO viewers VALUES(?,?,?)", (suffix, viewer.kind, viewer.key)
            )
        else:
            db.execute("DELETE FROM viewers WHERE extension=?", (suffix,))


@dataclass
class Options:
    apps: list[Viewer]
    preferred: Viewer | None
    default: Viewer | None

    def automatic(self, suffix):
        if suffix in _ORDINARY:
            return self.preferred or self.default
        # An archive app must be explicitly chosen first. Other unrecognized
        # and potentially executable formats always require the picker.
        if suffix in AUTO_TYPES:
            return self.preferred
        return None


def options(journal, name: str) -> Options:
    suffix = Path(name).suffix.lower()
    preferred = _preference(journal, suffix)
    apps = {}
    default = None
    try:
        associations = desktop.handlers(name)
        handler = desktop.default_handler(name)
    except (OSError, ValueError):
        associations, handler = [], None
    for path in _known(suffix):
        if _program(path):
            apps.setdefault(_identity(str(path)), program(path, suffix))
    for key, label in associations:
        if not key or not label:
            continue
        identity = _identity(key)
        if suffix in _MEDIA and Path(key).stem.lower() in ("vlc", "mpv") and _program(Path(key)):
            apps.setdefault(identity, program(Path(key), suffix))
        if sys.platform.startswith("linux") and suffix in _MEDIA:
            # Prefer direct playback over mounting the file for the same player.
            player = {"vlc.desktop": "vlc", "vlc_vlc.desktop": "vlc", "mpv.desktop": "mpv"}.get(key)
            match = next((v for v in apps.values() if Path(v.key).stem == player), None)
            if match:
                identity = _identity(match.key)
        if suffix in _ARCHIVES and (
            key.lower().endswith(("\\vlc.exe", "/vlc.app"))
            or key.lower() in ("vlc.desktop", "vlc_vlc.desktop", "org.videolan.vlc.desktop")
        ):
            continue
        candidate = apps.setdefault(identity, Viewer("desktop", key, label))
        if handler and _identity(key) == _identity(handler):
            default = candidate

    selected = None
    if preferred and all(isinstance(part, str) and part for part in preferred):
        kind, key = preferred
        selected = apps.get(_identity(key))
        if not selected and kind in ("program", "stream"):
            try:
                selected = program(Path(key), suffix)
                apps[_identity(key)] = selected
            except (OSError, ValueError):
                pass
        if not selected:
            # Never silently substitute another app for an unavailable preference.
            default = None
    return Options(list(apps.values()), selected, default)


def _start(path: Path, target: str):
    if not _program(path):
        raise OSError("The selected application is no longer available.")
    process = QProcess()
    env = QProcessEnvironment()
    for key, value in launch_env().items():
        env.insert(key, value)
    process.setProcessEnvironment(env)
    if sys.platform == "darwin" and path.suffix.lower() == ".app":
        process.setProgram("/usr/bin/open")
        process.setArguments(["-a", str(path), target])
    else:
        process.setProgram(str(path))
        process.setArguments([target])
    process.setWorkingDirectory(str(path.parent))
    if not process.startDetached():
        raise OSError("Could not start the selected viewer.")


def launch(viewer: Viewer, bridge, mount) -> None:
    """Pass one real path to desktop apps. Only media players receive a private URL."""
    with external_libraries():
        if viewer.streams:
            path = Path(viewer.key)
            if not program(path, Path(bridge.name).suffix.lower()).streams:
                raise ValueError("Choose a supported media player.")
            _start(path, bridge.url)
            return
        if not mount or not mount.running:
            raise OSError("The read-only drive is unavailable.")
        target = mount.path / bridge.name
        if viewer.kind == "desktop":
            desktop.launch(viewer.key, target)
        elif viewer.kind == "program":
            _start(Path(viewer.key), str(target))
        else:
            raise ValueError("Unknown viewer.")
