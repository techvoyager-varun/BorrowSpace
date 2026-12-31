"""Resumable imports with a durable prefix and no published partial files."""

import hashlib
import secrets
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import storage, transfer
from ..wireless.library import _check_source, _safe_name
from .blocks import BLOCK, OVERHEAD, WIRELESS, Part, read_block, seal, write_block
from .store import (
    _clean,
    _count,
    _ignore,
    _members,
    _new_name,
    _Placement,
    _publish,
    _read_exact,
    _size,
    _upgrade,
)

# The catalog's original web flag now records the source kind. Values 0 and
# 1 stay compatible with existing checkpoints without changing table layouts.
LOCAL, WEB, FOLDER = range(3)

# Unlike the one-shot importer's garbage list, these reservations remain owned
# by the job until publication or explicit discard. Count them toward drive limits.
SCHEMA = """
CREATE TABLE IF NOT EXISTS transfer_jobs (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, folded TEXT UNIQUE NOT NULL,
    web INTEGER NOT NULL, size INTEGER NOT NULL, source_id BLOB NOT NULL, secret BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS job_blocks (
    job_id TEXT REFERENCES transfer_jobs(id) ON DELETE CASCADE NOT NULL,
    number INTEGER NOT NULL, disk TEXT REFERENCES members(id) NOT NULL,
    blob TEXT UNIQUE NOT NULL, length INTEGER NOT NULL, digest TEXT NOT NULL,
    confirmed INTEGER NOT NULL, PRIMARY KEY(job_id, number)
);
CREATE INDEX IF NOT EXISTS job_usage ON job_blocks(disk, length);
CREATE TRIGGER IF NOT EXISTS transfer_published AFTER INSERT ON files
WHEN EXISTS(SELECT 1 FROM transfer_jobs WHERE id=NEW.id) BEGIN
    DELETE FROM transfer_jobs WHERE id=NEW.id;
END;
"""


@dataclass(frozen=True)
class Transfer:
    id: str
    name: str
    web: bool
    size: int
    done: int
    reserved: int
    locations: tuple[str, ...]
    folder: bool = False


def count(pool):
    with pool._db() as db:
        return db.execute("SELECT COUNT(*) FROM transfer_jobs").fetchone()[0]


def affected(pool, drive_id):
    """Count unfinished transfers separately from already published files."""
    with pool._db() as db:
        return db.execute(
            "SELECT COUNT(DISTINCT job_id) FROM job_blocks WHERE disk=?", (drive_id,)
        ).fetchone()[0]


def pending(pool):
    with pool._db() as db:
        # Avoid drive probing in the UI. Recorded locations are useful even offline.
        locations = defaultdict(list)
        for key, folder, volume in db.execute(
            """SELECT DISTINCT b.job_id, m.folder, m.volume FROM job_blocks b
               JOIN members m ON b.disk=m.id ORDER BY m.rowid"""
        ):
            locations[key].append(folder or "Computer · " + volume.removeprefix(WIRELESS)[:8])
        return [
            Transfer(
                key, name, web == WEB, size, done, reserved, tuple(locations[key]), web == FOLDER
            )
            for key, name, web, size, done, reserved in db.execute(
                """SELECT j.id, j.name, j.web, j.size,
                    COALESCE(SUM(b.length * b.confirmed), 0),
                    COALESCE(SUM(b.length + ?), 0)
                FROM transfer_jobs j LEFT JOIN job_blocks b ON j.id=b.job_id
                GROUP BY j.id ORDER BY j.rowid DESC""",
                (OVERHEAD,),
            )
        ]


def _record(db, ident):
    row = db.execute(
        "SELECT name,web,size,source_id,secret FROM transfer_jobs WHERE id=?", (ident,)
    ).fetchone()
    if not row:
        raise ValueError("This transfer is no longer paused.")
    return row


def _release(db, ident, start):
    # Actual retirement goes through the same digest + volume checks as file
    # deletion. An offline or changed block stays in the ordinary cleanup queue.
    db.execute(
        """INSERT INTO garbage SELECT disk,blob,digest FROM job_blocks
           WHERE job_id=? AND number>=?""",
        (ident, start),
    )
    db.execute("DELETE FROM job_blocks WHERE job_id=? AND number>=?", (ident, start))


def discard(pool, ident):
    discard_many(pool, [ident])


