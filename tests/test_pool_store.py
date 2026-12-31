"""End-to-end checks on disposable files only. No network or installed drivers required."""

import hashlib
import io
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from borrowspace import storage, transfer
from borrowspace.pool import download, store
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.wireless.library import _check_source


@pytest.fixture
def pool(tmp_path):
    result = Pool(tmp_path / "data" / "pool.sqlite")
    result.add_drive(tmp_path)
    return result


def test_legacy_xfs_pool_pins_uuid_only_after_matching_marker(pool, tmp_path, monkeypatch):
    from borrowspace.pool import recovery

    (drive,) = pool.drives()
    item = pool.write(pool.create("notes.txt"), 0, b"original")
    marker = drive.root / "member.id"
    legacy = "xfs:2048"
    kit = tmp_path / "legacy.bspool"
    password = "temporary recovery test"
    with pool._db() as db, db:
        db.execute("UPDATE members SET volume=?", (legacy,))
        recovery.backup(db, kit, password)

    actual = storage.volume(tmp_path)
    disk = replace(actual, fs="xfs")
    monkeypatch.setattr(storage, "volume", lambda path: disk)
    marker.write_bytes(b"0" * 32)
    assert not pool.drives()[0].online
    with pytest.raises(ValueError, match="Reconnect"):
        pool.add_drive(tmp_path)
    with pool._db() as db:
        assert db.execute("SELECT volume FROM members").fetchone() == (legacy,)

    marker.write_bytes(drive.id.encode("ascii"))
    assert pool.read(item, 0, 8) == b"original"
    with pytest.raises(ValueError, match="different drive"):
        pool.add_drive(tmp_path)
    with pool._db() as db:
        assert db.execute("SELECT volume FROM members").fetchone() == (actual.key,)
    assert pool.needs_backup()
    restored = Pool(tmp_path / "recovered.sqlite")
    assert restored.recover(kit, password) == 1
    assert restored.read(item, 0, 8) == b"original"
    with restored._db() as db:
        assert db.execute("SELECT volume FROM members").fetchone() == (actual.key,)
    monkeypatch.setattr(storage, "volume_key", lambda path: "different-id")
    assert not restored.drives()[0].online
    assert not pool.drives()[0].online


def test_import_reads_only_requested_blocks_and_keeps_original(pool, tmp_path, monkeypatch):
    source = tmp_path / "music.wav"
    data = random.Random(44).randbytes(BLOCK * 4 + 123)
    source.write_bytes(data)
    item = pool.store(source)
    assert item.parts == 5 and item.drives == 1
    seen = []
    original = store.read_block

    def observe(cipher, file_id, part, drive):
        seen.append(part.number)
        return original(cipher, file_id, part, drive)

    monkeypatch.setattr(store, "read_block", observe)
    assert pool.read(item, BLOCK - 17, 40) == data[BLOCK - 17 : BLOCK + 23]
    assert seen == [0, 1]
    assert pool.read(item, len(data), 100) == b""
    assert pool.read(item, len(data) - 1, 50) == data[-1:]
    assert pool.get(item.id) == item == pool.lookup("MUSIC.wav")
    with pytest.raises(FileExistsError):
        pool.create("Music.WAV")
    with pytest.raises(ValueError):
        pool.save(item, tmp_path)
    saved = tmp_path / "output"
    saved.mkdir()
    assert pool.save(item, saved).read_bytes() == data == source.read_bytes()
    (drive,) = pool.drives()
    assert drive.used == len(data) + 5 * OVERHEAD
    assert all(data[:100] not in f.read_bytes() for f in drive.root.glob("*.bsc"))
    pool.delete(item)
    assert not pool.items() and not pool.pending_cleanup()
    assert not list(drive.root.glob("*.bsc"))
    assert source.read_bytes() == data
    with pytest.raises(FileNotFoundError):
        pool.get(item.id)


@pytest.mark.parametrize(
    "name",
    [
        "../a.part",
        "b/a.crdownload",
        r"..\a.part",
        "a.exe.part",
        "demo.bspool",
        "test.bsc",
        "a.bat",
        "t.exe.partial",
        "NUL.part",
        ".config",
        "a.dll.part.part",
        "a.exe.download",
        "bad\x00.x",
    ],
)
def test_storage_names_and_executables_excluded(pool, name):
    with pytest.raises(ValueError):
        pool.create(name)


def test_catalog_names_unicode_and_rename_protection(pool):
    original = pool.create("caf\u00e9.pdf")
    with pytest.raises(FileExistsError):
        pool.create("CAFE\u0301.pdf")
    partial = pool.create("notes.pdf.crdownload")
    with pytest.raises(FileExistsError):
        pool.rename(partial, original.name)
    current = pool.rename(partial, "notes.pdf")
    with pytest.raises(OSError, match="changed"):
        pool.write(partial, 0, b"wrong")
    assert current.id == partial.id and pool.get(original.id) == original


