"""No spare disks needed. Real writes, retained maps and a local TLS peer."""

import pytest

from borrowspace.pool import mobility
from borrowspace.pool import relocate as r
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.rescue import Rescue
from borrowspace.pool.store import Pool
from borrowspace.wireless.peer import Host, PoolPeer

UNIT = BLOCK + OVERHEAD
PASSWORD = "backup test directory"


@pytest.fixture
def disks(tmp_path):
    shared = tmp_path / "wireless"
    shared.mkdir()
    app = Pool(tmp_path / "live.sqlite")
    a = app.add_drive(tmp_path, 3 * UNIT)
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        b = app.add_wireless(PoolPeer.connect(host.invite, loopback=True), 3 * UNIT)
        yield app, a, b, tmp_path
    finally:
        app.close()
        host.close()


def add(app, root, name, count, policy):
    app.set_policy(policy)
    file = root / name
    file.write_bytes(bytes([ord(name[0])]) * BLOCK * count)
    return app.store(file)


def check(app, item, root):
    assert app.read(app.get(item.id), 0, item.size) == (root / item.name).read_bytes()


def test_shrink_existing_and_empty_drive(disks):
    app, a, b, root = disks
    data = add(app, root, "photos.dat", 2, "spare")
    plan = r.preview_return(app, b.id, {a.id}, BLOCK)
    assert plan.released == UNIT and not plan.shortfall and plan.files == 1
    r.give_back(app, b.id, {a.id}, BLOCK, expected=plan)
    assert app.drives()[1].used == UNIT
    check(app, data, root)
    r.give_back(app, b.id, {a.id})
    assert app.drives()[1].used == 0
    app.remove_drive(b.id)
    check(app, data, root)


def test_return_all_eligible_preserves_protected_files(disks):
    app, a, b, root = disks
    protected = add(app, root, "protected.dat", 1, "local")
    other = add(app, root, "eligible.dat", 1, "local")
    mobility.prepare(app, protected, {b.id}, protect=True)
    assert r.preview_return(app, a.id, {b.id}, 2 * UNIT).shortfall == UNIT
    plan = r.preview_return(app, a.id, {b.id})
    assert plan.blocked == plan.released == UNIT and plan.shortfall == 0
    r.give_back(app, a.id, {b.id}, expected=plan)
    assert app.drives()[0].used == UNIT
    mobility.verify_set(app, protected, {b.id}, protect=True)
    check(app, other, root)
    with pytest.raises(ValueError, match="No eligible"):
        r.preview_return(app, a.id, {b.id})


def test_unrelated_offline_cleanup_does_not_block_swap(disks):
    app, a, b, root = disks
    left = add(app, root, "first.dat", 2, "local")
    right = add(app, root, "second.dat", 2, "spare")
    shared = root / "temporary"
    shared.mkdir()
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        third = app.add_wireless(PoolPeer.connect(host.invite, loopback=True))
        mobility.prepare(app, left, {third.id}, protect=True)
        app.disconnect(third.id)
    finally:
        host.close()
    mobility.release_copies(app, left)
    assert app.pending_cleanup() == 2
    assert r.swap(app, left, right, a.id, b.id) == 4 * UNIT
    assert app.pending_cleanup() == 2
    check(app, left, root)
    check(app, right, root)


def test_return_reports_failed_cleanup_for_its_own_blocks(disks, monkeypatch):
    from borrowspace.pool import store

    app, a, b, root = disks
    item = add(app, root, "picture.dat", 1, "local")

    def unavailable(*args):
        raise OSError("Cannot retire the old block")

    with monkeypatch.context() as patch:
        patch.setattr(store, "retire_block", unavailable)
        with pytest.raises(OSError, match="retry cleanup"):
            r.give_back(app, a.id, {b.id})
    assert app.pending_cleanup() == 1
    check(app, item, root)
    assert app.cleanup() == 0


def test_cancel_and_encrypted_checkpoint_failure_preserve_map(disks, monkeypatch):
    app, a, b, root = disks
    data = add(app, root, "pictures.dat", 2, "local")

    def cancel(done, total):
        if done:
            raise InterruptedError()

    with pytest.raises(InterruptedError):
        r.give_back(app, a.id, {b.id}, tick=cancel)
    assert not app.pending_cleanup()
    assert app.drives()[1].used == 0
    checkpoint = app.enable_backups(root, PASSWORD)
    assert checkpoint.is_file() and not app.needs_backup()
    from borrowspace.pool import recovery

    def fail(*args):
        raise OSError("kit unavailable")

    monkeypatch.setattr(recovery, "backup", fail)
    with pytest.raises(OSError, match="kit unavailable"):
        r.give_back(app, a.id, {b.id})
    assert app.get(data.id) == data
    check(app, data, root)
    assert not app.pending_cleanup()
    app.set_limit(a.id, 6 * UNIT)
    assert app.needs_backup() and app.kit_error
    assert Rescue(checkpoint, PASSWORD).inspect()[0].verified


def test_exchange_near_full_with_reopen(disks):
    app, a, b, root = disks
    left = add(app, root, "first.dat", 2, "local")
    right = add(app, root, "second.dat", 2, "spare")
    assert r.preview_swap(app, left, right, a.id, b.id) == {a.id: 2 * UNIT, b.id: 2 * UNIT}

    def stop_after_first_batch(done, total):
        if done > 2 * UNIT:
            raise InterruptedError()

    with pytest.raises(InterruptedError):
        r.swap(app, left, right, a.id, b.id, tick=stop_after_first_batch)
    reopened = Pool(app.path, peers=app.peers)
    for item in (left, right):
        check(reopened, item, root)
        assert reopened.get(item.id).drives == 2
    assert r.swap(reopened, reopened.get(left.id), reopened.get(right.id), a.id, b.id) == 2 * UNIT
    check(reopened, left, root)
    check(reopened, right, root)
    assert reopened.affected(a.id) == [reopened.get(right.id)]
    assert reopened.affected(b.id) == [reopened.get(left.id)]
    assert reopened.pending_cleanup() == 0


def test_reject_when_no_scratch_or_not_enough_room(disks):
    app, a, b, root = disks
    left = add(app, root, "first.dat", 3, "local")
    right = add(app, root, "second.dat", 3, "spare")
    assert r.preview_return(app, a.id, {b.id}).shortfall == 3 * UNIT
    with pytest.raises(ValueError):
        r.give_back(app, a.id, {b.id})
    with pytest.raises(ValueError, match="free block"):
        r.preview_swap(app, left, right, a.id, b.id)
    with pytest.raises(OSError):
        r.swap(app, left, right, a.id, b.id)
    check(app, left, root)
    check(app, right, root)


def test_swap_one_tail_first_creates_room_for_full_parts(disks):
    app, a, b, root = disks
    tail = BLOCK * 3 // 5
    limit = UNIT + 2 * (tail + OVERHEAD)
    files = []
    for disk, policy in ((a, "local"), (b, "spare")):
        app.set_limit(disk.id, limit)
        app.set_policy(policy)
        path = root / (policy + ".bin")
        path.write_bytes(policy[0].encode() * (BLOCK + tail))
        files.append(app.store(path))
    assert r.preview_swap(app, *files, a.id, b.id)
    r.swap(app, *files, a.id, b.id)
    for file in files:
        check(app, file, root)
    assert app.affected(a.id)[0].name == "spare.bin"
    assert app.affected(b.id)[0].name == "local.bin"
