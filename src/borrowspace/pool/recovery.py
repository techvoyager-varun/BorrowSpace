"""Password-protected catalog snapshots. The original drives still hold the data."""

import hashlib
import json
import re
import secrets
import sqlite3
from collections import Counter
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import storage, transfer
from ..wireless.library import _backup_cipher, _write_file
from . import tree
from .blocks import BLOCK, MAX_SIZE, OVERHEAD, WIRELESS, Part, check_id, discover, read_block
from .layout import mark_saved
from .store import _upgrade

MAGIC = b"Borrow Space pool v1\n"
MIXED_MAGIC = b"Borrow Space pool v2\n"
COPIES_MAGIC = b"Borrow Space pool v3\n"
TREE_MAGIC = b"Borrow Space pool v4\n"
MAX_BACKUP = 64 * 1024**2
_ENVELOPE = len(MAGIC) + 16 + 12 + 16  # Salt, nonce and authentication tag.
_INVALID = "Invalid virtual drive backup. Check the password and recovery file."

# Preserve drive placement and file order. Never export obsolete blocks or deletion jobs.
_TABLES = (
    "SELECT id,folder,quota,volume FROM members ORDER BY rowid",
    "SELECT id,name,size,mtime,lower(hex(secret)),version FROM files ORDER BY rowid",
    """SELECT file_id,number,disk,blob,length,digest FROM parts
       LEFT JOIN files ON files.id=parts.file_id ORDER BY files.rowid,number""",
)


def _has_copies(db):
    return db.execute("SELECT 1 FROM copies LIMIT 1").fetchone() is not None


def _has_directories(db):
    return db.execute("SELECT 1 FROM directories LIMIT 1").fetchone() is not None


def _catalog(db):
    """Bound the export while building the JSON tables, even on a huge drive."""
    data = bytearray(b"[")
    queries = _TABLES
    if _has_copies(db) or _has_directories(db):
        queries += ("SELECT file_id,number,disk,blob,length,digest FROM copies ORDER BY rowid",)
    if _has_directories(db):
        queries += ("SELECT name,mtime FROM directories ORDER BY rowid",)
    for index, query in enumerate(queries):
        data.extend(b",[" if index else b"[")
        for n, row in enumerate(db.execute(query)):
            if n:
                data.extend(b",")
            data.extend(json.dumps(tuple(row), separators=(",", ":")).encode())
            if len(data) + _ENVELOPE + 2 > MAX_BACKUP:
                raise ValueError("The virtual drive catalog exceeds the 64 MiB backup limit.")
        data.extend(b"]")
    data.extend(b"]")
    return data


def _check_path(path: Path):
    if path.suffix.lower() != ".bspool" or storage.in_storage(path):
        raise ValueError("Choose a .bspool file outside Borrow Space storage.")


def backup(db, target: Path, password: str, staged=False):
    """Publish only the encrypted snapshot, verifying both staging and destination."""
    if staged and target.suffix != ".pending":
        raise ValueError("Invalid pending recovery kit name.")
    _check_path(target.with_suffix("") if staged else target)
    if not db.execute("SELECT 1 FROM members LIMIT 1").fetchone():
        raise ValueError("Add a drive before backing up this library.")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    cipher = _backup_cipher(password, salt)
    mixed = db.execute("SELECT 1 FROM members WHERE volume LIKE 'wireless:%'").fetchone()
    magic = COPIES_MAGIC if _has_copies(db) else MIXED_MAGIC if mixed else MAGIC
    if _has_directories(db):
        magic = TREE_MAGIC
    encoded = magic + salt + nonce + cipher.encrypt(nonce, _catalog(db), magic)
    if len(encoded) > MAX_BACKUP:
        raise ValueError("The virtual drive catalog exceeds the 64 MiB backup limit.")
    digest = hashlib.sha256(encoded).hexdigest()
    _write_file(target, [encoded], lambda p: transfer.inspect_copy(p, digest))
    return digest


