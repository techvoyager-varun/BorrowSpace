"""Local catalog for a seekable, encrypted multi-volume drive.

Only the catalog publishes writes. Until a transaction commits, new blocks are
disposable and the previous revision remains intact. No source file is retired.
"""

import errno
import hashlib
import os
import secrets
import sqlite3
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import _database, storage, transfer
from ..engine import _exclusive
from ..wireless.library import _check_source, _safe_name, _write_file
from . import layout, tree
from .blocks import (
    BLOCK,
    MAX_SIZE,
    OVERHEAD,
    RESERVE,
    WIRELESS,
    Drive,
    Part,
    check_id,
    discover,
    initialize,
    read_block,
    retire_block,
    seal,
    space_error,
    write_block,
)
from .tree import fold_name

_SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id TEXT PRIMARY KEY, folder TEXT NOT NULL, quota INTEGER NOT NULL, volume TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, folded TEXT UNIQUE NOT NULL,
    size INTEGER NOT NULL, mtime INTEGER NOT NULL, secret BLOB NOT NULL, version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS parts (
    file_id TEXT REFERENCES files(id) NOT NULL, number INTEGER NOT NULL,
    disk TEXT REFERENCES members(id) NOT NULL, blob TEXT UNIQUE NOT NULL,
    length INTEGER NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(file_id, number)
);
CREATE INDEX IF NOT EXISTS disk_usage ON parts(disk, length);
CREATE TABLE IF NOT EXISTS garbage(
    disk TEXT REFERENCES members(id) NOT NULL, blob TEXT PRIMARY KEY, digest TEXT NOT NULL
);
"""

# Keep the cost of a seek independent of the number of blocks in the file.
# These derived counts change in the same transaction as the block map. A
# recovered catalog regenerates them from authenticated parts, never a snapshot.
_COVERAGE = """
CREATE TABLE IF NOT EXISTS coverage(
    file_id TEXT REFERENCES files(id), disk TEXT REFERENCES members(id),
    blocks INTEGER NOT NULL, bytes INTEGER NOT NULL, PRIMARY KEY(file_id, disk)
);
CREATE INDEX IF NOT EXISTS by_disk ON coverage(disk, blocks, bytes);
CREATE TRIGGER IF NOT EXISTS placed AFTER INSERT ON parts BEGIN
    INSERT INTO coverage VALUES(NEW.file_id,NEW.disk,1,NEW.length)
    ON CONFLICT(file_id,disk) DO UPDATE SET blocks=blocks+1, bytes=bytes+NEW.length;
END;
CREATE TRIGGER IF NOT EXISTS retired AFTER DELETE ON parts BEGIN
    UPDATE coverage SET blocks=blocks-1, bytes=bytes-OLD.length
        WHERE file_id=OLD.file_id AND disk=OLD.disk;
    DELETE FROM coverage WHERE file_id=OLD.file_id AND disk=OLD.disk AND blocks=0;
