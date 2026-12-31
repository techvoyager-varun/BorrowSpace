"""Durable, machine-local journal. Each method opens a short, thread-local transaction."""

import json
import os
import sqlite3
import sys
import threading
import time
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from uuid import uuid4

from . import transfer


@dataclass(frozen=True)
class Move:
    src: str
    dst: str
    volume: str
    mount: str
    size: int
    mtime: int
    inode: str
    digest: str = ""
    state: str = "pending"
    issue: str = ""


@dataclass(frozen=True)
class Session:
    id: str
    created: float
    folder: str
    source_volume: str
    source_mount: str
    target: int
    moves: tuple[Move, ...]
    phase: str = "parking"
    map_version: int = 1

    @property
    def size(self):
        return sum(m.size for m in self.moves)

    @property
    def parked(self):
        return sum(m.size for m in self.moves if m.state == "parked")

    @property
    def errors(self):
        return [m for m in self.moves if m.issue]

    @classmethod
    def new(cls, folder, source, target, moves):
        return cls(
            uuid4().hex,
            time.time(),
            str(folder),
            source.key,
            str(source.root),
            target,
            tuple(moves),
            map_version=2,
        )


class Journal:
    def __init__(self, path: Path):
        self.path = path
        self._local = threading.local()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "posix":
            # Local journals contain full paths even when a custom data
            # directory has permissive defaults.
            fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, created REAL NOT NULL, header TEXT NOT NULL,
                    phase TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS moves(
                    job TEXT NOT NULL REFERENCES jobs(id), num INTEGER NOT NULL,
                    record TEXT NOT NULL, PRIMARY KEY(job, num));
                CREATE TABLE IF NOT EXISTS history(
                    created REAL NOT NULL, total_bytes INTEGER NOT NULL, file_count INTEGER NOT NULL);
                """)
            # Earlier builds retained every file in completed sessions. Summarize
            # and remove them together, leaving unfinished recovery records intact.
            db.execute("BEGIN IMMEDIATE")
            completed = db.execute(
                "SELECT id,created FROM jobs WHERE phase='done' ORDER BY created,rowid"
            ).fetchall()
            for sid, created in completed:
                sizes = []
                for (record,) in db.execute("SELECT record FROM moves WHERE job=?", (sid,)):
                    move = json.loads(record)
                    # Older undo operations marked even unstarted files as home.
                    if move.get("state") in {"home", "parked"} and move.get("digest"):
                        sizes.append(move["size"])
                self._archive(db, sid, created, sizes)

    @contextmanager
    def _open(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            # In rollback mode also sync the directory after journal removal.
            # A lost digest commit can otherwise strand a published copy.
            db.execute("PRAGMA synchronous=EXTRA")
            if sys.platform == "darwin":
                db.execute("PRAGMA fullfsync=ON")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            yield db

    @contextmanager
    def transfer_connection(self):
        """Reuse one handle for this worker, keeping a full commit per checkpoint."""
        if getattr(self._local, "db", None) is not None:
            raise RuntimeError("A transfer connection is already in use.")
        with self._open() as db:
            self._local.db = db
            try:
                yield
            finally:
                del self._local.db

    @contextmanager
    def connect(self):
        db = getattr(self._local, "db", None)
        if db is not None:
            with db:
                yield db
        else:
            with self._open() as connection, connection:
                yield connection

    def has_active(self):
        with self.connect() as db:
            return (
                db.execute("SELECT 1 FROM jobs WHERE phase!='done' LIMIT 1").fetchone() is not None
            )

    def begin(self, session: Session):
        if not session.moves:
            raise ValueError("No files to move")
        if session.phase == "done":
            raise ValueError("A completed session cannot be reopened.")
        header = asdict(replace(session, moves=()))
        for k in ("moves", "phase"):
            del header[k]
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM jobs WHERE phase!='done'").fetchone():
                raise ValueError("Finish restoring the active session first.")
            # On first launch the application directory may itself be new.
            # SQLite syncs entries inside it, not its name in its parent.
            # Retry on each new job, leaving reads and recovery independent.
            if os.name == "posix":
                folder = self.path.absolute().parent
                transfer._sync_dir(folder)
                if not folder.is_mount():
                    transfer._sync_dir(folder.parent)
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?)",
                (session.id, session.created, json.dumps(header), session.phase),
            )
            db.executemany(
                "INSERT INTO moves VALUES(?,?,?)",
                ((session.id, i, json.dumps(asdict(m))) for i, m in enumerate(session.moves)),
            )

    def change(self, sid: str, phase: str):
        if phase == "done":
            session = self.get(sid)
            if session is None:
                raise ValueError("Unknown session")
            self.complete(session)
            return
        with self.connect() as db:
            if db.execute("UPDATE jobs SET phase=? WHERE id=?", (phase, sid)).rowcount != 1:
                raise ValueError("Unknown session")

    def record(self, sid: str, index: int, move: Move):
        self.record_many(sid, [(index, move)])

    def record_many(self, sid: str, changes: list[tuple[int, Move]]):
        """Commit an entire group or roll it all back, including on missing rows."""
        if not changes:
            return
        if len({i for i, _ in changes}) != len(changes):
            raise ValueError("Duplicate file index in checkpoint")
        with self.connect() as db:
            cursor = db.executemany(
                "UPDATE moves SET record=? WHERE job=? AND num=?",
                ((json.dumps(asdict(move)), sid, index) for index, move in changes),
            )
            if cursor.rowcount != len(changes):
                raise ValueError("Unknown transfer")

    @staticmethod
    def _read(db, sid: str | None) -> Session | None:
        row = (
            db.execute("SELECT id,header,phase FROM jobs WHERE id=?", (sid,)).fetchone()
            if sid is not None
            else db.execute(
                "SELECT id,header,phase FROM jobs WHERE phase!='done' ORDER BY created DESC LIMIT 1"
            ).fetchone()
        )
        if not row:
            return None
        entries = tuple(
            Move(**json.loads(r[0]))
            for r in db.execute("SELECT record FROM moves WHERE job=? ORDER BY num", (row[0],))
        )
        return Session(**json.loads(row[1]), moves=entries, phase=row[2])

    def get(self, sid: str | None = None) -> Session | None:
        with self.connect() as db:
            db.execute("BEGIN")
            return self._read(db, sid)

    @staticmethod
    def _archive(db, sid: str, created: float, sizes: list[int]) -> None:
        db.execute("DELETE FROM moves WHERE job=?", (sid,))
        db.execute("DELETE FROM jobs WHERE id=?", (sid,))
        if sizes:
            db.execute("INSERT INTO history VALUES(?,?,?)", (created, sum(sizes), len(sizes)))
            db.execute(
                "DELETE FROM history WHERE rowid NOT IN "
                "(SELECT rowid FROM history ORDER BY created DESC,rowid DESC LIMIT 20)"
            )

    def complete(self, session: Session) -> Session:
        """Return the final snapshot in memory. Persist only anonymous totals."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if self._read(db, session.id) != session:
                raise ValueError("Session changed. Review the current transfer before finishing.")
            if not session.moves or any(
                m.state not in {"home", "untouched"} or m.issue for m in session.moves
            ):
                raise ValueError("Finish restoring all moved files before closing this session.")
            # Resumed legacy undos can include unstarted files marked as home.
            sizes = [m.size for m in session.moves if m.state == "home" and m.digest]
            self._archive(db, session.id, session.created, sizes)
        return replace(session, phase="done")

    def history(self) -> list[tuple[float, int, int]]:
        with self.connect() as db:
            return db.execute(
                "SELECT created,total_bytes,file_count FROM history ORDER BY created DESC,rowid DESC"
            ).fetchall()

    def forget_completed(self):
        with self.connect() as db:
            db.execute("DELETE FROM history")
