"""Relocate verified blocks inside the managed library. Never modify an import source."""

from collections import Counter, deque
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .blocks import BLOCK, OVERHEAD, Part, read_block, space_error
from .mobility import _online, confirm_online, stage_block
from .store import _clean, _ignore, _members, _parts, _require, _size


@dataclass(frozen=True)
class ReturnPlan:
    released: int
    files: int
    destinations: tuple
    shortfall: int
    blocked: int
    generation: int
    steps: tuple


def _plan(db, drives, source, destinations, requested):
    if source in destinations or not drives.get(source) or not drives[source].online:
        raise ValueError("Choose a connected source and different destinations.")
    targets = _online(drives, destinations)
    left = {k: d.free for k, d in targets.items()}
    total = drives[source].used
    goal = _size(requested) or total
    if not total or goal > total:
        raise ValueError("Request a positive amount up to the space in use.")
    released = 0
    ids = set()
    steps = []
    usage = Counter()
    blocked = total
    # Do not invalidate a protected set by moving its primary onto a replica.
    for ident, n, disk, blob, length, digest in db.execute(
        """SELECT file_id,number,disk,blob,length,digest FROM parts p
        WHERE disk=? AND NOT EXISTS (SELECT 1 FROM copies c WHERE c.file_id=p.file_id)
        ORDER BY length DESC,file_id,number""",
        (source,),
    ):
        size = length + OVERHEAD
        blocked -= size
        if released >= goal:
            continue
        destination = max(left, key=left.get)
        if left[destination] < size:
            continue
        left[destination] -= size
        usage[destination] += size
        ids.add(ident)
        steps.append((ident, Part(n, disk, blob, length, digest), destination))
        released += size
    # Zero means every eligible part. An explicit request must still be met
    # in full, including when a host asks to reclaim a specific amount.
    if not requested:
        goal = total - blocked
        if not goal:
            raise ValueError(
                "No eligible parts. Check paused transfers and files with extra copies."
            )
    generation = db.execute("SELECT generation FROM layout").fetchone()[0]
    return ReturnPlan(
        released,
        len(ids),
        tuple(usage.items()),
        max(0, goal - released),
        blocked,
        generation,
        tuple(steps),
    )


def preview_return(pool, source, destinations, requested=0):
    with pool._db() as db:
        return _plan(db, _members(db, pool.peers), source, destinations, requested)


def _commit(pool, db, drives, steps, tick, done, total, *, balance_reserve=None):
    staged = []
    keys = {}
    for ident, part, destination in steps:
        if ident not in keys:
            keys[ident] = AESGCM(
                db.execute("SELECT secret FROM files WHERE id=?", (ident,)).fetchone()[0]
            )
        data = read_block(keys[ident], ident, part, drives[part.disk])
        new = stage_block(db, ident, keys[ident], drives[destination], part.number, data)
        staged.append((ident, part, new))
        # Balance reports two passes. Give-back and swap report bytes moved,
        # so only advance halfway until the destination has been rechecked.
        size = part.length + OVERHEAD
        done += size if balance_reserve is not None else size // 2
        tick(done, total)
    # A staged block can disappear while another part is being copied.
    # Validate the complete batch before retiring anything on any source.
    targets = {p.disk for _, _, p in staged}
    for ident, _, new in staged:
        read_block(keys[ident], ident, new, drives[new.disk])
        size = new.length + OVERHEAD
        done += size if balance_reserve is not None else size - size // 2
        tick(done, total)
    for disk in targets:
        confirm_online(drives[disk])
    if balance_reserve is not None:
        # The catalog still charges the old location, but physical free
        # space already includes all staged writes and file allocation.
        current = _members(db, pool.peers)
        if any(
            not current[d].online
            or current[d].free < balance_reserve
            or getattr(current[d].peer, "requested_bytes", 0)
            for d in targets
        ):
            raise OSError("A destination needs more space. Review the balance rule again.")
    with pool._verified_change(db):
        for ident, old, new in staged:
            if (
                db.execute(
                    "DELETE FROM parts WHERE file_id=? AND number=? AND blob=?",
                    (ident, old.number, old.blob),
                ).rowcount
                != 1
            ):
                raise OSError("The storage map changed. Refresh and retry.")
            db.execute("INSERT INTO parts VALUES(?,?,?,?,?,?)", (ident, *new))
            db.execute("DELETE FROM garbage WHERE blob=?", (new.blob,))
            db.execute("INSERT INTO garbage VALUES(?,?,?)", (old.disk, old.blob, old.digest))
        db.executemany(
            "UPDATE files SET version=version+1 WHERE id=?", [(ident,) for ident in keys]
        )
    _clean(db, pool.peers)
    # An unrelated offline drive may still have obsolete blocks. Only the
    # parts retired in this batch affect the space we promised to return.
    retired = {old.blob for _, old, _ in staged}
    if any(blob in retired for (blob,) in db.execute("SELECT blob FROM garbage")):
        raise OSError(
            "New locations saved. Reconnect the drives and retry cleanup before claiming free space."
        )
    return done


