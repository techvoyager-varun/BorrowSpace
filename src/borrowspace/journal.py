"""Durable, machine-local journal. Each method opens a short, thread-local transaction."""

import json
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from uuid import uuid4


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
        )


class Journal:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, created REAL NOT NULL, header TEXT NOT NULL,
                    phase TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS moves(
                    job TEXT NOT NULL REFERENCES jobs(id), num INTEGER NOT NULL,
                    record TEXT NOT NULL, PRIMARY KEY(job, num));
                """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def begin(self, session: Session):
        if not session.moves:
            raise ValueError("No files to move")
        header = asdict(replace(session, moves=()))
        for k in ("moves", "phase"):
            del header[k]
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM jobs WHERE phase!='done'").fetchone():
                raise ValueError("Finish restoring the active session first.")
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?)",
                (session.id, session.created, json.dumps(header), session.phase),
            )
            db.executemany(
                "INSERT INTO moves VALUES(?,?,?)",
                ((session.id, i, json.dumps(asdict(m))) for i, m in enumerate(session.moves)),
            )

    def change(self, sid: str, phase: str):
        with self.connect() as db:
            if db.execute("UPDATE jobs SET phase=? WHERE id=?", (phase, sid)).rowcount != 1:
                raise ValueError("Unknown session")

    def record(self, sid: str, index: int, move: Move):
        with self.connect() as db:
            if (
                db.execute(
                    "UPDATE moves SET record=? WHERE job=? AND num=?",
                    (json.dumps(asdict(move)), sid, index),
                ).rowcount
                != 1
            ):
                raise ValueError("Unknown transfer")

    def get(self, sid: str | None = None) -> Session | None:
        with self.connect() as db:
            row = (
                db.execute("SELECT id,header,phase FROM jobs WHERE id=?", (sid,)).fetchone()
                if sid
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

    def history(self) -> list[tuple[float, str, int]]:
        with self.connect() as db:
            return [
                (created, json.loads(header)["folder"], count)
                for created, header, count in db.execute(
                    "SELECT created,header,count(*) FROM jobs JOIN moves ON jobs.id=moves.job "
                    "WHERE phase='done' GROUP BY jobs.id ORDER BY created DESC LIMIT 20"
                )
            ]

    def forget_completed(self):
        with self.connect() as db:
            db.execute("DELETE FROM moves WHERE job IN (SELECT id FROM jobs WHERE phase='done')")
            db.execute("DELETE FROM jobs WHERE phase='done'")
