"""A private, restartable transfer queue for the virtual drive."""

import errno
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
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


@dataclass
class _Batch:
    total: int
    current: str | None = None
    last: str | None = None
    finished: int = 0


class Transfers(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.pool = parent.pool
        self.job = None
        self.completed = None
        self.manage_storage = False
        self.setWindowTitle(f"Transfers · {APP_NAME}")
        self.resize(810, 580)

        form = QVBoxLayout(self)
        form.setContentsMargins(24, 20, 24, 20)
        form.setSpacing(12)
        self.count = text("", "pill")
        form.addWidget(row(text("Transfers", "section"), None, self.count))
        form.addWidget(
            text(
                "Select one or more local files. After a restart, choose the originals again. "
                "Resume folders and HTTPS downloads one at a time.",
                "muted",
                True,
            )
        )
        with self.pool._db() as db:
            upgrading = db.execute("PRAGMA user_version").fetchone()[0] < 3
        if upgrading:
            self.notice = text(
                "Starting a transfer upgrades the library. Borrow Space 0.4.0 cannot reopen it.",
                "notice",
                True,
            )
            form.addWidget(self.notice)
        self.add = button("Import files", self.local, "dark", "plus")
        self.download = button("Download", self.web)
        self.storage = button("Manage storage", self.manage)
        self.storage.setToolTip("Add a drive or computer, reconnect storage or change a limit")
        form.addWidget(row(self.add, self.download, None, self.storage))

        self.table = QTableWidget(0, 5)
        self.table.setAccessibleName("Paused transfers")
        self.table.setHorizontalHeaderLabels(["File", "Source", "Checked", "Remaining", "Total"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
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

        self.destination = QComboBox()
        self.destination.setAccessibleName("Resume destination")
        self.destination.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.destination.setMinimumContentsLength(18)
        self.destination.addItem("Automatic · use the current placement rule", None)
        for drive in getattr(parent, "drives", []):
            if drive.online:
                self.destination.addItem(short(drive.label, 54), drive.id)
                self.destination.setItemData(
                    self.destination.count() - 1, drive.label, Qt.ToolTipRole
                )
        self.target_row = row(text("Resume destination", "strong"), (self.destination, 1))
        form.addWidget(self.target_row)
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
        self.count.setText(f"{len(self.rows):,} unfinished")
        self.target_row.setVisible(bool(self.rows))
        if hasattr(self, "notice") and (self.rows or self.completed):
            self.notice.hide()
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
            self.table.setRowCount(len(self.rows))
            for index, record in enumerate(self.rows):
                labels = (
                    record.name,
                    "Folder" if record.folder else "HTTPS" if record.web else "Local",
                    amount(record.done),
                    amount(record.size - record.done),
                    amount(record.size),
                )
                for column, label in enumerate(labels):
                    self.table.setItem(index, column, QTableWidgetItem(label))
            if self.rows:
                self.table.selectRow(
                    next((i for i, r in enumerate(self.rows) if r.id == preferred), 0)
                )
        self.select()

    def selection(self):
        entries = self.table.selectionModel().selectedRows()
        return [self.rows[i] for i in sorted(x.row() for x in entries) if i < len(self.rows)]

    def selected(self):
        return next(iter(self.selection()), None)

    def select(self):
        records = self.selection()
        record = records[0] if records else None
        many = len(records) > 1
        mixed = many and any(r.web or r.folder for r in records)
        self.discard.setEnabled(bool(records) and not self.job)
        self.resume.setEnabled(bool(records) and not mixed and not self.job)
        self.resume.setText(f"Resume {len(records):,}" if many else "Resume")
        self.destination.setEnabled(
            self.resume.isEnabled() and any(r.done < r.size for r in records)
        )
        self.detail.setToolTip("")
        if many:
            self.detail.setText(
                "Choose local files only to resume several at once."
                if mixed
                else f"{len(records):,} files selected · {amount(sum(r.reserved for r in records))} reserved\n"
                "Choose the matching originals together."
            )
        elif record and record.locations:
            labels = " · ".join(record.locations)
            self.detail.setToolTip("\n".join(record.locations))
            self.detail.setText(
                f"{amount(record.reserved)} reserved · {short(labels, 52)}\n"
                "Keep these locations connected. Only new parts use the destination above."
            )
        elif record:
            self.detail.setText("Queued. Resume to start copying, or discard this transfer.")
        else:
            self.detail.setText("Paused transfers appear here. Completed files appear in Files.")

    def manage(self):
        self.manage_storage = True
        self.accept()

    def local(self, record=None):
        if record:
            path, _ = QFileDialog.getOpenFileName(
                self, "Choose the original file", "", "", options=QFileDialog.DontResolveSymlinks
            )
            if path:
                self.start(Path(path), record)
        else:
            self.pick_files()

    def pick_files(self, records=None):
        label = (
            "Choose the matching original files"
            if records
            else "Import files with pause and resume"
        )
        paths, _ = QFileDialog.getOpenFileNames(
            self, label, "", "", options=QFileDialog.DontResolveSymlinks
        )
        if not paths:
            return
        if not records and len(paths) == 1:
            self.start(Path(paths[0]))
            return
        try:
            files = jobs.match_files(records, paths) if records else [Path(p) for p in paths]
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        batch = _Batch(len(files))
        destination = self.destination.currentData() if records else None

        def action(tick):
            identifiers = (
                [r.id for r in records]
                if records
                else jobs.queue_files(
                    self.pool, files, lambda n, t: tick(n, t, stage="Checking files")
                )
            )
            for i, (ident, path) in enumerate(zip(identifiers, files, strict=True)):
                batch.current = ident

                def report(done, total, index=i):
                    tick(
                        done,
                        total,
                        prefix=f"File {index + 1:,} of {len(files):,}",
                        previous=records[index].done if records else 0,
                    )

                item = jobs.resume(self.pool, ident, path, report, destination=destination)
                batch.finished += 1
                batch.last = item.id
            return item

        self.work(action, batch=batch)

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
        records = self.selection()
        if len(records) > 1:
            self.pick_files(records)
        elif records:
            record = records[0]
            if record.folder:
                folder = QFileDialog.getExistingDirectory(
                    self,
                    "Choose the original folder",
                    "",
                    QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
                )
                if folder:
                    self.start(Path(folder), record)
            else:
                (self.web if record.web else self.local)(record)

    def remove(self):
        records = self.selection()
        if not records:
            return
        what = records[0].name if len(records) == 1 else f"all {len(records):,} selected transfers"
        if confirm(
            self,
            "Discard unfinished transfers?",
            f"Discard saved progress for {what}? "
            "Originals stay in place. You’ll need to start over. "
            "Reconnect offline locations later to finish cleanup.",
        ):
            self.work(
                lambda tick: jobs.discard_many(self.pool, [r.id for r in records]), discard=True
            )

    def start(self, source, record=None, *, name=None):
        destination = self.destination.currentData()

        def action(tick):
            if record:
                return jobs.resume(
                    self.pool,
                    record.id,
                    source,
                    tick,
                    destination=destination,
                    progress=lambda stage, done, total: tick(done, total, stage=stage),
                )
            if name is not None:
                return jobs.start_download(self.pool, source, name, tick)
            return jobs.start_file(self.pool, source, tick)

        self.work(action, record=record, web=name is not None)

    def work(self, action, *, record=None, web=False, discard=False, batch=None):
        if self.job:
            return
        self.preferred = record.id if record else None
        self.batch = batch
        previous_bytes = record.done if record else 0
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
            def tick(done, total, *, prefix="", previous=previous_bytes, stage=""):
                if cancel():
                    raise Halt
                report((done, total, prefix, previous, stage))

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
                done, total, prefix, previous, stage = step
                if stage == "Reading files":
                    detail = f"{stage} · {amount(done)} of {amount(total)}"
                elif stage:
                    detail = f"{stage} · {done:,}" + (f" of {total:,}" if total else "")
                else:
                    phase = "Checking saved blocks" if previous and done <= previous else "Saving"
                    detail = f"{phase} · {amount(done)} of {amount(total)}"
                self.note.setText(f"{prefix} · {detail}" if prefix else detail)
                self.bar.setRange(0, 1000 if total else 0)
                if total:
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
        if self.batch and self.batch.current:
            self.preferred = self.batch.current
            self.completed = self.batch.last or self.completed
        if isinstance(error, Halt) and self.batch and not self.batch.current:
            message = "Stopped before queueing. Select the files again to start."
        elif isinstance(error, Halt):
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
                "Progress discarded. Reconnect unavailable drives and retry cleanup in Storage."
            )
        else:
            self.completed = worker.result.id
            message = "Saved to Files. Create a fresh recovery kit after your transfers finish."
        if self.batch and self.batch.current:
            message = f"{self.batch.finished:,} of {self.batch.total:,} saved. " + message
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
            status = (
                "Files saved. Return to Transfers for unfinished items."
                if form.rows
                else "Transfer complete. Back up the updated library."
            )
            parent.refresh(status, select_id=form.completed)
        else:
            parent.refresh()
    finally:
        form.deleteLater()
