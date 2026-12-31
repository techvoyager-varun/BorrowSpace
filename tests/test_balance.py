"""Automatic placement boundaries, atomic replacement and missing-device recovery."""

import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest

from borrowspace import storage
from borrowspace.pool import availability, balance, jobs, mobility, replacement, store
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.transfer import Halt
from borrowspace.wireless.peer import Host, PoolPeer

UNIT = BLOCK + OVERHEAD
PASSWORD = "local disposable recovery kit"


def _volumes(root, monkeypatch):
    folders = [root / name for name in ("source", "target", "other")]

    def volume(path):
        folder = next((d for d in folders if path.is_relative_to(d)), root)
        return storage.Volume(folder, folder.name, folder.name, 1024**3, 1024**3, "test")

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    return folders


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    folders = _volumes(root, monkeypatch)
    for f in folders:
        f.mkdir()
    pool = Pool(root / "data.sqlite")
    drives = [pool.add_drive(path, 6 * UNIT) for path in folders]
    pool.set_policy("local")
    try:
        yield pool, root, *drives
    finally:
        pool.close()


def sample(pool, root, name="sample.dat", blocks=3):
    f = root / name
    f.write_bytes(b"".join(bytes([n + 1]) * BLOCK for n in range(blocks)))
    return pool.store(f)


def verify(pool, item, root):
    current = pool.get(item.id)
    assert pool.read(current, 0, current.size) == (root / current.name).read_bytes()
    assert current.online
    with pool._db() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_manual_balance_leaves_reserve_and_preserves_offline_checks(library):
    pool, root, a, b, c = library
    carry = sample(pool, root, "keep.dat", 1)
    mobility.verify_set(pool, carry, {a.id})
    protected = sample(pool, root, "protected.dat", 1)
    mobility.prepare(pool, protected, {c.id}, protect=True)
    other = sample(pool, root)
    rule = balance.Rule(a.id, {b.id, c.id}, 6 * UNIT, 4 * UNIT)
    plan = balance.preview(pool, rule)
    assert (plan.needed, plan.moved, plan.files) == (5 * UNIT, 3 * UNIT, 1)
    assert dict(plan.allocations) == {b.id: 2 * UNIT, c.id: UNIT}
    balance.apply(pool, rule, expected=plan)
    assert [d.used for d in pool.drives()] == [2 * UNIT] * 3
    assert not balance.preview(pool, rule).moved
    assert pool.get(carry.id) == carry and pool.get(protected.id) == protected
    for item in (carry, protected, other):
        verify(pool, item, root)


def test_automatic_pass_needs_kits_and_obeys_budget(library, monkeypatch):
    pool, root, a, b, _ = library
    data = sample(pool, root)
    rule = balance.Rule(a.id, {b.id}, 5 * UNIT)
    with pytest.raises(ValueError, match="versioned kits"):
        balance.apply(pool, rule, automatic=True)
    pool.enable_backups(root, PASSWORD)
    monkeypatch.setattr(balance, "PASS_LIMIT", UNIT)
    for n in [1, 2]:
        assert balance.apply(pool, rule, automatic=True).moved == UNIT
        assert pool.drives()[1].used == n * UNIT
        assert not pool.needs_backup()
    assert not balance.apply(pool, rule, automatic=True).needed
    verify(pool, data, root)
    assert len(list(root.glob("*.bspool"))) == 3


def test_ineligible_or_stale_rule(library):
    pool, root, a, b, c = library
    with pytest.raises(ValueError):
        balance.Rule(a.id, {a.id, b.id}, UNIT)
    with pytest.raises(ValueError):
        balance.Rule(a.id, {b.id}, 0)
    with pytest.raises(ValueError, match="source limit"):
        balance.preview(pool, balance.Rule(a.id, {b.id}, 7 * UNIT))
    data = sample(pool, root)
    rule = balance.Rule(a.id, {b.id}, 4 * UNIT)
    plan = balance.preview(pool, rule)
    pool.set_limit(c.id, 7 * UNIT)
    with pytest.raises(OSError, match="changed"):
        balance.apply(pool, rule, expected=plan)
    assert pool.get(data.id) == data
    assert not pool.pending_cleanup()


