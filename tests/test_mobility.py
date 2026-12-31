"""Exercise storage choices and recovery using throwaway disk and TLS locations."""

from contextlib import ExitStack, closing
from http.client import HTTPConnection
from urllib.parse import urlsplit

import pytest

from borrowspace.pool import mobility as m
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.rescue import Rescue
from borrowspace.pool.store import Pool
from borrowspace.wireless.access import Access
from borrowspace.wireless.peer import Host, PoolPeer

PASSWORD = "mixed offline test backup"
UNIT = BLOCK + OVERHEAD


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve()
    with ExitStack() as stack:
        pool = Pool(root / "data.sqlite")
        stack.callback(pool.close)

        def pair(name="shared"):
            folder = root / name
            folder.mkdir(exist_ok=True)
            host = Host(folder, "127.0.0.1", loopback=True).start()
            stack.callback(host.close)
            peer = PoolPeer.connect(host.invite, loopback=True)
            stack.callback(peer.close)
            return peer

        local = pool.add_drive(root, 8 * UNIT)
        peer = pair()
        remote = pool.add_wireless(peer, 8 * UNIT)
        sample = root / "sample.bin"
        sample.write_bytes(b"abc" * BLOCK + b"tail")
        yield pool, local, remote, sample, pair


def test_pdf_ranges_use_ready_local_blocks_without_waiting_for_wifi(library, monkeypatch):
    pool, local, remote, sample, _ = library
    data = sample.read_bytes()
    item = pool.store(sample.rename(sample.with_suffix(".pdf")))
    m.prepare(pool, item, {local.id})
    peer = pool.peers[remote.vault_id]
    requests = []

    def sleeping(*args):
        requests.append(args)
        raise OSError("Host stopped after the document was opened")

    with closing(pool.reader(item)) as reader:
        with closing(Access(item.name, item.size, reader.read).start()) as bridge:
            url = urlsplit(bridge.url)
            for pos in (0, BLOCK - 10, 3 * BLOCK, BLOCK + 31):
                if pos:
                    monkeypatch.setattr(peer, "read", sleeping)
                with closing(HTTPConnection(url.hostname, url.port, timeout=5)) as client:
                    client.request("GET", url.path, headers={"Range": f"bytes={pos}-{pos + 39}"})
                    with client.getresponse() as response:
                        assert response.status == 206
                        assert response.read() == data[pos : pos + 40]
    assert not requests


def test_damaged_local_copy_uses_healthy_remote_and_never_serves_bad_bytes(library):
    pool, local, remote, sample, _ = library
    item = pool.store(sample)
    m.prepare(pool, item, {local.id})
    with pool._db() as db:
        number, blob = db.execute(
            "SELECT number,blob FROM copies WHERE file_id=? AND disk=? ORDER BY number LIMIT 1",
            (item.id, local.id),
        ).fetchone()
    path = local.block_path(blob)
    raw = path.read_bytes()
    path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    pos = number * BLOCK
    assert pool.read(item, pos, 40) == sample.read_bytes()[pos : pos + 40]
    pool.disconnect(remote.id)
    with pytest.raises(OSError):
        pool.read(item, pos, 40)


def test_offline_seeks_reuse_coverage_until_layout_changes(library, monkeypatch):
    from borrowspace.pool import layout

    pool, local, remote, sample, pair = library
    item = pool.store(sample)
    m.prepare(pool, item, {local.id})
    pool.disconnect(remote.id)
    checks = []
    covers = layout.covers

    def count(db, ident, online):
        checks.append(ident)
        return covers(db, ident, online)

    monkeypatch.setattr(layout, "covers", count)
    data = sample.read_bytes()
    for pos in (0, BLOCK, 8, 2 * BLOCK - 10):
        assert pool.read(pool.get(item.id), pos, 20) == data[pos : pos + 20]
        assert pool.lookup(item.name).online
    assert checks == [item.id]
    with pool._db() as db, db:
        layout.dirty(db)
    assert pool.get(item.id).online
    assert checks == [item.id] * 2
    pool.reconnect(remote.id, pair())
    m.release_copies(pool, item)
    pool.disconnect(remote.id)
    assert not pool.get(item.id).online
    with pytest.raises(OSError, match="Reconnect"):
        pool.read(item, 0, 20)


