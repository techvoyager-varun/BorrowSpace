"""A private, restartable transfer queue for the virtual drive."""

import errno
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHeaderView,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import APP_NAME
from ..transfer import Halt
from ..widgets import amount, button, line, row, text
from ..window import Worker, short
from ..wireless.dialog import confirm
from . import jobs
from .download import ResumeUnavailable


class Transfers(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.pool = parent.pool
        self.job = None
        self.completed = None
        self.manage_storage = False
        self.setWindowTitle(f"Transfers · {APP_NAME}")
        self.resize(766, 494)

        form = QVBoxLayout(self)
        form.setContentsMargins(24, 20, 24, 20)
        form.setSpacing(12)
        self.count = text("", "pill")
        form.addWidget(row(text("Transfers", "section"), None, self.count))
        form.addWidget(
            text(
                "Pause at any time. To resume after a restart, choose the original file or paste the same HTTPS link.",
                "muted",
                True,
            )
        )
        with self.pool._db() as db:
            upgrading = db.execute("PRAGMA user_version").fetchone()[0] < 3
        if upgrading:
            form.addWidget(
                text(
                    "Starting a transfer upgrades the library. Borrow Space 0.4.0 cannot reopen it.",
                    "notice",
                    True,
                )
            )
        self.add = button("Import file", self.local, "dark", "plus")
        self.download = button("Download", self.web)
        self.storage = button("Manage storage", self.manage)
        form.addWidget(row(self.add, self.download, None, self.storage))

        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Paused transfers")
        self.table.setHorizontalHeaderLabels(["File", "Source", "Checked", "Total"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(38)
        head = self.table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        head.setSectionResizeMode(QHeaderView.ResizeToContents)
        head.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.select)
        form.addWidget(self.table, 1)

        self.detail = text("", "muted", True)
        self.discard = button("Discard", self.remove, "delete")
        self.resume = button("Resume", self.continue_transfer, "dark", "play")
        form.addWidget(row((self.detail, 1), self.discard, self.resume))
        form.addWidget(line())
        self.bar = QProgressBar()
        self.bar.hide()
        form.addWidget(self.bar)
        self.note = text(
            "Paused blocks use storage. Recovery kits omit unfinished transfers.", "body", True
        )
        self.note.setAccessibleName("Transfer status")
        self.close_button = button("Close", self.reject)
        form.addWidget(row((self.note, 1), self.close_button))
        for control in self.findChildren(QPushButton):
            control.setAutoDefault(False)
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.poll)
        self.refresh()

    def refresh(self, preferred=None):
        self.rows = jobs.pending(self.pool)
        self.count.setText(f"{len(self.rows)} paused")
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.rows))
        for index, record in enumerate(self.rows):
            for column, label in enumerate(
                [
                    record.name,
                    "HTTPS" if record.web else "Local",
                    amount(record.done),
                    amount(record.size),
                ]
            ):
                self.table.setItem(index, column, QTableWidgetItem(label))
        if self.rows:
            self.table.selectRow(next((i for i, r in enumerate(self.rows) if r.id == preferred), 0))
        self.select()

    def selected(self):
        entries = self.table.selectionModel().selectedRows()
        if entries and entries[0].row() < len(self.rows):
            return self.rows[entries[0].row()]

    def select(self):
        record = self.selected()
        self.discard.setEnabled(bool(record) and not self.job)
        self.resume.setEnabled(bool(record) and not self.job)
        self.detail.setToolTip("")
        if record and record.locations:
            labels = " · ".join(record.locations)
            self.detail.setToolTip("\n".join(record.locations))
            self.detail.setText(
                f"{amount(record.reserved)} reserved · {short(labels, 52)}\n"
                "Resume or discard before removing storage."
            )
        elif record:
            self.detail.setText("No blocks saved yet. Resume or discard this transfer.")
        else:
            self.detail.setText("Paused transfers appear here. Completed files appear in Files.")

    def manage(self):
        self.manage_storage = True
        self.accept()

    def local(self, record=None):
        label = "Choose the original file" if record else "Import a file with pause and resume"
        path, _ = QFileDialog.getOpenFileName(
            self, label, "", "", options=QFileDialog.DontResolveSymlinks
        )
        if path:
            self.start(Path(path), record)

    def web(self, record=None):
        from .dialog import Download

        form = Download(self)
        form.setWindowTitle("Resume download" if record else "Download with pause and resume")
        form.layout().insertWidget(
            2,
            text(
                "Resuming requires a strong file version tag and byte range support.", "muted", True
            ),
        )
        if record:
            form.submit.setText("Resume")
            form.filename.setText(record.name)
            form.filename.setReadOnly(True)
        try:
            if form.exec() == QDialog.Accepted:
                self.start(form.link.text().strip(), record, name=form.filename.text().strip())
        finally:
            form.link.clear()
            form.deleteLater()

    def continue_transfer(self):
        record = self.selected()
        if record:
            (self.web if record.web else self.local)(record)

    def remove(self):
        record = self.selected()
        if record and confirm(
            self,
            "Discard transfer?",
            f"Discard the unfinished transfer of {record.name}? "
            "The original stays in place. You’ll need to start over. "
            "Reconnect offline locations later to finish cleanup.",
        ):
            self.work(lambda tick: jobs.discard(self.pool, record.id), discard=True)

    def start(self, source, record=None, *, name=None):
        def action(tick):
            if record:
                return jobs.resume(self.pool, record.id, source, tick)
            if name is not None:
                return jobs.start_download(self.pool, source, name, tick)
            return jobs.start_file(self.pool, source, tick)

        self.work(action, record=record, web=name is not None)

    def work(self, action, *, record=None, web=False, discard=False):
        if self.job:
            return
        self.preferred = record.id if record else None
        self.previous = record.done if record else 0
        self.web_job = web
        self.entries = [self.table, self.add, self.download, self.storage]
        self.note.setText("Removing unfinished blocks…" if discard else "Opening source…")
        self.bar.show()
        self.bar.setRange(0, 0)
        self.close_button.setText("Please wait" if discard else "Pause")
        self.close_button.setEnabled(not discard)
        for control in self.entries:
            control.setEnabled(False)

        def run(cancel, report):
            def tick(done, total):
                if cancel():
                    raise Halt
                report((done, total))

            return action(tick)

        self.job = Worker(run)
        self.select()
        self.job.finished.connect(self.finished_job, Qt.QueuedConnection)
        self.timer.start()
        self.job.start()

    def poll(self):
        if self.job and not self.job.stop.is_set():
            step = self.job.take_progress()
            if step:
                done, total = step
                phase = (
                    "Checking saved blocks" if self.previous and done <= self.previous else "Saving"
                )
                self.note.setText(f"{phase} · {amount(done)} of {amount(total)}")
                self.bar.setRange(0, 1000)
                self.bar.setValue(1000 * done // total)

    @Slot()
    def finished_job(self):
        worker, self.job = self.job, None
        self.timer.stop()
        self.bar.hide()
        self.close_button.setText("Close")
        self.close_button.setEnabled(True)
        for control in self.entries:
            control.setEnabled(True)
        worker.work = None
        error, worker.error = worker.error, None
        worker.deleteLater()
        if isinstance(error, Halt):
            message = "Paused. Resume to check and reuse the saved blocks."
        elif getattr(error, "errno", None) == errno.ENOSPC:
            message = (
                "Out of space. Open Manage storage, add a location or raise a limit, then resume."
            )
        elif error:
            if isinstance(error, ResumeUnavailable):
                message = str(error)
            elif isinstance(error, FileExistsError):
                message = "That name is in use. Check Files and paused transfers."
            elif self.web_job:
                message = "Check the direct link, version and storage connections. Resume to retry."
            elif isinstance(error, (ValueError, OSError)):
                message = str(error)
            else:
                message = "Could not finish. Check the source and storage, then retry."
        elif worker.result is None:
            message = (
                "Transfer discarded. Reconnect unavailable drives and retry cleanup in Storage."
            )
        else:
            self.completed = worker.result.id
            message = "Saved to Files. Create a fresh recovery kit after your transfers finish."
        self.note.setText(message)
        self.refresh(self.preferred)

    def done(self, result):
        if self.job:
            if self.close_button.isEnabled():
                self.close_button.setEnabled(False)
                self.job.stop.set()
                self.note.setText("Pausing after the current batch…")
            return
        super().done(result)


def open_transfers(parent):
    if parent.job or parent.mount or parent.bridge:
        return
    form = Transfers(parent)
    try:
        form.exec()
        if form.manage_storage:
            parent.pages.setCurrentIndex(1)
            parent.refresh("Add or reconnect a location, then return to Transfers.")
        elif form.completed:
            parent.refresh(
                "Transfer complete. Back up the updated library.", select_id=form.completed
            )
        else:
            parent.refresh()
    finally:
        form.deleteLater()
