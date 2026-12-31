"""The local WebDAV adapter against a real catalog and encrypted test blocks."""

import errno
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from unittest.mock import Mock

import pytest

from borrowspace import storage
from borrowspace.pool import folders, layout, mobility, store, tree
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.dav_store import DavStore


@pytest.fixture
def dav(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    disks = root / "one", root / "two"

    def volume(path):
        disk = next((d for d in disks if path.is_relative_to(d)), root)
        return storage.Volume(disk, disk.name, disk.name, 10**9, 10**10, "test")

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    with closing(store.Pool(root / "pool.sqlite")) as pool:
        for disk in disks:
            disk.mkdir()
            pool.add_drive(disk, limit=3 * (BLOCK + OVERHEAD))
        yield DavStore(pool)


def read(dav, name, size=100):
    with closing(dav.open_reader(name)) as reader:
        return reader.read(0, size)


@pytest.mark.parametrize("chunked", [False, True])
def test_put_reads_bounded_blocks_and_clips_a_framed_body(dav, chunked):
    capacity = 6 * (BLOCK + OVERHEAD)
    assert dav.space() == (capacity, capacity)
    payload = 5 * BLOCK + 7

    class ShortReads:
        position = 0

        def read(self, count):
            assert 0 < count <= BLOCK
            if self.position == payload:
                assert chunked, "A known-length upload must not read into the next request"
                return b""
            if self.position >= 4 * BLOCK:
                # Staging has reached disk before the end of the request, but
                # another reader still sees the previous revision.
                assert dav.pool.pending_cleanup() == 4
                assert read(dav, "clip.mp4") == b"old"
            take = min(count, payload - self.position, 128 * 1024)
            self.position += take
            return b"x" * take

    old = dav.put("Clip.mp4", BytesIO(b"old"), 3)
    with closing(dav.open_reader(old.name, expected=old)) as stale:
        assert stale.read(0, 3) == b"old"
        new = dav.put("clip.mp4", ShortReads(), None if chunked else payload, expected=old)
        with pytest.raises(OSError, match="changed"):
            stale.read(0, 3)
    assert new.name == old.name and new.id == old.id and new.revision == old.revision + 1
    assert new.size == payload and dav.pool.lookup(new.name).drives == 2
    assert dav.space() == (capacity, capacity - payload - 6 * OVERHEAD)
    with closing(dav.open_reader(new.name, expected=new)) as reader:
        assert reader.read(BLOCK - 2, 4) == b"xxxx"
        assert reader.read(payload - 2, 100) == b"xx"
    assert not dav.pool.pending_cleanup()
    empty = dav.put(new.name, BytesIO(), None if chunked else 0)
    assert empty.size == 0 and not read(dav, empty.name)
    assert dav.space() == (capacity, capacity)


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("existing", [False, True])
def test_interrupted_put_keeps_published_bytes_and_cleans_staged_blocks(dav, chunked, existing):
    name = "asset.bin"
    old = dav.put(name, BytesIO(b"keep"), 4) if existing else None
    blocks = set(dav.pool.path.parent.rglob("*.bsc"))

    class Interrupted:
        left = 4

        def read(self, count):
            if self.left:
                self.left -= 1
                return bytes(count)
            assert dav.pool.pending_cleanup() == 4
            if chunked:
                raise ValueError("Missing final chunk")
            return b""

    with pytest.raises((ValueError, OSError), match="final chunk|ended early"):
        dav.put(name, Interrupted(), None if chunked else 5 * BLOCK)
    assert dav.info(name) == old and not dav.pool.pending_cleanup()
    assert set(dav.pool.path.parent.rglob("*.bsc")) == blocks
    if old:
        assert read(dav, name) == b"keep"


@pytest.mark.parametrize("chunked", [False, True])
def test_quota_reuses_replaced_blocks_once_across_batches(dav, chunked):
    size = 6 * BLOCK
    dav.put("all.bin", BytesIO(bytes(size)), size)
    assert dav.space()[1] == 0
    old = dav.put("all.bin", BytesIO(b"a" * size), None if chunked else size)
    with pytest.raises(OSError) as error:
        dav.put("all.bin", BytesIO(bytes(size + 1)), None if chunked else size + 1)
    assert error.value.errno == errno.ENOSPC
    assert dav.info(old.name) == old and read(dav, old.name, 3) == b"aaa"
    assert not dav.pool.pending_cleanup()


def test_failed_block_write_and_late_cleanup_error_are_distinct(dav, monkeypatch):
    old = dav.put("one.txt", BytesIO(b"old"), 3)
    write = store.write_block

    def fail(*args):
        write(*args)
        raise OSError("Failed to finish")

    with monkeypatch.context() as patch:
        patch.setattr(store, "write_block", fail)
        with pytest.raises(OSError, match="Failed to finish"):
            dav.put(old.name, BytesIO(b"partial"), 7)
    assert not dav.pool.pending_cleanup() and dav.info(old.name) == old
    with monkeypatch.context() as patch:
        patch.setattr(store, "_clean", Mock(side_effect=OSError("cleanup interrupted")))
        new = dav.put(old.name, BytesIO(b"new"), 3)
    assert dav.info(old.name) == new and read(dav, old.name) == b"new"
    assert dav.pool.pending_cleanup() == 1 and dav.pool.cleanup() == 0


def test_kit_stage_failure_rolls_back_and_post_commit_failure_holds_cleanup(dav):
    old = dav.put("one.txt", BytesIO(b"old"), 3)
    with dav.pool._db() as db, db:
        layout.mark_saved(db)
    kits = dav.pool.automatic = Mock()
    kits.stage.side_effect = OSError("Could not stage kit")
    with pytest.raises(OSError, match="stage kit"):
        dav.put(old.name, BytesIO(b"new"), 3)
    assert dav.info(old.name) == old and not dav.pool.pending_cleanup()
    kits.stage.side_effect = None
    kits.stage.return_value = ("pending", "digest")
    kits.publish.side_effect = OSError("Could not publish kit")
    new = dav.put(old.name, BytesIO(b"new"), 3)
    assert new.revision == old.revision + 1 and read(dav, old.name) == b"new"
    assert dav.pool.kit_error and dav.pool.pending_cleanup() == 1
    with pytest.raises(OSError, match="new kit"):
        dav.delete(old.name)


def test_disconnection_mid_upload_keeps_an_earlier_revision_on_other_storage(dav):
    old = dav.put("travel.bin", BytesIO(bytes(BLOCK + 1)), BLOCK + 1)
    other = dav.pool.drives()[1]
    marker = other.root / "member.id"
    missing = other.root / "disconnected"

    class Disconnect:
        def read(self, count):
            marker.rename(missing)
            return b"new"

    with pytest.raises(OSError, match="Reconnect"):
        dav.put(old.name, Disconnect(), 3)
    missing.rename(marker)
    assert dav.info(old.name) == old and not dav.pool.pending_cleanup()
    assert read(dav, old.name, 5) == bytes(5)


def test_move_cannot_destroy_a_good_copy_if_the_incoming_file_is_damaged(dav):
    target = dav.put("Trip.pdf", BytesIO(b"keep"), 4)
    draft = dav.put("Trip.pdf.part", BytesIO(b"update"), 6)
    with dav.pool._db() as db:
        (part,) = store._parts(db, dav.pool.lookup(draft.name))
    drive = next(d for d in dav.pool.drives() if d.id == part.disk)
    drive.block_path(part.blob).write_bytes(b"damaged")
    with pytest.raises(OSError, match="damaged"):
        dav.move(draft.name, target.name, overwrite=True)
    assert read(dav, target.name) == b"keep"
    assert dav.info(draft.name) == draft and not dav.pool.pending_cleanup()


def test_concurrent_replacements_and_stale_read_delete_move_preconditions(dav):
    old = dav.put("Path.txt", BytesIO(b"old"), 3)

    def write(data):
        try:
            return dav.put(old.name, BytesIO(data), len(data), expected=old)
        except OSError as exc:
            assert exc.errno == errno.ESTALE

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(write, [b"aaa", b"bbb"]))
    assert results.count(None) == 1
    current = dav.info(old.name)
    assert current in results and current.revision == old.revision + 1
    draft = dav.put("draft.txt", BytesIO(b"draft"), 5)
    for action in (
        lambda: dav.open_reader(old.name, expected=old),
        lambda: dav.delete(old.name, expected=old),
        lambda: dav.move(old.name, "new.txt", overwrite=True, expected=old),
        lambda: dav.move(draft.name, old.name, overwrite=True, expected_destination=old),
    ):
        with pytest.raises(OSError) as error:
            action()
        assert error.value.errno == errno.ESTALE
    with pytest.raises(FileExistsError):
        dav.put(old.name, BytesIO(), 0, overwrite=False)
    with pytest.raises(FileExistsError):
        dav.move(draft.name, old.name, overwrite=False)
    assert dav.info(old.name) == current
    moved = dav.move(
        draft.name, old.name, overwrite=True, expected=draft, expected_destination=current
    )
    assert moved.id == draft.id and read(dav, old.name) == b"draft"
    assert not dav.info(draft.name) and not dav.pool.pending_cleanup()
    dav.delete(old.name, expected=moved)
    with pytest.raises(OSError) as error:
        dav.put(old.name, BytesIO(), 0, expected=moved)
    assert error.value.errno == errno.ESTALE and not dav.children("")


