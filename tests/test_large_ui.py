"""Large desktop sessions, without touching user files or relying on timing budgets."""

import os
import threading
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton

from borrowspace import storage
from borrowspace.engine import Progress
from borrowspace.journal import Journal, Move, Session
from borrowspace.views import MoveTable
from borrowspace.window import Window, Worker

COUNT = 50_000


@pytest.fixture
def window(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    w = Window(Journal(tmp_path / "ui.db"), animate=False)
    qtbot.addWidget(w)
    w.show()
    return w


def progress(n):
    return Progress("Verifying", f"{n}.bin", n, COUNT, n, COUNT)


@pytest.mark.parametrize("phase,state", [("parking", "pending"), ("restoring", "parked")])
def test_incomplete_checkpoints_do_not_claim_a_location(window, phase, state):
    move = Move("Folder/A", "Disk/A", "spare", "Disk", 1234, 0, "1", "abc", state)
    window.session(Session("test", 0, "Folder", "source", "Laptop", 0, (move,), phase))
    table = window.current.findChild(MoveTable)
    assert table.model().index(0, 3).data() == "Resume to verify"
    assert not any("on spare drives" in w.text() for w in window.current.findChildren(QLabel))


def test_worker_keeps_only_latest_event_when_ui_is_busy(qapp):
    def burst(cancel, report):
        for n in range(1, COUNT + 1):
            report(progress(n))

    worker = Worker(burst)
    worker.start()
    assert worker.wait(15000)
    assert worker.error is None
    assert worker.take_progress() == progress(COUNT)
    assert worker.take_progress() is None


def test_parked_screen_reports_measured_free_space(window, monkeypatch):
    move = Move("Folder/A", "Disk/A", "spare", "Disk", 5_000_000, 0, "1", "abc", "parked")
    disk = storage.Volume("Laptop", "source", "Laptop", 2_000_000, 10**9, "mock")
    monkeypatch.setattr(storage, "volume", lambda _: disk)
    window.session(Session("test", 0, "Folder", "source", "Laptop", 9_000_000, (move,), "parked"))
    header = " ".join(w.text() for w in window.current.findChildren(QLabel))
    assert "2 MB free" in header and "planned total was 9 MB" in header
    assert "at least 3 MB more" in header


def test_worker_finishes_between_ticks(window, qtbot):
    results = []

    def quick(cancel, report):
        report(progress(1))
        report(progress(COUNT))
        return "complete"

    def done(result):
        results.append((result, window.bar.value(), window.status.text()))

    window.task("Moving files", quick, done)
    window.progress_timer.stop()  # The completion slot must flush the final report.
    qtbot.waitUntil(lambda: not window.busy)
    assert results == [("complete", 1000, "Verifying  ·  50000.bin  ·  50,000 of 50,000")]


def test_pause_stays_visible_during_a_progress_burst(window, qtbot):
    release = threading.Event()
    results = []

    def burst(cancel, report):
        for n in range(1, COUNT):
            report(progress(n))
        release.wait(15)
        report(progress(COUNT))  # A late callback must not overwrite the pause message.
        return cancel()

    window.task("Moving files", burst, results.append)
    try:
        qtbot.waitUntil(lambda: "49,999 of 50,000" in window.status.text())
        assert window.bar.value() == 999
        pause = window.current.findChild(QPushButton)
        pause.click()
        assert not pause.isEnabled()
        assert window.worker.stop.is_set()
    finally:
        release.set()
        qtbot.waitUntil(lambda: not window.busy)
    assert results == [True]
    assert "Stopping" in window.status.text()
    assert not window.progress_timer.isActive()
    assert window.nav.isEnabled()


def test_large_selection_filter_and_sort_do_not_rewalk_all_selected_files(window, monkeypatch):
    class Name(str):
        folds = 0

        def casefold(self):
            Name.folds += 1
            return super().casefold()

    moves = tuple(
        Move(Name(f"Folder/Clip-{n}.mov"), f"Drive/{n}", "spare", "Drive", n, 0, str(n))
        for n in range(1, COUNT + 1)
    )
    job = Session("test", 0, "Folder", "source", "Laptop", 0, moves)
    window.review(job, "Large selection")
    table = window.current.findChild(MoveTable)
    exclude = next(
        b for b in window.current.findChildren(QPushButton) if b.text() == "Exclude selected"
    )
    assert Name.folds == 0  # Initial size sort does not need the path strings.
    assert table.model().index(0, 0).data() == "Clip-50000.mov"
    with monkeypatch.context() as patch:
        patch.setattr(table, "selected_files", lambda: pytest.fail("Expanded the whole selection"))
        table.selectAll()
        assert exclude.isEnabled()

    search = window.current.findChild(QLineEdit)
    search.setText("cLip-499")
    assert not exclude.isEnabled()
    search.setText("CLIP-4999")
    table.sortByColumn(1, Qt.AscendingOrder)
    table.selectAll()
    assert [m.size for m in table.selected_files()] == [4999, *range(49990, 50000)]
    search.clear()
    assert table.model().rowCount() == COUNT
    assert table.model().index(0, 0).data() == "Clip-1.mov"
    assert Name.folds == COUNT

    problem = replace(moves[-1], issue="Drive missing")
    window.session(replace(job, moves=(*moves[:-1], problem)))
    table = window.current.findChild(MoveTable)
    assert table.model().index(0, 3).data() == "Needs attention"
    table.selectAll()
    assert next(table.selected_files()) is problem
