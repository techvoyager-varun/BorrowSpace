"""Desktop update controls. Checking and automatic downloads start disabled."""

import sys
import time
from contextlib import suppress
from pathlib import Path

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
)

from . import __version__
from .widgets import amount, button, row, text
from .window import Worker

DAY = 86_400


class Updates(QObject):
    changed = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.path = window.db.path.with_name("update-check")
        self.automatic = False
        self.last = 0
        try:
            if (
                self.path.is_file()
                and not self.path.is_symlink()
                and self.path.stat().st_size <= 24
            ):
                mode, timestamp = self.path.read_text(encoding="ascii").split()
                self.last = int(timestamp)
                self.automatic = mode == "daily" and self.last >= 0
        except (OSError, ValueError):
            pass
        self.message = "Check for a stable version when you’re ready."
        self.job = self.release = self.work = None
        self.progress = 0
        self.installing = self.closing = False
        self.daily = QTimer(self)
        self.daily.setInterval(60 * 60 * 1000)
        self.daily.timeout.connect(self.due)
        self.poll = QTimer(self)
        self.poll.setInterval(150)
        self.poll.timeout.connect(self.tick)

    def start(self):
        self.daily.start()
        self.due()

    def due(self):
        if self.automatic and not self.job and not self.work and not self.window.busy:
            if not 0 <= time.time() - self.last < DAY:
                self.check()

    def save(self, enabled, timestamp):
        target = QSaveFile(str(self.path))
        data = f"{'daily' if enabled else 'off'} {timestamp}\n".encode("ascii")
        if (
            self.path.is_symlink()
            or not target.open(QIODevice.WriteOnly)
            or target.write(data) != len(data)
            or not target.commit()
        ):
            self.message = "Could not save the update setting. Check your app data folder."
            self.changed.emit()
            return False
        self.automatic, self.last = enabled, timestamp
        return True

    def set_automatic(self, enabled):
        if self.save(enabled, self.last):
            if enabled:
                self.due()
            elif self.job and not self.installing:
                self.job.stop.set()
        self.changed.emit()

    def run(self, task, message):
        self.job = Worker(task)
        self.message = message
        self.progress = 0
        self.job.finished.connect(self.done)
        self.job.start()
        self.poll.start()
        self.changed.emit()

    def check(self):
        if self.job or self.work:
            return
        if self.automatic and not self.save(True, int(time.time())):
            return
        self.release = None

        def check_release(cancel, report):
            from .release_check import latest

            return latest()

        self.run(check_release, "Checking GitHub for a signed release…")

    def download(self):
        if self.job or not self.release or self.work:
            return

        def fetch(cancel, report):
            from .release_check import download

            return download(self.release, cancel, report)

        self.run(fetch, f"Downloading {self.release.version} · {amount(self.release.size)}")

    def tick(self):
        if self.job and (value := self.job.take_progress()) is not None:
            self.progress = int(100 * value / self.release.size)
            self.changed.emit()

    def done(self):
        self.poll.stop()
        job, self.job = self.job, None
        job.deleteLater()
        installing, self.installing = self.installing, False
        if job.stop.is_set():
            if self.release and job.result:
                with suppress(OSError):
                    job.result.cleanup()
            self.message = "Update cancelled."
        elif job.error:
            if installing:
                self.discard_download()
                self.message = (
                    "Couldn’t install this update. Check again to download a fresh copy "
                    "or follow the manual installation guide."
                )
            elif isinstance(job.error, ValueError):
                self.release = None
                self.message = "Couldn’t verify this release. The update was stopped."
            else:
                self.message = (
                    "Update unavailable. Check the connection and free space, then retry."
                )
        elif installing:
            self.finish_install(job.result)
            return
        elif not self.release:
            self.release = job.result
            if not self.release:
                self.message = "No newer stable version is available."
            elif self.automatic:
                self.download()
                return
            else:
                self.message = (
                    f"Version {self.release.version} is available · {amount(self.release.size)}"
                )
        else:
            self.work = job.result
            self.message = f"Version {self.release.version} verified. Ready to install."
            self.window.guide_button.setText("Guide •")
            self.window.guide_button.setToolTip("App update ready")
        self.changed.emit()
        if self.closing:
            self.window.close()

    def discard_download(self):
        work, self.work = self.work, None
        self.release = None
        self.window.guide_button.setText("Guide")
        self.window.guide_button.setToolTip("")
        if work:
            # The OS may have removed or temporarily locked the staged package.
            with suppress(OSError):
                work.cleanup()

    def request_close(self):
        if not self.job:
            self.discard_download()
            return True
        if not self.installing:
            self.closing = True
            self.job.stop.set()
        return False

    def install(self, dialog):
        if (
            self.job
            or not self.work
            or self.window.busy
            or getattr(self.window, "background_sharing", None)
            or QApplication.activeModalWidget() != dialog
        ):
            self.message = "Stop transfers and background sharing before installing."
            self.changed.emit()
            return
        action = (
            "Open the Windows Setup program. Portable users will get a separate installation."
            if sys.platform == "win32"
            else "Replace the running app. The previous version stays in a folder next to it."
        )
        if (
            QMessageBox.question(
                dialog,
                "Install verified update?",
                f"{action}\n\nBorrow Space will close. Back up your library and files first. Continue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        self.installing = True
        self.dialog = dialog

        def apply(cancel, report):
            from .update_install import install

            return install(self.release, Path(self.work.name) / self.release.filename)

        self.run(apply, "Installing the verified update…")

    def finish_install(self, path):
        if sys.platform == "win32":
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self.message = f"Couldn’t open Setup. Close Borrow Space and open {path}."
                self.changed.emit()
                return
        else:
            QMessageBox.information(
                self.dialog,
                "Update installed",
                f"Open Borrow Space again to use {self.release.version}.\n\nPrevious app saved in {path.parent}.",
            )
        self.dialog.accept()
        self.window.close()

    def show(self):
        dialog = UpdateDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()


class UpdateDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.window)
        self.control = controller
        self.setWindowTitle("App updates · Borrow Space")
        self.resize(540, 342)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        layout.addWidget(text(f"Borrow Space {__version__}", "section"))
        layout.addWidget(
            text(
                "Updates contact GitHub over HTTPS. GitHub sees your IP address and package request. "
                "Your library, filenames and keys stay here.",
                "muted",
                True,
            )
        )
        self.auto = QCheckBox("Check daily and download verified updates automatically")
        self.auto.clicked.connect(controller.set_automatic)
        layout.addWidget(self.auto)
        layout.addWidget(
            text(
                "Installation always asks first. Closing the app discards pending downloads. "
                "Look for a dot beside Guide when an update is ready.",
                "muted",
                True,
            )
        )
        layout.addStretch()
        self.status = text("", "strong", True)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        self.close_button = button("Close", self.reject)
        self.go = button("", self.action, "dark")
        layout.addWidget(row(self.close_button, None, self.go))
        controller.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        state = self.control
        self.status.setText(state.message)
        self.auto.setChecked(state.automatic)
        self.auto.setEnabled(not state.installing)
        self.close_button.setEnabled(not state.installing)
        self.bar.setVisible(bool(state.job and state.release and not state.installing))
        self.bar.setValue(state.progress)
        self.go.setEnabled(not state.installing)
        if state.job:
            label = "Installing…" if state.installing else "Cancel"
        elif state.work:
            label = "Install update" if getattr(sys, "frozen", False) else "Open install guide"
        elif state.release:
            label = "Download update"
        else:
            label = "Check now"
        self.go.setText(label)

    def action(self):
        state = self.control
        if state.job:
            if not state.installing:
                state.job.stop.set()
        elif state.work:
            if getattr(sys, "frozen", False):
                state.install(self)
            else:
                QDesktopServices.openUrl(
                    QUrl(
                        "https://github.com/techvoyager-varun/BorrowSpace/blob/main/docs/INSTALL.md"
                    )
                )
        elif state.release:
            state.download()
        else:
            state.check()

    def reject(self):
        if not self.control.installing:
            super().reject()
