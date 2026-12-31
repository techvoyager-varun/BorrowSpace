"""Persistent mount locations and portable directory paths on real encrypted blocks."""

import errno
import os
import shutil
import stat

import pytest

from borrowspace import storage
from borrowspace.pool import mount, mount_preferences, recovery, tree
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.rescue import Rescue
from borrowspace.pool.store import Pool


@pytest.fixture
def files(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    volume = storage.Volume(root, "disk", "local", 10**9, 10**10, "test")
    monkeypatch.setattr(storage, "volume", lambda path: volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume.key)
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(root, limit=16 * BLOCK)
    return mount._Files(pool)


def test_folded_directories_rename_live_handles_and_literal_index_bounds(files):
    with files.pool._db() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
    files.mkdir("/100%_Ä", 0o700)
    files.mkdir("/100xxä", 0o700)
    files.mkdir("/100%_ä/Travel", 0o700)
    assert stat.S_ISDIR(files.getattr("/100%_A\u0308")["st_mode"])
    path = "/100%_ä/travel/Flight.pdf.part"
    handle = files.create(path, 0o600)
    files.write(path, b"before", 0, handle)
    original = files.pool.lookup("100%_Ä/Travel/Flight.pdf.part")
    assert original.name == "100%_Ä/Travel/Flight.pdf.part"
    assert files.readdir("/100%_A\u0308", 0) == [".", "..", "Travel"]
    assert files.readdir("/100xxä", 0) == [".", ".."]
    with pytest.raises(OSError) as err:
        files.rmdir("/100%_ä")
    assert err.value.errno == errno.ENOTEMPTY
    files.rename("/100%_ä", "/100xxä/Tickets")
    files.rename("/100xxä/tickets", "/100xxÄ/TICKETS")
    new = "/100xxä/TICKETS/Travel/Flight.pdf"
    files.rename(new + ".part", new)
    files.write(path, b"after", 6, handle)
    assert files.read(path, 11, 0, handle) == b"beforeafter"
    files.release(path, handle)
    assert files.pool.lookup(new[1:]).id == original.id
    assert files.pool.lookup(new[1:]).name == new[1:]
    with files.pool._db() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4,)
    second = mount._Files(Pool(files.pool.path))
    assert second.readdir("/", 0) == [".", "..", "100xxä"]
    assert second.readdir("/100xxä/TICKETS/Travel", 0) == [".", "..", "Flight.pdf"]
    second.unlink(new)
    second.rmdir("/100xxä/TICKETS/Travel")
    second.rmdir("/100xxä/TICKETS")
    second.rmdir("/100xxä")
    assert second.readdir("/", 0) == [".", ".."]


def test_mount_rejects_missing_unsafe_and_conflicting_paths(files):
    files.mkdir("/Trips", 0o700)
    files.mkdir("/Trips/Paris", 0o700)
    files.pool.create("Data")
    for path in (
        "/Trips",
        "/Trips/PARIS",
        "/TRIPS/paris",
        "/Trips/../bad",
        "/Trips//bad",
        "/Trips/.",
        "/Trips/bad\\path",
        "/Trips/NUL",
        "/data/x",
        "/missing/x",
        "/Trips/.private",
        "/Trips/" + "A" * 256,
        "/Trips/\0bad",
    ):
        with pytest.raises(OSError):
            files.mkdir(path, 0o700)
    for source, target in (
        ("/Trips", "/TRIPS/Paris/inside"),
        ("/Trips/Paris", "/Data"),
        ("/Data", "/Trips"),
        ("/Trips", "/unknown/test"),
    ):
        with pytest.raises(OSError):
            files.rename(source, target)
    with pytest.raises(FileExistsError):
        files.pool.create("trips")
    with pytest.raises(ValueError):
        files.pool.create("trips/file")
    with pytest.raises(IsADirectoryError):
        files.open("/trips", os.O_RDWR)
    with pytest.raises(NotADirectoryError):
        files.rmdir("/Data")
    assert files.readdir("/trips", 0) == [".", "..", "Paris"]
    assert files.readdir("/", 0) == [".", "..", "Trips", "Data"]