def test_cancelled_balance_is_unpublished(library):
    pool, root, a, b, _ = library
    data = sample(pool, root)
    rule = balance.Rule(a.id, {b.id}, 6 * UNIT)

    def cancel(done, total):
        if done:
            raise Halt

    with pytest.raises(Halt):
        balance.apply(pool, rule, expected=balance.preview(pool, rule), tick=cancel)
    assert pool.get(data.id) == data
    assert not pool.pending_cleanup() and not list(b.root.glob("*.bsc"))
    verify(pool, data, root)


@pytest.mark.parametrize("operation", ["balance", "replace"])
def test_destination_lost_during_staging_preserves_source(library, operation):
    pool, root, a, b, _ = library
    file = sample(pool, root)

    def remove_first(done, total):
        if done == UNIT:
            next(b.root.glob("*.bsc")).unlink()

    with pytest.raises(OSError, match="damaged file data"):
        if operation == "balance":
            rule = balance.Rule(a.id, {b.id}, 6 * UNIT)
            balance.apply(pool, rule, expected=balance.preview(pool, rule), tick=remove_first)
        else:
            replacement.replace_device(
                pool, replacement.preview(pool, a.id, b.id), tick=remove_first
            )
    assert pool.get(file.id) == file
    assert not pool.pending_cleanup() and not list(b.root.glob("*.bsc"))
    verify(pool, file, root)


def test_balance_rechecks_target_reserve_before_publish(library, monkeypatch):
    from dataclasses import replace

    pool, root, a, b, _ = library
    data = sample(pool, root)
    rule = balance.Rule(a.id, {b.id}, 6 * UNIT, 2 * UNIT)
    volume = storage.volume

    def consume_space(done, total):
        if done == total:
            monkeypatch.setattr(
                storage,
                "volume",
                lambda p: replace(volume(p), free=0) if p.is_relative_to(b.folder) else volume(p),
            )

    with pytest.raises(OSError, match="more space"):
        balance.apply(pool, rule, expected=balance.preview(pool, rule), tick=consume_space)
    assert pool.get(data.id) == data and not pool.pending_cleanup()
    assert not list(b.root.glob("*.bsc"))
    verify(pool, data, root)


@pytest.mark.parametrize("lost", [False, True])
@pytest.mark.parametrize("secondary", [False, True])
def test_rebuild_primary_or_extra_and_recover_kit(library, lost, secondary):
    pool, root, a, b, c = library
    data = sample(pool, root)
    mobility.prepare(pool, data, {b.id}, protect=True)
    old = b if secondary else a
    if lost:
        old.root.rename(old.folder / "detached")
    pool.enable_backups(root, PASSWORD)
    plan = replacement.preview(pool, old.id, c.id)
    assert plan.copies == (3 if secondary else 0) and plan.connected != lost
    assert plan.files == 1 and plan.required == 3 * UNIT
    replacement.replace_device(pool, plan)
    assert [d.used for d in pool.drives()] == [3 * UNIT, 3 * UNIT]
    assert all(d.id != old.id for d in pool.drives())
    if lost:
        assert len(list((old.folder / "detached").glob("*.bsc"))) == 3
    else:
        assert not old.root.exists()
    assert not pool.needs_backup() and not pool.pending_cleanup()
    current = pool.get(data.id)
    status = availability.status(
        current, availability.history(pool)[data.id], {d.id for d in pool.drives()}
    )
    assert status == "Test again"
    mobility.verify_set(pool, current, {c.id if secondary else b.id}, protect=True)
    verify(pool, data, root)
    kit = max(root.glob("*.bspool"), key=lambda path: int(path.stem.split("-")[-2]))
    recovered = Pool(root / "recovered.sqlite")
    assert recovered.recover(kit, PASSWORD) == 1
    verify(recovered, data, root)