def discard_many(pool, identifiers):
    """Discard all selected checkpoints together, or none if the queue changed."""
    with pool._writer() as db, db:
        for ident in identifiers:
            _record(db, ident)
            _release(db, ident, 0)
            db.execute("DELETE FROM transfer_jobs WHERE id=?", (ident,))


def _local_id(path, info, *, legacy=False):
    signature = transfer._identity(info)
    if legacy:
        return hashlib.sha256(repr((path.name, signature)).encode()).digest()
    # POSIX st_dev can change on reboot. Bind the file to the volume's
    # persistent identity instead. Existing unversioned hashes still resume.
    stable = signature[:3] + signature[4:]
    source = (path.name, storage.volume_key(path), stable)
    return b"2" + hashlib.sha256(repr(source).encode()).digest()


def _reserve(db, name, folded, kind, size, identity):
    ident = secrets.token_hex(16)
    key = AESGCM.generate_key(bit_length=256)
    db.execute(
        "INSERT INTO transfer_jobs VALUES (?,?,?,?,?,?,?)",
        (ident, name, folded, kind, size, identity, key),
    )
    return ident, key


def queue_files(pool, paths, tick=_ignore):
    """Reserve every filename atomically before copying any of the selected files."""
    sources = [Path(path) for path in paths]
    if not sources:
        raise ValueError("Choose at least one file.")
    with pool._writer() as db, db:
        if not any(d.online for d in _members(db, pool.peers).values()):
            raise OSError("Add or reconnect a storage drive first.")
        identifiers = []
        for path in sources:
            tick(len(identifiers), len(sources))
            info = _check_source(path)
            folded = _new_name(db, path.name)
            ident, _ = _reserve(
                db, path.name, folded, LOCAL, _size(info.st_size), _local_id(path, info)
            )
            identifiers.append(ident)
        _upgrade(db)
        return identifiers


def match_files(records, paths):
    """Match a selected subset by name, then let resume verify each source identity."""
    names = {Path(p).name: Path(p) for p in paths}
    if (
        len(paths) != len(records)
        or len(names) != len(paths)
        or any(r.folder or r.web or r.name not in names for r in records)
    ):
        raise ValueError("Choose exactly the original files for the selected rows.")
    return [names[r.name] for r in records]


def _prefix(pool, db, ident, cipher, size, local, tick):
    """Validate every saved part, including writes whose acknowledgements were lost."""
    drives = _members(db, pool.peers)
    rows = db.execute(
        """SELECT number,disk,blob,length,digest,confirmed FROM job_blocks
           WHERE job_id=? ORDER BY number""",
        (ident,),
    )
    parts = []
    for number, row in enumerate(rows):
        part = Part(*row[:-1])
        if part.number != number or part.length != min(BLOCK, size - number * BLOCK):
            raise OSError("Invalid transfer checkpoint. Keep your source and start again.")
        drive = drives[part.disk]
        if not drive.online:
            raise OSError("Reconnect the original transfer locations in Storage, then resume.")
        try:
            data = read_block(cipher, ident, part, drive)
        except OSError:
            # Preserve every previously acknowledged write. Only the tail of a
            # single batch can have uncertain outcomes after an interrupted write.
            if (
                row[-1]
                or db.execute(
                    "SELECT 1 FROM job_blocks WHERE job_id=? AND number>? AND confirmed=1 LIMIT 1",
                    (ident, number),
                ).fetchone()
            ):
                raise
            rows.close()
            with db:
                _release(db, ident, number)
            _clean(db, pool.peers)
            break
        if local is not None and _read_exact(local, part.length) != data:
            raise ValueError("The source file changed. The previous transfer is still paused.")
        parts.append(part)
        tick(number * BLOCK + part.length, size)
    with db:
        db.execute("UPDATE job_blocks SET confirmed=1 WHERE job_id=? AND confirmed=0", (ident,))
    return parts


def _write_batch(db, workers, ident, batch):
    # Checkpoint before touching storage. A crash before, during or after these
    # writes leaves exactly the information needed to verify or discard them.
    with db:
        db.executemany(
            "INSERT INTO job_blocks VALUES (?,?,?,?,?,?,0)",
            ((ident, *part) for _, part, _ in batch),
        )
    tasks = [workers.submit(write_block, *entry) for entry in batch]
    for future in tasks:
        future.result()
    with db:
        db.execute(
            "UPDATE job_blocks SET confirmed=1 WHERE job_id=? AND number>=?",
            (ident, batch[0][1].number),
        )