def test_backups_restore_empty_directories_and_rescue_duplicate_basenames(files):
    pool = files.pool
    kit = pool.path.parent / "Map.bspool"
    password = "preserve my original tree"
    mount_preferences.save_mode(pool, "auto")
    files.mkdir("/Empty", 0o700)
    for name in ("Work", "Home"):
        files.mkdir("/" + name, 0o700)
        path = f"/{name}/Budget.xlsx"
        handle = files.create(path, 0o600)
        files.write(path, name.encode(), 0, handle)
        files.release(path, handle)
    pool.backup(kit, password)
    assert kit.read_bytes().startswith(recovery.TREE_MAGIC)
    assert b"Work/Budget.xlsx" not in kit.read_bytes()
    fresh = Pool(kit.parent / "recovered.sqlite")
    assert fresh.recover(kit, password) == 2
    assert not mount_preferences.reopening(fresh.path)
    assert fresh.items() == pool.items()
    assert tree.children(fresh, "Empty") == []
    assert tree.children(fresh, "Home") == ["Budget.xlsx"]
    out = kit.parent / "export"
    out.mkdir()
    fresh.save(fresh.lookup("Home/Budget.xlsx"), out)
    assert (out / "Budget.xlsx").read_bytes() == b"Home"
    rescue = Rescue(kit, password)
    for finding in rescue.inspect():
        path = rescue.export(finding.ident, out)
        assert path == out / finding.name
        assert path.read_bytes() == path.parent.name.encode()
    assert (out / "Budget.xlsx").read_bytes() == b"Home"


@pytest.mark.parametrize(
    ("files", "dirs"),
    [
        ([("id", "Missing/item")], []),
        ([("id", "X")], [("x", 0)]),
        ([("id", "x/../y")], [("x", 0)]),
        ([("id", "x/y")], [("X", 0)]),
        ([], [("a", 0), ("A", 1)]),
        ([], [("a/b", 0)]),
        ([], [("x", -1)]),
        ([], [("x", 2**64)]),
        ([], [("/etc", 0)]),
    ],
)
def test_recovery_rejects_invalid_tree(files, dirs):
    with pytest.raises(ValueError):
        tree.validate_snapshot(files, dirs)


def test_automatic_mount_opt_in_and_occupied_path(files):
    pool = files.pool
    assert not mount_preferences.reopening(pool.path.with_name("missing.sqlite"))
    for mode in ("", "fixed", "auto", ""):
        mount_preferences.save_mode(pool, mode)
        assert mount_preferences.reopening(pool.path) == (mode == "auto")
    path = mount._fixed_location(pool.path)
    path.mkdir(mode=0o700)
    data = path / "unrelated.txt"
    data.write_bytes(b"keep")
    drive = mount.DriveMount(pool, persistent=True)
    with pytest.raises(OSError, match="occupied"):
        drive.start()
    drive.close()
    assert data.read_bytes() == b"keep"


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions and symbolic links")
def test_fixed_mount_refuses_symlinks_and_public_directories(files):
    path = mount._fixed_location(files.pool.path)
    path.symlink_to(files.pool.path.parent, target_is_directory=True)
    with pytest.raises(OSError):
        mount._fixed_location(files.pool.path)
    path.unlink()
    path.parent.chmod(0o755)
    with pytest.raises(OSError):
        mount._fixed_location(files.pool.path)


@pytest.mark.skipif(
    os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires an installed FUSE driver and a writable test volume.",
)
def test_native_nested_rename_remount_and_delete(tmp_path):
    root = tmp_path.resolve()
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(root, limit=16 * BLOCK)
    drive = mount.DriveMount(pool, persistent=True).start()
    data = os.urandom(BLOCK + 43)
    try:
        trip = drive.path / "Archive" / "My trip"
        source = root / "source" / "My trip"
        source.mkdir(parents=True)
        (source / "Movie.mp4.part").write_bytes(data)
        shutil.copytree(source.parent, trip.parent)
        part = trip / "Movie.mp4.part"
        part.rename(trip / "Movie.mp4")
        trip.rename(drive.path / "Travel")
        (drive.path / "Archive").rmdir()
        assert (drive.path / "Travel" / "Movie.mp4").read_bytes() == data
    finally:
        drive.close()
    assert not drive.path.exists()
    second = mount.DriveMount(Pool(pool.path), persistent=True).start()
    try:
        assert second.path == drive.path
        movie = second.path / "Travel" / "Movie.mp4"
        assert movie.read_bytes() == data
        movie.unlink()
        movie.parent.rmdir()
    finally:
        second.close()
    assert tree.children(pool, "") == []