def test_replace_rejects_missing_or_conflicting_copies(library):
    pool, root, a, b, c = library
    data = sample(pool, root)
    mobility.prepare(pool, data, {b.id}, protect=True)
    with pytest.raises(ValueError, match="same part"):
        replacement.preview(pool, a.id, b.id)
    extra = sample(pool, root, "unique.dat", 1)
    a.root.rename(a.folder / "missing")
    with pytest.raises(OSError, match="no connected copy"):
        replacement.preview(pool, a.id, c.id)
    assert not list(c.root.glob("*.bsc"))
    (a.folder / "missing").rename(a.root)
    verify(pool, data, root)
    verify(pool, extra, root)


def test_paused_transfer_continues_on_new_drive(library):
    pool, root, a, b, c = library
    path = root / "pending.bin"
    path.write_bytes(b"z" * (3 * BLOCK + 15))

    def cancel(done, total):
        if done:
            raise Halt

    with pytest.raises(Halt):
        jobs.start_file(pool, path, cancel)
    (job,) = jobs.pending(pool)
    assert 0 < job.done < job.size
    a.root.rename(a.folder / "missing")
    with pytest.raises(OSError, match="paused transfer"):
        replacement.preview(pool, a.id, b.id)
    (a.folder / "missing").rename(a.root)
    plan = replacement.preview(pool, a.id, b.id)
    assert plan.transfers == 1 and not plan.files
    replacement.replace_device(pool, plan)
    assert jobs.pending(pool)[0].done == job.done
    completed = jobs.resume(pool, job.id, path, destination=c.id)
    verify(pool, completed, root)
    assert not jobs.pending(pool)


def test_interrupted_replacement_keeps_all_originals(library):
    pool, root, a, b, _ = library
    file = sample(pool, root)
    plan = replacement.preview(pool, a.id, b.id)

    def cancel(done, total):
        if done == total:
            raise Halt

    with pytest.raises(Halt):
        replacement.replace_device(pool, plan, tick=cancel)
    assert not pool.pending_cleanup() and not list(b.root.glob("*.bsc"))
    assert pool.get(file.id) == file
    verify(pool, file, root)
    pool.set_limit(b.id, UNIT)
    with pytest.raises(ValueError, match="more bytes"):
        replacement.preview(pool, a.id, b.id)


def test_replacement_read_failure_blocks_publication(library):
    pool, root, a, b, _ = library
    file = sample(pool, root)
    plan = replacement.preview(pool, a.id, b.id)
    damaged = next(a.root.glob("*.bsc"))
    original = damaged.read_bytes()
    damaged.write_bytes(b"broken")
    with pytest.raises(OSError, match="No readable copy"):
        replacement.replace_device(pool, plan)
    assert not pool.pending_cleanup() and not list(b.root.glob("*.bsc"))
    assert pool.get(file.id) == file
    damaged.write_bytes(original)
    verify(pool, file, root)


