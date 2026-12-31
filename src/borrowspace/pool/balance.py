"""Keep a chosen amount of space available, only on explicitly selected devices."""

from collections import Counter
from dataclasses import dataclass

from . import relocate
from .blocks import BLOCK, OVERHEAD, Part
from .mobility import _online, confirm_online
from .store import _ignore, _members, _size

# A scheduled pass has a finite work budget, even when a large disk fills up.
PASS_LIMIT = 1024 * (BLOCK + OVERHEAD)


@dataclass(frozen=True)
class Rule:
    source: str
    destinations: frozenset[str]
    floor: int
    reserve: int = 0

    def __post_init__(self):
        object.__setattr__(self, "destinations", frozenset(self.destinations))
        if not self.destinations or self.source in self.destinations:
            raise ValueError("Choose at least one destination different from the source.")
        if not _size(self.floor):
            raise ValueError("Enter a positive amount of space to keep available.")
        _size(self.reserve)


@dataclass(frozen=True)
class Plan:
    rule: Rule
    generation: int
    needed: int
    moved: int
    files: int
    allocations: tuple
    # Parts are immutable and identify precisely which bytes were reviewed.
    steps: tuple[tuple[str, Part, str], ...]


def _plan(pool, db, rule, automatic):
    drives = _members(db, pool.peers)
    devices = _online(drives, rule.destinations | {rule.source})
    for drive in devices.values():
        if drive.wireless:
            confirm_online(drive)
    drives = _members(db, pool.peers)
    targets = _online(drives, rule.destinations)
    src = _online(drives, {rule.source})[rule.source]
    if src.limit and rule.floor > src.limit:
        raise ValueError(
            "The free space goal exceeds the source limit. Lower it in Balance storage."
        )
    if any(getattr(d.peer, "requested_bytes", 0) for d in targets.values()):
        raise ValueError("A destination has requested space back. Choose another location.")
    needed = max(0, rule.floor - src.free)
    left = {k: max(0, d.free - rule.reserve) for k, d in targets.items()}
    moves = []
    allocations = Counter()
    affected = set()
    moved = 0
    budget = PASS_LIMIT if automatic else src.used
    if needed and budget and any(left.values()):
        # Do not silently change a tested travel set or consume a protection copy.
        # Skip incomplete files, files with extra copies and unfinished transfers.
        offline = {d.id for d in drives.values() if not d.online}
        blocked = (
            {
                file_id
                for file_id, disk in db.execute("SELECT file_id,disk FROM coverage")
                if disk in offline
            }
            if offline
            else set()
        )
        rows = db.execute(
            """SELECT p.file_id,p.number,p.disk,p.blob,p.length,p.digest FROM parts p
               JOIN files f ON f.id=p.file_id WHERE p.disk=?
               AND NOT EXISTS(SELECT 1 FROM copies c WHERE c.file_id=p.file_id)
               AND NOT EXISTS(SELECT 1 FROM access_checks t WHERE t.file_id=p.file_id
                    AND t.purpose='offline' AND t.revision=f.version)
               ORDER BY p.length DESC,p.file_id,p.number""",
            (src.id,),
        )
        for ident, *record in rows:
            if moved >= needed or moved >= budget:
                break
            if ident in blocked:
                continue
            part = Part(*record)
            dest = max(left, key=left.get)
            size = part.length + OVERHEAD
            if size > left[dest] or size > budget - moved:
                continue
            moves.append((ident, part, dest))
            left[dest] -= size
            moved += size
            allocations[dest] += size
            affected.add(ident)
    generation = db.execute("SELECT generation FROM layout").fetchone()[0]
    return Plan(
        rule, generation, needed, moved, len(affected), tuple(allocations.items()), tuple(moves)
    )


def preview(pool, rule, *, automatic=False):
    with pool._db() as db:
        return _plan(pool, db, rule, automatic)


def apply(pool, rule, *, expected=None, automatic=False, tick=_ignore):
    """Plan under the writer lock, commit one verified batch or leave the old map."""
    if not automatic and expected is None:
        raise ValueError("Review the balance plan first.")
    with pool._writer() as db:
        if automatic and (not pool.automatic or pool.kit_error):
            raise ValueError("Enable versioned kits before automatic balancing.")
        plan = _plan(pool, db, rule, automatic)
        # Free bytes can fluctuate on the system volume. Only accept changes
        # that keep the exact set of reviewed blocks and destinations intact.
        if expected is not None and (
            rule != expected.rule
            or plan.generation != expected.generation
            or plan.steps != expected.steps
        ):
            raise OSError("Storage changed. Review the balance plan again.")
        if plan.moved:
            total = 2 * plan.moved
            tick(0, total)
            drives = _members(db, pool.peers)
            if any(drives[d].free < n + rule.reserve for d, n in plan.allocations):
                raise OSError("The destination no longer has enough room.")
            relocate._commit(
                pool, db, drives, plan.steps, tick, 0, total, balance_reserve=rule.reserve
            )
        return plan
