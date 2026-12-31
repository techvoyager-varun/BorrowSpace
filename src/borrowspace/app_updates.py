"""Background release checks and user-initiated desktop updates."""

import stat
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
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
)

from . import __version__
from .widgets import amount, box, button, row, text
from .window import Worker

DAY = 86_400
INSTALL_GUIDE = "https://github.com/techvoyager-varun/BorrowSpace/blob/main/docs/INSTALL.md#upgrade"


def _preferences(path):
    # A missing file is the original default. A damaged or unreadable
    # preference might be an opt-out, so do not start network requests.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "notify", 0
    except OSError:
        return "off", 0
    if stat.S_ISREG(info.st_mode) and info.st_size <= 24:
        try:
            mode, stamp = path.read_text(encoding="ascii").split()
            if mode == "daily" and stamp.isdecimal():
                # Versions 0.6.0–0.6.1 recorded the last check, not a download.
                return "download", 0
            if mode in ("download", "notify", "off") and stamp.isdecimal():
                return mode, int(stamp)
        except (OSError, ValueError):
            pass
    return "off", 0


def _packaged():
    return getattr(sys, "frozen", False)


def _portable():
    if sys.platform == "win32" and _packaged():
        from .windows_update import installed

        return not installed()
    return False


class Updates(QObject):
    changed = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.path = window.db.path.with_name("update-check")
        mode, self.last_download = _preferences(self.path)
        self.automatic = mode != "off"
        self.auto_download = mode == "download"
        self.message = "Check for a stable version when you’re ready."
        self.job = self.release = self.work = None
        self.progress = 0
        self.installing = self.closing = self.pending_install = False
        self.dismissed = None
        self.blocked = False
        self.daily = QTimer(self)
        self.daily.setInterval(DAY * 1000)
        self.daily.timeout.connect(self.due)
        self.poll = QTimer(self)
        self.poll.setInterval(150)
        self.poll.timeout.connect(self.tick)
        self.changed.connect(self._badge)

    def start(self):
        if not self.daily.isActive():
            self.daily.start()
            self.due()

    def due(self):
        # Always check on a normal launch, even after a same-day release.
        # Only automatic package downloads share a daily limit across launches.
        deferred = self.automatic and self.window.busy
        self.daily.setInterval(60_000 if deferred else DAY * 1000)
        if self.automatic and not deferred:
            self.check()

    def save(self, mode, timestamp):
        target = QSaveFile(str(self.path))
        data = f"{mode} {timestamp}\n".encode("ascii")
        if (
            self.path.is_symlink()
            or not target.open(QIODevice.WriteOnly)
            or target.write(data) != len(data)
            or not target.commit()
        ):
            self.message = "Could not save the update setting. Check your app data folder."
            self.changed.emit()
            return False
        self.automatic = mode != "off"
        self.auto_download = mode == "download"
        self.last_download = timestamp
        return True

    def set_automatic(self, enabled):
        if self.save("notify" if enabled else "off", self.last_download):
            if enabled:
                self.due()
            elif self.job and not self.installing:
                self.cancel()
        self.changed.emit()

    def set_downloads(self, enabled):
        if self.automatic and self.save("download" if enabled else "notify", self.last_download):
            if enabled:
                self._maybe_download()
            elif self.job and self.release and not self.pending_install and not self.installing:
                self.cancel()
        self.changed.emit()

    def _maybe_download(self):
        if (
            self.auto_download
            and self.release
            and not self.work
            and not self.job
            and not self.closing
            and _packaged()
            and time.time() - self.last_download >= DAY
            and self.save("download", int(time.time()))
        ):
            self.download()

    def _badge(self):
        self.window.guide_button.setText("Guide •" if self.release else "Guide")
        self.window.guide_button.setToolTip("App update available" if self.release else "")

    def run(self, task, message):
        self.job = Worker(task)
        self.message = message
        self.progress = 0
        self.blocked = False
        self.job.finished.connect(self.done)
        self.job.start()
        self.poll.start()
        self.changed.emit()

    def check(self):
        if self.job or self.work or self.closing or self.installing:
            return
        self.release = None

        def check_release(cancel, report):
            from .release_check import latest

            return latest(cancel)

        self.run(check_release, "Checking GitHub for a signed release…")

    def download(self):
        if self.job or not self.release or self.work or self.closing:
            return
        release = self.release

        def fetch(cancel, report):
            from .release_check import download

            return download(release, cancel, report)

        self.run(fetch, f"Downloading {release.version} · {amount(release.size)}")

    def tick(self):
        if self.job and (value := self.job.take_progress()) is not None:
            self.progress = int(100 * value / self.release.size)
            self.changed.emit()

    def cancel(self):
        self.pending_install = False
        if self.job and not self.installing:
            self.job.stop.set()

    def done(self):
        self.poll.stop()
        job, self.job = self.job, None
        job.deleteLater()
        installing, self.installing = self.installing, False
        requested, self.pending_install = self.pending_install, False
        if installing:
            self.window.base.setEnabled(True)
        if job.stop.is_set():
            if self.release and job.result:
                with suppress(OSError):
                    job.result.cleanup()
            self.message = "Update cancelled."
        elif job.error:
            if installing:
                self.discard_download()
                self.message = "Couldn’t install this update. Check again or use the install guide."
            elif isinstance(job.error, ValueError):
                self.release = None
                self.message = "Couldn’t verify this release. The update was stopped."
            else:
                self.message = (
                    "Update unavailable. Check the connection and free space, then retry."
                )
            if (requested or installing) and not isinstance(
                QApplication.activeModalWidget(), UpdateDialog
            ):
                self.window.warn(self.message)
        elif installing:
            self.finish_install(job.result)
            return
        elif not self.release:
            self.release = job.result
            if not self.release:
                self.message = "No newer stable version is available."
            else:
                self.message = (
                    f"Version {self.release.version} is available · {amount(self.release.size)}"
                )
                self._maybe_download()
        else:
            self.work = job.result
            self.message = f"Version {self.release.version} verified. Ready to install."
            if requested:
                self.install()
                return
        self.changed.emit()
        if self.closing:
            # Do not route a deferred close through Window.closeEvent if a
            # different task has started. That event also pauses transfers.
            self.closing = False
            self.window.base.setEnabled(True)
            if (
                self.window.busy
                or getattr(self.window, "background_sharing", None) is not None
                or QApplication.activeModalWidget() is not None
                or not self.window.close()
            ):
                self.daily.start()

    def discard_download(self):
        work, self.work = self.work, None
        self.release = None
        self._badge()
        if work:
            with suppress(OSError):
                work.cleanup()

    def request_close(self):
        if self.installing:
            return False
        self.daily.stop()
        if not self.job:
            self.discard_download()
            return True
        self.closing = True
        self.window.base.setEnabled(False)
        self.cancel()
        return False

    def _ready(self):
        active = QApplication.activeModalWidget()
        if (
            self.window.busy
            or getattr(self.window, "background_sharing", None) is not None
            or any(
                getattr(panel, "mount", None) is not None
                or getattr(panel, "bridge", None) is not None
                for panel in self.window.findChildren(QDialog)
            )
            or (
                active is not None
                and not (isinstance(active, UpdateDialog) and active.control is self)
            )
        ):
            self.blocked = True
            self.message = "Finish transfers, unmount drives and stop sharing before updating."
            self.changed.emit()
            return False
        return not self.job and not self.closing and not self.installing

    def update_now(self):
        if not self.release or not self._ready():
            return
        if not _packaged():
            QDesktopServices.openUrl(QUrl(INSTALL_GUIDE))
        elif self.work:
            self.install()
        else:
            self.pending_install = True
            self.download()

    def install(self):
        # Consent applies only to this download. Recheck after the network
        # wait, since a transfer or a mounted drive may have started meanwhile.
        if not self.work or not self._ready():
            return
        self.installing = True
        self.window.base.setEnabled(False)
        release = self.release
        path = Path(self.work.name) / release.filename

        def apply(cancel, report):
            from .update_install import install

            return install(release, path)

        self.run(apply, "Installing the verified update…")

    def finish_install(self, path):
        dialog = QApplication.activeModalWidget()
        if sys.platform == "win32":
            from .windows_update import launch

            if not launch(path):
                self.message = f"Couldn’t open Setup. Close Borrow Space and open {path}."
                self.changed.emit()
                self.window.warn(self.message)
                return
        else:
            QMessageBox.information(
                dialog or self.window,
                "Update installed",
                f"Reopen Borrow Space to use {self.release.version}.\n\nPrevious app saved in {path.parent}.",
            )
        if isinstance(dialog, UpdateDialog) and dialog.control is self:
            dialog.accept()
        self.window.close()

    def show(self):
        dialog = UpdateDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()


