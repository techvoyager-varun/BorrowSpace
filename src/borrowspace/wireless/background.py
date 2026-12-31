"""A visible, revocable host session, scoped to this application process."""

from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget

from .. import APP_NAME
from ..widgets import amount, button, row, text


class _Status(QWidget):
    """Keep an independent, minimizable window when no tray is available."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.setWindowIcon(session.window.windowIcon())
        self.setWindowTitle(f"{APP_NAME} · Sharing")
        self.setStyleSheet(session.window.styleSheet())
        self.setMinimumWidth(360)
        form = QVBoxLayout(self)
        form.setContentsMargins(20, 16, 20, 16)
        form.setSpacing(12)
        form.addWidget(text("Sharing storage", "section"))
        self.status = text("", "strong", True)
        form.addWidget(self.status)
        form.addWidget(
            text("Minimize to keep sharing. Closing this window ends access.", "muted", True)
        )
        form.addWidget(
            row(
                button("Manage", session.manage), None, button("Stop sharing", session.stop, "dark")
            )
        )
        self.resize(410, 195)

    def closeEvent(self, event):
        self.session.stop()
        event.accept()


class Background(QObject):
    """Take ownership of a single running host until stopped or handed back."""

    def __init__(self, panel):
        window = panel.parent()
        super().__init__(window)
        self.window = window
        self.host = panel.host
        self.approved = panel.approved
        self.folder = panel.host_folder.text()
        self.tray = self.menu = self.status = None
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.update)
        self.timer.start()
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        window.destroyed.connect(self.shutdown)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(window.windowIcon(), self)
            self.menu = QMenu(window)
            self.label = self.menu.addAction("Sharing storage")
            self.label.setEnabled(False)
            self.menu.addSeparator()
            self.menu.addAction("Show Borrow Space", self.show_window)
            self.menu.addAction("Manage sharing", self.manage)
            self.menu.addSeparator()
            self.menu.addAction("Stop sharing", self.stop)
            self.menu.addAction("Stop sharing and quit", self.quit)
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self.activated)
            self.tray.show()
        window.background_sharing = self
        panel.host = None
        self.update()

    def show_window(self):
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        target = QApplication.activeModalWidget() or self.window
        target.raise_()
        target.activateWindow()

    def activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    def manage(self):
        self.show_window()
        if self.host and not self.window.busy and not QApplication.activeModalWidget():
            self.window.wireless()

    def update(self):
        if not self.host:
            return
        if self.host.status not in ("Waiting", "Connected", "Reconnecting"):
            self.stop()
            return
        label = f"{self.host.status} · {amount(self.host.used)} in use"
        if self.host.pending and not self.approved:
            label = "Pairing request · Open Manage sharing"
        if self.tray and (not self.tray.isVisible() or not QSystemTrayIcon.isSystemTrayAvailable()):
            self.tray.hide()
            self.tray = None
        if self.tray:
            self.tray.setToolTip(f"{APP_NAME} · Sharing\n{label}")
            self.label.setText(label)
        else:
            if self.status is None:
                self.status = _Status(self)
                self.status.show()
            self.status.status.setText(label)

    def release(self):
        self.timer.stop()
        if self.tray:
            self.tray.hide()
        if self.menu:
            self.menu.deleteLater()
        if self.status:
            self.status.hide()
            self.status.deleteLater()
            self.status = None
        self.host = None
        self.window.background_sharing = None
        self.deleteLater()

    def resume(self, panel):
        panel.host_folder.setText(self.folder)
        panel.host_started(self.host)
        panel.approved = self.approved
        self.release()

    @Slot()
    def shutdown(self):
        # No UI work when the application itself is exiting.
        self.timer.stop()
        if self.host:
            self.host.close()
            self.host = None
        if self.status:
            self.status.hide()
            self.status.deleteLater()
            self.status = None

    def stop(self):
        if self.host:
            self.host.close()
            self.show_window()
            self.release()

    def quit(self):
        self.stop()
        if not self.window.busy and not QApplication.activeModalWidget():
            self.window.close()


def hide_while_sharing(window):
    session = getattr(window, "background_sharing", None)
    if not session or not session.host:
        return False
    session.update()
    if not session.host:
        return False
    window.hide()
    return True
