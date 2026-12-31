"""Exercise streaming folder storage, portable path validation and verified exports."""

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace

import pytest
from PySide6.QtWidgets import QFileDialog, QInputDialog

from borrowspace import storage, transfer
from borrowspace.journal import Journal
from borrowspace.pool import dialog, folders, folders_ui, jobs
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.window import Window
from borrowspace.wireless.peer import Host, PoolPeer


@pytest.fixture
def layout(tmp_path):
    root = tmp_path.resolve()
    path = root / "Photos"
    for name in ("Day 1", "Day 2", "Empty"):
        (path / name).mkdir(parents=True)
    (path / "Day 1" / "001.jpg").write_bytes(b"x" * BLOCK + b"image")
    (path / "Day 2" / "001.jpg").write_bytes("a second photo".encode())
    (path / "Notes.txt").write_bytes(b"")
    (root / "output").mkdir()
    (root / "spare").mkdir()
    (root / "portable").mkdir()
    return path, root / "output"


@pytest.fixture
def pool(layout):
    lib = Pool(layout[0].parent / "catalog.sqlite")
    lib.add_drive(layout[0].parent / "spare")
    yield lib
    lib.close()


def compare(source, copy):
    def contents(root):
        return {
            item.relative_to(root): item.read_bytes() if item.is_file() else None
            for item in root.rglob("*")
        }

    assert contents(copy) == contents(source)


def test_complete_folder_round_trip_and_library_recovery(layout, pool):
    src, dest = layout
    phases = []
    item = folders.import_folder(pool, src, lambda stage, *_: phases.append(stage))
    assert item.name == "Photos.bsfolder" and item.parts == 2
    assert "Storing folder" in phases and "Rechecking folder" in phases
    assert all(b"001.jpg" not in f.read_bytes() for f in src.parent.rglob("*.bsc"))
    assert folders.browse(pool, item).files == 3
    target = folders.export_folder(pool, item, dest)
    assert target == dest / src.name
    compare(src, target)
    with pytest.raises(FileExistsError):
        folders.export_folder(pool, item, dest)
    compare(src, target)
    with pytest.raises(FileExistsError):
        folders.import_folder(pool, src)
    assert not pool.pending_cleanup()
    kit = src.parent / "kit.bspool"
    pool.backup(kit, "backup for tests")
    newer = Pool(src.parent / "restored.sqlite")
    assert newer.recover(kit, "backup for tests") == 1
    chosen = "Photos/Day 2/001.jpg"
    copy = folders.export_folder(newer, newer.items()[0], dest, selected=chosen)
    assert copy.read_bytes() == (src.parent / chosen).read_bytes()
    newer.close()


def test_restore_from_readable_copy_and_detect_corruption(layout, pool):
    src, dest = layout
    item = folders.import_folder(pool, src)
    portable = pool.save(item, src.parent / "portable")
    snapshot = folders.browse(None, portable)
    pool.delete(item)
    copy = folders.export_folder(None, portable, dest, selected="Photos/Day 1")
    compare(src / "Day 1", copy)
    with pytest.raises(ValueError, match="Select"):
        folders.export_folder(None, portable, dest, selected="../escape")
    with pytest.raises(transfer.Conflict, match="changed"):
        folders.export_folder(None, portable, dest, expected=b"stale")
    data = bytearray(portable.read_bytes())
    data[snapshot.entries[2].offset] ^= 1
    portable.write_bytes(data)
    with pytest.raises(transfer.Conflict, match="match"):
        folders.export_folder(None, portable, dest)
    assert not (dest / "Photos").exists()
    data[folders.HEADER] ^= 1
    portable.write_bytes(data)
    with pytest.raises(ValueError, match="verification"):
        folders.browse(None, portable)


def test_changed_source_and_stopped_import_do_not_publish_or_retire_files(layout, pool):
    src, _ = layout
    changed = src / "Extra.txt"

    def mutate(phase, *_):
        if phase == "Storing folder" and not changed.exists():
            changed.write_bytes(b"new")

    with pytest.raises(transfer.Conflict, match="changed"):
        folders.import_folder(pool, src, mutate)
    assert changed.read_bytes() == b"new"
    assert not pool.items() and not pool.pending_cleanup()
    (record,) = jobs.pending(pool)
    assert record.folder
    with pytest.raises(ValueError, match="same source"):
        folders.resume_folder(pool, record, src)
    jobs.discard(pool, record.id)

    def stop(phase, done, total):
        if phase == "Storing folder" and done:
            raise transfer.Halt

    with pytest.raises(transfer.Halt):
        folders.import_folder(pool, src, stop)
    assert not pool.items() and not pool.pending_cleanup()
    assert (src / "Day 1" / "001.jpg").stat().st_size == BLOCK + 5


