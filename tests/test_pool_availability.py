"""Offline estimates, saved verification results and changed-file warnings."""

from itertools import combinations

import pytest

from borrowspace.pool import availability as access
from borrowspace.pool import mobility
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool
from borrowspace.wireless.peer import Host, PoolPeer


def test_arbitrary_device_sets_match_each_encrypted_block(tmp_path):
    pool = Pool(tmp_path / "pool.sqlite")
    local = pool.add_drive(tmp_path, 16 * BLOCK)
    hosts = []
    try:
        for n in range(2):
            folder = tmp_path / str(n)
            folder.mkdir()
            host = Host(folder, "127.0.0.1", loopback=True, limit=16 * BLOCK).start()
            hosts.append(host)
            pool.add_wireless(PoolPeer.connect(host.invite, loopback=True))
        file = tmp_path / "notes.bin"
        file.write_bytes(b"p" * (BLOCK * 5 + 41))
        item = pool.store(file)
        all_ids = [d.id for d in pool.drives()]
        mobility.prepare(pool, item, {local.id})
        mobility.prepare(pool, item, {all_ids[2]})
        _, (estimate,) = access.snapshot(pool, lambda *_: None)
        with pool._db() as db:
            parts = list(mobility._groups(db, item))
        for size in range(4):
            for subset in combinations(all_ids, size):
                available = set(subset)
                result = estimate.predict(available)
                expected = 0
                needed = set()
                for primary, extra in parts:
                    choices = available & {p.disk for p in (primary, *extra)}
                    if not choices:
                        expected += primary.length
                    elif len(choices) == 1:
                        needed.update(choices)
                assert result.missing == expected
                assert result.required == needed
                assert result.resilient == (not expected and not needed)
        assert estimate.predict({local.id}).missing == 0
        assert estimate.predict(set(all_ids)).resilient
        assert access.history(pool)[item.id][0].devices == {local.id}
        mobility.release_copies(pool, item)
        assert access.status(item, access.history(pool)[item.id], set(all_ids)) == "Test again"
    finally:
        pool.close()
        for h in hosts:
            h.close()


def test_verified_revision_survives_restart_and_failed_retest_invalidates(tmp_path):
    pool = Pool(tmp_path / "pool.sqlite")
    location = pool.add_drive(tmp_path, 8 * BLOCK)
    file = tmp_path / "photo"
    file.write_bytes(b"bytes")
    item = pool.store(file)
    selected = {location.id}
    mobility.verify_set(pool, item, selected)
    pool.close()
    pool = Pool(pool.path)
    previous = access.history(pool)[item.id]
    assert access.status(item, previous, selected) == "Offline tested"
    assert access.status(item, previous, set()) == "Set disconnected"
    item = pool.write(item, 0, b"X")
    assert access.status(item, previous, selected) == "Test again"
    mobility.verify_set(pool, item, selected)
    with pool._db() as db:
        blob = db.execute("SELECT blob FROM parts WHERE file_id=?", (item.id,)).fetchone()[0]
    path = location.block_path(blob)
    original = path.read_bytes()
    path.write_bytes(b"bad")
    with pytest.raises(OSError):
        mobility.verify_set(pool, item, selected)
    assert access.status(item, access.history(pool)[item.id], selected) == "Test again"
    path.write_bytes(original)
    pool.delete(item)
    assert not access.history(pool)
    pool.close()


def test_empty_file_does_not_need_storage_to_read(tmp_path):
    pool = Pool(tmp_path / "pool.sqlite")
    pool.add_drive(tmp_path)
    pool.create("empty")
    _, (estimate,) = access.snapshot(pool, lambda *_: None)
    assert estimate.predict(set()).missing == 0
    assert not estimate.groups
    pool.close()