def test_three_locations_can_protect_one_another_with_exact_space(library):
    pool, local, remote, sample, pair = library
    third = pool.add_wireless(pair("third"), 2 * UNIT)
    chosen = {local.id, remote.id, third.id}
    for ident in chosen:
        pool.set_limit(ident, 2 * UNIT)
    sample.write_bytes(b"abc" * BLOCK)
    item = pool.store(sample)
    assert item.drives == 3
    plan = m.preview(pool, item, chosen, protect=True)
    assert plan.shortfall == 0
    assert dict(plan.allocations) == dict.fromkeys(chosen, UNIT)
    m.prepare(pool, item, chosen, protect=True)
    for ident in chosen:
        m.verify_set(pool, item, chosen - {ident})


def test_prefer_local_spare_and_spread(library):
    pool, local, remote, sample, _ = library
    pool.set_policy("local")
    assert Pool(pool.path).policy == "local"
    a = pool.store(sample)
    assert a.drives == 1 and not pool.affected(remote.id)
    pool.delete(a)
    pool.set_policy("spare")
    b = pool.store(sample)
    assert b.drives == 1 and not pool.affected(local.id)
    pool.delete(b)
    pool.set_policy("spread")
    c = pool.store(sample)
    assert c.drives == 2 and pool.affected(remote.id) == [c]
    with pytest.raises(ValueError):
        pool.set_policy("other")


def test_travel_without_host_release_and_recover(library):
    pool, local, remote, sample, pair = library
    item = pool.store(sample)
    selected = {local.id}
    plan = m.preview(pool, item, selected)
    assert plan.missing == BLOCK + 4 and plan.extra == BLOCK + 4 + 2 * OVERHEAD
    with pytest.raises(OSError):
        m.verify_set(pool, item, selected)
    assert pool.needs_backup()
    pool.backup(sample.with_suffix(".bspool"), PASSWORD)
    assert not pool.needs_backup()
    m.prepare(pool, item, selected)
    assert pool.needs_backup() and m.preview(pool, item, selected).missing == 0
    assert not pool.affected(remote.id)
    m.verify_set(pool, item, selected)
    kit = sample.with_name("offline.bspool")
    pool.backup(kit, PASSWORD)
    pool.disconnect(remote.id)
    assert pool.get(item.id).online
    assert pool.read(item, 0, item.size) == sample.read_bytes()
    with pytest.raises(OSError):
        m.release_copies(pool, item)
    salvage = Rescue(kit, PASSWORD)
    assert salvage.inspect()[0].verified
    with pytest.raises(OSError):
        pool.write(item, 0, b"abc")
    peer = pair()
    restored = Pool(sample.with_name("restored.sqlite"))
    assert restored.recover(kit, PASSWORD, peers={peer.vault_id: peer}) == 1
    assert not restored.needs_backup()
    m.release_copies(restored, item)
    restored.disconnect(remote.id)
    assert not restored.get(item.id).online
    assert not restored.pending_cleanup()


def test_rescue_reports_every_missing_location_and_separate_damage(library, tmp_path):
    pool, local, remote, sample, pair = library
    other = pool.add_wireless(pair("other"))
    split = pool.store(sample)
    pool.set_policy("local")
    good = tmp_path / "whole"
    good.write_bytes(b"present")
    pool.store(good)
    broken = tmp_path / "damaged"
    broken.write_bytes(b"unreadable")
    bad = pool.store(broken)
    kit = tmp_path / "salvage.bspool"
    pool.backup(kit, PASSWORD)
    with pool._db() as db:
        blob = db.execute("SELECT blob FROM parts WHERE file_id=?", (bad.id,)).fetchone()[0]
    local.block_path(blob).write_bytes(b"broken")
    salvage = Rescue(kit, PASSWORD)
    results = {r.name: r for r in salvage.inspect()}
    assert results["whole"].category == "Verified"
    assert results["damaged"].category == "Unreadable"
    assert local.label in results["damaged"].status
    assert results[split.name].category == "Needs storage"
    assert remote.label in results[split.name].status
    assert other.label in results[split.name].status
    folder = tmp_path / "recovered"
    folder.mkdir()
    with pytest.raises(OSError):
        salvage.export(split.id, folder)
    assert not list(folder.iterdir())
    assert salvage.export(results["whole"].ident, folder).read_bytes() == good.read_bytes()