def test_volume_identity_and_limits(pool, tmp_path):
    (drive,) = pool.drives()
    with pytest.raises(ValueError, match="different"):
        pool.add_drive(tmp_path)
    pool.set_limit(drive.id, BLOCK + OVERHEAD)
    item = pool.write(pool.create("file.bin"), 0, b"x" * BLOCK)
    assert pool.drives()[0].free == 0
    item = pool.write(item, 10, b"ABCDE")
    assert pool.read(item, 9, 7) == b"xABCDEx"
    with pytest.raises(OSError):
        pool.write(item, BLOCK, b"z")
    with pytest.raises(ValueError):
        pool.set_limit(drive.id, 100)
    with pytest.raises(ValueError):
        pool.remove_drive(drive.id)
    assert pool.get(item.id) == item
    pool.delete(item)
    other = drive.root / "personal.txt"
    other.write_bytes(b"unrelated")
    pool.remove_drive(drive.id)
    assert not pool.drives() and other.read_bytes() == b"unrelated"


def test_disconnected_or_replaced_member_cannot_accept_io(pool):
    (drive,) = pool.drives()
    item = pool.write(pool.create("doc.txt"), 0, b"precious")
    marker = drive.root / "member.id"
    original = marker.read_bytes()
    marker.write_bytes(b"0" * 32)
    assert not pool.get(item.id).online
    for method in (
        lambda: pool.read(item, 0, 1),
        lambda: pool.write(item, 0, b"x"),
        lambda: pool.delete(item),
        lambda: pool.truncate(item, 0),
    ):
        with pytest.raises(OSError):
            method()
    marker.write_bytes(original)
    assert Pool(pool.path).read(item, 0, 99) == b"precious"


def test_cancellation_after_batch_rolls_back(pool, tmp_path):
    source = tmp_path / "movie.mp4"
    source.write_bytes(b"v" * (BLOCK * 5 + 1))

    def cancel(done, total):
        if done >= BLOCK * 4:
            raise transfer.Halt()

    with pytest.raises(transfer.Halt):
        pool.store(source, tick=cancel)
    assert not pool.items() and not pool.pending_cleanup()
    assert not list(pool.drives()[0].root.glob("*.bsc"))
    assert source.stat().st_size == BLOCK * 5 + 1


def test_unpublished_block_after_power_loss_and_changed_orphan_kept(pool):
    (drive,) = pool.drives()
    blob = "a" * 32
    path = drive.block_path(blob)
    data = b"obsolete data"
    with sqlite3.connect(pool.path) as db:
        db.execute(
            "INSERT INTO garbage VALUES(?,?,?)", (drive.id, blob, hashlib.sha256(data).hexdigest())
        )
    path.write_bytes(b"other")
    assert Pool(pool.path).cleanup() == 1 and path.read_bytes() == b"other"
    path.write_bytes(data)
    assert pool.cleanup() == 0 and not path.exists()


def test_failed_second_block_does_not_replace_first(pool, monkeypatch):
    old = b"q" * (BLOCK + 999)
    item = pool.write(pool.create("large.bin"), 0, old)
    original = store.write_block

    def fail(d, p, raw):
        if p.number:
            raise OSError("interrupted")
        original(d, p, raw)

    monkeypatch.setattr(store, "write_block", fail)
    with pytest.raises(OSError, match="interrupted"):
        pool.write(item, BLOCK - 2, b"new bytes")
    assert Pool(pool.path).read(item, 0, len(old)) == old
    assert not pool.pending_cleanup()


def test_corrupt_data_never_exported_or_silently_deleted(pool, tmp_path):
    item = pool.write(pool.create("test.bin"), 0, b"abc")
    block = next(pool.drives()[0].root.glob("*.bsc"))
    original = block.read_bytes()
    block.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    for func in (
        lambda: pool.verify(item),
        lambda: pool.save(item, tmp_path),
        lambda: pool.delete(item),
    ):
        with pytest.raises(OSError, match="damaged"):
            func()
    assert not (tmp_path / item.name).exists()
    assert not list(tmp_path.glob(".bs-*.partial"))
    assert pool.items() == [item] and block.exists()
    block.write_bytes(original)
    pool.verify(item)


def test_direct_download_never_stages_plaintext_and_does_not_store_link(
    pool, tmp_path, monkeypatch
):
    data = b"test content" * 200000
    url = "https://example.org/file?private=one-time-token"

    @contextmanager
    def http(link):
        assert link == url
        with io.BytesIO(data) as body:
            body.size = len(data)
            yield body

    monkeypatch.setattr(download, "download", http)
    item = pool.download(url, "movie.mp4")
    assert pool.read(item, 0, len(data)) == data
    assert b"one-time-token" not in pool.path.read_bytes()
    assert not (tmp_path / item.name).exists()
    assert not list(tmp_path.rglob("*.partial"))


