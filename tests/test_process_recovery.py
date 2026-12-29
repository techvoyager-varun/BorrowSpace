"""Interrupt a real group commit in a disposable child, then restart from disk."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

if __name__ == "__main__":
    # The isolated interpreter starts in a fresh temporary directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from borrowspace import engine, storage
from borrowspace.journal import Journal

INTERRUPTED = 73


def configure(base, patch):
    volumes = [
        storage.Volume(p, p.name, p.name, 2**30, 2**32, "test")
        for p in (base / "pc", base / "spare")
    ]

    def identify(path):
        for disk in volumes:
            if path.is_relative_to(disk.root):
                return disk
        raise ValueError("Path outside the test volumes")

    patch.setattr(storage, "volume", identify)
    patch.setattr(storage, "volume_key", lambda path: identify(path).key)
    patch.setattr(storage, "list_volumes", lambda: volumes)
    return engine.Engine(Journal(base / "session.db"))


def child(mode, direction):
    restoring = direction == "restore"
    app = configure(Path.cwd(), pytest.MonkeyPatch())
    if mode == "interrupt":
        record = app.db.record_many

        def before_status(sid, changes):
            # Let the digest transaction commit and all workers finish their
            # verified moves. Exit before the coordinator saves their new states.
            final = "home" if restoring else "parked"
            if changes and all(move.state == final for _, move in changes):
                os._exit(INTERRUPTED)
            record(sid, changes)

        app.db.record_many = before_status
        app.run(restore=restoring)
        raise AssertionError("The interruption point was never reached")
    assert mode == "resume"
    if not restoring:
        assert app.run().phase == "parked"
    assert app.run(restore=True).phase == "done"


@pytest.mark.parametrize("direction", ["move", "restore"])
def test_fresh_process_recovers_published_group(tmp_path_factory, monkeypatch, direction):
    base = tmp_path_factory.mktemp("restart")
    folder, spare = base / "pc" / "clips", base / "spare"
    folder.mkdir(parents=True)
    spare.mkdir()
    files = {folder / f"{i}.bin": bytes([i]) * (1024 + i) for i in range(3)}
    for path, data in files.items():
        path.write_bytes(data)
    app = configure(base, monkeypatch)
    size = sum(map(len, files.values()))
    job = engine.preview(folder, list(files), [spare], size, additional=True)
    app.start(job)
    restoring = direction == "restore"
    if restoring:
        assert app.run().phase == "parked"
    keep = Path(job.moves[0].dst).parent.parent / "unrelated.txt"
    keep.parent.mkdir(exist_ok=True)
    keep.write_bytes(b"leave this file alone")

    def run(mode, expected):
        command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), mode, direction]
        proc = subprocess.run(command, cwd=base, capture_output=True, timeout=10)
        assert proc.returncode == expected, (proc.stdout, proc.stderr)

    run("interrupt", INTERRUPTED)
    interrupted = Journal(app.db.path).get()
    assert interrupted.phase == ("restoring" if restoring else "parking")
    for move in interrupted.moves:
        original, parked = Path(move.src), Path(move.dst)
        data = files[original]
        assert move.state == ("parked" if restoring else "pending")
        assert move.digest == hashlib.sha256(data).hexdigest()
        assert (original if restoring else parked).read_bytes() == data
        assert not (parked if restoring else original).exists()

    run("resume", 0)
    assert not app.db.has_active()
    assert app.db.history() == [(job.created, size, len(files))]
    assert {p: p.read_bytes() for p in folder.iterdir()} == files
    assert [p for p in spare.rglob("*") if p.is_file()] == [keep]
    assert keep.read_bytes() == b"leave this file alone"


if __name__ == "__main__":
    child(*sys.argv[1:])
