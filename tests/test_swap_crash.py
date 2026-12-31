"""Crash a disposable exchange at boundaries invisible to ordinary cancellation."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

PASSWORD = "crash-test disposable key"


def _open(root, monkeypatch):
    from borrowspace import storage
    from borrowspace.pool.store import Pool

    # Both roots contain real encrypted files. Only volume identity is simulated.
    def key(path):
        return "second" if path.is_relative_to(root / "second") else "first"

    volume = storage.volume
    from dataclasses import replace

    monkeypatch.setattr(storage, "volume_key", key)
    monkeypatch.setattr(storage, "volume", lambda p: replace(volume(p), key=key(p)))
    return Pool(root / "catalog.sqlite")


def _crash(root, phase):
    from borrowspace.pool import relocate, store
    from borrowspace.pool.blocks import BLOCK, OVERHEAD

    with pytest.MonkeyPatch.context() as patch:
        pool = _open(root, patch)
        items = []
        drives = []
        for name, byte in [("first", b"A"), ("second", b"B")]:
            folder = root / name
            folder.mkdir()
            target = pool.add_drive(folder, 3 * (BLOCK + OVERHEAD))
            drives.append(target)
            if items:
                pool.set_policy("spare")
            src = root / (name + ".dat")
            src.write_bytes(byte * (2 * BLOCK))
            items.append(pool.store(src))
        assert all(f.drives == 1 for f in items)

        def interrupt(*args):
            os._exit(42)

        if phase == "during-staging":
            real_stage = relocate.stage_block

            def stop_after_verification(*args):
                real_stage(*args)
                interrupt()

            patch.setattr(relocate, "stage_block", stop_after_verification)
        elif phase in {"during-commit", "before-publication", "after-publication"}:
            from borrowspace.pool.checkpoints import Checkpoints

            pool.enable_backups(root, PASSWORD)
            stage, publish = Checkpoints.stage, Checkpoints.publish

            def staged(*args):
                stage(*args)
                interrupt()

            def published(*args):
                publish(*args)
                interrupt()

            if phase == "during-commit":
                patch.setattr(Checkpoints, "stage", staged)
            else:
                patch.setattr(
                    Checkpoints, "publish", published if phase == "after-publication" else interrupt
                )
        elif phase == "after-commit":
            patch.setattr(relocate, "_clean", interrupt)
        else:
            real_retire = store.retire_block

            def stop_after_deletion(*args):
                real_retire(*args)
                interrupt()

            patch.setattr(store, "retire_block", stop_after_deletion)
        relocate.swap(pool, *items, *(d.id for d in drives))


@pytest.mark.parametrize(
    "phase",
    [
        "during-staging",
        "during-commit",
        "after-commit",
        "during-cleanup",
        "before-publication",
        "after-publication",
    ],
)
def test_crash_reopen_finish_and_reclaim(tmp_path, monkeypatch, phase):
    from borrowspace.pool import relocate

    root = tmp_path.resolve()
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [str(Path(__file__).resolve().parents[1] / "src"), env.get("PYTHONPATH", "")]
    )
    process = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(root), phase],
        timeout=90,
        env=env,
        capture_output=True,
    )
    assert process.returncode == 42, process.stderr.decode(errors="replace")
    pool = _open(root, monkeypatch)
    a, b = pool.drives()
    left, right = (pool.lookup(name + ".dat") for name in ("first", "second"))

    def verify():
        for f in (left, right):
            assert pool.read(pool.get(f.id), 0, f.size) == (root / f.name).read_bytes()

    verify()
    assert pool.pending_cleanup() > 0
    if phase in {"during-commit", "before-publication", "after-publication"}:
        from borrowspace.pool.rescue import Rescue

        kits = sorted(root.glob("*.bspool"))
        assert len(kits) == (2 if phase == "after-publication" else 1)
        assert all(all(r.verified for r in Rescue(kit, PASSWORD).inspect()) for kit in kits)
        if phase == "during-commit":
            assert not pool.needs_backup()
            assert pool.cleanup() == 0
            assert all(r.verified for r in Rescue(kits[0], PASSWORD).inspect())
        else:
            assert pool.kit_error and pool.needs_backup()
            with pytest.raises(OSError, match="Save a new kit"):
                pool.cleanup()
            with pytest.raises(OSError, match="Save a new kit"):
                pool.delete(left)
            assert pool.pending_cleanup() > 0
            fresh = root / "recovered.bspool"
            pool.backup(fresh, PASSWORD)
            assert not pool.kit_error and not pool.needs_backup()
            assert all(r.verified for r in Rescue(fresh, PASSWORD).inspect())
    assert pool.cleanup() == 0
    verify()
    relocate.swap(pool, left, right, a.id, b.id)
    verify()
    assert pool.affected(a.id) == [pool.get(right.id)]
    assert pool.affected(b.id) == [pool.get(left.id)]
    assert not pool.pending_cleanup()
    assert len(list(root.rglob("*.bsc"))) == 4
    pool.close()


if __name__ == "__main__":
    _crash(Path(sys.argv[1]), sys.argv[2])
