import os
import stat
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from borrowspace import storage


def sample(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"sample")
    return path


def test_volume_identity_and_space(tmp_path):
    file = sample(tmp_path / "ordinary.txt")
    disk = storage.volume(file)
    assert disk.key == storage.volume(disk.root).key
    assert disk.key == storage.volume(tmp_path / "not-yet-created").key
    assert disk.label and disk.fs and disk.key and 0 <= disk.free <= disk.total
    assert file.is_relative_to(disk.root)
    if os.name == "nt":
        assert disk.key.startswith("\\\\?\\Volume{")
    with pytest.raises(FrozenInstanceError):
        disk.key = "changed"


def test_fat32_limit_and_drive_filtering(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_WINDOWS", True)
    monkeypatch.setattr(os, "listdrives", lambda: ["good", "alias", "disconnected"], raising=False)
    monkeypatch.setattr(storage, "_check_spelling", lambda _: None)

    def describe(path):
        if path == Path("disconnected"):
            raise OSError("unavailable")
        return tmp_path, "my-disk", "Local", "FAT32"

    monkeypatch.setattr(storage, "_windows_volume", describe)
    (disk,) = storage.list_volumes()
    assert disk.max_file == (1 << 32) - 1
    assert disk.key == "my-disk"


def test_scan_skips_hidden_cloud_and_app_content(tmp_path):
    valid = {sample(tmp_path / "home movie.mp4"), sample(tmp_path / "nested" / "写真.jpg")}
    for name in (
        ".hidden",
        "file.LNK",
        "one.url",
        "Installer.EXE",
        "script.cmd",
        "book.part",
        "BorrowSpace-session/00001/video.mp4",
        ".borrowspace-staging/foo.txt",
        "OneDrive - Work/cloud.mp4",
        "Dropbox/photo.jpg",
        "Program Files/app.dat",
        "Photos.photoslibrary/items.zip",
        ".private/hidden.txt",
    ):
        sample(tmp_path / name)
    result = storage.scan(tmp_path)
    assert set(result.files) == valid
    assert result.skipped == 13 and not result.truncated
    for path in valid:
        assert storage.validate_file(path).st_size == 6


def test_parked_and_staging_files_are_valid_but_never_rediscovered(tmp_path):
    parked = sample(tmp_path / "BorrowSpace-123" / "00001" / "photos.zip")
    partial = sample(tmp_path / ".bs-abc123.partial")
    for file in (parked, partial):
        assert storage.validate_file(file).st_size == 6
    assert storage.scan(tmp_path).files == []
    with pytest.raises(ValueError):
        storage.scan(parked.parent)


def test_empty_files_do_not_consume_the_scan_limit(tmp_path, monkeypatch):
    (tmp_path / "empty.dat").touch()
    useful = sample(tmp_path / "movie.mp4")
    monkeypatch.setattr(storage, "MAX_FILES", 2)
    result = storage.scan(tmp_path)
    assert result.files == [useful]
    assert result.skipped == 1 and not result.truncated


def test_scan_is_bounded_and_cancellable(tmp_path, monkeypatch):
    for i in range(5):
        sample(tmp_path / f"{i}.txt")
    monkeypatch.setattr(storage, "MAX_FILES", 2)
    result = storage.scan(tmp_path)
    assert len(result.files) == 2 and result.truncated
    monkeypatch.setattr(storage, "MAX_ENTRIES", 1)
    result = storage.scan(tmp_path)
    assert len(result.files) == 1 and result.truncated
    with pytest.raises(InterruptedError):
        storage.scan(tmp_path, cancel=lambda: True)
    checks = iter([False, False, False, True])
    with pytest.raises(InterruptedError):
        storage.scan(tmp_path, cancel=lambda: next(checks))


def test_no_root_scans_or_unsafe_ancestors(tmp_path):
    with pytest.raises(ValueError):
        storage.scan(Path(tmp_path.anchor))
    for path in (Path("relative"), tmp_path / ".." / "file", tmp_path / "Windows" / "x"):
        with pytest.raises(ValueError):
            storage.validate_path(path)
    with pytest.raises(NotADirectoryError):
        storage.validate_path(sample(tmp_path / "file.txt") / "nested")
    planned = tmp_path / "new" / "target"
    storage.validate_path(planned)
    assert not planned.exists()
    with pytest.raises(FileNotFoundError):
        storage.validate_file(planned)


def test_single_link_only(tmp_path, monkeypatch):
    original = sample(tmp_path / "original.txt")
    try:
        (tmp_path / "another.txt").hardlink_to(original)
        expected = 2
    except (PermissionError, NotImplementedError):
        # Some Windows sandboxes won't create hard links. Exercise the identical
        # link-count decision with metadata from the test file.
        read_info = storage._entry_info

        def extra_link(path):
            info = read_info(path)
            if path == original:
                return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_nlink=2)
            return info

        monkeypatch.setattr(storage, "_entry_info", extra_link)
        expected = 1
    with pytest.raises(ValueError):
        storage.validate_file(original)
    assert storage.scan(tmp_path).skipped == expected


