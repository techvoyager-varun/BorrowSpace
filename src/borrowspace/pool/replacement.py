"""Replace a library location without merging duplicate copies or publishing partial files."""

from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .blocks import OVERHEAD, Part, read_block
from .mobility import confirm_online, stage_block
from .store import _ignore, _members


@dataclass(frozen=True)
class Move:
    kind: str
    ident: str
    old: Part
    alternatives: tuple[Part, ...]


@dataclass(frozen=True)
class Replacement:
    source: str
    destination: str
    connected: bool
    generation: int
    moves: tuple[Move, ...]
    files: int
    transfers: int
    copies: int
    required: int


def _records(db, source):
    for kind, ident, *row in db.execute(
        """SELECT 'primary', file_id, number, disk, blob, length, digest
           FROM parts WHERE disk=?
           UNION ALL SELECT 'copy', file_id, number, disk, blob, length, digest
           FROM copies WHERE disk=?
           UNION ALL SELECT 'transfer', job_id, number, disk, blob, length, digest
           FROM job_blocks WHERE disk=? ORDER BY 1,2,3""",
        (source, source, source),
    ):
        yield kind, ident, Part(*row)


def _other_locations(db, ident, old):
    for row in db.execute(
        """SELECT number,disk,blob,length,digest FROM parts
           WHERE file_id=? AND number=? AND disk!=?
           UNION ALL SELECT number,disk,blob,length,digest FROM copies
           WHERE file_id=? AND number=? AND disk!=? ORDER BY disk""",
        (ident, old.number, old.disk) * 2,
    ):
        if row[3] != old.length:
            raise OSError("Invalid copy size. Check your library and recovery kit.")
        yield Part(*row)


def _plan(db, drives, source, destination):
    old, target = drives.get(source), drives.get(destination)
    if not old or not target or not target.online or source == destination:
        raise ValueError("Add a different connected destination in Storage first.")
    if not old.used:
        raise ValueError("This location is empty. Use Remove empty drive in Storage.")
    if old.online and db.execute("SELECT 1 FROM garbage WHERE disk=?", (source,)).fetchone():
        raise OSError("Use Retry cleanup on the old location before replacing it.")
    if getattr(target.peer, "requested_bytes", 0):
        raise ValueError("This destination has requested space back. Choose another location.")
    if target.free < old.used:
        raise ValueError(f"The replacement needs {old.used - target.free:,} more bytes.")
    moves = []
    files = set()
    transfers = set()
    copies = 0
    missing = 0
    for kind, ident, part in _records(db, source):
        if kind == "transfer":
            transfers.add(ident)
            if not old.online:
                raise OSError(
                    "The missing location holds paused transfer data. Reconnect it and finish "
                    "those transfers before replacing it. Keep the original sources."
                )
            alternatives = ()
        else:
            files.add(ident)
            copies += kind == "copy"
            alternatives = tuple(_other_locations(db, ident, part))
            if any(p.disk == destination for p in alternatives):
                raise ValueError(
                    "The destination already holds a copy of the same part. Choose a different "
                    "device to preserve separate copies."
                )
            alternatives = tuple(p for p in alternatives if drives[p.disk].online)
            if not old.online and not alternatives:
                missing += part.length
        moves.append(Move(kind, ident, part, alternatives))
    if missing:
        raise OSError(
            f"{missing:,} bytes have no connected copy. Reconnect the old device or other "
            "locations. Use Rescue files to save complete files separately."
        )
    if sum(m.old.length + OVERHEAD for m in moves) != old.used:
        raise OSError("Storage map is inconsistent. Keep your drives and recovery kit.")
    generation = db.execute("SELECT generation FROM layout").fetchone()[0]
    return Replacement(
        source,
        destination,
        old.online,
        generation,
        tuple(moves),
        len(files),
        len(transfers),
        copies,
        old.used,
    )


def _locations(pool, db, source, destination):
    drives = _members(db, pool.peers)
    for key in (source, destination):
        d = drives.get(key)
        if d and d.online and d.wireless:
            confirm_online(d)
    return _members(db, pool.peers)


def preview(pool, source, destination):
    with pool._db() as db:
        return _plan(db, _locations(pool, db, source, destination), source, destination)


def _fetch(cipher, move, drives):
    for part in (move.old, *move.alternatives):
        if drives[part.disk].online:
            try:
                return read_block(cipher, move.ident, part, drives[part.disk])
            except OSError:
                pass
    if move.kind == "transfer":
        raise OSError(
            "Could not verify a paused transfer. Resume it from the original source first."
        )
    raise OSError("No readable copy of a required part. No files were switched to the new device.")