@pytest.mark.parametrize("actual", [1, 3])
def test_server_size_mismatch_rolls_back(pool, monkeypatch, actual):
    @contextmanager
    def http(url):
        with io.BytesIO(b"a" * actual) as body:
            body.size = 2
            yield body

    monkeypatch.setattr(download, "download", http)
    with pytest.raises(OSError):
        pool.download("https://example.org/", "movie.mp4")
    assert not pool.items() and not pool.pending_cleanup()


def test_internal_files_excluded_from_other_storage_modes(tmp_path):
    for name in ("storage.bsc", "map.bspool"):
        path = tmp_path / name
        path.write_bytes(b"private")
        with pytest.raises(ValueError):
            _check_source(path)
    assert not storage.scan(tmp_path).files


def test_mount_random_writes_match_a_regular_file(pool, tmp_path):
    rng = random.Random(844)
    item = pool.create("sample.bin")
    with (tmp_path / "reference").open("w+b") as ref:
        for index in range(45):
            pos = rng.choice([0, 1, BLOCK - 1, BLOCK, BLOCK + 1, rng.randrange(BLOCK * 3)])
            if index % 4 == 0:
                ref.truncate(pos)
                item = pool.truncate(item, pos)
            else:
                data = rng.randbytes(rng.randrange(1, 65537))
                ref.seek(pos)
                ref.write(data)
                item = pool.write(item, pos, data)
            ref.seek(0)
            assert pool.read(item, 0, 4 * BLOCK) == ref.read()
    assert not pool.pending_cleanup()


@pytest.mark.parametrize("event", ["before_publish", "before_cleanup"])
def test_hard_exit_during_edit_preserves_one_committed_revision(pool, event):
    item = pool.write(pool.create("resume.txt"), 0, b"before")
    program = """
import os, sys
from borrowspace.pool import store
pool = store.Pool(sys.argv[1])
def stop(*args,**kwargs):
    os._exit(73)
if sys.argv[2] == "before_publish":
    store._publish = stop
else:
    store._clean = stop
pool.write(pool.lookup("resume.txt"), 0, b"after!")
"""
    result = subprocess.run(
        [sys.executable, "-c", program, str(pool.path), event],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        timeout=30,
    )
    assert result.returncode == 73
    restarted = Pool(pool.path)
    assert restarted.pending_cleanup() == 1
    current = restarted.get(item.id)
    expected = b"before" if event == "before_publish" else b"after!"
    assert restarted.read(current, 0, 6) == expected
    assert restarted.cleanup() == 0
    assert restarted.read(current, 0, 6) == expected
    (drive,) = restarted.drives()
    assert drive.used == 6 + OVERHEAD
    assert len(list(drive.root.glob("*.bsc"))) == 1


def test_export_can_stop_during_verification_before_publication(pool, tmp_path):
    item = pool.write(pool.create("example.txt"), 0, b"new bytes")
    phases = []

    def cancel(done, total, published):
        phases.append(published)
        if done == total:
            raise transfer.Halt()

    with pytest.raises(transfer.Halt):
        pool.save(item, tmp_path, checking=cancel)
    assert phases and not any(phases)
    assert not (tmp_path / item.name).exists() and not list(tmp_path.glob(".bs-*.partial"))
    assert pool.read(item, 0, 9) == b"new bytes"


def test_real_multi_volume_pool():
    roots = os.environ.get("BORROWSPACE_TEST_VOLUMES")
    if not roots:
        pytest.skip("Set BORROWSPACE_TEST_VOLUMES for the physical multi-volume check.")
    with ExitStack() as stack:
        paths = [
            Path(stack.enter_context(tempfile.TemporaryDirectory(dir=base))).resolve()
            for base in roots.split(os.pathsep)
        ]
        pool = Pool(paths[0] / "pool.sqlite")
        drives = [pool.add_drive(p, (i + 1) * (BLOCK + OVERHEAD)) for i, p in enumerate(paths)]
        data = random.Random(41).randbytes(BLOCK * 5 + 300)
        item = pool.write(pool.create("movie.mp4"), 0, data)
        assert item.drives == 3
        assert [d.used for d in pool.drives()] == [
            BLOCK + OVERHEAD,
            2 * (BLOCK + OVERHEAD),
            2 * (BLOCK + OVERHEAD) + 300 + OVERHEAD,
        ]
        assert Pool(pool.path).read(item, BLOCK - 4, 10) == data[BLOCK - 4 : BLOCK + 6]
        hidden = drives[1].root.rename(paths[1] / "detached")
        try:
            assert not pool.items()[0].online
            with pytest.raises(OSError):
                pool.read(item, 0, 500)
        finally:
            hidden.rename(drives[1].root)
        assert pool.save(item, paths[0]).read_bytes() == data
        pool.delete(item)
        for drive in drives:
            pool.remove_drive(drive.id)
            assert not drive.root.exists()
