"""Real filesystem operations on disposable files with simulated volume identities."""

import sqlite3
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event, Lock, get_ident
from types import SimpleNamespace

import pytest

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal


@pytest.fixture
def batch(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("g")
    pc, disk = base / "pc", base / "usb"
    folder = pc / "clips"
    folder.mkdir(parents=True)
    disk.mkdir()
    originals = {}
    for i in range(engine.WORKERS):
        file = folder / str(i) / "same name.bin"
        file.parent.mkdir()
        originals[file] = bytes([i]) * 1024
        file.write_bytes(originals[file])
    volumes = {
        p: storage.Volume(p, p.name, p.name, engine.RESERVE + 1024 * len(originals), 2**35, "mock")
        for p in (pc, disk)
    }

    def identify(path):
        return next(v for root, v in volumes.items() if path.is_relative_to(root))

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda path: identify(path).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: list(volumes.values()))
    db = Journal(base / "db.sqlite")
    job = engine.preview(folder, list(originals), [disk], 1024 * len(originals), additional=True)
    app = engine.Engine(db)
    app.start(job)
    return SimpleNamespace(db=db, app=app, job=job, originals=originals, disk=disk, volumes=volumes)


def assert_intact(batch):
    for m in batch.job.moves:
        data = batch.originals[Path(m.src)]
        assert any(p.exists() and p.read_bytes() == data for p in (Path(m.src), Path(m.dst)))


def finish(batch):
    reopened = engine.Engine(Journal(batch.db.path))
    result = reopened.run(restore=True)
    assert result.phase == "done", result.errors
    assert all(p.read_bytes() == data for p, data in batch.originals.items())
    assert not list(batch.disk.iterdir())
    assert not reopened.db.has_active()


def test_concurrent_copies_share_two_durable_transactions(batch, monkeypatch):
    owner = get_ident()
    guard = Lock()
    copying = set()
    pair = Barrier(2, timeout=10)
    first = Event()
    commits = []
    original = batch.db.record_many

    def record(sid, changes):
        assert get_ident() == owner
        original(sid, changes)
        snapshot = Journal(batch.db.path).get()
        assert all(m.digest for m in snapshot.moves)
        commits.append([m.state for m in snapshot.moves])
        if len(commits) == 1:
            assert all(Path(m.src).exists() and not Path(m.dst).exists() for m in snapshot.moves)

    monkeypatch.setattr(batch.db, "record_many", record)
    stage = transfer._stage

    def observe(*args, **kwargs):
        with guard:
            copying.add(get_ident())
            meet = not first.is_set()
            if len(copying) == 2:
                first.set()
        if meet:
            pair.wait()
        return stage(*args, **kwargs)

    monkeypatch.setattr(transfer, "_stage", observe)
    events = []
    assert batch.app.run(progress=events.append).phase == "parked"
    assert 2 <= len(copying) <= engine.WORKERS
    assert commits == [["pending"] * engine.WORKERS, ["parked"] * engine.WORKERS]
    assert [e.completed for e in events] == sorted(e.completed for e in events)
    assert events[-1].completed == batch.job.size
    finish(batch)


def test_missing_journal_row_rolls_back_the_group(batch):
    m = replace(batch.job.moves[0], digest="uncommitted")
    with pytest.raises(ValueError, match="Unknown transfer"):
        batch.db.record_many(batch.job.id, [(0, m), (10000, m)])
    assert not Journal(batch.db.path).get().moves[0].digest
    with pytest.raises(ValueError, match="Duplicate"):
        batch.db.record_many(batch.job.id, [(0, m), (0, m)])


