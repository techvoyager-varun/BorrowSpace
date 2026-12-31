"""Checks for interrupted device transitions, changing storage and stale approvals."""

import pytest

from borrowspace import storage
from borrowspace.pool import availability, balance, mobility, relocate, replacement, tree
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.checkpoints import Checkpoints
from borrowspace.pool.store import Pool

PASSWORD = "disposable recovery password"
UNIT = BLOCK + OVERHEAD


@pytest.fixture
def devices(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    paths = [root / name for name in ("laptop", "spare")]

    def volume(path):
        parent = next((p for p in paths if path.is_relative_to(p)), root)
        return storage.Volume(parent, parent.name, parent.name, 10**9, 10**9, "fixture")

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    pool = Pool(root / "library.sqlite")
    for path in paths:
        path.mkdir()
        pool.add_drive(path, 4 * UNIT)
    pool.set_policy("local")
    try:
        yield pool, root, *pool.drives()
    finally:
        pool.close()


def test_replacement_keeps_last_working_kit_if_final_snapshot_fails(devices, monkeypatch):
    pool, root, source, target = devices
    item = pool.write(pool.create("notes.txt"), 0, b"original")
    first = pool.enable_backups(root, PASSWORD)
    plan = replacement.preview(pool, source.id, target.id)
    original = Checkpoints._path

    def unavailable_after_removal(self, db):
        if not db.execute("SELECT 1 FROM members WHERE id=?", (source.id,)).fetchone():
            raise OSError("kit drive disconnected")
        return original(self, db)

    monkeypatch.setattr(Checkpoints, "_path", unavailable_after_removal)
    with pytest.raises(OSError, match="kit"):
        replacement.replace_device(pool, plan)
    assert source.root.exists()
    assert [d.used for d in pool.drives()] == [0, 8 + OVERHEAD]
    (latest,) = set(root.glob("*.bspool")) - {first}
    recovered = Pool(root / "recovered.sqlite")
    try:
        assert recovered.recover(latest, PASSWORD) == 1
        assert recovered.read(recovered.get(item.id), 0, 8) == b"original"
    finally:
        recovered.close()


@pytest.mark.parametrize("folder", [False, True])
def test_cannot_strand_empty_files_or_directories_without_storage(devices, folder):
    pool, root, source, target = devices
    pool.remove_drive(target.id)
    if folder:
        tree.mkdir(pool, "empty")
    else:
        pool.create("empty.txt")
    with pytest.raises(ValueError, match="last"):
        pool.remove_drive(source.id)
    pool.backup(root / "after.bspool", PASSWORD)


def test_return_requires_same_review_even_after_same_size_edit(devices):
    pool, _, source, target = devices
    item = pool.write(pool.create("notes.txt"), 0, b"before")
    plan = relocate.preview_return(pool, source.id, {target.id})
    current = pool.write(item, 0, b"edited")
    with pytest.raises(OSError, match="changed"):
        relocate.give_back(pool, source.id, {target.id}, expected=plan)
    assert pool.read(current, 0, 6) == b"edited"
    assert not pool.drives()[1].used


def test_return_does_not_retire_original_if_staged_part_disappears(devices):
    pool, _, source, target = devices
    data = b"x" * (BLOCK + 32)
    item = pool.write(pool.create("notes.txt"), 0, data)

    def lose_first_part(done, total):
        if done == UNIT // 2:
            (part,) = target.root.glob("*.bsc")
            part.unlink()

    with pytest.raises(OSError):
        relocate.give_back(pool, source.id, {target.id}, tick=lose_first_part)
    assert pool.read(item, 0, item.size) == data
    assert not pool.pending_cleanup()


def test_swap_rechecks_both_destinations_before_discarding_prior_parts(devices):
    pool, _, source, target = devices
    left = pool.write(pool.create("left.txt"), 0, b"alpha")
    pool.set_policy("spare")
    right = pool.write(pool.create("right.txt"), 0, b"bravo")
    previous = set(target.root.glob("*.bsc"))

    def lose_part(done, total):
        if done == (5 + OVERHEAD) // 2:
            (set(target.root.glob("*.bsc")) - previous).pop().unlink()

    with pytest.raises(OSError):
        relocate.swap(pool, left, right, source.id, target.id, tick=lose_part)
    assert pool.read(left, 0, left.size) == b"alpha"
    assert pool.read(right, 0, right.size) == b"bravo"
    assert not pool.pending_cleanup()


def test_return_reports_all_bytes_only_after_verification(devices):
    pool, _, source, target = devices
    pool.write(pool.create("odd.txt"), 0, b"hello")
    steps = []
    plan = relocate.give_back(pool, source.id, {target.id}, tick=lambda a, b: steps.append((a, b)))
    size = plan.released
    assert steps == [(0, size), (size // 2, size), (size, size)]


def test_failed_destination_read_never_reports_completion(devices, monkeypatch):
    pool, _, source, target = devices
    item = pool.write(pool.create("odd.txt"), 0, b"hello")
    steps = []
    read = relocate.read_block

    def fail_at_destination(cipher, ident, part, drive):
        if drive.id == target.id:
            raise OSError("Destination read failed")
        return read(cipher, ident, part, drive)

    monkeypatch.setattr(relocate, "read_block", fail_at_destination)
    with pytest.raises(OSError, match="Destination read failed"):
        relocate.give_back(pool, source.id, {target.id}, tick=lambda a, b: steps.append((a, b)))
    assert steps and all(done < total for done, total in steps)
    assert pool.read(item, 0, item.size) == b"hello"
    assert not pool.pending_cleanup()


def test_publishing_removal_failure_holds_cleanup_and_preserves_old_member(devices, monkeypatch):
    pool, root, source, target = devices
    item = pool.write(pool.create("notes.txt"), 0, b"hello")
    kit = pool.enable_backups(root, PASSWORD)

    def offline(*_):
        raise OSError("Save failed")

    monkeypatch.setattr(Checkpoints, "publish", offline)
    with pytest.raises(OSError, match="new kit"):
        pool.remove_drive(target.id)
    assert pool.kit_error and target.root.exists()
    assert [d.id for d in pool.drives()] == [source.id]
    recovered = Pool(root / "restored.sqlite")
    try:
        assert recovered.recover(kit, PASSWORD) == 1
        assert recovered.read(recovered.get(item.id), 0, 5) == b"hello"
    finally:
        recovered.close()
    pool.backup(root / "after.bspool", PASSWORD)
    assert not pool.kit_error and not pool.needs_backup()


def test_failed_verification_during_disconnect_must_clear_badge(devices):
    pool, _, source, _ = devices
    item = pool.write(pool.create("notes.txt"), 0, b"ok")
    selected = {source.id}
    mobility.verify_set(pool, item, selected)
    moved = source.root.with_name("detached")
    source.root.rename(moved)
    with pytest.raises(OSError):
        mobility.verify_set(pool, item, selected)
    moved.rename(source.root)
    assert (
        availability.status(pool.get(item.id), availability.history(pool)[item.id], selected)
        == "Test again"
    )


def test_repeated_protection_failures_do_not_release_an_offline_file(devices):
    pool, root, laptop, spare = devices
    item = pool.write(pool.create("trip.txt"), 0, b"keep offline")
    mobility.verify_set(pool, item, {laptop.id})
    (valid,) = availability.history(pool)[item.id]
    pool.enable_backups(root, PASSWORD)
    rule = balance.Rule(laptop.id, {spare.id}, laptop.limit)
    for _ in range(2):
        assert not mobility.preview(pool, item, {spare.id}, protect=True).shortfall
        detached = spare.root.rename(root / "unplugged")
        try:
            with pytest.raises(OSError):
                mobility.prepare(pool, item, {spare.id}, protect=True)
        finally:
            detached.rename(spare.root)
        checks = availability.history(pool)[item.id]
        assert availability.status(item, checks, {laptop.id, spare.id}) == "Test again"
    assert balance.apply(pool, rule, automatic=True).moved == 0
    assert valid in checks
    assert pool.drives()[0].used == len(b"keep offline") + OVERHEAD
    mobility.prepare(pool, item, {spare.id}, protect=True)
    checks = availability.history(pool)[item.id]
    assert availability.status(item, checks, {laptop.id, spare.id}) == "Both tested"