def _snapshot(path, password):
    _check_path(path)
    with transfer._read(path) as (stream, info):
        magic = stream.read(len(MAGIC))
        if not _ENVELOPE < info.st_size <= MAX_BACKUP or magic not in (
            MAGIC,
            MIXED_MAGIC,
            COPIES_MAGIC,
            TREE_MAGIC,
        ):
            raise ValueError(_INVALID)
        salt, nonce = stream.read(16), stream.read(12)
        body = stream.read(info.st_size - len(MAGIC) - 28)
        transfer._unchanged(path, stream, info)
    try:
        plain = _backup_cipher(password, salt).decrypt(nonce, body, magic)
        tables = json.loads(plain)
    except (InvalidTag, ValueError, RecursionError):
        raise ValueError(_INVALID) from None
    widths = (4, 6, 6)
    if magic in (COPIES_MAGIC, TREE_MAGIC):
        widths += (6,)
    if magic == TREE_MAGIC:
        widths += (2,)
    if not isinstance(tables, list) or len(tables) != len(widths) or not tables[0]:
        raise ValueError(_INVALID)
    for rows, columns in zip(tables, widths, strict=True):
        if not isinstance(rows, list) or any(
            not isinstance(row, list) or len(row) != columns for row in rows
        ):
            raise ValueError(_INVALID)
    if bool(_vaults(tables[0])) != (magic == MIXED_MAGIC) and magic in (MAGIC, MIXED_MAGIC):
        raise ValueError(_INVALID)
    tree.validate_snapshot(tables[1], tables[4] if magic == TREE_MAGIC else ())
    return tables


def _vaults(members):
    result = []
    for _, folder, _, volume in members:
        if not isinstance(volume, str):
            raise ValueError(_INVALID)
        if volume.startswith(WIRELESS):
            if folder != "":
                raise ValueError(_INVALID)
            result.append(check_id(volume[len(WIRELESS) :]))
    if len(set(result)) != len(result):
        raise ValueError(_INVALID)
    return result


def required_vaults(path, password):
    return _vaults(_snapshot(path, password)[0])


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_SIZE


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def _drives(members, peers, *, partial=False):
    drives = {}
    volumes = set()
    for ident, folder, quota, volume in members:
        check_id(ident)
        if (
            ident in drives
            or not isinstance(folder, str)
            or not _integer(quota)
            or not isinstance(volume, str)
            or volume in volumes
        ):
            raise ValueError(_INVALID)
        if not volume.startswith(WIRELESS):
            try:
                storage.validate_path(Path(folder))
            except (ValueError, OSError):
                if not partial or not Path(folder).is_absolute():
                    raise
                from .blocks import Drive

                drives[ident] = Drive(ident, Path(folder), quota, 0, 0, False, volume)
                volumes.add(volume)
                continue
        drive = discover(ident, folder, quota, volume, 0, peers=peers)
        if drive.volume in volumes:
            raise ValueError(_INVALID)
        if not partial and not drive.online:
            if drive.wireless:
                raise OSError("Reconnect the original wireless storage folder.")
            raise OSError("Reconnect every original drive at its original location.")
        drives[ident] = drive
        volumes.update((volume, drive.volume))
    return drives


def _files(rows):
    for ident, name, size, mtime, key, version in rows:
        check_id(ident)
        if (
            not _integer(size)
            or not _integer(mtime, -MAX_SIZE)
            or not _integer(version, 1)
            or not _digest(key)
            or not isinstance(name, str)
        ):
            raise ValueError(_INVALID)
        yield ident, name, tree.key(name), size, mtime, bytes.fromhex(key), version


def _check_copies(drives, parts, copies):
    if not copies:
        return
    main = {(r[0], r[1]): (r[2], r[4]) for r in parts}
    seen = set()
    blobs = {r[3] for r in parts}
    for ident, n, disk, blob, length, digest in copies:
        check_id(ident)
        check_id(disk)
        check_id(blob)
        if (
            not _integer(n)
            or not _integer(length, 1)
            or not _digest(digest)
            or (ident, n) not in main
            or disk not in drives
            or blob in blobs
            or (ident, n, disk) in seen
            or main[ident, n][0] == disk
            or main[ident, n][1] != length
        ):
            raise ValueError(_INVALID)
        seen.add((ident, n, disk))
        blobs.add(blob)


