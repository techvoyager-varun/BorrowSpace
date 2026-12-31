"""Model storage dependencies without opening file contents or changing connections."""

import time
from collections import Counter, defaultdict
from dataclasses import dataclass

from .store import Item, _items, _members


@dataclass(frozen=True)
class LastTest:
    purpose: str
    revision: int
    devices: frozenset
    tested_at: int


def history(pool):
    with pool._db() as db:
        results = defaultdict(list)
        for ident, purpose, revision, devices, when in db.execute(
            "SELECT file_id,purpose,revision,devices,tested_at FROM access_checks ORDER BY purpose"
        ):
            results[ident].append(LastTest(purpose, revision, frozenset(devices.split()), when))
        return dict(results)


def begin_test(db, item, targets, protect):
    if not protect and any(d.wireless for d in targets.values()):
        return None
    purpose = "protection" if protect else "offline"
    # A cancelled or failed re-test must never leave a current-looking success.
    with db:
        # A current offline result also keeps automatic balancing from moving
        # the file. A failed attempt to add protection must not release it.
        # A new offline test replaces that row below, even on cancellation.
        if db.execute(
            "SELECT 1 FROM access_checks WHERE file_id=? AND revision!=?",
            (item.id, item.revision),
        ).fetchone():
            db.execute(
                "DELETE FROM access_checks WHERE file_id=? AND (purpose!='offline' OR revision!=?)",
                (item.id, item.revision),
            )
        db.execute(
            "INSERT OR REPLACE INTO access_checks VALUES(?,?,-1,?,?)",
            (item.id, purpose, " ".join(sorted(targets)), int(time.time())),
        )
    return purpose


def passed(db, item, purpose, devices):
    if purpose:
        with db:
            db.execute(
                "INSERT OR REPLACE INTO access_checks VALUES(?,?,?,?,?)",
                (item.id, purpose, item.revision, " ".join(sorted(devices)), int(time.time())),
            )


def status(item, tests, connected):
    if not item.online:
        return "Offline"
    if any(t.revision != item.revision for t in tests):
        return "Test again"
    tested = {t.purpose for t in tests if t.revision == item.revision and t.devices <= connected}
    if len(tested) == 2:
        return "Both tested"
    if "protection" in tested:
        return "Protection tested"
    if "offline" in tested:
        return "Offline tested"
    return "Set disconnected" if tests else "Available"


@dataclass(frozen=True)
class Prediction:
    missing: int
    required: frozenset
    alternatives: tuple

    @property
    def resilient(self):
        return not self.missing and not self.required


@dataclass(frozen=True)
class Dependencies:
    item: Item
    groups: tuple

    def predict(self, devices):
        """Each group needs at least one member. A sole remaining member is essential."""
        missing = 0
        required = set()
        alternatives = []
        for locations, size in self.groups:
            usable = locations & devices
            if not usable:
                missing += size
                alternatives.append(locations)
            elif len(usable) == 1:
                required.update(usable)
        return Prediction(missing, frozenset(required), tuple(alternatives))


def snapshot(pool, tick):
    """Aggregate identical choices once, keeping the common single-copy path small."""
    with pool._db() as db:
        db.execute("BEGIN")
        drives = _members(db, pool.peers)
        items = list(_items(db, drives))
        totals = defaultdict(Counter)
        for ident, disk, size in db.execute("SELECT file_id,disk,bytes FROM coverage"):
            totals[ident][frozenset((disk,))] += size
        # One row per replicated block. Multiple alternatives must be counted once.
        query = """SELECT c.file_id,c.number,p.disk,p.length,group_concat(c.disk,' ')
                   FROM copies c JOIN parts p ON c.file_id=p.file_id AND c.number=p.number
                   WHERE c.length=p.length GROUP BY c.file_id,c.number"""
        tick(0, len(items))
        for i, (ident, _, disk, size, others) in enumerate(db.execute(query)):
            if i % 1024 == 0:
                tick(0, len(items))
            totals[ident][frozenset((disk,))] -= size
            totals[ident][frozenset((disk, *others.split()))] += size
        files = []
        for i, item in enumerate(items, 1):
            groups = tuple((k, n) for k, n in totals[item.id].items() if n)
            if any(n < 0 for _, n in groups) or sum(n for _, n in groups) != item.size:
                raise OSError("Incomplete storage map. Verify this file before disconnecting.")
            files.append(Dependencies(item, groups))
            if i % 256 == 0 or i == len(items):
                tick(i, len(items))
        return list(drives.values()), files
