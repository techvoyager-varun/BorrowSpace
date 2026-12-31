"""Large files use distinct spares and the same durable gate as small batches."""

import sqlite3
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event, get_ident
from types import SimpleNamespace

import pytest

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal

LARGE = engine.SMALL + 101


@pytest.fixture
def pair(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("parallel").resolve()
    source, left, right = [base / name for name in ("pc", "left", "right")]
    disks = {}
    for path in (source, left, right):
        path.mkdir()
        disks[path] = storage.Volume(
            path, path.name, path.name, engine.RESERVE + LARGE, 2**35, "mock"
        )

    def volume(path):
        return next(disk for root, disk in disks.items() if path.is_relative_to(root))

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: list(disks.values()))
    folder = source / "media"
    folder.mkdir()
    originals = {folder / f"{i}.bin": bytes([i]) * LARGE for i in range(2)}
    for path, data in originals.items():
        path.write_bytes(data)
    plan = engine.preview(folder, list(originals), [left, right], LARGE * 2, additional=True)
    assert {m.volume for m in plan.moves} == {"left", "right"}
    app = engine.Engine(Journal(base / "db.sqlite"))
    app.start(plan)
    return SimpleNamespace(app=app, source=source, disks=disks, originals=originals, plan=plan)


def finish(pair):
    app = engine.Engine(Journal(pair.app.db.path))
    assert app.run(restore=True).phase == "done"
    assert all(path.read_bytes() == data for path, data in pair.originals.items())
    assert all(not list(d.iterdir()) for d in pair.disks if d != pair.source)


def test_parallel_both_directions_and_monotonic_progress(pair, monkeypatch):
    # Neither worker can continue until the other is inside the copy routine.
    barrier = Barrier(2, timeout=10)
    stage = transfer._stage
    owner = get_ident()
    record = pair.app.db.record_many
    batches = []

    def concurrent(*args, **kwargs):
        assert get_ident() != owner
        barrier.wait()
        return stage(*args, **kwargs)

    def checkpoint(sid, changes):
        assert get_ident() == owner
        assert [i for i, _ in changes] == [0, 1]
        assert all(move.digest for _, move in changes)
        batches.append([move.state for _, move in changes])
        record(sid, changes)

    monkeypatch.setattr(transfer, "_stage", concurrent)
    monkeypatch.setattr(pair.app.db, "record_many", checkpoint)
    for restore, phase in ((False, "parked"), (True, "done")):
        events = []
        assert pair.app.run(restore=restore, progress=events.append).phase == phase
        completed = [e.completed for e in events]
        assert completed == sorted(completed) and completed[-1] == pair.plan.size
    assert batches == [[state] * 2 for state in ("pending", "parked", "parked", "home")]
    assert all(path.read_bytes() == data for path, data in pair.originals.items())


@pytest.mark.parametrize("restore", [False, True])
def test_pause_at_durable_checkpoint_preserves_both_files(pair, monkeypatch, restore):
    if restore:
        assert pair.app.run().phase == "parked"
    stop = Event()
    record = pair.app.db.record_many

    def pause(sid, changes):
        record(sid, changes)
        stop.set()

    monkeypatch.setattr(pair.app.db, "record_many", pause)
    paused = pair.app.run(restore=restore, cancel=stop.is_set)
    assert paused.phase == ("restoring" if restore else "parking")
    assert all(move.digest and not move.issue for move in paused.moves)
    assert not list(pair.source.parent.rglob("*.partial"))
    for move in paused.moves:
        kept, other = (move.dst, move.src) if restore else (move.src, move.dst)
        assert Path(kept).read_bytes() == pair.originals[Path(move.src)]
        assert not Path(other).exists()
    if not restore:
        assert engine.Engine(Journal(pair.app.db.path)).run().phase == "parked"
    finish(pair)


def test_lost_final_journal_update_can_reconcile_the_pair(pair, monkeypatch):
    record = pair.app.db.record_many

    def interrupt(sid, changes):
        if any(move.state == "parked" for _, move in changes):
            raise sqlite3.OperationalError("simulated final commit failure")
        record(sid, changes)

    monkeypatch.setattr(pair.app.db, "record_many", interrupt)
    with pytest.raises(sqlite3.OperationalError):
        pair.app.run()
    reopened = engine.Engine(Journal(pair.app.db.path))
    for move in reopened.db.get().moves:
        assert move.state == "pending" and move.digest
        assert Path(move.dst).read_bytes() == pair.originals[Path(move.src)]
    assert reopened.run().phase == "parked"
    finish(pair)


def test_restore_claims_shared_destination_capacity_once(pair):
    assert pair.app.run().phase == "parked"
    disk = pair.disks[pair.source]
    pair.disks[pair.source] = replace(disk, free=LARGE)
    result = pair.app.run(restore=True)
    assert len(result.errors) == 1 and result.parked == LARGE
    for move in result.moves:
        path = Path(move.dst if move.issue else move.src)
        assert path.read_bytes() == pair.originals[Path(move.src)]
    finish(pair)


def test_preserves_order_at_size_boundaries_and_same_drive(monkeypatch):
    monkeypatch.setattr(engine, "WORKERS", 3)
    moves = [
        SimpleNamespace(volume=v, size=LARGE if v.isupper() else engine.SMALL, state="pending")
        for v in "aaaaAABCAaaB"
    ]
    job = SimpleNamespace(moves=moves, size=sum(m.size for m in moves))
    run = engine._Transfer(job, False, lambda: False, lambda _: None)
    assert list(run.groups()) == [[0, 1, 2], [3], [4], [5, 6], [7, 8], [9, 10], [11]]
    monkeypatch.setattr(engine, "WORKERS", 1)
    assert list(run.groups()) == [[i] for i in range(len(moves))]


def test_resume_accounts_for_skipped_tail_before_last_pair(pair):
    first, second = pair.plan.moves
    job = replace(pair.plan, moves=(first, second, replace(first, state="parked")))
    events = []
    run = engine._Transfer(job, False, lambda: False, events.append)
    assert next(run.groups()) == [0, 1]
    run._report(0, "Verified", LARGE)
    run._report(1, "Verified", LARGE)
    assert [event.completed for event in events] == [2 * LARGE, job.size]
