"""A second catalog handle can edit a file while the first one reads it."""

import pytest

from borrowspace.pool import store


@pytest.fixture
def catalog(tmp_path):
    pool = store.Pool(tmp_path / "catalog.sqlite")
    pool.add_drive(tmp_path)
    item = pool.write(pool.create("notes.pdf"), 0, b"version 1")
    other = store.Pool(pool.path)
    try:
        yield pool, item, other
    finally:
        other.close()
        pool.close()


@pytest.mark.parametrize("operation", ["verify", "save"])
@pytest.mark.parametrize("at_start", [True, False])
def test_changed_revision_cannot_pass_a_streaming_check(catalog, tmp_path, operation, at_start):
    pool, item, other = catalog
    changed = None

    def progress(done, total):
        nonlocal changed
        if changed is None and done == (0 if at_start else total):
            changed = other.write(item, 8, b"2")

    with pytest.raises(OSError, match="changed"):
        if operation == "verify":
            pool.verify(item, progress)
        else:
            pool.save(item, tmp_path, progress)
    assert not (tmp_path / item.name).exists() and not list(tmp_path.glob("*.partial"))
    assert pool.read(changed, 0, item.size) == b"version 2"


def test_export_rechecks_after_verifying_the_staged_copy(catalog, tmp_path):
    pool, item, other = catalog
    changed = None

    def checking(done, total, published):
        nonlocal changed
        if done == total and not published:
            changed = other.rename(item, "new.pdf")

    with pytest.raises(OSError, match="changed"):
        pool.save(item, tmp_path, checking=checking)
    assert not (tmp_path / item.name).exists() and not list(tmp_path.glob("*.partial"))
    assert pool.save(changed, tmp_path).read_bytes() == b"version 1"


@pytest.mark.parametrize("cached", [False, True])
def test_range_read_rejects_revision_changed_after_open(catalog, monkeypatch, cached):
    pool, item, other = catalog
    reader = pool.reader(item)
    try:
        if cached:
            assert reader.read(8, 1) == b"1"
        require = store._require
        changed = None

        def edit_after_check(*args, **kwargs):
            nonlocal changed
            key = require(*args, **kwargs)
            monkeypatch.setattr(store, "_require", require)
            changed = other.write(item, 8, b"2")
            return key

        monkeypatch.setattr(store, "_require", edit_after_check)
        with pytest.raises(OSError, match="changed"):
            if cached:
                reader.read(8, 1)
            else:
                pool.read(item, 8, 1)
        assert pool.read(changed, 8, 1) == b"2"
    finally:
        reader.close()


def test_deleted_file_between_lookup_and_open_reports_a_changed_selection(catalog, monkeypatch):
    pool, item, other = catalog
    get = store._get

    def delete_after_lookup(*args, **kwargs):
        snapshot = get(*args, **kwargs)
        monkeypatch.setattr(store, "_get", get)
        other.delete(item)
        return snapshot

    monkeypatch.setattr(store, "_get", delete_after_lookup)
    with pytest.raises(OSError, match="changed"):
        pool.read(item, 0, item.size)
    assert pool.items() == []
