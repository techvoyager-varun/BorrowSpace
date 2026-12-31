"""Optional, temporary one-file mount using an existing rclone installation."""

import os
import re
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from threading import Event, Lock
from time import monotonic

from .. import _mount_cleanup
from . import access

_START_TIMEOUT = 12
_WINDOWS = sys.platform == "win32"
_MAC = sys.platform == "darwin"
_DRIVER = "WinFsp" if _WINDOWS else "macFUSE" if _MAC else "FUSE3 (fusermount3)"
_HELP = (
    f"Install rclone and {_DRIVER}, then restart Borrow Space. You can still open the local link."
)


def _programs() -> tuple[Path, dict[str, str]]:
    # Avoid the Windows implicit working-directory lookup, PATHEXT scripts and
    # relative entries. Finder may omit both Homebrew locations from PATH.
    cwd = Path.cwd().resolve()
    paths = os.environ.get("PATH", os.defpath).split(os.pathsep)
    if _MAC:
        paths.extend(("/opt/homebrew/bin", "/usr/local/bin", "/sbin"))
    folders = []
    for entry in paths:
        folder = Path(entry)
        if folder.is_absolute() and folder.resolve() != cwd:
            folders.append(folder)
    name = "rclone.exe" if _WINDOWS else "rclone"
    for folder in folders:
        program = folder / name
        if program.is_file() and os.access(program, os.X_OK):
            break
    else:
        raise OSError(_HELP)

    # In particular, do not pass proxies, rclone remotes, config, logging
    # settings or PyInstaller's private shared library search paths.
    keep = {
        "HOME",
        "USER",
        "LANG",
        "TMP",
        "TEMP",
        "TMPDIR",
        "SYSTEMROOT",
        "WINDIR",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_RUNTIME_DIR",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env["PATH"] = os.pathsep.join(map(str, folders))
    return program, env


class Mount:
    """Mount an Access.root_url. Call start in a worker and close before Access.close."""

    path: Path

    def __init__(self, root_url: str):
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/[A-Za-z0-9_-]+/", root_url)
        if not match or int(match[1]) > 65535:
            raise ValueError("Expected a local Borrow Space folder link.")
        self._root_url = root_url
        self._lock = Lock()
        self._closed = Event()
        self._process = None
        self._parent = None
        self._mount_id = None
        self._source = _mount_cleanup.source_name()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self) -> "Mount":
        with self._lock:
            if self._closed.is_set() or self._parent is not None:
                raise RuntimeError("This mount has already started or closed.")
            program, env = _programs()
            env["RCLONE_HTTP_URL"] = self._root_url
            # Ubuntu 24.04 ships rclone 1.60, which rejects --max-buffer-memory.
            # Older builds ignore the environment option. Keep the per-file
            # read buffer and disk cache disabled explicitly on every version.
            env["RCLONE_MAX_BUFFER_MEMORY"] = "8M"
            self._parent = Path(tempfile.mkdtemp(prefix="BorrowSpace-"))
            self.path = self._parent / "File"
            try:
                # WinFsp creates the leaf itself. Unix FUSE needs an empty directory.
                if not _WINDOWS:
                    self.path.mkdir(mode=0o700)
                args = [
                    str(program),
                    "mount",
                    ":http:",
                    str(self.path),
                    "--config=",
                    "--read-only",
                    f"--devname={self._source}",
                    "--volname=BorrowSpace",
                    "--vfs-cache-mode=off",
                    "--buffer-size=0",
                    "--vfs-read-chunk-size=1M",
                    "--vfs-read-chunk-size-limit=1M",
                    "--contimeout=3s",
                    # Let the bridge finish a reconnect or time out first.
                    # A shorter timeout reissues a still-active range request.
                    f"--timeout={access._TIMEOUT + 5}s",
                    "--retries=1",
                    "--low-level-retries=1",
                    "--poll-interval=0",
                    "--log-level=ERROR",
                ]
                self._process = subprocess.Popen(
                    args,
                    shell=False,
                    cwd=self._parent,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    start_new_session=not _WINDOWS,
                )
            except OSError:
                self._cleanup()
                raise OSError(f"Could not start the read-only mount. {_HELP}") from None

        deadline = monotonic() + _START_TIMEOUT
        while not self._closed.is_set() and self._process.poll() is None:
            try:
                files = list(self.path.iterdir())
                if len(files) == 1 and files[0].is_file() and not self._closed.is_set():
                    self._mount_id = _mount_cleanup.mount_id(self.path, self._source)
                    return self
            except OSError:
                pass  # The mountpoint may not exist until the driver is ready.
            if monotonic() >= deadline:
                break
            self._closed.wait(0.1)
        self.close()
        raise OSError(f"Could not open the read-only folder. {_HELP}")

    def _cleanup(self):
        _mount_cleanup.detach_failed(self.path, self._mount_id, self._source)
        # Never traverse or recursively remove a mountpoint.
        for folder in (self.path, self._parent):
            with suppress(OSError):
                folder.rmdir()

    def close(self) -> None:
        self._closed.set()
        with self._lock:
            if self._parent is None:
                return
            proc = self._process
            if self.running:
                # Foreground rclone unmounts on SIGTERM. WinFsp detaches on process exit.
                with suppress(ProcessLookupError):
                    proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        raise OSError("Close open files, then retry unmounting.") from None
            self._cleanup()
            self._parent = None