def test_protection_and_rescue_intact_only(library, tmp_path):
    pool, local, remote, sample, _ = library
    pool.set_policy("local")
    a = pool.store(sample)
    b = tmp_path / "other.txt"
    b.write_bytes(b"test")
    pool.set_policy("spare")
    second = pool.store(b)
    m.prepare(pool, a, {remote.id}, protect=True)
    m.verify_set(pool, a, {remote.id}, protect=True)
    kit = tmp_path / "recovery.bspool"
    pool.backup(kit, PASSWORD)
    out = tmp_path / "export"
    out.mkdir()
    rescue = Rescue(kit, PASSWORD)
    results = {r.name: r for r in rescue.inspect()}
    assert results[a.name].verified
    assert "Needs" in results[second.name].status
    assert rescue.export(a.id, out).read_bytes() == sample.read_bytes()
    with pytest.raises(ValueError):
        rescue.export(a.id, out)
    with pytest.raises(OSError):
        rescue.export(second.id, out)
    assert not (out / b.name).exists()
    with pytest.raises(ValueError):
        Rescue(kit, "different password")
    with pool._db() as db:
        blob = db.execute(
            "SELECT blob FROM parts WHERE file_id=? AND number=0", (a.id,)
        ).fetchone()[0]
    local.block_path(blob).write_bytes(b"damaged")
    assert pool.read(a, 0, a.size) == sample.read_bytes()
    with pytest.raises(OSError):
        m.release_copies(pool, a)
    assert not rescue.inspect()[0].verified


def test_partial_offline_copy_fails_closed(library, monkeypatch):
    pool, local, remote, sample, _ = library
    item = pool.store(sample)
    pool.set_limit(local.id, 2 * UNIT)
    assert m.preview(pool, item, {local.id}).shortfall > 0
    with pytest.raises(OSError):
        m.prepare(pool, item, {local.id})
    pool.set_limit(local.id, 5 * UNIT)

    def fail(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(m, "write_block", fail)
    with pytest.raises(OSError, match="interrupted"):
        m.prepare(pool, item, {local.id})
    assert not pool.pending_cleanup()
    assert pool.read(item, 0, item.size) == sample.read_bytes()
    assert m.preview(pool, item, {local.id}).copies == 0
    pool.disconnect(remote.id)
    with pytest.raises(OSError):
        pool.verify(item)


def test_last_copy_survives_final_disconnect(library):
    pool, local, remote, sample, _ = library
    pool.set_policy("spare")
    item = pool.store(sample)
    m.prepare(pool, item, {local.id})

    def interrupt(done, total):
        if done == total:
            remote.peer.close()

    with pytest.raises(OSError):
        m.release_copies(pool, item, interrupt)
    assert pool.read(item, 0, item.size) == sample.read_bytes()


def test_destination_must_still_be_reachable_before_commit(library):
    from borrowspace.pool.relocate import give_back

    pool, local, remote, sample, _ = library
    pool.set_policy("local")
    item = pool.store(sample)

    def interrupt(done, total):
        if done == total:
            remote.peer.close()

    with pytest.raises(OSError):
        give_back(pool, local.id, {remote.id}, tick=interrupt)
    assert pool.get(item.id) == item
    assert pool.read(item, 0, item.size) == sample.read_bytes()


def test_releasing_copies_requires_the_enabled_checkpoint(library, tmp_path):
    pool, local, remote, sample, _ = library
    pool.set_policy("local")
    item = pool.store(sample)
    m.prepare(pool, item, {remote.id}, protect=True)
    folder = tmp_path / "kits"
    folder.mkdir()
    kit = pool.enable_backups(folder, PASSWORD)
    away = folder.rename(tmp_path / "unavailable")
    with pytest.raises((OSError, ValueError)):
        m.release_copies(pool, item)
    away.rename(folder)
    m.verify_set(pool, item, {remote.id}, protect=True)
    assert not pool.pending_cleanup()
    restored = Pool(tmp_path / "restored.sqlite")
    assert restored.recover(kit, PASSWORD, peers={remote.vault_id: remote.peer}) == 1
    m.verify_set(restored, item, {local.id})

    m.release_copies(pool, item)
    assert not m.preview(pool, item, {local.id}).copies
    assert not pool.needs_backup()
    assert len(list(folder.glob("*.bspool"))) == 2
    # A stale snapshot still describes the old replicas. Rescue can extract
    # the complete file from its primaries without claiming those copies exist.
    output = tmp_path / "rescued"
    output.mkdir()
    assert Rescue(kit, PASSWORD).export(item.id, output).read_bytes() == sample.read_bytes()
