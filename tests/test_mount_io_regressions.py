"""Save, rename and close behavior on the writable mount."""

import errno
import os

import pytest

from borrowspace import storage
from borrowspace.pool import folders, mount, store
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool


@pytest.fixture
def files(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    volume = storage.Volume(root, "disk", "local", 10**9, 10**10, "test")
    monkeypatch.setattr(storage, "volume", lambda path: volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume.key)
    pool = Pool(root / "pool.sqlite")
    try:
        pool.add_drive(root, limit=16 * BLOCK)
        fs = mount._Files(pool)
        fs.mkdir("/Trip", 0o700)
        yield fs
    finally:
        pool.close()


def test_raw_snapshot_creation_fails_before_the_first_block(files):
    with pytest.raises(OSError) as error:
        files.create("/Trip/Album.BSFOLDER", 0o600)
    assert error.value.errno == errno.EROFS
    assert files.readdir("/Trip", 0) == [".", ".."]
    assert not files.pool.items()
    assert files.stop()


def test_snapshot_rename_cannot_lock_an_ordinary_file(files):
    path = "/Trip/Notes.txt"
    handle = files.create(path, 0o600)
    files.write(path, b"notes", 0, handle)
    with pytest.raises(OSError) as error:
        files.rename(path, "/Trip/Notes.bsfolder")
    assert error.value.errno == errno.EINVAL
    files.write(path, b" updated", 5, handle)
    assert files.read(path, 13, 0, handle) == b"notes updated"
    assert files.readdir("/Trip", 0) == [".", "..", "Notes.txt"]
    files.release(path, handle)


def test_complete_temporary_snapshot_can_still_be_finalized(files, tmp_path, monkeypatch):
    source = tmp_path.resolve() / "Photos"
    source.mkdir()
    (source / "picture.jpg").write_bytes(b"x" * BLOCK)
    pool = files.pool
    item = folders.import_folder(pool, source)
    data = pool.read(item, 0, item.size)
    path = "/Trip/Album.bsfolder"
    temp = path + ".part"
    handle = files.create(temp, 0o600)
    files.write(temp, data[:BLOCK], 0, handle)
    with pytest.raises(OSError):
        files.rename(temp, path)
    files.write(temp, data[BLOCK:], BLOCK, handle)
    with monkeypatch.context() as patch:
        # Closing a wireless reader can wait for a thread that needs the same
        # catalog lock held by rename. Index validation must be synchronous.
        patch.setattr(pool, "reader", lambda _: pytest.fail("Unexpected read-ahead"))
        files.rename(temp, path)
    with pytest.raises(OSError) as error:
        files.truncate(temp, 0, handle)
    assert error.value.errno == errno.EROFS
    files.release(temp, handle)
    files.rename(path, "/Trip/Final.bsfolder")
    result = pool.lookup("Trip/Final.bsfolder")
    assert folders.browse(pool, result).files == 1
    assert pool.read(result, 0, result.size) == data


@pytest.mark.parametrize("operation", ["write", "truncate"])
def test_winfsp_activity_after_flush_blocks_delete_until_new_cleanup(files, tmp_path, operation):
    fs = mount._WinFspFiles(files.pool, tmp_path)
    path = "/Trip/Map.txt"
    handle = fs.create(path, 0o600)
    fs.write(path, b"map", 0, handle)
    fs.flush(path, handle)
    fs.rename("/Trip", "/Holiday")
    if operation == "write":
        fs.write(path, b"2", 3, handle)
    else:
        fs.truncate(path, 2, handle)
    current = "/Holiday/Map.txt"
    with pytest.raises(OSError) as busy:
        fs.unlink(current)
    assert busy.value.errno == errno.EBUSY
    assert fs.read(current, 4, 0, handle) == (b"map2" if operation == "write" else b"ma")
    fs.flush(path, handle)
    fs.unlink(current)
    fs.release(path, handle)
    assert not files.pool.items()


@pytest.mark.parametrize("operation", ["write", "truncate"])
def test_interrupted_nested_save_preserves_the_renamed_revision(
    files, tmp_path, monkeypatch, operation
):
    path = "/Trip/Map.pdf"
    handle = files.create(path, 0o600)
    data = b"old" * (BLOCK // 2)
    files.write(path, data, 0, handle)
    files.rename("/Trip", "/Holiday")
    original = files.pool.lookup("Holiday/Map.pdf")
    write_block = store.write_block

    def interrupted(*args):
        write_block(*args)
        raise OSError(errno.EIO, "Interrupted before publish.")

    with monkeypatch.context() as patch:
        patch.setattr(store, "write_block", interrupted)
        with pytest.raises(OSError) as error:
            if operation == "write":
                files.write(path, b"replacement", BLOCK - 3, handle)
            else:
                files.truncate(path, BLOCK + 3, handle)
    assert error.value.errno == errno.EIO
    assert files.pool.get(original.id) == original
    assert files.read(path, len(data), 0, handle) == data
    assert not files.pool.pending_cleanup()
    files.release(path, handle)
    kit = tmp_path.resolve() / "backup.bspool"
    files.pool.backup(kit, "a disposable test password")
    restored = Pool(tmp_path.resolve() / "restored.sqlite")
    try:
        restored.recover(kit, "a disposable test password")
        assert restored.read(restored.lookup("Holiday/Map.pdf"), 0, len(data)) == data
    finally:
        restored.close()


@pytest.mark.skipif(
    os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires a native mount driver.",
)
def test_native_snapshot_copy_never_leaves_a_read_only_prefix(tmp_path):
    root = tmp_path.resolve()
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(root, limit=8 * BLOCK)
    drive = mount.DriveMount(pool).start()
    try:
        folder = drive.path / "Trip"
        folder.mkdir()
        snapshot = folder / "Album.bsfolder"
        with pytest.raises(OSError):
            snapshot.write_bytes(b"x" * (4 * BLOCK))
        assert not snapshot.exists()
    finally:
        drive.close()
        pool.close()
