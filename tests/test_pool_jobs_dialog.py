"""Desktop controls for pause, retry, branch to Storage and discard."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QDialog, QFileDialog

from borrowspace.pool import jobs, jobs_dialog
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
