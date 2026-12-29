import json
import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from borrowspace import storage
from borrowspace.engine import RESERVE, Engine, preview
from borrowspace.journal import Journal


@pytest.fixture
def disks(tmp_path, monkeypatch):
    roots = [tmp_path / label for label in ("computer", "a", "b")]
    for root in roots:
        root.mkdir()
    volumes = [storage.Volume(p, p.name, p.name, RESERVE + 12, 2**40, "local") for p in roots]
    monkeypatch.setattr(
        storage, "volume", lambda path: next(v for v in volumes if path.is_relative_to(v.root))
    )
    monkeypatch.setattr(storage, "list_volumes", lambda: volumes)
    monkeypatch.setattr(storage, "volume_key", lambda p: storage.volume(p).key)
    return roots


def make_set(root):
    folder = root / "media"
    folder.mkdir()
    files = []
    for i, n in enumerate([7, 6, 4, 3, 2, 2]):
        p = folder / f"{i}" / "sample.bin"
        p.parent.mkdir()
        p.write_bytes(bytes([i]) * n)
        files.append(p)
    return folder, files


def test_session_across_two_volumes(tmp_path, disks):
    src, d1, d2 = disks
    folder, files = make_set(src)
    contents = {p: p.read_bytes() for p in files}
    plan = preview(folder, files, [d1, d2], RESERVE + 36)
    assert plan.size == 24
    assert all(p.exists() for p in files)
    j = Journal(tmp_path / "journal.db")
    e = Engine(j)
    e.start(plan)
    events = []
    parked = e.run(progress=events.append)
    assert not parked.errors
    assert parked.parked == 24 and parked.phase == "parked"
    assert events[-1].completed == 24
    assert all(not p.exists() for p in files)
    for disk in [d1, d2]:
        data = json.loads(next(disk.rglob("RESTORE.json")).read_text())
        assert data["version"] == 2
        assert "original_volume" not in data
        assert all(set(f) == {"relative", "stored", "bytes"} for f in data["files"])
        assert all(folder / f["relative"] in files for f in data["files"])
        assert folder.name not in json.dumps(data) and str(tmp_path.name) not in json.dumps(data)
        assert sum(row["bytes"] for row in data["files"]) == 12
    result = Engine(Journal(j.path)).run(restore=True)
    assert result.phase == "done" and not result.errors
    assert all(p.read_bytes() == data for p, data in contents.items())
    assert not list(d1.iterdir()) and not list(d2.iterdir())
    assert not j.get(plan.id)
    assert j.history() == [(plan.created, 24, 6)]


def test_resume_legacy_map_and_clean_up_when_unrelated_files_remain(tmp_path, disks):
    src, d1, d2 = disks
    folder, files = make_set(src)
    plan = replace(preview(folder, files, [d1, d2], RESERVE + 36), map_version=1)
    j = Journal(tmp_path / "journal.db")
    e = Engine(j)
    e.start(plan)
    assert e.run().phase == "parked"
    manifest = next(d1.rglob("RESTORE.json"))
    assert json.loads(manifest.read_text())["version"] == 1
    other = manifest.with_name("unrelated.txt")
    other.write_text("keep")
    result = Engine(Journal(j.path)).run(restore=True)
    assert result.phase == "done" and not manifest.exists()
    assert other.read_text() == "keep" and all(p.exists() for p in files)


@pytest.mark.parametrize("resume", [False, True])
def test_pause_before_first_file(tmp_path, disks, resume):
    src, d1, d2 = disks
    folder, files = make_set(src)
    e = Engine(Journal(tmp_path / "journal.db"))
    e.start(preview(folder, files, [d1, d2], RESERVE + 36))
    assert e.run(cancel=lambda: True).phase == "parking"
    assert all(p.exists() for p in files)
    if resume:
        assert e.run().phase == "parked"
    assert e.run(restore=True).phase == "done"
    assert all(p.exists() for p in files)


def test_source_and_destination_preflight(disks):
    src, d1, d2 = disks
    folder, files = make_set(src)
    with pytest.raises(ValueError, match="already"):
        preview(folder, files, [d1], 100)
    with pytest.raises(ValueError, match="separate"):
        preview(folder, files, [src], RESERVE + 18)
    with pytest.raises(ValueError, match="separate"):
        preview(folder, files, [d1, d1], RESERVE + 18)
    with pytest.raises(ValueError, match="twice"):
        preview(folder, files + files, [d1, d2], RESERVE + 18)


def test_temporary_volumes():
    """Opt-in test, with new disposable folders on three distinct local volumes."""
    if not os.environ.get("BORROWSPACE_TEST_VOLUMES"):
        pytest.skip("Set BORROWSPACE_TEST_VOLUMES to three local roots for a physical test.")
    with ExitStack() as stack:
        paths = [
            Path(stack.enter_context(TemporaryDirectory(dir=base, prefix="bstest-")))
            for base in os.environ["BORROWSPACE_TEST_VOLUMES"].split(os.pathsep)
        ]
        src, a, b = paths
        assert all(storage.volume_key(p) == storage.volume(p).key for p in paths)
        assert len({storage.volume(d).key for d in paths}) == 3
        folder = src / "inputs"
        folder.mkdir()
        files = [folder / f"sample-{i}.bin" for i in range(6)]
        for p in files:
            p.write_bytes(os.urandom(2 * 1024**2))
        data = [p.read_bytes() for p in files]
        job = preview(folder, files, [a, b], storage.volume(src).free + 8 * 1024**2)

        # Force both real destinations even if all inputs fit on one disk.
        def assign(n, m):
            root = (a, b)[n % 2]
            v = storage.volume(root)
            return replace(
                m, volume=v.key, mount=str(v.root), dst=str(root / Path(*Path(m.dst).parts[-3:]))
            )

        job = replace(job, moves=tuple(assign(n, m) for n, m in enumerate(job.moves)))
        assert len(job.moves) >= 2
        db = Journal(src / "journal.db")
        engine = Engine(db)
        engine.start(job)
        parked = engine.run()
        assert parked.phase == "parked", parked.errors
        assert next(a.rglob("RESTORE.json")) and next(b.rglob("RESTORE.json"))
        restored = Engine(Journal(db.path)).run(restore=True)
        assert restored.phase == "done", restored.errors
        assert [p.read_bytes() for p in files] == data