def test_nested_names_keep_the_catalog_spelling_and_never_replace_nonempty_trees(dav):
    root = dav.mkdir("100%_Ä")
    folder = dav.mkdir("100%_ä/Photo")
    assert folder.directory and folder.name == "100%_Ä/Photo"
    assert dav.children("") == [root] and dav.children("100%_a\u0308") == [folder]
    item = dav.put("100%_ä/photo/image.png.part", BytesIO(b"image"), 5)
    final = dav.move(item.name, "100%_Ä/photo/image.png", overwrite=False)
    assert dav.children(folder.name) == [final]
    with pytest.raises(IsADirectoryError):
        dav.open_reader(folder.name)
    with pytest.raises(IsADirectoryError):
        dav.put(folder.name, BytesIO(), 0)
    with pytest.raises(NotADirectoryError):
        dav.children(final.name)
    other = dav.mkdir("other")
    for action in (
        lambda: dav.delete(folder.name),
        lambda: dav.move(other.name, root.name, overwrite=True),
    ):
        with pytest.raises(OSError) as error:
            action()
        assert error.value.errno == errno.ENOTEMPTY
    dav.mkdir("100%_Ä/empty")
    with pytest.raises(OSError):
        dav.move(root.name, "100%_Ä/empty", overwrite=True)
    assert dav.info("100%_Ä/empty").directory
    moved = dav.move(root.name, other.name, overwrite=True)
    assert moved.directory and read(dav, "other/Photo/image.png") == b"image"
    dav.move("other", "OTHER", overwrite=False)
    assert dav.info("other/photo/image.png").name == "OTHER/Photo/image.png"
    dav.delete("other/empty")
    assert tree.children(dav.pool, "other") == ["Photo"]


