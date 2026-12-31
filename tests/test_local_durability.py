"""Local move and restore boundaries where identical bytes alone are insufficient."""

import errno
import os
from pathlib import Path

import pytest

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal

DATA = b"original on one volume"


@pytest.fixture
def pair(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("local")
    home, spare = root / "home", root / "spare"
    source = home / "photos" / "photo.jpg"
    source.parent.mkdir(parents=True)
    source.write_bytes(DATA)
    earlier = source.stat().st_mtime_ns - 60_000_000_000
    os.utime(source, ns=(earlier, earlier))
    spare.mkdir()
    drives = [storage.Volume(p, p.name, p.name, 2**30, 2**32, "test") for p in (home, spare)]

    def identify(path):
        return next(d for d in drives if path.is_relative_to(d.root))

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda p: identify(p).key)

    def restart():
        return engine.Engine(Journal(root / "journal.db"))

    plan = engine.preview(source.parent, [source], [spare], len(DATA), additional=True)
    restart().start(plan)
    return restart, source, Path(plan.moves[0].dst)


@pytest.mark.skipif(os.name != "posix", reason="Directory fsync is POSIX-only.")
def test_first_session_requires_a_durable_journal_directory(pair, monkeypatch):
    restart, src, dst = pair
    plan = restart().db.get()
    path = restart().db.path.parent / "new" / "sessions.db"
    journal = Journal(path)
    sync = transfer._sync_dir

    def fail(directory):
        if directory == path.parent.parent:
            raise OSError("Cannot persist the app data directory")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", fail)
        with pytest.raises(OSError, match="app data directory"):
            journal.begin(plan)
        assert Journal(path).get() is None
        assert src.read_bytes() == DATA and not dst.exists()
    Journal(path).begin(plan)
    assert Journal(path).get() == plan


@pytest.mark.parametrize("restore", [True, False])
def test_matching_file_must_flush_before_releasing_the_other_copy(pair, monkeypatch, restore):
    restart, src, dst = pair
    if restore:
        assert restart().run().phase == "parked"
        # A manual copy may look complete while the data is still in the OS cache.
        src.write_bytes(DATA)
    else:
        stop = []
        result = restart().run(
            progress=lambda e: stop.append(e) if e.stage == "Verified" else None,
            cancel=lambda: bool(stop),
        )
        assert result.phase == "parking" and result.moves[0].digest

    def failed_flush(stream):
        assert os.fstat(stream.fileno()).st_ino == (src if restore else dst).stat().st_ino
        raise OSError("Could not flush the existing target")

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "sync_file", failed_flush)
        result = restart().run(restore=restore)
        assert result.errors and "flush" in result.errors[0].issue
        assert src.read_bytes() == dst.read_bytes() == DATA
    assert restart().run(restore=restore).phase == ("done" if restore else "parked")
    assert (src if restore else dst).read_bytes() == DATA
    assert not (dst if restore else src).exists()


@pytest.mark.parametrize("missing", [True, False])
def test_recovery_map_must_still_match_at_source_removal(pair, missing):
    restart, src, dst = pair
    index = dst.parent.parent / engine.INDEX

    def interrupt(event):
        if event.stage == "Verified":
            if missing:
                index.unlink()
            else:
                previous = index.stat()
                replacement = index.with_suffix(".other")
                replacement.write_bytes(b"?" * previous.st_size)
                os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns))
                replacement.replace(index)

    result = restart().run(progress=interrupt)
    assert result.errors and src.read_bytes() == dst.read_bytes() == DATA
    if not missing:
        assert restart().run().errors
        assert index.read_bytes() == b"?" * index.stat().st_size
        index.rename(index.with_suffix(".saved"))
    assert restart().run().phase == "parked"
    assert index.is_file() and not src.exists()
    assert restart().run(restore=True).phase == "done" and src.read_bytes() == DATA


def test_staged_timestamp_is_included_in_the_file_flush(pair, monkeypatch):
    restart, src, dst = pair
    assert restart().run().phase == "parked"
    expected = restart().db.get().moves[0].mtime
    # Simulate a drive that stores an imprecise modification time.
    rounded = expected - 10_000_000_000
    os.utime(dst, ns=(rounded, rounded))
    flushed = []
    sync = transfer.sync_file

    def observe(stream):
        sync(stream)
        flushed.append(os.fstat(stream.fileno()).st_mtime_ns)

    monkeypatch.setattr(transfer, "sync_file", observe)
    assert restart().run(restore=True).phase == "done"
    assert flushed == [expected] and src.stat().st_mtime_ns == expected


@pytest.mark.skipif(os.name == "nt", reason="The Windows source handle blocks writes.")
def test_source_edited_during_staging_does_not_poison_undo(pair):
    restart, src, dst = pair
    modified = b"x" * len(DATA)

    def edit(event):
        if event.stage == "Copying":
            src.write_bytes(modified)
            old = src.stat().st_mtime_ns
            os.utime(src, ns=(old, old + 2_000_000_000))

    result = restart().run(progress=edit)
    assert result.errors and not result.moves[0].digest
    assert src.read_bytes() == modified and not dst.exists()
    assert restart().run(restore=True).phase == "done"
    assert src.read_bytes() == modified


@pytest.mark.skipif(os.name != "posix", reason="Windows deletes by handle.")
@pytest.mark.parametrize("replace", [False, True])
def test_edit_at_retirement_keeps_the_new_contents(pair, monkeypatch, replace):
    restart, src, dst = pair
    retire = transfer._retire
    modified = b"x" * len(DATA)

    def race(path, stream, *args, **kwargs):
        assert path == src
        if replace:
            newer = src.with_suffix(".new")
            newer.write_bytes(modified)
            newer.replace(src)
        else:
            src.write_bytes(modified)
        retire(path, stream, *args, **kwargs)

    monkeypatch.setattr(transfer, "_retire", race)
    result = restart().run()
    assert result.errors and restart().db.has_active()
    assert src.read_bytes() == modified and dst.read_bytes() == DATA


@pytest.mark.skipif(os.name != "posix", reason="POSIX advisory locks.")
def test_locked_source_is_kept_until_the_writer_releases_it(pair):
    import fcntl

    restart, src, dst = pair
    with src.open("r+b") as editor:
        fcntl.flock(editor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = restart().run()
        assert result.errors and not result.moves[0].digest
        assert src.read_bytes() == DATA and not dst.exists()
    assert restart().run().phase == "parked"
    assert dst.read_bytes() == DATA and not src.exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX directory handles.")
def test_drive_error_on_last_source_identity_check_keeps_both_files(pair, monkeypatch):
    restart, src, dst = pair
    stat = os.stat

    def disconnected(path, *args, **kwargs):
        if path == src.name and kwargs.get("dir_fd") is not None:
            raise OSError(errno.EIO, "Drive unavailable")
        return stat(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "stat", disconnected)
        result = restart().run()
    assert result.errors and "Drive unavailable" in result.errors[0].issue
    assert src.read_bytes() == dst.read_bytes() == DATA
    assert restart().run().phase == "parked"
    assert dst.read_bytes() == DATA and not src.exists()
