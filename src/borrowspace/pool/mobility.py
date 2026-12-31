"""Plan offline sets, create independent encrypted copies and verify without cached reads."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..engine import _exclusive
from . import availability, layout
from .blocks import OVERHEAD, Part, read_block, seal, space_error, write_block
from .store import _ignore, _members, _parts, _read_any, _require, _upgrade


@dataclass(frozen=True)
class Plan:
    existing: int
    missing: int
    extra: int
    shortfall: int
    allocations: tuple
    dependencies: tuple
    copies: int


def _groups(db, item):
    secondary = defaultdict(list)
    for row in db.execute(
        "SELECT number,disk,blob,length,digest FROM copies WHERE file_id=? ORDER BY number",
        (item.id,),
    ):
        p = Part(*row)
        secondary[p.number].append(p)
    for primary in _parts(db, item):
        yield primary, secondary[primary.number]


def _online(drives, chosen):
    machines = {d.id: d for d in drives.values() if d.id in chosen and d.online}
    if not machines or set(chosen) != set(machines):
        raise OSError("Choose connected storage locations.")
    return machines


def _plan(db, drives, item, chosen, protect):
    targets = _online(drives, chosen)
    available = {d.id: d.free for d in targets.values()}
    deps = Counter()
    extra = Counter()
    steps = []
    next_swap = 0
    missing = shortfall = copies = required = 0
    for primary, others in _groups(db, item):
        deps[primary.disk] += primary.length
        copies += len(others)
        usable = [p for p in others if p.disk in targets]
        if usable or (not protect and primary.disk in targets):
            continue
        size = primary.length + OVERHEAD
        missing += primary.length
        required += size
        options = [k for k in targets if k != primary.disk]
        disk = max(options, key=available.get, default=None)
        if (
            protect
            and disk is not None
            and available[disk] < size
            and available.get(primary.disk, 0) >= size
        ):
            # Only the primary still has room. An earlier block from another
            # origin can use that space, leaving its planned slot for this one.
            # All earlier blocks are full-sized. Once only one disk has room
            # it stays the only candidate, so scan earlier plans just once.
            while next_swap < len(steps):
                index = next_swap
                next_swap += 1
                previous, target = steps[index]
                old_size = previous.length + OVERHEAD
                if primary.disk in (previous.disk, target) or available[primary.disk] < old_size:
                    continue
                steps[index] = previous, primary.disk
                available[primary.disk] -= old_size
                extra[primary.disk] += old_size
                available[target] += old_size
                extra[target] -= old_size
                disk = target
                break
        if disk is None or available[disk] < size:
            shortfall += size if disk is None else size - max(available[disk], 0)
            if disk is not None:
                available[disk] -= size
            continue
        extra[disk] += size
        available[disk] -= size
        steps.append((primary, disk))
    return Plan(
        item.size - missing,
        missing,
        required,
        shortfall,
        tuple(extra.items()),
        tuple(deps.items()),
        copies,
    ), steps


def preview(pool, item, chosen, *, protect=False):
    with pool._db() as db:
        drives = _members(db, pool.peers)
        from .store import _get

        if _get(db, drives, item.id).revision != item.revision:
            raise OSError("File changed. Refresh the selection.")
        return _plan(db, drives, item, chosen, protect)[0]


def confirm_online(drive):
    drive.check()
    if drive.wireless:
        drive.peer.refresh()
        drive.check()


def _begin(db, drives, item, chosen, protect):
    # A drive may have disconnected since the preview. Invalidate the previous
    # badge before checking connectivity, but never touch a newer revision.
    if not db.execute(
        "SELECT 1 FROM files WHERE id=? AND version=?", (item.id, item.revision)
    ).fetchone():
        raise OSError("File changed. Refresh the selection.")
    targets = {d.id: d for d in drives.values() if d.id in chosen}
    if not targets or set(chosen) != set(targets):
        raise OSError("Choose connected storage locations.")
    purpose = availability.begin_test(db, item, targets, protect)
    return _online(drives, chosen), AESGCM(_require(db, drives, item)), purpose


def _check(db, drives, item, targets, cipher, protect, tick, purpose):
    required = set(targets)
    done = 0
    tick(0, item.size)
    for primary, others in _groups(db, item):
        if protect:
            required.add(primary.disk)
            read_block(cipher, item.id, primary, drives[primary.disk])
        candidates = others if protect else [primary, *others]
        for part in candidates:
            if part.disk not in targets or part.length != primary.length:
                continue
            try:
                read_block(cipher, item.id, part, targets[part.disk])
            except OSError:
                continue
            break
        else:
            raise OSError(f"Cannot verify part {primary.number + 1} on the selected devices.")
        done += primary.length
        tick(done, item.size)
    for disk in required:
        confirm_online(drives[disk])
    availability.passed(db, item, purpose, required)


def verify_set(pool, item, chosen, *, protect=False, tick=_ignore):
    with pool._db() as db, _exclusive(pool.path):
        drives = _members(db, pool.peers)
        targets, cipher, purpose = _begin(db, drives, item, chosen, protect)
        _check(db, drives, item, targets, cipher, protect, tick, purpose)


def stage_block(db, ident, cipher, destination, number, data):
    """An unpublished write is garbage until its map is committed."""
    part, raw = seal(cipher, ident, number, destination, data)
    with db:
        db.execute("INSERT INTO garbage VALUES(?,?,?)", (part.disk, part.blob, part.digest))
    write_block(destination, part, raw)
    if read_block(cipher, ident, part, destination) != data:
        raise OSError("The new copy could not be verified.")
    return part


def prepare(pool, item, chosen, *, protect=False, tick=_ignore):
    """Each completed batch is reusable after cancellation or a lost connection."""
    with pool._writer() as db:
        drives = _members(db, pool.peers)
        targets, cipher, purpose = _begin(db, drives, item, chosen, protect)
        plan, steps = _plan(db, drives, item, chosen, protect)
        if plan.shortfall:
            raise space_error()
        done = 0
        tick(0, plan.missing)
        for offset in range(0, len(steps), 16):
            staged = []
            for primary, disk in steps[offset : offset + 16]:
                data = _read_any(db, cipher, item.id, primary, drives)
                part = stage_block(db, item.id, cipher, targets[disk], primary.number, data)
                staged.append(part)
                done += len(data)
                tick(done, plan.missing)
            with db:
                db.executemany(
                    "INSERT INTO copies VALUES(?,?,?,?,?,?)", [(item.id, *p) for p in staged]
                )
                db.executemany("DELETE FROM garbage WHERE blob=?", [(p.blob,) for p in staged])
                _upgrade(db)
                layout.dirty(db)
        _check(db, drives, item, targets, cipher, protect, tick, purpose)
        return plan


def release_copies(pool, item, tick=_ignore):
    """Require every primary block to be readable before retiring alternatives."""
    with pool._writer() as db:
        drives = _members(db, pool.peers)
        cipher = AESGCM(_require(db, drives, item))
        done = 0
        required = set()
        for part in _parts(db, item):
            required.add(part.disk)
            read_block(cipher, item.id, part, drives[part.disk])
            done += part.length
            tick(done, item.size)
        for disk in required:
            confirm_online(drives[disk])
        with pool._verified_change(db):
            db.execute(
                "INSERT INTO garbage SELECT disk,blob,digest FROM copies WHERE file_id=?",
                (item.id,),
            )
            if db.execute("DELETE FROM copies WHERE file_id=?", (item.id,)).rowcount:
                layout.dirty(db)