def test_protected_offline_and_reserved_files_cannot_be_replaced(dav):
    item = dav.put("Trip.pdf", BytesIO(b"hello"), 5)
    draft = dav.put("draft", BytesIO(b"new"), 3)
    disk, spare = dav.pool.drives()
    marker = disk.root / "member.id"
    missing = marker.rename(disk.root / "disconnected")
    assert not dav.info(item.name).online and dav.space()[0] == spare.free + spare.used
    for action in (
        lambda: dav.put(item.name, BytesIO(), 0),
        lambda: dav.open_reader(item.name),
        lambda: dav.move(item.name, "elsewhere", overwrite=True),
        lambda: dav.delete(item.name),
    ):
        with pytest.raises(OSError) as error:
            action()
        assert error.value.errno == errno.EIO
    missing.rename(marker)
    mobility.prepare(dav.pool, dav.pool.lookup(item.name), {spare.id})
    source = dav.pool.path.parent / "album"
    source.mkdir()
    snapshot = folders.import_folder(dav.pool, source)
    for name in (item.name, snapshot.name):
        with pytest.raises(OSError) as error:
            dav.put(name, BytesIO(), 0)
        assert error.value.errno == errno.EROFS
        with pytest.raises(OSError) as error:
            dav.move(draft.name, name, overwrite=True)
        assert error.value.errno == errno.EROFS
    assert read(dav, item.name) == b"hello" and read(dav, draft.name) == b"new"
    with pytest.raises(ValueError):
        dav.move(draft.name, "invalid.bsfolder", overwrite=True)
    assert folders.browse(dav.pool, snapshot).files == 0


def test_paths_streams_and_sizes_are_checked_before_publication(dav):
    for path in ("", "/bad", "../bad", "x//bad", "bad\\name", "NUL", "app.exe.part"):
        with pytest.raises(ValueError):
            dav.put(path, BytesIO(), 0)
    with pytest.raises(FileNotFoundError):
        dav.put("missing/file", BytesIO(), 0)
    for size in (-1, True, 1.5, 2**63):
        with pytest.raises(ValueError):
            dav.put("bad", BytesIO(), size)
    for data in (None, "text", b"extra"):
        with pytest.raises(OSError):
            dav.put("bad", Mock(read=Mock(return_value=data)), 1)
    assert not dav.children("") and not dav.pool.pending_cleanup()
