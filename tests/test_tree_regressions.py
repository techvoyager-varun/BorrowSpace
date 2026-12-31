"""Cross-feature behavior of the mounted directory tree."""

import pytest

from borrowspace import storage
from borrowspace.pool import availability, balance, mobility, mount, tree
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.rescue import Rescue
from borrowspace.pool.store import Pool


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    locations = root / "laptop", root / "desktop"

    def volume(path):
        disk = next((d for d in locations if path.is_relative_to(d)), root)
        return storage.Volume(disk, disk.name, disk.name, 10**9, 10**10, "test")

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    pool = Pool(root / "pool.sqlite")
    for folder in locations:
        folder.mkdir()
        pool.add_drive(folder, limit=8 * BLOCK)
    tree.mkdir(pool, "Trip")
    item = pool.write(pool.create("Trip/Map.pdf", nested=True), 0, b"directions")
    try:
        yield pool, item
    finally:
        pool.close()


def metadata_only(files, action):
    if action == "rename":
        files.rename("/Trip/Map.pdf", "/Map.pdf")
    elif action == "folder":
        files.rename("/Trip", "/Holiday")
    else:
        files.utimens("/Trip/Map.pdf", (123, 456))


@pytest.mark.parametrize("action", ["rename", "folder", "timestamp"])
def test_metadata_edits_keep_an_offline_file_out_of_automatic_balance(library, action):
    pool, original = library
    first, second = pool.drives()
    chosen = {first.id}
    mobility.verify_set(pool, original, chosen)
    checked = availability.history(pool)[original.id][0]
    metadata_only(mount._Files(pool), action)
    with pytest.raises(OSError, match="changed"):
        pool.read(original, 0, 1)
    pool.enable_backups(pool.path.parent, "a disposable recovery password")
    rule = balance.Rule(first.id, {second.id}, first.limit)
    plan = balance.apply(pool, rule, automatic=True)
    assert plan.needed and not plan.moved
    current = pool.get(original.id)
    tests = availability.history(pool)[current.id]
    assert availability.status(current, tests, chosen) == "Offline tested"
    assert tests[0].tested_at == checked.tested_at
    assert pool.read(current, 0, current.size) == b"directions"


@pytest.mark.parametrize("changed", [True, False])
def test_rename_never_revives_a_failed_or_outdated_test(library, changed):
    pool, item = library
    first, second = pool.drives()
    mobility.verify_set(pool, item, {first.id})
    if changed:
        pool.write(item, 0, b"updated")
    else:
        with pytest.raises(OSError):
            mobility.verify_set(pool, item, {second.id})
    files = mount._Files(pool)
    files.utimens("/Trip/Map.pdf", (123, 456))
    files.rename("/Trip", "/Holiday")
    files.rename("/Holiday/Map.pdf", "/Map.pdf")
    after = pool.get(item.id)
    assert (
        availability.status(after, availability.history(pool)[item.id], {first.id, second.id})
        == "Test again"
    )


def test_export_incomplete_browser_files_while_preserving_sources_and_existing_copies(library):
    pool, _ = library
    kit = pool.path.parent / "recovery.bspool"
    out = pool.path.parent / "copies"
    out.mkdir()
    names = ("Movie.mp4.part", "Photo.jpg.CRDOWNLOAD", "Notes.partial", "Sound.wav.download")
    long_names = ("界" * 83 + "A.part", "界" * 83 + "B.part")
    for name in names + long_names:
        entry = pool.create("Trip/" + name, nested=True)
        pool.write(entry, 0, name.encode())
    pool.backup(kit, "recover partial downloads")
    rescue = Rescue(kit, "recover partial downloads")
    for name in names + long_names:
        item = pool.lookup("Trip/" + name)
        saved = pool.save(item, out)
        assert saved.name.endswith(".incomplete") and len(saved.name.encode()) <= 255
        if name in names:
            assert saved.name == name + ".incomplete"
        recovered = rescue.export(item.id, out)
        assert recovered == out / "Trip" / saved.name
        assert saved.read_bytes() == recovered.read_bytes() == name.encode()
        saved.write_bytes(b"already here")
        with pytest.raises(ValueError):
            pool.save(item, out)
        with pytest.raises(ValueError):
            rescue.export(item.id, out)
        assert saved.read_bytes() == b"already here"
        assert recovered.read_bytes() == pool.read(item, 0, item.size) == name.encode()


@pytest.mark.parametrize("name", ["App.exe.part", "NUL.download", "Folder/../App.crdownload"])
def test_unfinished_exports_keep_portable_filename_rules(name):
    with pytest.raises(ValueError):
        tree.export_name(name)
