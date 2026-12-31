"""Recovery after interruption at the last handoff between storage locations."""

import sys
from contextlib import closing

import pytest

from borrowspace import transfer
from borrowspace.pool.checkpoints import Checkpoints
from borrowspace.pool.rescue import Rescue
from borrowspace.pool.store import Pool
from borrowspace.wireless import library
from borrowspace.wireless.peer import Host, Peer

PASSWORD = "only for these tests"
DATA = b"the verified original"


@pytest.fixture
def share(tmp_path):
    root = tmp_path.resolve()
    host = root / "host"
    host.mkdir()
    source = root / "report.dat"
    source.write_bytes(DATA)
    with closing(Host(host, "127.0.0.1", loopback=True).start()) as server:
        with closing(Peer.connect(server.invite, loopback=True)) as peer:
            catalog = library.Library(root / "keys.sqlite")
            item = catalog.store(peer, source)
            yield catalog, peer, item, source


def test_lost_host_after_final_read_keeps_the_source(share):
    catalog, peer, item, source = share
    catalog.backup(peer.vault_id, source.with_suffix(".bskeys"), PASSWORD)
    (item,) = catalog.items(peer.vault_id)

    def drop(done, total):
        assert done == total
        peer.close()

    with pytest.raises((OSError, ValueError)):
        catalog.free_local(peer, item, tick=drop)
    assert source.read_bytes() == DATA
    assert catalog.items(item.vault) == [item]


@pytest.mark.parametrize("failure", ["sync_file", "_sync_dir", "drive"])
def test_release_requires_a_durable_local_copy(share, failure, monkeypatch):
    catalog, peer, item, source = share

    def unavailable(_):
        raise OSError("Saving the local copy failed")

    with monkeypatch.context() as patch:
        if failure == "drive":
            original = library.storage.volume_key

            def changed(path):
                if path in {source, source.parent}:
                    return "different volume"
                return original(path)

            # Simulate a change at the final check, after the file was opened.
            def switch(stream):
                patch.setattr(library.storage, "volume_key", changed)

            patch.setattr(library, "sync_file", switch)
        else:
            patch.setattr(library, failure, unavailable)
        with pytest.raises((OSError, ValueError)):
            catalog.release(peer, item, source)
    assert catalog.items(peer.vault_id) == [item]
    assert source.read_bytes() == DATA
    with closing(library.Reader(peer, item)) as reader:
        assert reader.read(0, len(DATA)) == DATA
    catalog.release(peer, item, source)
    assert catalog.items(peer.vault_id) == []


@pytest.mark.parametrize("operation", ["write", "truncate", "delete"])
@pytest.mark.parametrize("failure", ["stage", "publish"])
def test_last_good_kit_survives_a_failed_destructive_change(
    tmp_path, monkeypatch, operation, failure
):
    root = tmp_path.resolve()
    pool = Pool(root / "catalog.db")
    pool.add_drive(root)
    item = pool.write(pool.create("file.txt"), 0, DATA)
    kit = pool.enable_backups(root, PASSWORD)

    def interrupt(*args):
        raise OSError("recovery drive lost")

    with monkeypatch.context() as patch:
        patch.setattr(Checkpoints, failure, interrupt)
        with pytest.raises(OSError):
            if operation == "write":
                pool.write(item, 0, b"new")
            elif operation == "truncate":
                pool.truncate(item, 0)
            else:
                pool.delete(item)
    pool.close()
    pool = Pool(pool.path)
    assert Rescue(kit, PASSWORD).inspect()[0].verified
    if failure == "stage":
        assert pool.read(item, 0, item.size) == DATA
        assert not pool.kit_error and not pool.pending_cleanup()
        return
    assert pool.kit_error and pool.pending_cleanup()
    with pytest.raises(OSError, match="Save a new kit"):
        pool.cleanup()
    fresh = root / "current.bspool"
    pool.backup(fresh, PASSWORD)
    assert not pool.kit_error and not pool.pending_cleanup()
    restored = Pool(root / "recovered.db")
    restored.recover(fresh, PASSWORD)
    if operation == "delete":
        assert not restored.items()
    else:
        wanted = b"new" + DATA[3:] if operation == "write" else b""
        assert restored.read(restored.lookup(item.name), 0, len(DATA)) == wanted


@pytest.mark.parametrize("kind", ["wireless", "pool"])
def test_catalog_synchronizes_rollback_journal_removal(tmp_path, kind):
    path = tmp_path.resolve() / "catalog.sqlite"
    database = Pool(path)._db() if kind == "pool" else library.Library(path).db()
    with database as db:
        assert db.execute("PRAGMA synchronous").fetchone() == (3,)
        if sys.platform == "darwin":
            assert db.execute("PRAGMA fullfsync").fetchone() == (1,)


def test_retired_blocks_stay_pending_until_directory_flush_succeeds(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    pool = Pool(root / "catalog.sqlite")
    drive = pool.add_drive(root)
    item = pool.write(pool.create("notes.txt"), 0, DATA)
    (old,) = drive.root.glob("*.bsc")
    sync = transfer._sync_dir

    def unplug_after_unlink(path):
        if path == drive.root and not old.exists():
            raise OSError("drive disconnected before the directory was flushed")
        sync(path)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "_sync_dir", unplug_after_unlink)
        current = pool.write(item, 0, b"new")
        assert not old.exists()
        assert pool.pending_cleanup() == 1
        assert pool.cleanup() == 1
    pool = Pool(pool.path)
    assert pool.cleanup() == 0
    assert pool.read(current, 0, current.size) == b"new" + DATA[3:]