def _action_label():
    if not _packaged():
        return "Install guide"
    return "Open Setup" if _portable() else "Update now"


def _install_note():
    if not _packaged():
        return "Follow the manual steps to update a source checkout."
    if _portable():
        return "Setup installs a separate copy. To stay portable, download the ZIP."
    return "Borrow Space will close to install. Reopen it when installation finishes."


class UpdateBanner(QFrame):
    """Stay visible across pages without stealing focus from startup or an active transfer."""

    def __init__(self, controller):
        super().__init__(controller.window)
        self.control = controller
        self.setObjectName("updateBanner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 10, 22, 10)
        layout.setSpacing(10)
        copy, lines = box(gap=2)
        self.title = text("", "strong", True)
        self.detail = text("", "muted", True)
        lines.addWidget(self.title)
        lines.addWidget(self.detail)
        layout.addWidget(copy, 1)
        self.later = button("Later", self.dismiss, "ghost")
        self.go = button("", self.action, "dark")
        layout.addWidget(self.later)
        layout.addWidget(self.go)
        controller.changed.connect(self.refresh)
        self.refresh()

    def dismiss(self):
        state = self.control
        if state.release:
            state.dismissed = state.release.version
        self.hide()

    def action(self):
        if self.control.job:
            self.control.cancel()
        else:
            self.control.update_now()

    def refresh(self):
        state = self.control
        release = state.release
        if not release or state.dismissed == release.version:
            self.hide()
            return
        if state.job:
            self.title.setText(state.message)
            self.detail.setText(
                "Keep the app open." if state.installing else f"{state.progress}% downloaded"
            )
            self.go.setText("Installing…" if state.installing else "Cancel")
        else:
            self.title.setText(
                f"Borrow Space {release.version} is available  ·  {amount(release.size)}"
            )
            self.detail.setText(state.message if state.blocked else _install_note())
            self.go.setText(_action_label())
        self.go.setEnabled(not state.installing)
        self.later.setVisible(not state.job)
        self.show()


class UpdateDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.window)
        self.control = controller
        self.setWindowTitle("App updates · Borrow Space")
        self.resize(540, 376)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        layout.addWidget(text(f"Borrow Space {__version__}", "section"))
        layout.addWidget(
            text(
                "Checks run at launch and daily while the app is open. GitHub sees your IP "
                "address and update requests. Your library, filenames and keys stay here.",
                "muted",
                True,
            )
        )
        self.auto = QCheckBox("Check for updates automatically")
        self.auto.clicked.connect(controller.set_automatic)
        layout.addWidget(self.auto)
        self.downloads = QCheckBox("Download verified updates automatically")
        self.downloads.clicked.connect(controller.set_downloads)
        layout.addWidget(self.downloads)
        layout.addWidget(text(_install_note(), "muted", True))
        layout.addStretch()
        self.status = text("", "strong", True)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        self.close_button = button("Close", self.reject)
        self.go = button("", self.action, "dark")
        self.go.setAutoDefault(False)
        layout.addWidget(row(self.close_button, None, self.go))
        controller.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        state = self.control
        self.status.setText(state.message)
        self.auto.setChecked(state.automatic)
        self.auto.setEnabled(not state.installing)
        self.downloads.setChecked(state.auto_download)
        self.downloads.setEnabled(state.automatic and not state.installing and _packaged())
        self.close_button.setEnabled(not state.installing)
        self.bar.setVisible(bool(state.job and state.release and not state.installing))
        self.bar.setValue(state.progress)
        self.go.setEnabled(not state.installing)
        if state.job:
            label = "Installing…" if state.installing else "Cancel"
        elif state.release:
            label = _action_label()
        else:
            label = "Check now"
        self.go.setText(label)

    def action(self):
        state = self.control
        if state.job:
            state.cancel()
        elif state.release:
            state.update_now()
        else:
            state.check()

    def reject(self):
        if not self.control.installing:
            if self.control.pending_install:
                self.control.cancel()
            super().reject()
