"""Durability settings shared by the transfer journal and file catalogs."""

import os
import sys

from . import transfer


def configure(db):
    # In DELETE journal mode the commit is the directory change removing
    # the journal. Persist that before cleanup can retire an old block on
    # a different volume. FULL alone can lose this change after power loss.
    db.execute("PRAGMA synchronous=EXTRA")
    if sys.platform == "darwin":
        db.execute("PRAGMA fullfsync=ON")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA secure_delete=ON")


def persist_directory(path):
    # SQLite syncs entries in the application directory, not its name in
    # its parent. Retry on the next operation if this fails on first use.
    if os.name == "posix":
        folder = path.absolute().parent
        transfer._sync_dir(folder)
        if not folder.is_mount():
            transfer._sync_dir(folder.parent)