END;
"""


def _count(size):
    return (size + BLOCK - 1) // BLOCK


def _size(value):
    if type(value) is not int or not 0 <= value <= MAX_SIZE:
        raise ValueError("Invalid size or offset.")
    return value


def _ignore(done, total):
    pass


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    size: int
    online: bool
    parts: int
    drives: int
    mtime_ns: int
    revision: int


def _upgrade(db):
    if db.execute("PRAGMA user_version").fetchone()[0] < 3:
        db.execute("PRAGMA user_version=3")


def _pin_xfs_members(db):
    """Replace obsolete numeric XFS keys only after checking their member markers."""
    rows = db.execute(
        "SELECT id,folder,quota,volume FROM members WHERE volume GLOB 'xfs:[0-9]*'"
    ).fetchall()
    if not rows:
        return
    with db:
        for row in rows:
            drive = discover(*row, 0, measure=False)
            if not drive.online:
                continue
            if db.execute("SELECT 1 FROM members WHERE volume=?", (drive.volume,)).fetchone():
                raise ValueError("Two storage folders identify the same XFS drive.")
            db.execute("UPDATE members SET volume=? WHERE id=?", (drive.volume, drive.id))


def _members(db, peers):
    rows = db.execute(
        """SELECT m.id,m.folder,m.quota,m.volume,
        COALESCE((SELECT SUM(bytes + blocks * ?) FROM coverage WHERE disk=m.id),0)
        + COALESCE((SELECT SUM(length + ?) FROM copies WHERE disk=m.id),0)
        + COALESCE((SELECT SUM(length + ?) FROM job_blocks WHERE disk=m.id),0)
        FROM members m ORDER BY m.rowid""",
        (OVERHEAD, OVERHEAD, OVERHEAD),
    )
    return {d.id: d for d in (discover(*row, peers=peers) for row in rows)}


def _read_members(db, peers, item_id):
    # Seeks still validate every required marker and connection. Avoid querying
    # unrelated disks, volume labels, quotas and filesystem free space on each read.
    rows = db.execute(
        """SELECT id, folder, quota, volume FROM members m
           WHERE EXISTS(SELECT 1 FROM coverage WHERE file_id=? AND disk=m.id)
              OR EXISTS(SELECT 1 FROM copies WHERE file_id=? AND disk=m.id)""",
        (item_id, item_id),
    )
    return {row[0]: discover(*row, 0, peers=peers, measure=False) for row in rows}


def _items(db, drives, ident=None, availability=None):
    rows = db.execute(
        """SELECT f.id, f.name, f.size,f.mtime, f.version, p.disk, COALESCE(p.blocks,0)
         FROM files f LEFT JOIN coverage p ON f.id=p.file_id
         """
        + ("WHERE f.id=? " if ident is not None else "")
        + "ORDER BY f.rowid DESC",
        (ident,) if ident is not None else (),
    )
    items = {}
    for key, name, size, mtime, version, disk, count in rows:
        item = items.get(key, Item(key, name, size, True, 0, 0, mtime, version))
        online = item.online and (disk is None or disk in drives and drives[disk].online)
        items[key] = replace(
            item,
            online=online,
            parts=item.parts + count,
            drives=item.drives + int(disk is not None),
        )
    for item in items.values():
        if item.parts != _count(item.size):
            raise OSError("Incomplete block map. Check your recovery backup.")
        if (
            not item.online
            and db.execute("SELECT 1 FROM copies WHERE file_id=? LIMIT 1", (item.id,)).fetchone()
        ):
            online = frozenset(d for d in drives if drives[d].online)
            if availability is None:
                available = layout.covers(db, item.id, online)
            else:
                # Each seek still checks the file revision, markers and peer state.
                # Only reuse the map calculation for an unchanged set of locations.
                generation = db.execute("SELECT generation FROM layout").fetchone()[0]
                key = item.id, item.revision, generation, online
                if key not in availability:
                    availability.clear()
                    availability[key] = layout.covers(db, item.id, online)
                available = availability[key]
            item = replace(item, online=available)
        yield item


def _get(db, drives, ident, availability=None):
    item = next(_items(db, drives, ident, availability), None)
    if item is None:
        raise FileNotFoundError(errno.ENOENT, "File no longer exists.")
    return item


def _require(db, drives, item, availability=None):
    current = _get(db, drives, item.id, availability)
    if replace(current, online=True) != replace(item, online=True):
        raise OSError("File changed. Refresh and try again.")
    if not current.online:
        raise OSError("Reconnect all drives used by this file.")
    row = db.execute(
        "SELECT secret FROM files WHERE id=? AND version=?", (item.id, item.revision)
    ).fetchone()
    if row is None:
        raise OSError("File changed. Refresh and try again.")
    return row[0]


def _parts(db, item, start=0, end=None):
    end = item.parts if end is None else end
    cursor = db.execute(
        """SELECT number,disk,blob,length,digest FROM parts
            WHERE file_id=? AND number>=? AND number<? ORDER BY number""",
        (item.id, start, end),
    )
    for number in range(start, end):
        row = cursor.fetchone()
        if row is None or row[0] != number or row[3] != min(BLOCK, item.size - number * BLOCK):
            raise OSError("Incomplete block map. Check your recovery backup.")
        yield Part(*row)


def _new_name(db, name, ident=None, *, nested=False):
    folded = tree.key(name) if nested else fold_name(name)
    if db.execute("SELECT 1 FROM directories WHERE folded=?", (folded,)).fetchone():
        raise FileExistsError(errno.EEXIST, "A folder with this name already exists.")
    if db.execute("SELECT 1 FROM transfer_jobs WHERE folded=?", (folded,)).fetchone():
        raise FileExistsError(errno.EEXIST, "A transfer already uses this name.")
    row = db.execute("SELECT id FROM files WHERE folded=?", (folded,)).fetchone()
    if row and row[0] != ident:
        raise FileExistsError(errno.EEXIST, "A file with this name already exists.")
    return folded


def _read_exact(stream, count):
    buf = bytearray()
    while len(buf) < count:
        data = stream.read(count - len(buf))
        if not data:
            raise OSError("The source ended early.")
        buf.extend(data)
    return bytes(buf)


def file_capacity(capacities):
    """Largest new file that fits. Only the final block may be shorter than 1 MiB."""
    full = tail = 0
    for free in capacities:
        blocks, remainder = divmod(max(0, free), BLOCK + OVERHEAD)
        full += blocks * BLOCK
        tail = max(tail, remainder - OVERHEAD)
    return min(MAX_SIZE, full + tail)


class _Placement:
    """Round-robin across online volumes. Spill to a member with remaining capacity."""

    def __init__(self, drives, retired, start, policy="spread"):
        self.options = [d for d in drives.values() if d.online]
        if not self.options:
            raise OSError("Add or reconnect a storage drive first.")
        self.left = {d.id: d.free for d in self.options}
        for d in self.options:
            if d.limit and retired[d.id]:
                # Replaced blocks count against disk free space until commit, but
                # their quota can immediately be reused by their replacement.
                physical = d.peer.free if d.wireless else storage.volume(d.root).free - RESERVE
                self.left[d.id] = max(0, min(physical, d.limit - d.used + retired[d.id]))
        self.policy = policy
        if policy == "local":
            self.options.sort(key=lambda d: d.wireless)
        elif policy == "spare" and self.options[0].id == next(iter(drives)):
            # The preference names the first registered location. If it is
            # offline, the remaining drives keep their original priority.
            self.options = self.options[1:] + self.options[:1]
        self.next = start % len(self.options)

    def take(self, length):
        required = length + OVERHEAD
        for candidate in self.options:
            drive = candidate
            if self.policy == "spread":
                drive = self.options[self.next]
                self.next = (self.next + 1) % len(self.options)
            if self.left[drive.id] >= required:
                self.left[drive.id] -= required
                return drive
        raise space_error()


def _stage(db, drives, ident, key, start, size, retired, chunks, tick):
    placement = _Placement(
        drives, retired, start, db.execute("SELECT policy FROM layout").fetchone()[0]
    )
    if size - start * BLOCK > file_capacity(placement.left.values()):
        raise space_error()
    cipher = AESGCM(key)
    parts = []
    # Limit both work in flight and memory regardless of the file size.
    with ThreadPoolExecutor(max_workers=min(4, len(placement.options))) as workers:
        iterator = iter(chunks)
        for base in range(start, _count(size), 4):
            batch = []
            for number in range(base, min(base + 4, _count(size))):
                data = next(iterator, None)
                if data is None or len(data) != min(BLOCK, size - number * BLOCK):
                    raise OSError("Incomplete block write.")
                drive = placement.take(len(data))
                part, raw = seal(cipher, ident, number, drive, data)
                batch.append((drive, part, raw))
            with db:
                db.executemany(
                    "INSERT INTO garbage VALUES (?,?,?)",
                    [(p.disk, p.blob, p.digest) for _, p, _ in batch],
                )
            tasks = [workers.submit(write_block, *entry) for entry in batch]
            for (_, part, _), future in zip(batch, tasks, strict=True):
                future.result()
                parts.append(part)
                tick(part.number * BLOCK + part.length, size)
        # Run any final checks in the input iterator before publishing.
        if next(iterator, None) is not None:
            raise OSError("Unexpected extra data.")
    return parts


def _check_wireless_object(drive, blob, length):
    # A zero-length read at the expected end checks presence and minimum
    # length through both the live connection and the mount relay.
    drive.check()
    try:
        drive.peer.read(blob, length + OVERHEAD, 0)
    except OSError as exc:
        raise OSError(
            "Wireless file data is unavailable or incomplete. "
            "Reconnect the original storage and check the file before retrying."
        ) from exc


def _publish(
    db,
    drives,
    ident,
    name,
    size,
    secret,
    parts,
    old=None,
    start=0,
    end=None,
    *,
    tick=_ignore,
    change=None,
):
    used = set()
    for part in parts:
        used.add(part.disk)
        drive = drives[part.disk]
        if drive.wireless:
            # A later upload to this host cannot confirm an earlier object.
            _check_wireless_object(drive, part.blob, part.length)
            # This final pass can take time on a slow link. Keep Pause
            # responsive before committing even when all bytes are stored.
            tick(size, size)
    if old and old.drives and any(d.wireless and d.id not in used for d in drives.values()):
        # An edit may only change the local tail of a file whose earlier
        # blocks still depend on another computer.
        for (disk,) in db.execute("SELECT disk FROM coverage WHERE file_id=?", (ident,)):
            if drives[disk].wireless and disk not in used:
                row = db.execute(
                    """SELECT blob,length FROM parts
                       WHERE file_id=? AND disk=? ORDER BY number LIMIT 1""",
                    (ident, disk),
                ).fetchone()
                if row is None:
                    raise OSError("Incomplete block map. Check your recovery backup.")
                _check_wireless_object(drives[disk], *row)
                used.add(disk)
    for disk in used:
        drives[disk].check()
    # Edits retire blocks used by the previous recovery kit. Keep the
    # transaction open until the new map has been staged successfully.
    with change if change is not None else db:
        if old is None:
            db.execute(
                "INSERT INTO files VALUES(?,?,?,?,?,?,1)",
                (ident, name, tree.key(name), size, time.time_ns(), secret),
            )
        else:
            _retire(db, ident, start, end)
            db.execute(
                "UPDATE files SET size=?,mtime=?,version=version+1 WHERE id=?",
                (size, time.time_ns(), ident),
            )
        db.executemany("INSERT INTO parts VALUES(?,?,?,?,?,?)", ((ident, *p) for p in parts))
        db.executemany("DELETE FROM garbage WHERE blob=?", ((p.blob,) for p in parts))
        item = _get(db, drives, ident)
    return item


def _read_any(db, cipher, ident, part, drives, cache=None):
    def fetch(p):
        drive = drives.get(p.disk)
        if not drive or not drive.online:
            raise OSError("Reconnect the drive containing this file.")
        key = (p, drive.peer)
        if cache is not None and key in cache:
            cache.move_to_end(key)
            return cache[key]
        data = read_block(cipher, ident, p, drive)
        if cache is not None:
            cache[key] = data
            if len(cache) > 8:
                cache.popitem(last=False)
        return data

    def candidates():
        # A sleeping computer can look connected until a request times out.
        # Read a prepared local block first, still verifying it normally.
        primary = drives.get(part.disk)
        if primary and not primary.wireless:
            yield part
        wireless = []
        for row in db.execute(
            "SELECT number,disk,blob,length,digest FROM copies WHERE file_id=? AND number=?",
            (ident, part.number),
        ):
            drive = drives.get(row[1])
            if row[3] != part.length or not drive or not drive.online:
                continue
            if drive.wireless:
                wireless.append(Part(*row))
            else:
                yield Part(*row)
        if primary and primary.wireless:
            yield part
        yield from wireless

    error = None
    for candidate in candidates():
        try:
            return fetch(candidate)
        except OSError as exc:
            error = error or exc
    if error:
        raise error
    raise OSError("Storage changed. Refresh and try again.")


def _retire(db, ident, start, end):
    where = " WHERE file_id=? AND number>=? AND number<?"
    db.execute(
        "INSERT INTO garbage SELECT disk,blob,digest FROM copies" + where, (ident, start, end)
    )
    db.execute("DELETE FROM copies" + where, (ident, start, end))
    db.execute(
        "INSERT INTO garbage SELECT disk,blob,digest FROM parts" + where, (ident, start, end)
    )
    db.execute("DELETE FROM parts" + where, (ident, start, end))


def _clean(db, peers):
    if not db.execute("SELECT 1 FROM garbage LIMIT 1").fetchone():
        return
    if layout.cleanup_held(db):
        return
    drives = _members(db, peers)
    cleaned = []
    local = {}
    for disk, blob, digest in db.execute("""SELECT disk,blob,digest FROM garbage g
        WHERE NOT EXISTS(SELECT 1 FROM parts WHERE blob=g.blob)
        AND NOT EXISTS(SELECT 1 FROM copies WHERE blob=g.blob)
        AND NOT EXISTS(SELECT 1 FROM job_blocks WHERE blob=g.blob)"""):
        if disk not in drives or not drives[disk].online:
            continue
        try:
            retire_block(drives[disk], blob, digest)
        except (OSError, ValueError):
            continue
        if drives[disk].wireless:
            cleaned.append((blob,))
        else:
            local.setdefault(disk, []).append((blob,))
    # The catalog and the blocks can be on different disks. Flush each
    # directory once before forgetting its cleanup records, even on a retry
    # where the previous unlink succeeded but its directory flush failed.
    for disk, blobs in local.items():
        drive = drives[disk]
        try:
            drive.check()
            transfer._sync_dir(drive.root)
            drive.check()
        except (OSError, ValueError):
            continue
        cleaned.extend(blobs)
    with db:
        db.executemany("DELETE FROM garbage WHERE blob=?", cleaned)


class Pool:
    def __init__(self, path, *, peers=None):
        self.peers = dict(peers or {})
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.automatic = None
        self.kit_error = False
        self._availability = {}
        self._guard = threading.RLock()
        if os.name != "nt":
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        with self._db() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > tree.VERSION:
                raise ValueError("Update Borrow Space before opening this virtual drive.")
            if not version:
                db.executescript(
                    "BEGIN IMMEDIATE;\n"
                    + _SCHEMA
                    + _COVERAGE
                    + """
                    INSERT OR IGNORE INTO coverage
                        SELECT file_id,disk,COUNT(*),SUM(length) FROM parts GROUP BY file_id,disk;
                    PRAGMA user_version=1;
                    COMMIT;
                """
                )

            from .jobs import SCHEMA as JOB_SCHEMA

            db.executescript(layout.SCHEMA + JOB_SCHEMA + tree.SCHEMA)
            self.kit_error = layout.cleanup_held(db)
        _database.persist_directory(self.path)

    @property
    def policy(self):
        with self._db() as db:
            return db.execute("SELECT policy FROM layout").fetchone()[0]

    def set_policy(self, policy):
        if policy not in ("spread", "local", "spare"):
            raise ValueError("Choose a valid storage policy.")
        with self._writer() as db, db:
            db.execute("UPDATE layout SET policy=?", (policy,))

    def needs_backup(self):
        with self._db() as db:
            return bool(
                db.execute(
                    "SELECT saved!=generation AND EXISTS(SELECT 1 FROM members) FROM layout"
                ).fetchone()[0]
            )

    @contextmanager
    def _db(self):
        with self._guard, closing(sqlite3.connect(self.path)) as db:
            _database.configure(db)
            yield db

    @contextmanager
    def _writer(self, *, saving_kit=False):
        with self._db() as db, _exclusive(self.path):
            if not saving_kit and layout.cleanup_held(db):
                raise OSError(
                    "Save a new kit in Recovery before changing files or retrying cleanup."
                )
            _pin_xfs_members(db)
            try:
                yield db
            finally:
                db.rollback()
                self._refresh_kit(db)
                _clean(db, self.peers)

    @contextmanager
    def _verified_change(self, db):
        """Commit a relocation, then publish its kit, then allow old blocks to go."""
        pending = None
        auto = self.automatic
        with db:
            yield
            if auto and db.execute("SELECT 1 FROM layout WHERE generation!=saved").fetchone():
                pending = auto.stage(db)
                layout.hold_cleanup(db)
        if pending:
            # A crash anywhere from commit to mark_saved leaves the old blocks
            # intact and forces a fresh kit before the next destructive write.
            self.kit_error = True
            try:
                auto.publish(*pending)
                with db:
                    layout.mark_saved(db)
            except (OSError, ValueError, sqlite3.Error) as exc:
                raise OSError(
                    "Storage changed. Old parts retained. Save a new kit in Recovery."
                ) from exc
            self.kit_error = False

    def enable_backups(self, folder, password):
        from .checkpoints import Checkpoints

        auto = Checkpoints.create(folder, password)
        with self._writer(saving_kit=True) as db, db:
            path = auto.save(db)
            self.automatic = auto
            self.kit_error = False
            return path

    def _refresh_kit(self, db):
        if layout.cleanup_held(db):
            self.kit_error = True
            return
        if (
            self.automatic
            and db.execute(
                "SELECT 1 FROM layout WHERE generation!=saved AND EXISTS(SELECT 1 FROM members)"
            ).fetchone()
        ):
            try:
                with db:
                    self.automatic.save(db)
            except (OSError, ValueError, sqlite3.Error):
                self.kit_error = True
            else:
                self.kit_error = False

    def checkpoint_after_mount(self):
        """The mount process can edit the catalog but never receives the kit password."""
        if self.automatic:
            try:
                with self._db() as db, _exclusive(self.path):
                    self._refresh_kit(db)
            except (OSError, ValueError, sqlite3.Error):
                self.kit_error = True

    def pending_cleanup(self):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM garbage").fetchone()[0]

    def cleanup(self):
        with self._writer():
            pass
        return self.pending_cleanup()

    def drives(self):
        with self._db() as db:
            return list(_members(db, self.peers).values())

    def affected(self, drive_id):
        """List only files that actually require this drive, without fetching any data."""
        with self._db() as db:
            drives = _members(db, self.peers)
            online = {d.id for d in drives.values() if d.online and d.id != drive_id}
            keys = {
                r[0]
                for r in db.execute(
                    "SELECT file_id FROM coverage WHERE disk=? UNION SELECT file_id FROM copies WHERE disk=?",
                    (drive_id, drive_id),
                )
            }
            return [
                f
                for f in _items(db, drives)
                if f.id in keys and not layout.covers(db, f.id, online)
            ]

    def add_wireless(self, peer, limit=0):
        """An invitation authorizes a session. Only the vault ID survives closing the app."""
        _size(limit)
        vault = check_id(peer.vault_id)
        volume = WIRELESS + vault
        with self._writer() as db:
            if db.execute("SELECT 1 FROM members WHERE volume=?", (volume,)).fetchone():
                raise ValueError("This computer is already registered. Choose Reconnect.")
            ident = secrets.token_hex(16)
            drive = discover(ident, "", limit, volume, 0, peers={vault: peer})
            drive.check()
            with db:
                db.execute("INSERT INTO members VALUES(?,?,?,?)", (ident, "", limit, volume))
                # Older clients must not treat a wireless member as a local path.
                if db.execute("PRAGMA user_version").fetchone()[0] < 2:
                    db.execute("PRAGMA user_version=2")
            self.peers[vault] = peer
            return drive

    def reconnect(self, drive_id, peer):
        with self._db() as db:
            drive = _members(db, self.peers).get(drive_id)
            if not drive or not drive.wireless or peer.vault_id != drive.vault_id:
                raise ValueError("This invitation belongs to a different storage folder.")
            if drive.online:
                raise ValueError("Disconnect this computer first.")
            if peer.closed:
                raise OSError("The connection has already closed.")
            self.peers[drive.vault_id] = peer
            return _members(db, self.peers)[drive_id]

    def _drop_peer(self, vault_id):
        peer = self.peers.pop(vault_id, None)
        if peer is not None:
            peer.close()

    def disconnect(self, drive_id):
        with self._db() as db:
            drive = _members(db, self.peers).get(drive_id)
            if not drive or not drive.wireless:
                raise ValueError("Choose a wireless computer.")
            self._drop_peer(drive.vault_id)

    def close(self):
        with self._guard:
            self.automatic = None
            for vault_id in tuple(self.peers):
                self._drop_peer(vault_id)

    def reader(self, item):
        from .reader import Reader

        return Reader(self, item)

    def add_drive(self, folder: Path, limit=0):
        folder = Path(folder)
        _size(limit)
        storage.validate_path(folder)
        if storage.in_storage(folder) or not folder.is_dir():
            raise ValueError("Choose an existing local folder outside Borrow Space storage.")
        volume = storage.volume(folder)
        with self._writer() as db:
            if (
                volume.fs == "xfs"
                and db.execute("SELECT 1 FROM members WHERE volume GLOB 'xfs:[0-9]*'").fetchone()
            ):
                raise ValueError("Reconnect the original XFS drives before adding another.")
            if db.execute("SELECT 1 FROM members WHERE volume=?", (volume.key,)).fetchone():
                raise ValueError("Choose a folder on a different drive.")
            drive = Drive(secrets.token_hex(16), folder, limit, 0, 0, False, volume.key)
            initialize(drive)
            with db:
                db.execute(
                    "INSERT INTO members VALUES(?,?,?,?)",
                    (drive.id, str(folder), limit, volume.key),
                )
            return _members(db, self.peers)[drive.id]

    def set_limit(self, drive_id, limit):
        _size(limit)
        with self._writer() as db:
            drive = _members(db, self.peers).get(drive_id)
            if not drive or limit and limit < drive.used:
                raise ValueError("Choose a limit large enough for the existing data.")
            with db:
                db.execute("UPDATE members SET quota=? WHERE id=?", (limit, drive_id))
            return _members(db, self.peers)[drive_id]

    def remove_drive(self, drive_id):
        with self._writer() as db:
            drive = _members(db, self.peers).get(drive_id)
            if (
                not drive
                or drive.used
                or db.execute("SELECT 1 FROM garbage WHERE disk=?", (drive_id,)).fetchone()
            ):
                raise ValueError("Remove all data on this drive first.")
            last = not db.execute("SELECT 1 FROM members WHERE id!=?", (drive_id,)).fetchone()
            if (
                last
                and db.execute(
                    "SELECT 1 FROM files UNION ALL SELECT 1 FROM directories LIMIT 1"
                ).fetchone()
            ):
                raise ValueError(
                    "Add another location before removing the last drive. "
                    "This library still contains empty files or folders."
                )
            # A kit needs every member marker, including empty ones. Publish
            # the new map before retiring the marker for the previous map.
            # A completely empty library has no recovery kit to write.
            try:
                with db if last else self._verified_change(db):
                    db.execute("DELETE FROM members WHERE id=?", (drive_id,))
                    if (
                        drive.wireless
                        and db.execute("PRAGMA user_version").fetchone()[0] < 3
                        and not db.execute(
                            "SELECT 1 FROM members WHERE volume LIKE 'wireless:%'"
                        ).fetchone()
                    ):
                        db.execute("PRAGMA user_version=1")
            finally:
                if (
                    drive.wireless
                    and not db.execute("SELECT 1 FROM members WHERE id=?", (drive_id,)).fetchone()
                ):
                    self._drop_peer(drive.vault_id)
            if drive.wireless:
                return
            # Never recursively delete a member folder.
            if drive.online:
                try:
                    drive.check()
                    marker = drive.root / "member.id"
                    if list(drive.root.iterdir()) == [marker]:
                        with transfer._read(marker, retire=True) as (stream, info):
                            if stream.read(33) == drive.id.encode():
                                transfer._unchanged(marker, stream, info)
                                transfer._retire(marker, stream, original=info)
                        drive.root.rmdir()
                except (OSError, ValueError):
                    pass

    def items(self):
        with self._db() as db:
            return list(_items(db, _members(db, self.peers)))

    def get(self, item_id):
        with self._db() as db:
            return _get(db, _read_members(db, self.peers, item_id), item_id, self._availability)

    def lookup(self, name):
        with self._db() as db:
            row = db.execute("SELECT id FROM files WHERE folded=?", (tree.key(name),)).fetchone()
            if not row:
                raise FileNotFoundError(errno.ENOENT, "File not found.")
            return _get(db, _read_members(db, self.peers, row[0]), row[0], self._availability)

    def _ingest(self, db, name, source, size, tick, finalize=None):
        _size(size)
        drives = _members(db, self.peers)
        ident, key = secrets.token_hex(16), AESGCM.generate_key(bit_length=256)

        def chunks():
            for offset in range(0, size, BLOCK):
                yield _read_exact(source, min(size - offset, BLOCK))
            if source.read(1):
                raise OSError("The source is larger than expected.")
            if finalize:
                finalize()

        tick(0, size)
        parts = _stage(db, drives, ident, key, 0, size, Counter(), chunks(), tick)
        return _publish(db, drives, ident, name, size, key, parts, tick=tick)

    def store(self, path, tick=_ignore):
        path = Path(path)
        _check_source(path)
        with self._writer() as db, transfer._read(path) as (stream, info):
            _new_name(db, path.name)
            return self._ingest(
                db,
                path.name,
                stream,
                info.st_size,
                tick,
                lambda: transfer._unchanged(path, stream, info),
            )

    def download(self, url, name, tick=_ignore):
        from .download import download

        _safe_name(name)
        with self._writer() as db:
            _new_name(db, name)
            if not any(d.online for d in _members(db, self.peers).values()):
                raise OSError("Add or reconnect a storage drive first.")
            with download(url) as source:
                return self._ingest(db, name, source, source.size, tick)

    def _chunks(self, db, item, tick):
        drives = _members(db, self.peers)
        cipher = AESGCM(_require(db, drives, item))
        tick(0, item.size)
        for part in _parts(db, item):
            data = _read_any(db, cipher, item.id, part, drives)
            tick(part.number * BLOCK + part.length, item.size)
            yield data
        self._check_revision(db, item)

    @staticmethod
    def _check_revision(db, item):
        # Another catalog handle can commit an edit between _require and the
        # first block query. Recheck once per operation without probing drives.
        if not db.execute(
            "SELECT 1 FROM files WHERE id=? AND version=?", (item.id, item.revision)
        ).fetchone():
            raise OSError("File changed. Refresh and try again.")

    def verify(self, item, tick=_ignore):
        with self._db() as db:
            for _ in self._chunks(db, item, tick):
                pass

    def save(self, item, directory, tick=_ignore, *, checking=None):
        # Save a copy exports only this file, never an arbitrary parent path.
        target = Path(directory) / tree.export_name(item.name)
        digest = hashlib.sha256()
        with self._db() as db:

            def chunks():
                for data in self._chunks(db, item, tick):
                    digest.update(data)
                    yield data

            def verify(path):
                # Cancellation is safe until the file is published. After that
                # point finish checking the visible copy, even if Stop was pressed.
                published = path == target

                def report(done):
                    if checking is not None:
                        checking(done, item.size, published)
                    elif not published:
                        tick(done, item.size)

                report(0)
                transfer.inspect_copy(path, digest.hexdigest(), report)
                if not published:
                    # The staged copy can take time to check. Confirm the
                    # selection again before publishing its original name.
                    self._check_revision(db, item)

            _write_file(target, chunks(), verify)
        return target

    def read(self, item, offset, length):
        return self._read_range(item, offset, length, None)

    def _read_range(self, item, offset, length, cache):
        _size(offset)
        _size(length)
        with self._db() as db:
            drives = _read_members(db, self.peers, item.id)
            cipher = AESGCM(_require(db, drives, item, self._availability))
            end = min(item.size, offset + length)
            if offset >= end:
                self._check_revision(db, item)
                return b""
            result = bytearray()
            for part in _parts(db, item, offset // BLOCK, _count(end)):
                # Only an explicitly opened reader can cache verified blocks.
                # Export, verification and edits always read the storage again.
                data = _read_any(db, cipher, item.id, part, drives, cache)
                base = part.number * BLOCK
                result.extend(data[max(offset - base, 0) : end - base])
            self._check_revision(db, item)
            return bytes(result)

    def delete(self, item):
        with self._writer() as db:
            for _ in self._chunks(db, item, _ignore):
                pass
            with self._verified_change(db):
                _retire(db, item.id, 0, item.parts)
                db.execute("DELETE FROM files WHERE id=?", (item.id,))

    def create(self, name, *, nested=False):
        with self._writer() as db:
            if nested:
                name = tree.destination(db, name)
            _new_name(db, name, nested=nested)
            drives = _members(db, self.peers)
            if not any(d.online for d in drives.values()):
                raise OSError("Add or reconnect a storage drive first.")
            return _publish(
                db, drives, secrets.token_hex(16), name, 0, AESGCM.generate_key(bit_length=256), []
            )

    def rename(self, item, new_name, *, nested=False):
        from . import folders

        with self._writer() as db:
            drives = _members(db, self.peers)
            _require(db, drives, item)
            if nested:
                new_name = tree.destination(db, new_name)
            folded = _new_name(db, new_name, item.id, nested=nested)
            if item.name.casefold().endswith(folders.EXTENSION):
                if not folded.endswith(folders.EXTENSION):
                    raise ValueError("Keep the .bsfolder extension on folder snapshots.")
            elif folded.endswith(folders.EXTENSION):
                # A browser may finalize a valid .bsfolder.part. Check its
                # index and total size before making the contents read-only.
                # Read synchronously while the writer lock is held. A
                # wireless read-ahead worker would wait for that same lock.
                folders._index(lambda offset, count: self.read(item, offset, count), item.size)
            with db:
                tree.keep_access_checks(db, item.id)
                db.execute(
                    "UPDATE files SET name=?,folded=?,version=version+1 WHERE id=?",
                    (new_name, folded, item.id),
                )
            return _get(db, drives, item.id)

    def write(self, item, offset, data):
        _size(offset)
        end = _size(offset + len(data))
        return self._edit(item, max(item.size, end) if data else item.size, offset, bytes(data))

    def truncate(self, item, size):
        return self._edit(item, _size(size), None, b"")

    def _edit(self, item, size, offset, data):
        with self._writer() as db:
            drives = _members(db, self.peers)
            key = _require(db, drives, item)
            if db.execute("SELECT 1 FROM copies WHERE file_id=? LIMIT 1", (item.id,)).fetchone():
                raise OSError(errno.EROFS, "Release offline copies before editing this file.")
            if item.name.casefold().endswith(".bsfolder"):
                raise OSError(errno.EROFS, "Folder snapshots are read-only.")
            if not data and size == item.size:
                return item
            if offset is None:
                start = min(item.size, size) // BLOCK
                end = item.parts
                offset = size
            else:
                start = min(item.size, offset) // BLOCK
                end = min(item.parts, _count(offset + len(data)))
            retired = Counter()
            for part in _parts(db, item, start, end):
                retired[part.disk] += part.length + OVERHEAD
            cipher = AESGCM(key)

            def chunks():
                old = iter(_parts(db, item, start, end))
                for number in range(start, stop):
                    base = number * BLOCK
                    count = min(BLOCK, size - base)
                    buf = bytearray(count)
                    part = next(old, None)
                    if part:
                        before = read_block(cipher, item.id, part, drives[part.disk])
                        buf[: min(count, len(before))] = before[:count]
                    left, right = max(offset, base), min(offset + len(data), base + count)
                    if left < right:
                        buf[left - base : right - base] = data[left - offset : right - offset]
                    yield bytes(buf)

            stop = _count(size) if size != item.size else _count(offset + len(data))
            parts = _stage(
                db, drives, item.id, key, start, min(size, stop * BLOCK), retired, chunks(), _ignore
            )
            return _publish(
                db,
                drives,
                item.id,
                item.name,
                size,
                key,
                parts,
                item,
                start,
                end,
                change=self._verified_change(db),
            )

    def backup(self, target, password):
        from .recovery import backup

        with self._writer(saving_kit=True) as db:
            backup(db, Path(target), password)
            with db:
                layout.mark_saved(db)
                self.kit_error = False

    @staticmethod
    def recovery_vaults(path, password):
        from .recovery import required_vaults

        return required_vaults(Path(path), password)

    def recover(self, path, password, tick=_ignore, *, peers=None):
        from .recovery import recover

        connections = dict(peers or {})
        with self._writer() as db:
            with db:
                result = recover(db, Path(path), password, tick=tick, peers=connections)
            self.peers.update(connections)
            return result
