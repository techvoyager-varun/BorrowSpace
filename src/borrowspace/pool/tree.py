"""The writable drive's directory namespace. Catalog paths never address host files."""

import errno
import hashlib
import time
import unicodedata
from itertools import chain
from pathlib import Path

from .. import storage
from ..wireless.library import _safe_name
from . import layout
from .blocks import MAX_SIZE

SCHEMA = """
CREATE TABLE IF NOT EXISTS directories(
    folded TEXT PRIMARY KEY, name TEXT NOT NULL, mtime INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS mount_settings(
    id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL CHECK(mode IN ('fixed','auto'))
);
"""
VERSION = 4
_TEMP = {".partial", ".part", ".crdownload", ".download"}


def _fold(name):
    return unicodedata.normalize("NFC", name).casefold()


def fold_name(name):
    """Validate a single file component, including temporary browser suffixes."""
    if not isinstance(name, str):
        raise ValueError("Choose a portable name.")
    suffix = Path(name).suffix
    if suffix.lower() in _TEMP:
        _safe_name(name[: -len(suffix)])
        if len(name.encode()) > 255:
            raise ValueError("Choose a shorter name.")
    else:
        _safe_name(name)
    return _fold(name)


def key(name, *, directory=False):
    if not isinstance(name, str) or name.count("/") >= 64 or len(name) > 4095:
        raise ValueError("Choose a shorter path.")
    segments = name.split("/")
    for segment in segments[:-1] if not directory else segments:
        _safe_name(segment)
        if storage.in_storage(Path(segment)):
            raise ValueError("Choose a different folder name.")
    if not directory:
        fold_name(segments[-1])
    if len(name.encode()) > 4095:
        raise ValueError("Choose a shorter path.")
    return _fold(name)


def export_name(name):
    """Export a single checked filename without presenting a partial download as complete."""
    key(name)
    leaf = name.rsplit("/", 1)[-1]
    suffix = Path(leaf).suffix
    if suffix.lower() in _TEMP:
        marker = ".incomplete"
        if len((leaf + marker).encode()) > 255:
            # Preserve the original temporary suffix and distinguish long
            # Unicode names that differ only beyond the shortened prefix.
            tag = hashlib.sha256(leaf.encode()).hexdigest()[:12]
            tail = f"-{tag}{suffix}{marker}"
            prefix = leaf.encode()[: 255 - len(tail)].decode("utf-8", errors="ignore")
            leaf = prefix + tail
        else:
            leaf += marker
    return _safe_name(leaf)


def destination(db, name, *, directory=False):
    """Resolve the actual spelling of each parent before creating its child."""
    key(name, directory=directory)
    parent, _, leaf = name.rpartition("/")
    if not parent:
        return leaf
    found = db.execute("SELECT name FROM directories WHERE folded=?", (_fold(parent),)).fetchone()
    if not found:
        if db.execute("SELECT 1 FROM files WHERE folded=?", (_fold(parent),)).fetchone():
            raise NotADirectoryError(errno.ENOTDIR, "The parent is a file.")
        raise FileNotFoundError(errno.ENOENT, "The parent folder does not exist.")
    normalized = f"{found[0]}/{leaf}"
    key(normalized, directory=directory)
    return normalized


def directory(pool, name):
    with pool._db() as db:
        return db.execute(
            "SELECT name,mtime FROM directories WHERE folded=?", (key(name),)
        ).fetchone()


def _bounds(folded):
    # All descendants start with the literal slash (U+002F). Do not interpret
    # user names containing '%' or '_' as SQL LIKE patterns.
    return folded + "/", folded + "0"


def children(pool, name):
    prefix = key(name) if name else ""
    with pool._db() as db:
        if (
            name
            and not db.execute("SELECT 1 FROM directories WHERE folded=?", (prefix,)).fetchone()
        ):
            if db.execute("SELECT 1 FROM files WHERE folded=?", (prefix,)).fetchone():
                raise NotADirectoryError(errno.ENOTDIR, "Expected a directory.")
            raise FileNotFoundError(errno.ENOENT, "Folder does not exist.")
        # Names are canonicalized at entry and during recovery. Use the folded
        # path for the index range and slash count, keeping original casing.
        result = []
        for table in ("directories", "files"):
            if name:
                cursor = db.execute(
                    f"SELECT name FROM {table} WHERE folded >= ? AND folded < ? "
                    "AND instr(substr(folded,?),'/')=0 ORDER BY rowid DESC",
                    (*_bounds(prefix), len(prefix) + 2),
                )
            else:
                cursor = db.execute(
                    f"SELECT name FROM {table} WHERE instr(folded,'/')=0 ORDER BY rowid DESC"
                )
            result.extend(row[0].rsplit("/", 1)[-1] for row in cursor)
        return result


def _free(db, folded):
    if db.execute(
        "SELECT 1 FROM files WHERE folded=? UNION ALL SELECT 1 FROM directories WHERE folded=? "
        "UNION ALL SELECT 1 FROM transfer_jobs WHERE folded=? LIMIT 1",
        (folded,) * 3,
    ).fetchone():
        raise FileExistsError(errno.EEXIST, "That name is already in use.")


