"""Retry an interrupted local transfer from the on-disk journal on each run."""

import errno
import json
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal

DATA = b"whole file for a round trip"


@pytest.fixture(params=[1, 2], ids=["original-map", "current-map"])
def session(request, tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("t")
    home, spare = root / "home", root / "spare"
    src = home / "docs" / "sample.txt"
    src.parent.mkdir(parents=True)
    src.write_bytes(DATA)
    spare.mkdir()
    disks = [
        storage.Volume(p, p.name, p.name, engine.RESERVE + 100, 2**32, "test")
        for p in (home, spare)
    ]

    def identify(path):
        return next(d for d in disks if path.is_relative_to(d.root))

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda p: identify(p).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: disks)

    def restart():
        return engine.Engine(Journal(root / "session.db"))

    job = engine.preview(src.parent, [src], [spare], len(DATA), additional=True)
    restart().start(job)
    if request.param == 1:
        # Original journals predate the map_version field.
        with restart().db.connect() as db:
            header = json.loads(db.execute("SELECT header FROM jobs").fetchone()[0])
            del header["map_version"]
            db.execute("UPDATE jobs SET header=?", (json.dumps(header),))
    assert restart().db.get().map_version == request.param
    return restart, src, Path(job.moves[0].dst)


@pytest.mark.parametrize("restore", [False, True])
def test_retry_requires_a_successful_directory_flush(session, monkeypatch, restore):
    restart, src, dst = session
    if restore:
        assert restart().run().phase == "parked"
    target = src if restore else dst
    sync = transfer._sync_dir

    def disk_full(directory):
        if directory == target.parent:
            raise OSError(errno.ENOSPC, "No space for directory update")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", disk_full)
        for _ in range(2):
            result = restart().run(restore=restore)
            assert result.errors and result.moves[0].digest
            assert src.read_bytes() == dst.read_bytes() == DATA

    assert restart().run(restore=restore).phase == ("done" if restore else "parked")
    assert target.read_bytes() == DATA
    assert not (dst if restore else src).exists()


@pytest.mark.parametrize("fail_at", ["session", "map", "file-folder"])
def test_park_requires_a_durable_path_to_the_file(session, monkeypatch, fail_at):
    restart, src, dst = session
    home = dst.parent.parent
    sync = transfer._sync_dir

    def disk_full(directory):
        if (
            (fail_at == "session" and directory == home.parent)
            or (fail_at == "map" and directory == home)
            or (fail_at == "file-folder" and directory == home and dst.parent.exists())
        ):
            raise OSError(errno.ENOSPC, "No space for new directory")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", disk_full)
        for _ in range(2):
            assert restart().run().errors
            assert src.read_bytes() == DATA and not dst.exists()
    assert restart().run().phase == "parked"
    assert (home / engine.INDEX).is_file() and dst.read_bytes() == DATA


def test_resume_old_undo_does_not_count_unmoved_files(session):
    restart, src, dst = session
    journal = restart().db
    job = journal.get()
    # Earlier versions marked unstarted files as home without a copy checksum.
    journal.change(job.id, "restoring")
    journal.record(job.id, 0, replace(job.moves[0], state="home"))
    assert restart().run(restore=True).phase == "done"
    assert src.read_bytes() == DATA and not dst.exists()
    assert not restart().db.history()


def test_short_source_read_never_commits_a_partial_checksum(session, monkeypatch):
    restart, src, dst = session
    read = transfer._guarded_reader

    @contextmanager
    def interrupted(path, retire, **kwargs):
        with read(path, retire, **kwargs) as stream:
            if path == src:
                original = stream.read
                stream.read = lambda n: original(3) if stream.tell() == 0 else b""
            yield stream

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_guarded_reader", interrupted)
        result = restart().run()
    assert result.errors and not result.moves[0].digest
    assert not dst.exists() and not list(dst.parent.glob("*.partial"))
    assert src.read_bytes() == DATA
    assert restart().run().phase == "parked"
    assert dst.read_bytes() == DATA


@pytest.mark.parametrize("restore", [False, True])
def test_reconcile_checks_retirement_and_remaining_volume(session, monkeypatch, restore):
    restart, src, dst = session
    if restore:
        assert restart().run().phase == "parked"
    source, target = (dst, src) if restore else (src, dst)
    sync = transfer._sync_dir

    def interrupt(directory):
        if directory == source.parent:
            raise OSError("Interrupted after retiring the source")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", interrupt)
        for _ in range(2):
            assert restart().run(restore=restore).errors
    assert not source.exists() and target.read_bytes() == DATA

    volume_key = storage.volume_key
    with monkeypatch.context() as patch:

        def swap(event):
            if event.stage == "Verifying":
                patch.setattr(
                    storage,
                    "volume_key",
                    lambda p: "different" if p == target.parent else volume_key(p),
                )

        assert restart().run(restore=restore, progress=swap).errors
    assert restart().db.get() and (dst.parent.parent / engine.INDEX).exists()
    assert restart().run(restore=restore).phase == ("done" if restore else "parked")
    assert target.read_bytes() == DATA