def _verify(drives, files, parts, tick, copies=()):
    """Require one contiguous, exact-length, authenticated block map per file."""
    _check_copies(drives, parts, copies)
    total = sum(row[3] for row in files) + sum(r[4] for r in copies)
    done = 0
    used = Counter()
    entries = iter(parts)
    for ident, _, _, size, _, key, _ in files:
        cipher = AESGCM(key)
        for number, offset in enumerate(range(0, size, BLOCK)):
            row = next(entries, None)
            if not row or row[0] != ident:
                raise ValueError(_INVALID)
            part = Part(*row[1:])
            check_id(part.disk)
            check_id(part.blob)
            if (
                not _integer(part.number)
                or part.number != number
                or part.disk not in drives
                or not _integer(part.length)
                or part.length != min(BLOCK, size - offset)
                or not _digest(part.digest)
            ):
                raise ValueError(_INVALID)
            drive = drives[part.disk]
            used[drive.id] += part.length + OVERHEAD
            if drive.limit and used[drive.id] > drive.limit:
                raise ValueError(_INVALID)
            read_block(cipher, ident, part, drive)
            done += part.length
            if tick:
                tick(done, total)
    if next(entries, None) is not None:
        raise ValueError(_INVALID)
    keys = {row[0]: row[5] for row in files}
    for ident, n, disk, blob, length, digest in copies:
        drive = drives[disk]
        used[disk] += length + OVERHEAD
        if drive.limit and used[disk] > drive.limit:
            raise ValueError(_INVALID)
        read_block(AESGCM(keys[ident]), ident, Part(n, disk, blob, length, digest), drive)
        done += length
        if tick:
            tick(done, total)
    for drive in drives.values():
        drive.check()


def recover(db, path: Path, password: str, tick=None, *, peers=None):
    """Called in the writer transaction. Leave the database untouched on any failed check."""
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if db.execute("""SELECT 1 FROM members UNION ALL SELECT 1 FROM files
                     UNION ALL SELECT 1 FROM parts UNION ALL SELECT 1 FROM garbage
                     UNION ALL SELECT 1 FROM transfer_jobs UNION ALL
                     SELECT 1 FROM directories LIMIT 1""").fetchone():
        raise ValueError("Recover into an empty library with no drives or files.")
    members, rows, parts, *extras = _snapshot(path, password)
    copies = extras[0] if extras else []
    folders = extras[1] if len(extras) > 1 else []
    if set(_vaults(members)) != set(peers or {}):
        raise ValueError("Provide an invitation for each original wireless storage folder.")
    drives = _drives(members, peers)
    files = list(_files(rows))
    _verify(drives, files, parts, tick, copies)
    try:
        db.executemany(
            "INSERT INTO members VALUES(?,?,?,?)",
            ((i, folder, quota, drives[i].volume) for i, folder, quota, _ in members),
        )
        db.executemany("INSERT INTO files VALUES(?,?,?,?,?,?,?)", files)
        db.executemany("INSERT INTO parts VALUES(?,?,?,?,?,?)", parts)
        if copies:
            _upgrade(db)
            db.executemany("INSERT INTO copies VALUES(?,?,?,?,?,?)", copies)
        elif peers and db.execute("PRAGMA user_version").fetchone()[0] < 3:
            db.execute("PRAGMA user_version=2")
        if folders:
            db.executemany(
                "INSERT INTO directories VALUES(?,?,?)",
                ((tree.key(name, directory=True), name, mtime) for name, mtime in folders),
            )
            db.execute(f"PRAGMA user_version={tree.VERSION}")
        mark_saved(db)
    except sqlite3.IntegrityError:
        raise ValueError(_INVALID) from None
    return len(files)
