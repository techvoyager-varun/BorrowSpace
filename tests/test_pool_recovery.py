"""A library backup is useful only with the exact original, intact blocks."""

import json
import os
import stat
from copy import deepcopy

import pytest

from borrowspace import storage
from borrowspace.pool import recovery
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool

PASSWORD = "local recovery test passphrase"


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    folders = [root / "first", root / "second"]
    for folder in folders:
        folder.mkdir()

    def identify(path):
        disk = next((f for f in folders if path.is_relative_to(f)), root)
        return storage.Volume(disk, disk.name, disk.name, 2**30, 2**31, "test")

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda path: identify(path).key)
    pool = Pool(root / "library.sqlite")
    for folder in folders:
        pool.add_drive(folder, limit=4 * BLOCK)
    source = root / "Family trip 旅行.mp4"
    source.write_bytes(os.urandom(BLOCK + 73))
    assert pool.store(source).drives == 2
    pool.create("empty.txt")
    return pool, source, root / "Virtual drive.bspool", Pool(root / "new.sqlite")


def test_encrypted_catalog_restores_exact_multi_drive_library(library):
    pool, source, path, fresh = library
    with pool._db() as db:
        secret = db.execute("SELECT secret FROM files WHERE size>0").fetchone()[0]
    pool.backup(path, PASSWORD)
    raw = path.read_bytes()
    assert raw.startswith(recovery.MAGIC)
    assert len(raw) < 4096
    assert source.name.encode() not in raw and str(source.parent).encode() not in raw
    assert secret not in raw and secret.hex().encode() not in raw and PASSWORD.encode() not in raw
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    other = path.with_name("another.bspool")
    pool.backup(other, PASSWORD)
    assert raw != other.read_bytes()
    with pytest.raises(ValueError):
        pool.backup(path, PASSWORD)
    assert path.read_bytes() == raw

    progress = []
    assert fresh.recover(path, PASSWORD, tick=lambda *args: progress.append(args)) == 2
    assert progress == [(BLOCK, BLOCK + 73), (BLOCK + 73, BLOCK + 73)]
    assert fresh.items() == pool.items()
    assert [d.id for d in fresh.drives()] == [d.id for d in pool.drives()]
    assert fresh.lookup("EMPTY.TXT").size == 0
    item = fresh.lookup(source.name)
    assert fresh.read(item, 0, item.size) == source.read_bytes()
    assert fresh.pending_cleanup() == 0
    with pytest.raises(ValueError, match="empty library"):
        fresh.recover(path, PASSWORD)
    assert fresh.items() == pool.items()


def test_wrong_password_and_modified_or_truncated_backup_leave_no_records(library):
    pool, _, path, fresh = library
    pool.backup(path, PASSWORD)
    with pytest.raises(ValueError, match="password"):
        fresh.recover(path, "different test passphrase")
    raw = path.read_bytes()
    for damaged in (raw[:40], raw[:-1], b"?" + raw[1:], raw[:-1] + bytes([raw[-1] ^ 1])):
        path.write_bytes(damaged)
        with pytest.raises(ValueError, match="backup"):
            fresh.recover(path, PASSWORD)
        assert fresh.drives() == fresh.items() == []


def test_requires_every_marker_and_checks_last_block_before_publication(library):
    pool, source, path, fresh = library
    pool.backup(path, PASSWORD)
    disk = pool.drives()[1]
    marker = disk.root / "member.id"
    marker.write_bytes(b"0" * 32)
    with pytest.raises(OSError, match="Reconnect"):
        fresh.recover(path, PASSWORD)
    marker.write_bytes(disk.id.encode())
    (last,) = disk.root.glob("*.bsc")
    data = last.read_bytes()
    last.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    with pytest.raises(OSError, match="damaged"):
        fresh.recover(path, PASSWORD)
    assert source.exists() and fresh.items() == fresh.drives() == []
    last.write_bytes(data)
    assert fresh.recover(path, PASSWORD) == 2