def test_kit_failure_before_and_after_commit(library, monkeypatch):
    from borrowspace.pool.checkpoints import Checkpoints

    pool, root, a, b, _ = library
    sample_file = sample(pool, root)
    pool.enable_backups(root, PASSWORD)
    plan = replacement.preview(pool, a.id, b.id)

    def fail(*_):
        raise OSError("kit unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(Checkpoints, "stage", fail)
        with pytest.raises(OSError, match="kit unavailable"):
            replacement.replace_device(pool, plan)
    assert not list(b.root.glob("*.bsc"))
    assert pool.get(sample_file.id) == sample_file
    verify(pool, sample_file, root)
    with monkeypatch.context() as patch:
        patch.setattr(Checkpoints, "publish", fail)
        with pytest.raises(OSError, match="Old parts retained"):
            replacement.replace_device(pool, plan)
    assert len(list(a.root.glob("*.bsc"))) == len(list(b.root.glob("*.bsc"))) == 3
    reopened = Pool(pool.path)
    assert reopened.kit_error and reopened.pending_cleanup() == 3
    with pytest.raises(OSError, match="new kit"):
        reopened.cleanup()
    verify(reopened, sample_file, root)
    reopened.backup(root / "new.bspool", PASSWORD)
    assert not reopened.pending_cleanup()
    reopened.remove_drive(a.id)
    verify(reopened, sample_file, root)


def test_old_drive_cleanup_can_be_retried(library, monkeypatch):
    pool, root, a, b, _ = library
    file = sample(pool, root)
    plan = replacement.preview(pool, a.id, b.id)

    def unavailable(*_):
        raise OSError("unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(store, "retire_block", unavailable)
        with pytest.raises(OSError, match="Retry cleanup"):
            replacement.replace_device(pool, plan)
    assert pool.pending_cleanup() == 3 and pool.drives()[0].used == 0
    verify(pool, file, root)
    assert pool.cleanup() == 0
    pool.remove_drive(a.id)
    verify(pool, file, root)


def test_wireless_balance_and_replace(tmp_path):
    root = tmp_path.resolve()
    with ExitStack() as stack:
        shared = root / "computer"
        shared.mkdir()
        host = Host(shared, "127.0.0.1", loopback=True).start()
        stack.callback(host.close)
        pool = Pool(root / "lib.sqlite")
        stack.callback(pool.close)
        a = pool.add_drive(root, 4 * UNIT)
        pool.set_policy("local")
        file = sample(pool, root)
        b = pool.add_wireless(PoolPeer.connect(host.invite, loopback=True), 5 * UNIT)
        rule = balance.Rule(a.id, {b.id}, 3 * UNIT)
        balance.apply(pool, rule, expected=balance.preview(pool, rule))
        assert [d.used for d in pool.drives()] == [UNIT, 2 * UNIT]
        verify(pool, file, root)
        host.request_all()
        with pytest.raises(ValueError, match="requested space back"):
            balance.preview(pool, rule)
        with pytest.raises(ValueError, match="requested space back"):
            replacement.preview(pool, a.id, b.id)
        replacement.replace_device(pool, replacement.preview(pool, b.id, a.id))
        assert pool.drives()[0].used == 3 * UNIT and not pool.peers
        assert not list(shared.rglob("*.bsw"))
        verify(pool, file, root)


def _interrupt(root, phase):
    with pytest.MonkeyPatch.context() as patch:
        _volumes(root, patch)
        pool = Pool(root / "data.sqlite")
        source, _, target = pool.drives()
        plan = replacement.preview(pool, source.id, target.id)
        publish = replacement._publish

        def interrupted_publish(*args):
            publish(*args)
            os._exit(42)

        if phase == "during":
            patch.setattr(replacement, "_publish", interrupted_publish)
        else:
            patch.setattr(store, "_clean", lambda *_: os._exit(42))
        replacement.replace_device(pool, plan)


@pytest.mark.parametrize("phase", ["during", "after"])
def test_process_loss_at_map_commit(library, phase):
    pool, root, a, b, c = library
    file = sample(pool, root)
    mobility.prepare(pool, file, {b.id}, protect=True)
    script = Path(__file__).resolve()
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(script.parents[1] / "src"), env.get("PYTHONPATH", "")])
    process = subprocess.run(
        [sys.executable, str(script), str(root), phase],
        timeout=90,
        env=env,
        capture_output=True,
    )
    assert process.returncode == 42, process.stderr.decode(errors="replace")
    with ExitStack() as stack:
        reopened = Pool(pool.path)
        stack.callback(reopened.close)
        assert reopened.pending_cleanup() == 3
        verify(reopened, file, root)
        assert not reopened.cleanup()
        if phase == "during":
            assert not list(c.root.glob("*.bsc"))
            replacement.replace_device(reopened, replacement.preview(reopened, a.id, c.id))
        else:
            assert not list(a.root.glob("*.bsc"))
            reopened.remove_drive(a.id)
        assert [d.used for d in reopened.drives()] == [3 * UNIT, 3 * UNIT]
        mobility.verify_set(reopened, reopened.get(file.id), {b.id}, protect=True)
        verify(reopened, file, root)


if __name__ == "__main__":
    _interrupt(Path(sys.argv[1]), sys.argv[2])
