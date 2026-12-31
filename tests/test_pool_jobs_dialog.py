"""Desktop controls for pause, retry, branch to Storage and discard."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QDialog, QFileDialog

from borrowspace.pool import folders, jobs, jobs_dialog
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.dialog import Download
from borrowspace.pool.store import Pool
from borrowspace.widgets import STYLE


@pytest.fixture
def queue(tmp_path, qtbot, monkeypatch):
    root = tmp_path.resolve()
    parent = QDialog()
    parent.setStyleSheet(STYLE)
    qtbot.addWidget(parent)
    parent.pool = Pool(root / "pool.sqlite")
    drive = parent.pool.add_drive(root, BLOCK + OVERHEAD)
    source = root / "trip.mp4"
    source.write_bytes(b"z" * BLOCK + b"the end")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(source), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **kw: ([str(source)], ""))
    parent.drives = parent.pool.drives()
    form = jobs_dialog.Transfers(parent)
    qtbot.addWidget(form)
    form.show()

    def finish():
        qtbot.waitUntil(lambda: form.job is None, timeout=20000)
        assert form.close_button.isEnabled()
        assert not form.bar.isVisible()

    yield SimpleNamespace(
        source=source, parent=parent, form=form, pool=parent.pool, drive=drive, finish=finish
    )
    finish()
    parent.pool.close()


def test_not_enough_space_resume_and_finish(queue):
    form = queue.form
    assert not form.discard.isEnabled()
    form.add.click()
    queue.finish()
    assert "Out of space" in form.note.text()
    assert "reserved" in form.detail.text()
    assert form.table.item(0, 0).text() == queue.source.name
    assert form.table.item(0, 1).text() == "Local"
    assert not queue.pool.items()
    queue.pool.set_limit(queue.drive.id, 2 * BLOCK)
    form.resume.click()
    queue.finish()
    assert form.table.rowCount() == 0
    assert form.completed == queue.pool.lookup(queue.source.name).id
    assert not form.resume.isEnabled() and not form.discard.isEnabled()


def test_pause_never_closes_during_write_and_discard_needs_confirmation(queue, qtbot, monkeypatch):
    form = queue.form
    started, release = Event(), Event()
    original = jobs.write_block

    def hold(*args):
        started.set()
        assert release.wait(10)
        original(*args)

    monkeypatch.setattr(jobs, "write_block", hold)
    form.add.click()
    try:
        qtbot.waitUntil(started.is_set, timeout=10000)
        assert not form.download.isEnabled()
        assert form.close_button.text() == "Pause"
        form.close_button.click()
        assert not form.close_button.isEnabled() and form.isVisible()
        form.close()
        assert form.isVisible()
    finally:
        release.set()
    queue.finish()
    assert form.note.text().startswith("Paused.")
    assert form.resume.isEnabled() and form.discard.isEnabled()
    monkeypatch.setattr(jobs_dialog, "confirm", lambda *a: False)
    form.discard.click()
    assert form.table.rowCount() == 1
    monkeypatch.setattr(jobs_dialog, "confirm", lambda *a: True)
    form.discard.click()
    queue.finish()
    assert not form.resume.isEnabled()
    assert form.table.rowCount() == 0
    assert queue.source.exists() and not queue.pool.drives()[0].used


@pytest.mark.parametrize("error_kind", [OSError, ValueError])
def test_web_errors_do_not_echo_signed_url(queue, monkeypatch, error_kind):
    form = queue.form
    link = "https://example.org/content?token=private"

    def enter(request):
        request.link.setText(link)
        request.filename.setText("archive.zip")
        assert request.submit.isEnabled()
        return QDialog.Accepted

    def fail(pool, url, name, tick):
        assert url == link and name == "archive.zip"
        raise error_kind("Cannot fetch " + url)

    monkeypatch.setattr(Download, "exec", enter)
    monkeypatch.setattr(jobs, "start_download", fail)
    form.download.click()
    queue.finish()
    assert "Check the direct link" in form.note.text()
    assert "private" not in form.note.text()


def test_manage_storage_opens_parent_storage_page(queue, monkeypatch):
    parent = queue.parent
    parent.job = parent.mount = parent.bridge = None
    parent.refresh = Mock()
    parent.pages = Mock()

    def manage(form):
        form.storage.click()
        return QDialog.Accepted

    monkeypatch.setattr(jobs_dialog.Transfers, "exec", manage)
    jobs_dialog.open_transfers(parent)
    parent.pages.setCurrentIndex.assert_called_once_with(1)
    parent.refresh.assert_called_once()
    parent.mount = True
    jobs_dialog.open_transfers(parent)
    parent.refresh.assert_called_once()


def test_batch_restart_resume_two_pending_files_in_picker_order(queue, qtbot, monkeypatch):
    first = queue.source.with_name("notes.txt")
    last = queue.source.with_name("album.txt")
    first.write_bytes(b"one")
    last.write_bytes(b"two")
    queue.pool.set_limit(queue.drive.id, BLOCK + 2 * OVERHEAD + 3)
    picks = [str(first), str(queue.source), str(last)]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **kw: (picks, ""))
    queue.form.add.click()
    queue.finish()
    assert queue.form.note.text().startswith("1 of 3 saved.")
    assert queue.form.selected().name == queue.source.name
    assert queue.form.selected().done == BLOCK and len(queue.form.rows) == 2
    assert queue.pool.items()[0].name == first.name
    queue.form.close()
    queue.pool.set_limit(queue.drive.id, 2 * BLOCK)
    queue.parent.pool = Pool(queue.pool.path)
    form = jobs_dialog.Transfers(queue.parent)
    qtbot.addWidget(form)
    form.show()
    assert form.table.rowCount() == 2
    assert form.table.item(0, 3).text() in ("3 B", "7 B")
    form.table.selectAll()
    assert form.resume.text() == "Resume 2"
    picks[:] = [str(queue.source), str(first)]
    form.resume.click()
    assert "exactly" in form.note.text() and form.job is None
    picks[:] = [str(queue.source), str(last)]
    form.destination.setCurrentIndex(1)
    assert form.destination.currentData() == queue.drive.id
    form.resume.click()
    qtbot.waitUntil(lambda: form.job is None, timeout=20000)
    assert form.note.text().startswith("2 of 2 saved.")
    assert not form.rows and not form.target_row.isVisible()
    for source in (first, queue.source, last):
        item = queue.pool.lookup(source.name)
        assert queue.pool.read(item, 0, item.size) == source.read_bytes()
    queue.parent.pool.close()


def test_resume_one_file_and_discard_the_rest_as_a_group(queue, monkeypatch):
    others = [queue.source.with_name(f"photo{i}.jpg") for i in range(3)]
    for file in others:
        file.write_bytes(b"photo")
    jobs.queue_files(queue.pool, others)
    form = queue.form
    form.refresh()
    source = queue.source.with_name(form.selected().name)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **kw: (str(source), ""))
    form.resume.click()
    queue.finish()
    assert queue.pool.items()[0].name == source.name
    assert len(form.rows) == 2
    form.table.selectAll()
    confirmations = []
    monkeypatch.setattr(jobs_dialog, "confirm", lambda *a: confirmations.append(a[-1]) or True)
    form.discard.click()
    queue.finish()
    assert "2 selected" in confirmations[0]
    assert len(queue.pool.items()) == 1 and not jobs.pending(queue.pool)
    assert all(file.read_bytes() == b"photo" for file in others)


def test_folder_resume_requires_one_folder_and_respects_saved_blocks(queue, monkeypatch):
    directory = queue.source.parent / "Project"
    directory.mkdir()
    (directory / "report.txt").write_bytes(b"file" * (BLOCK // 4))
    with pytest.raises(OSError):
        folders.import_folder(queue.pool, directory)
    (record,) = jobs.pending(queue.pool)
    jobs.queue_files(queue.pool, [queue.source])
    queue.pool.set_limit(queue.drive.id, 2 * BLOCK)
    form = queue.form
    form.refresh(record.id)
    assert form.table.item(form.table.currentRow(), 1).text() == "Folder"
    form.table.selectAll()
    assert not form.resume.isEnabled()
    form.refresh(record.id)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(directory))
    form.resume.click()
    queue.finish()
    assert form.completed == record.id
    assert folders.browse(queue.pool, queue.pool.get(record.id)).files == 1
    assert [r.name for r in form.rows] == [queue.source.name]