def mkdir(pool, name):
    with pool._writer() as db, db:
        name = destination(db, name, directory=True)
        folded = _fold(name)
        _free(db, folded)
        if not any(d.online for d in pool.drives()):
            raise OSError(errno.EIO, "Reconnect storage before creating a folder.")
        db.execute("INSERT INTO directories VALUES(?,?,?)", (folded, name, time.time_ns()))
        # The format switch commits atomically with the first directory.
        db.execute(f"PRAGMA user_version={VERSION}")
        layout.dirty(db)


def keep_access_checks(db, ident):
    """Carry only current checks into a metadata-only revision in the same transaction."""
    # A rename must invalidate open readers, but the verified bytes and their
    # locations did not change. Losing this test would let automatic balancing
    # move a traveller's only local copy. Never promote stale or failed tests.
    db.execute(
        "UPDATE access_checks SET revision=revision+1 WHERE file_id=? "
        "AND revision=(SELECT version FROM files WHERE id=?)",
        (ident, ident),
    )


def touch(pool, name, mtime):
    if type(mtime) is not int or not 0 <= mtime <= MAX_SIZE:
        raise ValueError("Unsupported modification time.")
    folded = key(name)
    with pool._writer() as db, db:
        if not db.execute(
            "UPDATE directories SET mtime=? WHERE folded=?", (mtime, folded)
        ).rowcount:
            item = pool.lookup(name)
            if not item.online:
                raise OSError(errno.EIO, "Reconnect storage before changing this file.")
            keep_access_checks(db, item.id)
            db.execute("UPDATE files SET mtime=?,version=version+1 WHERE id=?", (mtime, item.id))
        layout.dirty(db)


def rmdir(pool, name):
    folded = key(name)
    with pool._writer() as db, db:
        if db.execute("SELECT 1 FROM files WHERE folded=?", (folded,)).fetchone():
            raise NotADirectoryError(errno.ENOTDIR, "Expected a folder.")
        bounds = _bounds(folded)
        if db.execute(
            "SELECT 1 FROM files WHERE folded>=? AND folded<? UNION ALL "
            "SELECT 1 FROM directories WHERE folded>=? AND folded<? LIMIT 1",
            bounds + bounds,
        ).fetchone():
            raise OSError(errno.ENOTEMPTY, "Folder is not empty.")
        if not db.execute("DELETE FROM directories WHERE folded=?", (folded,)).rowcount:
            raise FileNotFoundError(errno.ENOENT, "Folder does not exist.")
        layout.dirty(db)


def move_directory(pool, old, new):
    """Either publish the entire rename or keep every prior path and file ID."""
    before = key(old, directory=True)
    with pool._writer() as db, db:
        old_row = db.execute("SELECT name FROM directories WHERE folded=?", (before,)).fetchone()
        if not old_row:
            raise FileNotFoundError(errno.ENOENT, "Folder does not exist.")
        new = destination(db, new, directory=True)
        after = _fold(new)
        if after.startswith(before + "/"):
            raise OSError(errno.EINVAL, "Cannot move a folder into itself.")
        if old_row[0] == new:
            return
        if after != before:
            _free(db, after)
        cut = len(old_row[0])
        bounds = _bounds(before)
        # Snapshot the rows before updating the same index. All paths use the
        # actual spelling of the parent, even on a case insensitive mount.
        dirs = db.execute(
            "SELECT name,folded FROM directories WHERE folded=? OR (folded>=? AND folded<?)",
            (before, *bounds),
        ).fetchall()
        files = db.execute(
            "SELECT name,id FROM files WHERE folded>=? AND folded<?", bounds
        ).fetchall()
        if files:
            wanted = {row[1] for row in files}
            if any(not f.online for f in pool.items() if f.id in wanted):
                raise OSError(errno.EIO, "Reconnect storage before moving this folder.")
        for path, ident in files:
            name = new + path[cut:]
            keep_access_checks(db, ident)
            db.execute(
                "UPDATE files SET name=?,folded=?,version=version+1 WHERE id=?",
                (name, key(name), ident),
            )
        for path, folded in dirs:
            name = new + path[cut:]
            db.execute(
                "UPDATE directories SET name=?,folded=? WHERE folded=?",
                (name, key(name, directory=True), folded),
            )
        layout.dirty(db)


def validate_snapshot(files, folders):
    """Validate the complete tree, including empty folders, before any use."""
    seen = {}
    for name, mtime in folders:
        folded = key(name, directory=True)
        if type(mtime) is not int or not 0 <= mtime <= MAX_SIZE or folded in seen:
            raise ValueError("Invalid directory in library backup.")
        seen[folded] = name
    for entry in chain(seen.values(), (row[1] for row in files)):
        if not isinstance(entry, str):
            raise ValueError("Invalid path in library backup.")
        parent = entry.rpartition("/")[0]
        if parent and seen.get(_fold(parent)) != parent:
            raise ValueError("Missing parent in library backup.")
    for row in files:
        if key(row[1]) in seen:
            raise ValueError("A backup file and directory share a name.")