def test_recheck_member_identity_after_verification_and_handle_cancellation(library):
    pool, _, path, fresh = library
    pool.backup(path, PASSWORD)
    marker = pool.drives()[0].root / "member.id"

    def cancel(done, total):
        raise InterruptedError("cancelled")

    def detach(done, total):
        if done == total:
            marker.unlink()

    with pytest.raises(InterruptedError):
        fresh.recover(path, PASSWORD, tick=cancel)
    with pytest.raises(OSError):
        fresh.recover(path, PASSWORD, tick=detach)
    assert fresh.items() == fresh.drives() == []


def test_backup_bounds_and_preexisting_member(library, monkeypatch):
    pool, source, path, fresh = library
    with pytest.raises(ValueError, match="Add a drive"):
        fresh.backup(path, PASSWORD)
    with pytest.raises(ValueError, match="12 characters"):
        pool.backup(path, "short")
    with pytest.raises(ValueError, match=".bspool"):
        pool.backup(source, PASSWORD)
    assert not path.exists()
    pool.backup(path, PASSWORD)
    monkeypatch.setattr(recovery, "MAX_BACKUP", 128)
    other = path.with_name("large.bspool")
    with pytest.raises(ValueError, match="64 MiB"):
        pool.backup(other, PASSWORD)
    assert not other.exists()
    with pytest.raises(ValueError, match="backup"):
        fresh.recover(path, PASSWORD)
    drive = fresh.add_drive(path.parent)
    with pytest.raises(ValueError, match="empty library"):
        fresh.recover(path, PASSWORD)
    assert fresh.drives() == [drive]


def test_superseded_backup_cannot_publish_an_old_revision(library):
    pool, source, path, fresh = library
    pool.backup(path, PASSWORD)
    original = pool.lookup(source.name)
    current = pool.write(original, BLOCK, b"updated")
    with pytest.raises(OSError, match="damaged"):
        fresh.recover(path, PASSWORD)
    assert fresh.items() == fresh.drives() == []
    assert pool.read(current, BLOCK, 7) == b"updated"
    replacement = path.with_name("updated.bspool")
    pool.backup(replacement, PASSWORD)
    fresh.recover(replacement, PASSWORD)
    assert fresh.lookup(source.name) == current
    assert fresh.read(current, BLOCK, 7) == b"updated"


def test_empty_drives_and_no_files_can_be_recovered(library):
    _, _, path, fresh = library
    drive = fresh.add_drive(path.parent)
    fresh.backup(path, PASSWORD)
    recovered = Pool(path.with_name("empty.sqlite"))
    assert recovered.recover(path, PASSWORD) == 0
    assert recovered.drives() == [drive]


def test_authenticated_metadata_still_requires_safe_complete_records(library, monkeypatch):
    pool, _, path, fresh = library
    with pool._db() as db:
        original = json.loads(recovery._catalog(db))
    for table, column, value in (
        (0, 0, "../invalid"),
        (0, 1, "../elsewhere"),
        (0, 2, True),
        (0, 2, 32),
        (0, 3, "wrong-drive"),
        (1, 0, "bad"),
        (1, 1, "../file.txt"),
        (1, 1, "EMPTY.txt"),
        (1, 2, -1),
        (1, 3, 2**63),
        (1, 4, "00" * 32),
        (1, 4, "invalid"),
        (1, 5, 0),
        (2, 0, "0" * 32),
        (2, 1, False),
        (2, 2, "1" * 32),
        (2, 3, "../blob"),
        (2, 4, 3),
        (2, 5, "bad digest"),
    ):
        tables = deepcopy(original)
        tables[table][0][column] = value
        monkeypatch.setattr(recovery, "_snapshot", lambda *_: tables)
        with pytest.raises((OSError, ValueError)):
            fresh.recover(path, PASSWORD)
        assert fresh.items() == fresh.drives() == []

    for parts in (original[2][:1], original[2][::-1], original[2] * 2):
        tables = [*original[:2], parts]
        monkeypatch.setattr(recovery, "_snapshot", lambda *_: tables)
        with pytest.raises(ValueError):
            fresh.recover(path, PASSWORD)
    assert fresh.items() == fresh.drives() == []
