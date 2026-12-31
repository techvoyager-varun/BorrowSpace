"""Portable names and verified, non-overwriting writes on local storage."""

import os
import re
import secrets
from pathlib import Path

from . import storage
from .transfer import Conflict, publish, sync_file


def _safe_name(name):
    if (
        not isinstance(name, str)
        or not name
        or name.startswith((".", "~$"))
        or name.endswith((" ", "."))
        or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069\ud800-\udfff]', name)
        or re.fullmatch(
            r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0].rstrip(), re.I
        )
        or len(name.encode()) > 255
        or Path(name).suffix.lower()
        in storage._APP_EXTENSIONS | {".bsw", ".bskeys", ".bsc", ".bspool"}
    ):
        raise ValueError("Choose an ordinary file with a portable name.")
    return name


def _write_file(path, chunks, verify):
    """Stage beside a new destination. Never replace a pre-existing name."""
    storage.validate_path(path)
    if storage.in_storage(path) or path.exists() or not path.parent.is_dir():
        raise ValueError(
            "Choose a new name in a private local folder outside Borrow Space storage."
        )
    volume = storage.volume_key(path.parent)
    tmp = path.with_name(".bs-" + secrets.token_hex(16) + ".partial")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(tmp, flags, 0o600), "wb") as stream:
        inode = os.fstat(stream.fileno()).st_ino
        try:
            for data in chunks:
                if stream.write(data) != len(data):
                    raise OSError("Incomplete write.")
            sync_file(stream)
            stream.close()
            verify(tmp)
            if storage.volume_key(path.parent) != volume:
                raise Conflict("The destination drive changed.")
            publish(tmp, path)
        finally:
            stream.close()
            try:
                if tmp.lstat().st_ino == inode:
                    tmp.unlink()
            except FileNotFoundError:
                pass
    verify(path)
    if storage.volume_key(path.parent) != volume:
        raise Conflict("The destination drive changed.")