def pause_after_block(stage, done, total):
    if stage == "Storing folder" and done:
        raise transfer.Halt


def test_resume_after_process_exit_reuses_blocks_and_keeps_private_names(layout, pool):
    src, dest = layout
    code = """
import os, sys
from pathlib import Path
from borrowspace.pool import folders
from borrowspace.pool.store import Pool
def crash(stage, done, total):
    if stage == "Storing folder" and done:
        os._exit(42)
folders.import_folder(Pool(Path(sys.argv[1])), Path(sys.argv[2]), crash, name='Private.bsfolder')
"""
    child = subprocess.run(
        [sys.executable, "-c", code, str(pool.path), str(src)],
        timeout=40,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert child.returncode == 42
    assert not pool.items() and pool.cleanup() == 0
    (record,) = jobs.pending(pool)
    assert record.folder and not record.web and record.done == BLOCK
    with pool._db() as db:
        (saved,) = db.execute("SELECT blob FROM job_blocks").fetchone()
        source_id = db.execute("SELECT source_id FROM transfer_jobs").fetchone()[0]
        assert len(source_id) == 32
    for raw in (str(src).encode(), b"Day 1", b"001.jpg"):
        assert raw not in pool.path.read_bytes()
    with pytest.raises(FileExistsError):
        folders.import_folder(pool, src, name=record.name)
    phases = set()
    item = folders.resume_folder(pool, record, src, lambda phase, *_: phases.add(phase))
    assert {"Checking saved blocks", "Storing folder", "Rechecking folder"} <= phases
    assert not jobs.pending(pool) and pool.items() == [item]
    with pool._db() as db:
        assert db.execute("SELECT blob FROM parts WHERE number=0").fetchone() == (saved,)
    compare(src, folders.export_folder(pool, item, dest))


def test_resume_checks_unsaved_tail_and_preserves_verified_prefix(layout, pool):
    src, _ = layout
    drive = pool.drives()[0]
    pool.set_limit(drive.id, BLOCK + OVERHEAD)
    with pytest.raises(OSError):
        folders.import_folder(pool, src)
    (record,) = jobs.pending(pool)
    assert record.done == BLOCK
    pool.set_limit(drive.id, 3 * BLOCK)
    tail = src / "Day 2" / "001.jpg"
    old_time = tail.stat().st_mtime_ns
    tail.write_bytes(b"q" * tail.stat().st_size)
    os.utime(tail, ns=(old_time, old_time + 5_000_000_000))
    with pytest.raises(ValueError, match="same source"):
        folders.resume_folder(pool, record, src)
    assert not pool.items() and jobs.pending(pool) == [record]
    jobs.discard(pool, record.id)
    assert not pool.drives()[0].used and not pool.items()
    assert tail.read_bytes() == b"q" * tail.stat().st_size


def test_matching_metadata_cannot_hide_changed_prefix(layout, pool, monkeypatch):
    src, _ = layout
    with pytest.raises(transfer.Halt):
        folders.import_folder(pool, src, pause_after_block)
    (record,) = jobs.pending(pool)
    file = src / "Day 1" / "001.jpg"
    before = transfer._identity(file.stat())
    file.write_bytes(b"q" * file.stat().st_size)
    actual = transfer._identity
    monkeypatch.setattr(
        transfer, "_identity", lambda info: before if info.st_ino == before[0] else actual(info)
    )
    with pytest.raises(ValueError, match="changed"):
        folders.resume_folder(pool, record, src)
    assert not pool.items() and jobs.pending(pool) == [record]


def test_folder_out_of_space_then_finish_on_wireless_storage(layout, pool):
    src, dest = layout
    local = pool.drives()[0]
    pool.set_limit(local.id, BLOCK + OVERHEAD)
    with pytest.raises(OSError):
        folders.import_folder(pool, src)
    (record,) = jobs.pending(pool)
    assert record.done == BLOCK
    shared = src.parent / "host"
    shared.mkdir()
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        pool.add_wireless(PoolPeer.connect(host.invite, loopback=True))
        item = folders.resume_folder(pool, record, src)
        assert not jobs.pending(pool) and item.drives == 2
        compare(src, folders.export_folder(pool, item, dest))
        assert all(b"001.jpg" not in p.read_bytes() for p in shared.rglob("*.bsw"))
    finally:
        pool.close()
        host.close()


def test_full_checkpoint_still_requires_final_scan(layout, pool):
    src, _ = layout

    def interrupt(stage, done, total):
        if stage == "Rechecking folder":
            raise transfer.Halt

    with pytest.raises(transfer.Halt):
        folders.import_folder(pool, src, interrupt)
    (record,) = jobs.pending(pool)
    assert record.done == record.size
    with pytest.raises(transfer.Halt):
        folders.resume_folder(pool, record, src, interrupt)
    assert not pool.items() and jobs.pending(pool) == [record]
    item = jobs.resume(pool, record.id, src)
    assert not jobs.pending(pool) and folders.browse(pool, item).files == 3


def test_does_not_skip_unsupported_files_or_fully_publish_a_cancelled_export(layout, pool):
    src, dest = layout
    blocked = src / "archive.exe"
    blocked.write_bytes(b"test")
    with pytest.raises(ValueError, match="Unsupported"):
        folders.import_folder(pool, src)
    assert not pool.items() and blocked.read_bytes() == b"test"
    blocked.rename(src / "ordinary.txt")
    item = folders.import_folder(pool, src)

    def stop(phase, done, total):
        if done:
            raise transfer.Halt

    with pytest.raises(transfer.Halt):
        folders.export_folder(pool, item, dest, stop)
    assert not (dest / src.name).exists()
    assert not list(dest.rglob("*.partial"))
    with pytest.raises(ValueError, match="room"):
        from unittest.mock import patch

        with patch.object(storage, "volume", return_value=replace(storage.volume(dest), free=1)):
            folders.export_folder(pool, item, dest)
    compare(src, folders.export_folder(pool, item, dest))


@pytest.mark.parametrize(
    "row",
    [
        ["../escape", 0],
        ["Docs/../escape", 0],
        ["Docs/a\\b", 0],
        ["Docs/C:alternate", 0],
        ["Docs/.hidden", 0],
        ["Docs/CON", 0],
        ["Docs/r.cmd", 0],
        ["Docs/test", True],
        ["Docs/missing/nested", 0],
        ["Docs/../x", None],
        ["Docs/other", -1],
        ["Docs/test.txt", 0],
        ["Docs/tEsT.txt", 0],
        ["Docs/test.txt/nested", 0],
        ["Docs/test.", None],
        ["Docs/OneDrive", None],
        ["Docs/", 0],
    ],
)
def test_strict_portable_index_rejects_untrusted_paths(tmp_path, row):
    data = json.dumps([["Docs", None], ["Docs/test.txt", 0], row]).encode()
    header = folders.MAGIC + len(data).to_bytes(4, "big") + hashlib.sha256(data).digest()
    file = tmp_path.resolve() / "notes.bsfolder"
    file.write_bytes(header + data + bytes(32 if row[1] is None else 64))
    with pytest.raises(ValueError):
        folders.export_folder(None, file, tmp_path.resolve())
    assert not (file.parent / "Docs").exists()


def test_small_files_use_a_bounded_stream_not_a_block_per_file(layout, pool):
    src, dest = layout
    small = src.parent / "small"
    small.mkdir()
    for i in range(40):
        (small / f"{i}.txt").write_bytes(bytes([i]))
    item = folders.import_folder(pool, small, name="Archive.bsfolder")
    assert item.parts == 1
    assert folders.browse(pool, item).files == 40
    compare(small, folders.export_folder(pool, item, dest))


def test_folder_browser_and_export_controls(layout, qtbot, monkeypatch):
    src, dest = layout
    errors = []
    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    window = Window(Journal(src.parent / "profile" / "app.db"), animate=False)
    qtbot.addWidget(window)
    monkeypatch.setattr(window, "warn", lambda msg: errors.append(str(msg)))
    parent = dialog.VirtualDrive(window)
    qtbot.addWidget(parent)
    qtbot.waitUntil(lambda: parent.job is None, timeout=20000)
    parent.pool.add_drive(src.parent / "spare")
    with pytest.raises(transfer.Halt):
        folders.import_folder(parent.pool, src, pause_after_block)
    panel = folders_ui.Folders(parent)
    qtbot.addWidget(panel)
    panel.show()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(src))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Archive", True))
    assert panel.paused.count() == 1 and panel.resume.isVisible()
    panel.resume.click()
    assert panel.stop.text() == "Pause"
    qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
    assert panel.snapshot.files == 3 and not panel.paused.count() and not errors
    panel.add.click()
    qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
    assert not errors
    assert panel.snapshot.files == 3 and panel.imported
    model = panel.model
    root = model.index(0, 0)
    child = model.index(0, 0, root)
    assert model.rowCount(root) == 4 and child.data() == "Day 1"
    assert model.parent(child) == root
    panel.tree.setCurrentIndex(child)
    assert panel.one.isEnabled()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(dest))
    panel.one.click()
    qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
    assert not errors
    compare(src / "Day 1", dest / "Day 1")
    assert not (dest / "Day 2").exists()
    panel.all.click()
    qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
    assert not errors
    compare(src, dest / src.name)
    panel.reject()