def _append(pool, db, item, parts, stream, tick, destination):
    ident, size, key = item
    drives = _members(db, pool.peers)
    targets = drives
    if destination is not None:
        if destination not in drives or not drives[destination].online:
            raise OSError("Reconnect the selected destination or choose another location.")
        targets = {destination: drives[destination]}
    placement = _Placement(targets, Counter(), len(parts), pool.policy)
    cipher = AESGCM(key)
    with ThreadPoolExecutor(max_workers=min(4, len(placement.options))) as workers:
        while len(parts) < _count(size):
            batch = []
            # Keep the first checkpoint small, then amortize catalog commits.
            count = min(4 if parts else 1, _count(size) - len(parts))
            try:
                for number in range(len(parts), len(parts) + count):
                    length = min(BLOCK, size - number * BLOCK)
                    drive = placement.take(length)
                    data = _read_exact(stream, length)
                    part, raw = seal(cipher, ident, number, drive, data)
                    batch.append((drive, part, raw))
            finally:
                # Even when space runs out or a short response ends the batch,
                # retain the complete blocks we already received.
                if batch:
                    _write_batch(db, workers, ident, batch)
                    parts.extend(p for _, p, _ in batch)
            tick(min(size, len(parts) * BLOCK), size)
    if stream.read(1):
        raise OSError("The source is larger than expected.")
    return drives


def _transfer(pool, source, name, kind, tick, ident=None, *, progress=None, destination=None):
    with pool._writer() as db, ExitStack() as stack:
        if ident is None:
            folded = _new_name(db, _safe_name(name))
            if not any(d.online for d in _members(db, pool.peers).values()):
                raise OSError("Add or reconnect a storage drive first.")
        else:
            name, kind, expected_size, expected_id, key = _record(db, ident)
        if kind == FOLDER:
            from .folders import snapshot_stream

            size, identity, local, finalize = stack.enter_context(
                snapshot_stream(Path(source), progress)
            )
            _size(size)
        elif kind == WEB:
            from .download import download

            remote = stack.enter_context(download(source))
            size = _size(remote.size)
            identity = remote.identity()
            local = None
        elif kind == LOCAL:
            path = Path(source)
            _check_source(path)
            local, info = stack.enter_context(transfer._read(path))
            size = _size(info.st_size)
            identity = _local_id(path, info, legacy=ident is not None and len(expected_id) == 32)
        else:
            raise ValueError("Unknown transfer source. Keep the original file.")
        if ident is None:
            with db:
                ident, key = _reserve(db, name, folded, kind, size, identity)
                # sqlite3 opens the transaction on INSERT. The catalog version
                # must roll back with the first checkpoint if the write fails.
                _upgrade(db)
        elif size != expected_size or identity != expected_id:
            from .download import ResumeUnavailable

            raise ResumeUnavailable(
                "Choose the same source and version. The transfer remains paused."
            )
        tick(0, size)
        parts = _prefix(pool, db, ident, AESGCM(key), size, local, tick)
        offset = min(size, len(parts) * BLOCK)
        if offset < size:
            stream = stack.enter_context(remote.remaining(offset)) if kind == WEB else local
            drives = _append(pool, db, (ident, size, key), parts, stream, tick, destination)
        else:
            drives = _members(db, pool.peers)
            if kind == FOLDER and local.read(1):
                raise OSError("The folder changed. Keep the previous transfer paused.")
        if kind == FOLDER:
            finalize()
        elif kind == LOCAL:
            transfer._unchanged(path, local, info)
        # The trigger removes the checkpoint in the same transaction as publication.
        return _publish(db, drives, ident, name, size, key, parts, tick=tick)


def start_file(pool, path, tick=_ignore):
    return _transfer(pool, path, Path(path).name, LOCAL, tick)


def start_folder(pool, path, name, tick=_ignore, *, progress=None):
    return _transfer(pool, path, name, FOLDER, tick, progress=progress)


def start_download(pool, url, name, tick=_ignore):
    return _transfer(pool, url, name, WEB, tick)


def resume(pool, ident, source, tick=_ignore, *, progress=None, destination=None):
    return _transfer(
        pool, source, None, None, tick, ident, progress=progress, destination=destination
    )