def _publish(db, plan, staged):
    # Deleting and reinserting a primary updates coverage via its existing
    # triggers. Its copy rows still reference the same (file_id, number)
    # at commit. Keep foreign key enforcement on throughout.
    db.execute("PRAGMA defer_foreign_keys=ON")
    affected = set()
    for move, new in zip(plan.moves, staged, strict=True):
        old = move.old
        if move.kind == "primary":
            changed = db.execute(
                "DELETE FROM parts WHERE file_id=? AND number=? AND blob=?",
                (move.ident, old.number, old.blob),
            )
            db.execute("INSERT INTO parts VALUES(?,?,?,?,?,?)", (move.ident, *new))
        elif move.kind == "copy":
            changed = db.execute(
                """UPDATE copies SET disk=?,blob=?,digest=?
                   WHERE file_id=? AND number=? AND blob=?""",
                (new.disk, new.blob, new.digest, move.ident, old.number, old.blob),
            )
        else:
            changed = db.execute(
                """UPDATE job_blocks SET disk=?,blob=?,digest=?
                   WHERE job_id=? AND number=? AND blob=?""",
                (new.disk, new.blob, new.digest, move.ident, old.number, old.blob),
            )
        if changed.rowcount != 1:
            raise OSError("The storage map changed. Refresh and review the replacement again.")
        if move.kind != "transfer":
            affected.add(move.ident)
        db.execute("DELETE FROM garbage WHERE blob=?", (new.blob,))
        if plan.connected:
            db.execute("INSERT INTO garbage VALUES(?,?,?)", (old.disk, old.blob, old.digest))
    db.executemany("UPDATE files SET version=version+1 WHERE id=?", [(i,) for i in affected])
    if not plan.connected:
        # The owner explicitly retired a lost device. Never queue commands
        # that could modify it if it is later reattached.
        db.execute("DELETE FROM garbage WHERE disk=?", (plan.source,))
        db.execute("DELETE FROM members WHERE id=?", (plan.source,))


def replace_device(pool, expected, *, tick=_ignore):
    """Stage and verify all new parts. Switch the complete map in one transaction."""
    source, destination = expected.source, expected.destination
    with pool._writer() as db:
        drives = _locations(pool, db, source, destination)
        plan = _plan(db, drives, source, destination)
        if plan != expected:
            raise OSError("Storage changed. Review the replacement again.")
        target = drives[destination]
        staged = []
        keys = {}
        done = 0
        tick(done, plan.required * 2)
        for move in plan.moves:
            if move.ident not in keys:
                query = (
                    "SELECT secret FROM transfer_jobs WHERE id=?"
                    if move.kind == "transfer"
                    else "SELECT secret FROM files WHERE id=?"
                )
                keys[move.ident] = AESGCM(db.execute(query, (move.ident,)).fetchone()[0])
            cipher = keys[move.ident]
            data = _fetch(cipher, move, drives)
            staged.append(stage_block(db, move.ident, cipher, target, move.old.number, data))
            done += move.old.length + OVERHEAD
            tick(done, plan.required * 2)
        # Revalidate the entire destination immediately before switching.
        # Nothing on the original device has been scheduled for removal yet.
        for move, new in zip(plan.moves, staged, strict=True):
            read_block(keys[move.ident], move.ident, new, target)
            done += new.length + OVERHEAD
            tick(done, plan.required * 2)
        confirm_online(target)
        if getattr(target.peer, "requested_bytes", 0):
            raise OSError("The new device requested space back. Choose another location.")
        with pool._verified_change(db):
            _publish(db, plan, staged)
    if plan.connected:
        # Cleanup is performed by _writer only after the new map and any
        # staged recovery kit are committed. Never forget unretired blocks.
        try:
            pool.remove_drive(source)
        except (OSError, ValueError) as exc:
            if pool.kit_error:
                raise OSError(
                    "New device verified. Keep both devices connected and save a new kit "
                    "in Recovery before making further changes."
                ) from exc
            raise OSError(
                "New device verified and saved. Keep the old device connected. "
                "Use Retry cleanup, then Remove empty drive and save a fresh recovery kit."
            ) from exc
    elif drives[source].wireless:
        pool._drop_peer(drives[source].vault_id)
    return plan
