"""Versioned recovery kits, enabled explicitly per unlocked desktop session."""

import secrets
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import storage
from . import layout, recovery


@dataclass(frozen=True)
class Checkpoints:
    directory: Path
    volume: str
    password: str = field(repr=False)

    @classmethod
    def create(cls, folder, password):
        root = Path(folder)
        storage.validate_path(root)
        if not root.is_dir() or storage.in_storage(root) or len(password) < 12:
            raise ValueError(
                "Choose a private backup folder and a password of at least 12 characters."
            )
        return cls(root, storage.volume_key(root), password)

    def save(self, db):
        storage.validate_path(self.directory)
        if storage.volume_key(self.directory) != self.volume:
            raise OSError("Reconnect the original recovery destination.")
        generation = db.execute("SELECT generation FROM layout").fetchone()[0]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = self.directory / f"Library-{stamp}-{generation:012d}-{secrets.token_hex(4)}.bspool"
        recovery.backup(db, path, self.password)
        layout.mark_saved(db)
        return path