def give_back(pool, source, destinations, requested=0, *, expected=None, tick=_ignore):
    with pool._writer() as db:
        drives = _members(db, pool.peers)
        plan = _plan(db, drives, source, destinations, requested)
        if expected is not None and expected != plan:
            raise OSError("Storage changed. Review the updated plan.")
        if plan.shortfall:
            raise ValueError(
                "Not enough eligible space. Check limits, paused transfers and offline copies."
            )
        tick(0, plan.released)
        _commit(pool, db, drives, plan.steps, tick, 0, plan.released)
        return plan


def _exchange(db, drives, first, second, a, b):
    if a == b or first.id == second.id:
        raise ValueError("Choose two different files and two different locations.")
    _online(drives, {a, b})
    tasks = {}
    for item, src, dst in ((first, a, b), (second, b, a)):
        _require(db, drives, item)
        if db.execute("SELECT 1 FROM copies WHERE file_id=? LIMIT 1", (item.id,)).fetchone():
            raise ValueError("Release the selected files’ offline copies before swapping.")
        queue = deque()
        for part in _parts(db, item):
            if part.disk not in (a, b):
                raise ValueError("Choose two locations containing all parts of these files.")
            if part.disk == src:
                queue.append((item.id, part, dst))
        tasks[dst] = queue
    amounts = {k: sum(p.length + OVERHEAD for _, p, _ in q) for k, q in tasks.items()}
    if not sum(amounts.values()):
        raise ValueError("Both files are already at their destinations.")
    for x, y in ((a, b), (b, a)):
        if amounts[x] > drives[x].free + amounts[y]:
            raise space_error()
    return tasks, amounts


def _batches(tasks, left):
    # Simulate the entire exchange first. When neither disk can hold a full
    # block, moving both tails at once can consume the only working space.
    while any(tasks.values()):
        batch = []
        for disk, queue in tasks.items():
            room = min(left[disk], 128 * (BLOCK + OVERHEAD))
            while queue and queue[0][1].length + OVERHEAD <= room:
                entry = queue.popleft()
                room -= entry[1].length + OVERHEAD
                batch.append(entry)
        if not batch:
            options = [
                q for dst, q in tasks.items() if q and q[-1][1].length + OVERHEAD <= left[dst]
            ]
            if not options:
                raise ValueError("Leave at least one free block on a destination before swapping.")
            # Free the largest usable slot for the next step.
            take = max(options, key=lambda q: left[q[-1][1].disk] + q[-1][1].length)
            batch.append(take.pop())
        for _, part, dst in batch:
            left[dst] -= part.length + OVERHEAD
            left[part.disk] += part.length + OVERHEAD
        yield batch


def preview_swap(pool, first, second, a, b):
    with pool._db() as db:
        drives = _members(db, pool.peers)
        tasks, amounts = _exchange(db, drives, first, second, a, b)
        for _ in _batches(tasks, {k: d.free for k, d in drives.items()}):
            pass
        return amounts


def swap(pool, first, second, a, b, *, tick=_ignore):
    """The committed block map doubles as the resume cursor after any interruption."""
    with pool._writer() as db:
        drives = _members(db, pool.peers)
        tasks, amounts = _exchange(db, drives, first, second, a, b)
        total = sum(amounts.values())
        done = 0
        tick(0, total)
        try:
            batches = list(_batches(tasks, {k: d.free for k, d in drives.items()}))
        except ValueError as exc:
            raise OSError(str(exc)) from exc
        for steps in batches:
            needed = Counter()
            for _, part, disk in steps:
                needed[disk] += part.length + OVERHEAD
            if any(drives[disk].free < n for disk, n in needed.items()):
                raise space_error()
            done = _commit(pool, db, drives, steps, tick, done, total)
            drives = _members(db, pool.peers)
        return done