def test_link_ancestor_never_followed(tmp_path):
    target = sample(tmp_path / "original" / "file.txt")
    folder = tmp_path / "scan"
    folder.mkdir()
    link = folder / "linked"
    try:
        link.symlink_to(target.parent, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi

        _winapi.CreateJunction(str(target.parent), str(link))
    with pytest.raises(ValueError):
        storage.validate_path(link / "future")
    with pytest.raises(ValueError):
        storage.validate_file(link / target.name)
    result = storage.scan(folder)
    assert result.files == [] and result.skipped == 1


def test_nested_mount_pruned(tmp_path, monkeypatch):
    inner = sample(tmp_path / "other_drive" / "photo.jpg")
    monkeypatch.setattr(Path, "is_mount", lambda path: path == inner.parent)
    result = storage.scan(tmp_path)
    assert result.skipped == 1 and not result.files


def test_explicit_hidden_folder_not_scanned(tmp_path):
    hidden = sample(tmp_path / ".private" / "example.txt")
    with pytest.raises(ValueError):
        storage.scan(hidden.parent)


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_nonstandard_cloud_folder(tmp_path, monkeypatch):
    synced = sample(tmp_path / "CustomSyncFolder" / "item.dat")
    sibling = sample(tmp_path / "CustomSyncFolder-old" / "item.dat")
    storage.validate_file(synced)
    monkeypatch.setenv("OneDrive", str(synced.parent).upper())
    with pytest.raises(ValueError):
        storage.validate_file(synced)
    assert storage.scan(tmp_path).files == [sibling]
    monkeypatch.setenv("OneDrive", str(sibling.parent))
    assert storage.scan(tmp_path).files == [synced]


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_drive_root_identity_is_queried_on_every_use(tmp_path, monkeypatch):
    root = Path(tmp_path.anchor)
    ids = iter(["first", "second"])

    def read_id(name, buf, size):
        assert name == str(root)
        buf.value = next(ids)
        return True

    monkeypatch.setattr(storage._kernel, "GetVolumeNameForVolumeMountPointW", read_id)
    assert storage.volume_key(root) == "first"
    assert storage.volume_key(root) == "second"


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_windows_long_temp_path_with_short_environment_name(monkeypatch):
    local = Path(r"C:\Users\runneradmin\AppData\Local")
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    for key in ("TEMP", "TMP"):
        monkeypatch.setenv(key, r"C:\Users\RUNNER~1\AppData\Local\Temp")
    # Check the lexical guard alone. This user profile need not exist.
    storage._check_roots(local / "Temp" / "sample.mp4")
    for folder in (local / "Browser", local / "Temp" / "AppData", local / "Temporary"):
        with pytest.raises(ValueError):
            storage._check_roots(folder / "sample.mp4")


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_system_and_application_folders_are_pruned(tmp_path):
    private = sample(tmp_path / "AppData" / "Local" / "item.dat")
    system = sample(tmp_path / "internal" / "item.dat")
    import ctypes

    attrs = system.parent.stat().st_file_attributes
    set_attrs = ctypes.windll.kernel32.SetFileAttributesW
    assert set_attrs(str(system.parent), attrs | stat.FILE_ATTRIBUTE_SYSTEM)
    try:
        for path in (private, system):
            with pytest.raises(ValueError):
                storage.validate_path(path)
        assert storage.scan(tmp_path).files == []
    finally:
        assert set_attrs(str(system.parent), attrs)


@pytest.mark.parametrize(
    "flag",
    [
        stat.FILE_ATTRIBUTE_REPARSE_POINT,
        stat.FILE_ATTRIBUTE_COMPRESSED,
        stat.FILE_ATTRIBUTE_ENCRYPTED,
        stat.FILE_ATTRIBUTE_OFFLINE,
        stat.FILE_ATTRIBUTE_HIDDEN,
        stat.FILE_ATTRIBUTE_SPARSE_FILE,
        stat.FILE_ATTRIBUTE_SYSTEM,
        stat.FILE_ATTRIBUTE_READONLY,
    ],
)
def test_unsafe_attributes(tmp_path, flag):
    info = SimpleNamespace(st_file_attributes=flag, st_mode=stat.S_IFREG, st_nlink=1)
    with pytest.raises(ValueError):
        storage._check_file(tmp_path / "photo.jpg", info)


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_windows_rejects_device_names_and_alternate_streams(tmp_path):
    for path in (
        Path(r"\\example\share\file"),
        Path(r"\\?\C:\example"),
        Path(r"\\.\PhysicalDrive0"),
        tmp_path / "NUL.txt",
        tmp_path / "trailing.",
        tmp_path / "trailing ",
        tmp_path / "data.txt:stream",
    ):
        with pytest.raises(ValueError):
            storage.validate_path(path)
    if storage.volume(tmp_path).fs != "NTFS":
        pytest.skip("Named stream test requires NTFS")
    ordinary = sample(tmp_path / "file.txt")
    Path(str(ordinary) + ":extra").write_bytes(b"extra")
    with pytest.raises(ValueError, match="streams"):
        storage.validate_file(ordinary)
    result = storage.scan(tmp_path)
    assert not result.files and result.skipped == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX only")
def test_posix_sparse_and_executable_files(tmp_path):
    script = sample(tmp_path / "tool")
    script.chmod(0o700)
    sparse = tmp_path / "sparse"
    with sparse.open("wb") as stream:
        stream.truncate(1024 * 1024 * 16)
    with pytest.raises(ValueError):
        storage.validate_file(script)
    if sparse.stat().st_blocks * 512 < sparse.stat().st_size:
        with pytest.raises(ValueError):
            storage.validate_file(sparse)