@pytest.mark.parametrize("restoring", [False, True])
@pytest.mark.parametrize("after_publish", [False, True])
def test_interruption_on_either_side_of_publication(batch, monkeypatch, restoring, after_publish):
    if restoring:
        assert batch.app.run().phase == "parked"
    writes = 0
    record = batch.db.record_many

    def interrupt(sid, changes):
        nonlocal writes
        writes += 1
        if writes == (2 if after_publish else 1):
            raise sqlite3.OperationalError("Simulated journal interruption")
        record(sid, changes)

    monkeypatch.setattr(batch.db, "record_many", interrupt)
    with pytest.raises(sqlite3.OperationalError):
        batch.app.run(restore=restoring)
    assert_intact(batch)
    assert not list(batch.disk.parent.rglob("*.partial"))
    for m in batch.job.moves:
        assert Path(m.src).exists() == (after_publish == restoring)
        assert Path(m.dst).exists() != Path(m.src).exists()
    if not restoring:
        assert engine.Engine(Journal(batch.db.path)).run().phase == "parked"
    finish(batch)


def test_pause_from_last_verification_preserves_both_locations(batch):
    stop = Event()

    def observe(event):
        if event.stage == "Verified":
            stop.set()

    result = batch.app.run(progress=observe, cancel=stop.is_set)
    assert stop.is_set() and result.phase == "parking"
    assert all(p.exists() for p in batch.originals)
    assert_intact(batch)
    assert not list(batch.disk.rglob("*.partial"))
    assert batch.app.run().phase == "parked"
    finish(batch)


def test_one_failed_stage_does_not_block_other_workers(batch, monkeypatch):
    stage = transfer._stage
    failed = batch.job.moves[1]

    def full(reader, info, target, *args, **kwargs):
        if target == Path(failed.dst):
            raise OSError("Disk full")
        return stage(reader, info, target, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_stage", full)
        result = batch.app.run()
    assert len(result.errors) == 1 and not result.errors[0].digest
    assert result.parked == result.size - failed.size
    assert_intact(batch)
    assert batch.app.run().phase == "parked"
    finish(batch)


def test_one_conflict_during_restore_keeps_newer_file(batch):
    assert batch.app.run().phase == "parked"
    path = next(iter(batch.originals))
    path.write_bytes(b"new file")
    result = batch.app.run(restore=True)
    assert path.read_bytes() == b"new file" and len(result.errors) == 1
    assert_intact(batch)
    path.rename(path.with_name("new.bin"))
    finish(batch)


def test_group_reserves_shared_capacity_once(batch):
    d = batch.disk
    volume = batch.volumes[d]
    batch.volumes[d] = replace(volume, free=engine.RESERVE + 2048)
    result = batch.app.run()
    assert result.parked == 2048
    assert len(result.errors) == engine.WORKERS - 2
    assert_intact(batch)
    finish(batch)


def test_pause_during_checkpoint_keeps_committed_digests(batch, monkeypatch):
    stop = Event()
    record = batch.db.record_many

    def pause(sid, changes):
        record(sid, changes)
        stop.set()

    with monkeypatch.context() as patch:
        patch.setattr(batch.db, "record_many", pause)
        result = batch.app.run(cancel=stop.is_set)
    assert all(m.digest and m.state == "pending" for m in result.moves)
    assert all(Path(m.src).exists() and not Path(m.dst).exists() for m in result.moves)
    assert batch.app.run().phase == "parked"
    finish(batch)


def test_progress_does_not_go_back_after_a_late_error(batch, monkeypatch):
    events = []
    retire = transfer._retire
    failed = batch.job.moves[0]

    def reject_one(path, stream, **kwargs):
        if str(path) == failed.src:
            raise PermissionError("Busy file")
        retire(path, stream, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(engine, "WORKERS", 2)
        patch.setattr(transfer, "_retire", reject_one)
        result = batch.app.run(progress=events.append)
    assert len(result.errors) == 1 and result.parked == result.size - failed.size
    assert Path(failed.src).exists() and Path(failed.dst).exists()
    assert [e.completed for e in events] == sorted(e.completed for e in events)
    assert batch.app.run().phase == "parked"
    finish(batch)
