"""Opt-in stable mount location and relaunch. Credentials stay with the host UI."""

import sqlite3
from contextlib import closing

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QVBoxLayout

from ..widgets import button, row, text
from .mount import client_notice, mount_location, native_client


def _mode(db):
    row = db.execute("SELECT mode FROM mount_settings WHERE id=1").fetchone()
    mode = row[0] if row and row[0] in ("auto", "fixed") else ""
    # An earlier opt-in to a private filesystem worker is not an opt-in
    # to a writable local WebDAV address. Show the new notice first.
    if mode == "auto" and native_client():
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_mount_consent'"
        ).fetchone()
        if not exists or not db.execute("SELECT 1 FROM native_mount_consent WHERE id=1").fetchone():
            return "fixed"
    return mode


def reopening(database):
    """A new profile, a pre-0.6 library or an unreadable preference never mounts."""
    try:
        if database.is_file() and not database.is_symlink():
            with closing(
                sqlite3.connect(database.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.2)
            ) as db:
                return _mode(db) == "auto"
    except (OSError, sqlite3.Error):
        pass
    return False


def reopen_at_startup(window):
    """Open the normal, visible dialog. Never run a separate unattended service."""
    if not reopening(window.db.path.with_name("pool.sqlite")):
        return

    def show():
        if (
            window.isVisible()
            and not window.busy
            and not window.demo
            and QApplication.activeModalWidget() is None
        ):
            window.virtual_drive()

    QTimer.singleShot(0, window, show)


def save_mode(pool, mode):
    if mode not in ("auto", "fixed", ""):
        raise ValueError("Choose a supported mount setting.")
    # Preferences are local to the active library. Never restore them from a kit.
    with pool._db() as db, db:
        db.execute("DELETE FROM mount_settings")
        db.execute(
            "CREATE TABLE IF NOT EXISTS native_mount_consent(id INTEGER PRIMARY KEY CHECK(id=1))"
        )
        db.execute("DELETE FROM native_mount_consent")
        if mode == "auto" and native_client():
            db.execute("INSERT INTO native_mount_consent VALUES(1)")
        if mode:
            db.execute("INSERT INTO mount_settings VALUES(1,?)", (mode,))


class MountSettings(QDialog):
    def __init__(self, panel, mode):
        super().__init__(panel)
        self.setWindowTitle("Mount settings")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(13)
        layout.addWidget(text("Keep a familiar location", "section"))
        self.fixed = QCheckBox("Use the same location every time I mount this drive")
        self.fixed.setChecked(bool(mode))
        layout.addWidget(self.fixed)
        path = text(str(mount_location(panel.pool.path)), "muted", True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(path)
        if notice := client_notice():
            layout.addWidget(text(notice, "body", True))
        self.auto = QCheckBox("Mount when I open Borrow Space or Virtual drive")
        self.auto.setChecked(mode == "auto")
        self.auto.setEnabled(self.fixed.isChecked())
        layout.addWidget(self.auto)
        layout.addWidget(
            text(
                "Launch Borrow Space to make the drive available. The app waits for all storage. "
                "You still unlock trusted computers yourself. Keep the app running while mounted.",
                "body",
                True,
            )
        )
        layout.addWidget(
            text(
                "Apps can change or delete files. Creating the first folder upgrades the "
                "library to format 4, which 0.5.0 cannot reopen. Back up your files and map first.",
                "body",
                True,
            )
        )
        layout.addWidget(
            row(None, button("Cancel", self.reject), button("Save settings", self.accept, "dark"))
        )
        self.fixed.toggled.connect(self.update_options)

    def update_options(self, enabled):
        self.auto.setEnabled(enabled)
        if not enabled:
            self.auto.setChecked(False)


class Remount:
    def __init__(self, panel):
        self.panel = panel
        with panel.pool._db() as db:
            self.mode = _mode(db)
        self.pending = self.mode == "auto"

    def configure(self):
        panel = self.panel
        settings = MountSettings(panel, self.mode)
        if settings.exec() != QDialog.Accepted:
            return
        mode = (
            "auto" if settings.auto.isChecked() else "fixed" if settings.fixed.isChecked() else ""
        )

        def saved(_):
            self.mode = mode
            self.pending = False
            panel.note.setText(
                {
                    "auto": "Automatic mount enabled for next time. Choose Mount drive to start now.",
                    "fixed": "The next mount will use the saved location.",
                    "": "Each mount will use a temporary location.",
                }[mode]
            )

        panel.work("Saving mount settings", lambda tick: save_mode(panel.pool, mode), saved)

    def ready(self):
        panel = self.panel
        if (
            not self.pending
            or panel.pool.kit_error
            or not panel.drives
            or any(not d.online for d in panel.drives)
            or panel.mount
            or panel.bridge
            or panel.job
            or not panel.isVisible()
            or QApplication.activeModalWidget() not in (None, panel)
        ):
            return
        self.pending = False
        panel.mount_drive(automatic=True)
