"""Single-file access from a folder snapshot, without restoring its contents."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
from threading import Event
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from PySide6.QtWidgets import QMenu

from borrowspace import open_with, storage, transfer, viewers
from borrowspace.file_view import FileView
from borrowspace.journal import Journal
from borrowspace.pool import dialog, folders, folders_ui
from borrowspace.pool.blocks import BLOCK
from borrowspace.pool.store import Pool
from borrowspace.window import Window


@pytest.fixture
def album(tmp_path):
    root = tmp_path.resolve()
    (root / "storage").mkdir()
    album = root / "Album"
    for day in ("Day 1", "Day 2"):
        (album / day).mkdir(parents=True)
        (album / day / "clip.mp4").write_bytes(day.encode() + b" content")
    (album / "empty.txt").touch()
    return album


@pytest.fixture
def pool(album):
    with closing(Pool(album.parent / "catalog.sqlite")) as pool:
        pool.add_drive(album.parent / "storage")
        yield pool


def test_snapshot_reader_stays_within_selected_file(pool, album, monkeypatch):
    source = folders.import_folder(pool, album)
    index = folders.browse(pool, source)
    root, _, _, _, clip, empty = index.entries
    with pytest.raises(ValueError, match="Select a file"):
        folders.SnapshotFile(source, index, root).reader(pool)
    with closing(folders.SnapshotFile(source, index, empty).reader(pool)) as reader:
        assert reader.read(0, 1) == b""
    selected = folders.SnapshotFile(source, index, clip)
    assert selected.name == "clip.mp4" and selected.size == len(b"Day 2 content")
    with pytest.raises(transfer.Conflict, match="changed"):
        replace(selected, entry=replace(clip, offset=clip.offset - 1)).reader(pool)

    with closing(selected.reader(pool)) as reader:
        reads = Mock(wraps=pool._read_range)
        monkeypatch.setattr(pool, "_read_range", reads)
        assert reader.read(selected.size, 1) == reader.read(0, 0) == b""
        for bad in ((-1, 1), (0, -1), (True, 1), (0, 1.5)):
            with pytest.raises(ValueError):
                reader.read(*bad)
        reads.assert_not_called()
        assert reader.read(6, BLOCK) == b"content"
        assert reads.call_args.args[1:3] == (clip.offset + 6, 7)
        assert reader.read(0, 5) == b"Day 2"
        pool.rename(source, "Renamed.bsfolder")
        with pytest.raises(OSError, match="changed"):
            reader.read(0, 5)
    reader.close()
    with pytest.raises(ValueError, match="closed"):
        reader.read(0, 5)


def test_read_ahead_stops_before_next_entry(pool, album, monkeypatch):
    (album / "Day 1" / "clip.mp4").write_bytes(bytes(2 * BLOCK))
    (album / "Day 2" / "clip.mp4").write_bytes(bytes(3 * BLOCK))
    source = folders.import_folder(pool, album)
    index = folders.browse(pool, source)
    clip = index.entries[2]
    prefetched = Event()
    reads = []
    original = pool._read_range

    def record(item, offset, length, cache):
        reads.append((offset, length))
        result = original(item, offset, length, cache)
        if offset == 2 * BLOCK:
            prefetched.set()
        return result

    # The wireless read-ahead policy is also active with local blocks and a connected peer.
    monkeypatch.setitem(pool.peers, "unused", Mock())
    monkeypatch.setattr(pool, "_read_range", record)
    with closing(folders.SnapshotFile(source, index, clip).reader(pool)) as reader:
        reads.clear()
        assert reader.read(0, BLOCK) == bytes(BLOCK)
        assert prefetched.wait(5)
        assert reads == [(clip.offset, BLOCK), (2 * BLOCK, clip.offset)]
        assert reader.read(BLOCK, BLOCK) == bytes(BLOCK)
    assert all(clip.offset <= offset < offset + n <= clip.offset + clip.size for offset, n in reads)


@pytest.mark.parametrize("damaged", [False, True])
def test_save_and_open_checks_the_selected_files_checksum(pool, album, damaged):
    source = folders.import_folder(pool, album)
    portable = pool.save(source, album.parent)
    if damaged:
        data = bytearray(portable.read_bytes())
        data[folders.browse(None, portable).entries[4].offset] ^= 1
        portable.write_bytes(data)
    index = folders.browse(None, portable)
    selected = folders.SnapshotFile(portable, index, index.entries[4])
    dest = album.parent / "out"
    dest.mkdir()
    choice = open_with.Choice(viewers.Viewer("desktop", "player", "Player"), copy_to=dest)
    with closing(selected.reader(None)) as reader:
        file = FileView(selected.name, selected.size, reader.read)
        if damaged:
            with pytest.raises(transfer.Conflict, match="verification"):
                reader.verify(Mock())
            with pytest.raises(transfer.Conflict, match="verification"):
                choice.save(file, Mock(), expected=reader.expected)
            assert not list(dest.iterdir())
        else:
            reader.verify(Mock())
            saved = choice.save(file, Mock(), expected=reader.expected)
            assert saved == dest / selected.name and saved.read_bytes() == b"Day 2 content"


def test_exported_snapshot_rechecks_identity_and_serializes_seeks(pool, album):
    source = folders.import_folder(pool, album)
    portable = pool.save(source, album.parent)
    original = portable.read_bytes()
    index = folders.browse(None, portable)
    selected = folders.SnapshotFile(portable, index, index.entries[4])
    with closing(selected.reader(None)) as reader, ThreadPoolExecutor(max_workers=4) as callers:
        offsets = list(range(selected.size)) * 5
        chunks = callers.map(lambda offset: reader.read(offset, 1), offsets)
        assert b"".join(chunks) == b"Day 2 content" * 5
    assert portable.read_bytes() == original
    updated = album.parent / "replacement.bsfolder"
    updated.write_bytes(original)
    updated.replace(portable)
    with pytest.raises(transfer.Conflict, match="changed"):
        selected.reader(None)
    portable.rename(album.parent / "closed.bsfolder")


@pytest.mark.parametrize("kind", ["stream", "desktop", "copy"])
def test_folder_browser_opens_only_the_selected_clip_and_closes_access(
    album, qtbot, monkeypatch, kind
):
    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    window = Window(Journal(album.parent / "profile" / "app.db"), animate=False)
    qtbot.addWidget(window)
    warn = Mock()
    monkeypatch.setattr(window, "warn", warn)
    drive = dialog.VirtualDrive(window)
    qtbot.addWidget(drive)
    drive.show()

    def finish(panel):
        qtbot.waitUntil(lambda: panel.job is None, timeout=20000)

    finish(drive)
    drive.pool.add_drive(album.parent / "storage")
    if kind == "desktop":
        folders.import_folder(drive.pool, album, name="Private.bsfolder")
    drive.refresh()
    finish(drive)
    dest = album.parent / "copies" if kind == "copy" else None
    if dest:
        dest.mkdir()
    viewer = viewers.Viewer("desktop" if dest else kind, "test-player", "Player")
    mount = Mock() if kind == "desktop" else None
    monkeypatch.setattr(open_with.FileMount, "start", lambda self: mount)
    choose = Mock(return_value=None)
    launch = Mock()
    open_copy = Mock()
    monkeypatch.setattr(open_with, "choose", choose)
    monkeypatch.setattr(viewers, "launch", launch)
    monkeypatch.setattr(viewers, "launch_copy", open_copy)
    monkeypatch.setattr(folders, "export_folder", Mock(side_effect=AssertionError))

    def browse(panel):
        panel.show()
        if not drive.items:
            panel.import_source(album, "Private.bsfolder")
        finish(panel)
        root = panel.model.index(0, 0)
        day = panel.model.index(1, 0, root)
        panel.tree.setCurrentIndex(day)
        panel.tree.doubleClicked.emit(day)
        assert panel.one.isEnabled() and not panel.open_with_button.isEnabled()
        choose.assert_not_called()
        panel.tree.expand(day)
        clip = panel.model.index(0, 0, day)
        panel.tree.setCurrentIndex(clip)
        panel.tree.doubleClicked.emit(clip)
        choose.assert_called_once_with(drive, "clip.mp4", automatic=True)
        assert not panel.open_request and panel.isVisible()

        # Ignore an old choice if selection changed while the picker was open.
        def change_selection(*args, **kwargs):
            panel.tree.setCurrentIndex(day)
            return open_with.Choice(viewer)

        choose.side_effect = change_selection
        panel.open_with_button.click()
        assert not panel.open_request and panel.isVisible()
        choose.side_effect = None
        panel.tree.customContextMenuRequested.emit(panel.tree.visualRect(clip).center())
        menu = panel.tree.findChild(QMenu)
        assert menu and panel.selected().path == "Album/Day 2/clip.mp4"
        menu.close()
        choose.return_value = open_with.Choice(viewer, copy_to=dest)
        panel.open_with_button.click()
        choose.assert_called_with(drive, "clip.mp4", automatic=False)
        return panel.result()

    monkeypatch.setattr(folders_ui.Folders, "exec", browse)
    if kind == "desktop":
        drive.open_with_button.click()
    else:
        folders_ui.open_folders(drive)
    finish(drive)
    warn.assert_not_called()
    folders.export_folder.assert_not_called()
    if dest:
        open_copy.assert_called_once_with(viewer, dest / "clip.mp4")
        launch.assert_not_called()
        assert list(dest.iterdir()) == [dest / "clip.mp4"]
        assert (dest / "clip.mp4").read_bytes() == b"Day 2 content"
        assert [item.name for item in drive.items] == ["Private.bsfolder"]
        assert not drive.bridge and not drive.mount and not drive.reader
        drive.reject()
        return
    open_copy.assert_not_called()
    access = drive.bridge
    launch.assert_called_once_with(viewer, access, mount)
    assert access.name == "clip.mp4" and access.size == len(b"Day 2 content")
    if mount:
        assert not access._server and access.read(4, BLOCK) == b"2 content"
    else:
        address = urlsplit(access.url)
        assert "Album" not in address.path and "Private" not in address.path
        with closing(HTTPConnection(address.hostname, address.port, timeout=5)) as conn:
            conn.request("GET", address.path, headers={"Range": "bytes=4-500"})
            response = conn.getresponse()
            assert response.status == 206 and response.read() == b"2 content"
    drive.stop.click()
    finish(drive)
    if mount:
        mount.close.assert_called_once()
    assert not drive.bridge and not drive.reader and not drive.mount and not access._server
    with pytest.raises(ValueError, match="closed"):
        access.read(0, 1)
    assert [item.name for item in drive.items] == ["Private.bsfolder"]
    assert (album / "Day 2" / "clip.mp4").read_bytes() == b"Day 2 content"
    warn.assert_not_called()
    drive.reject()
