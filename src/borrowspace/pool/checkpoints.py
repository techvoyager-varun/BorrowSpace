"""Versioned recovery kits, enabled explicitly per unlocked desktop session."""

import secrets
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import storage, transfer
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

    def _validate(self):
        storage.validate_path(self.directory)
        if storage.volume_key(self.directory) != self.volume:
            raise OSError("Reconnect the original recovery destination.")

    def _path(self, db):
        self._validate()
        generation = db.execute("SELECT generation FROM layout").fetchone()[0]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return self.directory / f"Library-{stamp}-{generation:012d}-{secrets.token_hex(4)}.bspool"

    def stage(self, db):
        """Never expose an uncommitted map as a usable recovery kit."""
        path = self._path(db).with_suffix(".bspool.pending")
        digest = recovery.backup(db, path, self.password, True)
        return path, digest

    def publish(self, pending, digest):
        self._validate()
        target = pending.with_suffix("")
        transfer.inspect_copy(pending, digest)
        transfer.publish(pending, target)
        transfer.inspect_copy(target, digest)

    def save(self, db):
        path = self._path(db)
        recovery.backup(db, path, self.password)
        layout.mark_saved(db)
        return path
