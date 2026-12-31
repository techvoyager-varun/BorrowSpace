import json
import os
import sqlite3
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from borrowspace.journal import Journal, Move, Session


def recovered():
    files = (
        Move("private/a", "disk/a", "drive-id", "spare", 25, 123, "inode-1", "hash1", "home"),
        Move("private/b", "disk/b", "drive-id", "spare", 17, 124, "inode-2", "hash2", "home"),
        Move("private/c", "disk/c", "drive-id", "spare", 30, 125, "inode-3", "", "untouched"),
    )
    source = SimpleNamespace(key="source-id", root="/source")
    return replace(Session.new(Path("private"), source, 72, files), phase="restoring")


@pytest.mark.skipif(os.name == "nt", reason="Unix permissions")
def test_journal_is_private_on_create_and_reopen(tmp_path):
    path = tmp_path / "local" / "sessions.sqlite"
    Journal(path)
    assert path.parent.stat().st_mode & 0o077 == 0
    assert path.stat().st_mode & 0o777 == 0o600
    path.chmod(0o644)
    Journal(path)
    assert path.stat().st_mode & 0o777 == 0o600


def test_journal_reopens_and_protects_pending_sessions(tmp_path):
    db = tmp_path / "sessions.sqlite"
    j = Journal(db)
    assert j.get() is None
    move = Move("Résumé/文件.mov", "dst", "B", "/disk", 25, 123, str(2**94))
    s = Session.new(Path("work"), SimpleNamespace(key="A", root="/"), 50, [move])
    j.begin(s)
    with pytest.raises(ValueError, match="active"):
        j.begin(replace(s, id="other"))
    j.record(s.id, 0, replace(move, state="parked", digest="sample"))
    reloaded = Journal(db)
    reloaded.forget_completed()
    assert reloaded.get().parked == 25
    assert reloaded.get().moves[0].src == move.src
    with pytest.raises(ValueError, match="restoring"):
        reloaded.change(s.id, "done")
    assert j.get(s.id).parked == 25
    reloaded.record(s.id, 0, replace(move, state="home", digest="sample"))
    reloaded.change(s.id, "done")
    assert j.get() is None
    assert j.get(s.id) is None
    assert j.history() == [(s.created, 25, 1)]
    j.forget_completed()
    assert not j.history()
    assert j.get(s.id) is None


def test_completion_keeps_only_totals_on_disk(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    s = recovered()
    assert s.map_version == 2
    j.begin(s)
    finished = j.complete(s)
    assert finished == replace(s, phase="done")
    reopened = Journal(j.path)
    assert reopened.get() is None and reopened.get(s.id) is None
    assert reopened.history() == [(s.created, 42, 2)]
    with reopened.connect() as db:
        assert db.execute("PRAGMA secure_delete").fetchone() == (1,)
        assert db.execute("SELECT * FROM jobs").fetchall() == []
        assert db.execute("SELECT * FROM moves").fetchall() == []
        assert db.execute("SELECT * FROM history").fetchall() == [(s.created, 42, 2)]
        dump = "\n".join(db.iterdump())
        for private in (s.id, s.folder, s.source_volume, "hash1", "inode-2", "drive-id", "disk/c"):
            assert private not in dump
    with pytest.raises(ValueError):
        j.complete(s)
    assert j.history() == [(s.created, 42, 2)]


def test_migrate_completed_only_and_preserve_old_recovery_map_version(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    old = recovered()
    # Before the untouched state existed, a cancelled move was 'home' with no digest.
    old = replace(old, moves=(*old.moves[:2], replace(old.moves[2], state="home")))
    j.begin(old)
    with j.connect() as db:
        db.execute("DROP TABLE history")
        db.execute("UPDATE jobs SET phase='done'")
    active = replace(recovered(), phase="parked", moves=(replace(old.moves[0], state="parked"),))
    j.begin(active)
    with j.connect() as db:
        for sid, header in db.execute("SELECT id,header FROM jobs").fetchall():
            data = json.loads(header)
            del data["map_version"]
            db.execute("UPDATE jobs SET header=? WHERE id=?", (json.dumps(data), sid))
    for _ in range(2):
        migrated = Journal(j.path)
        assert migrated.history() == [(old.created, 42, 2)]
        assert migrated.get(old.id) is None
        assert migrated.get() == replace(active, map_version=1)
    migrated.forget_completed()
    assert Journal(j.path).history() == []
    assert j.get() == replace(active, map_version=1)


def test_empty_undo_keeps_no_history(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    s = recovered()
    s = replace(s, moves=(s.moves[-1],))
    j.begin(s)
    j.complete(s)
    assert j.get() is None and j.history() == []


def test_failure_while_saving_totals_rolls_back_purge(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    s = recovered()
    j.begin(s)
    with j.connect() as db:
        db.execute("""
            CREATE TRIGGER interrupt BEFORE INSERT ON history
            BEGIN SELECT RAISE(ABORT, 'write failed'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="write failed"):
        j.complete(s)
    assert Journal(j.path).get() == s
    assert j.history() == []


def test_stale_or_unresolved_snapshot_cannot_purge_recovery_data(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    s = recovered()
    j.begin(s)
    j.record(s.id, 0, replace(s.moves[0], issue="drive offline"))
    with pytest.raises(ValueError):
        j.complete(s)
    with pytest.raises(ValueError):
        j.complete(j.get())
    assert j.get().errors[0].issue == "drive offline"
    assert not j.history()


def test_history_prunes_oldest_rows_from_storage(tmp_path):
    j = Journal(tmp_path / "sessions.sqlite")
    for created in [*range(1, 22), 0]:
        s = replace(recovered(), created=float(created))
        j.begin(s)
        j.complete(s)
    assert j.history() == [(stamp, 42, 2) for stamp in range(21, 1, -1)]
    with j.connect() as db:
        assert db.execute("SELECT count(*) FROM history").fetchone() == (20,)


def test_worker_checkpoints_reach_disk_before_returning(tmp_path):
    j = Journal(tmp_path / "journal.db")
    observer = Journal(j.path)
    session = recovered()
    assert not observer.has_active()
    with j.transfer_connection():
        j.begin(session)
        assert observer.has_active()
        with j.connect() as first:
            assert first.execute("PRAGMA synchronous").fetchone() == (3,)  # EXTRA
        with j.connect() as second:
            assert first is second
        j.record(session.id, 0, replace(session.moves[0], issue="paused"))
        assert observer.get().moves[0].issue == "paused"
    with pytest.raises(sqlite3.ProgrammingError):
        first.execute("SELECT 1")
