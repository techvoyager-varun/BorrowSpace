"""Shared desktop chooser for Virtual drive and Wireless."""

import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QVBoxLayout,
)

from . import viewers
from .pool.mount import _DRIVER
from .widgets import button, row, text


@dataclass(frozen=True)
class Choice:
    viewer: viewers.Viewer
    remember: bool | None = None

    def open(self, panel, bridge, mount):
        try:
            viewers.launch(self.viewer, bridge, mount)
        except Exception:
            # A platform exception can include the private URL or the mount path.
            panel.parent().warn(
                "Could not open the file in that app. Check the app is installed and "
                "accepts read-only files, then try Open with again."
            )
            return False
        if self.remember is not None:
            try:
                viewers.remember(
                    panel.parent().db,
                    Path(bridge.name).suffix.lower(),
                    self.viewer if self.remember else None,
                )
            except (OSError, sqlite3.Error):
                panel.parent().warn("The file opened, but the app preference could not be saved.")
        return True


def _driver_detected():
    """A hint for the chooser. Startup is the final test of driver availability."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\WinFsp",
                0,
                winreg.KEY_READ | winreg.KEY_WOW64_32KEY,
            ):
                return True
        except OSError:
            return False
    if sys.platform == "darwin":
        return Path("/Library/Filesystems/macfuse.fs").exists()
    return Path("/dev/fuse").exists()


class AppPicker(QDialog):
    def __init__(self, panel, name, choices, driver):
        super().__init__(panel)
        self.setWindowTitle("Open with")
        self.setObjectName("viewerPicker")
        self.setStyleSheet("""
            QDialog#viewerPicker {background:#f6f6f2;}
            QDialog#viewerPicker QListWidget {background:#fff; border:1px solid #d7d9d4;
                border-radius:9px;padding:4px;outline:none;}
            QDialog#viewerPicker QListWidget::item {padding:9px 10px;border-radius:5px;color:#20221f;}
            QDialog#viewerPicker QListWidget::item:hover {background:#eeefeb;}
            QDialog#viewerPicker QListWidget::item:selected {background:#ffe5d7;color:#20221f;}
        """)
        self.resize(498, 450)
        self.preferred = choices.preferred
        self.suffix = Path(name).suffix.lower()
        self.driver = driver
        self.choice = None
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(11)
        box.addWidget(row(text("Open with", "section"), None, text("Read only", "pill")))
        title = text(self.fontMetrics().elidedText(name, Qt.ElideMiddle, 430), "strong")
        title.setAccessibleName(name)
        box.addWidget(title)
        self.list = QListWidget()
        self.list.setAccessibleName("Installed apps")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setMinimumHeight(112)
        box.addWidget(self.list, 1)
        self.hint = text("", "muted", True)
        box.addWidget(self.hint)
        verb = "Always use" if self.suffix in viewers.AUTO_TYPES else "Suggest"
        self.always = QCheckBox(
            verb + " this app for " + self.suffix[:24].replace("&", "&&") + " in Borrow Space"
        )
        self.always.setVisible(bool(self.suffix))
        box.addWidget(self.always)
        self.browse = button("Choose another app…", self.browse_app, "mini")
        cancel = button("Cancel", self.reject)
        self.open = button("Open", self.accept, "dark", "open")
        for action in (self.browse, cancel):
            action.setAutoDefault(False)
        self.open.setDefault(True)
        box.addWidget(row(self.browse, None, cancel, self.open, gap=6))
        for app in sorted(
            choices.apps,
            key=lambda item: (
                item != self.preferred,
                not driver and not item.streams,
                item != choices.default,
            ),
        ):
            tag = (
                "Saved"
                if app == self.preferred
                else "System default"
                if app == choices.default
                else ""
            )
            self.add_app(app, tag)
        self.list.currentItemChanged.connect(self.changed)
        self.list.itemDoubleClicked.connect(self.accept)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self.changed()

    def add_app(self, app, tag=""):
        details = [tag] if tag else []
        if app.streams:
            details.append("Direct stream")
        item = QListWidgetItem("   ·   ".join([app.label, *details]))
        item.setData(Qt.UserRole, app)
        self.list.addItem(item)

    def changed(self):
        item = self.list.currentItem()
        self.open.setEnabled(bool(item))
        self.always.setEnabled(bool(item and self.suffix))
        if not item:
            self.hint.setText(
                "No matching apps found. Choose a trusted viewer installed on this computer."
            )
            return
        app = item.data(Qt.UserRole)
        self.always.setChecked(app == self.preferred)
        if app.streams:
            hint = (
                "The player receives a temporary local link. Other programs on this computer "
                "may see it. Close access when finished."
            )
        elif not self.driver:
            hint = (
                f"Install and enable {_DRIVER} to open this read-only file. No full copy is made."
            )
        elif self.suffix in viewers._ARCHIVES:
            hint = (
                "Choose an archive viewer to browse entries. Extract to a different folder. "
                "Some apps automatically extract the whole archive."
            )
        else:
            hint = (
                f"Only this file is mounted using {_DRIVER}. The app may read or cache "
                "the whole file. Choose Save a copy if you need to edit."
            )
        self.hint.setText(hint)

    def browse_app(self):
        start, pattern = "/usr/bin", "Applications (*)"
        if sys.platform == "win32":
            start, pattern = os.environ.get("ProgramFiles", ""), "Applications (*.exe)"
        elif sys.platform == "darwin":
            start, pattern = "/Applications", "Applications (*.app)"
        path, _ = QFileDialog.getOpenFileName(self, "Choose a trusted viewer", start, pattern)
        if not path:
            return
        try:
            app = viewers.program(Path(path), self.suffix)
        except (OSError, ValueError):
            self.hint.setText("Choose an installed application on this computer.")
            return
        self.add_app(app)
        self.list.setCurrentRow(self.list.count() - 1)

    def accept(self):
        item = self.list.currentItem()
        if item:
            app = item.data(Qt.UserRole)
            save = True if self.always.isChecked() else False if self.preferred == app else None
            self.choice = Choice(app, save)
            super().accept()


def choose(panel, name, *, automatic=False):
    name = name.rsplit("/", 1)[-1]
    choices = viewers.options(panel.parent().db, name)
    driver = _driver_detected()
    if automatic:
        viewer = choices.automatic(Path(name).suffix.lower())
        if viewer and (viewer.streams or driver):
            return Choice(viewer)
    dialog = AppPicker(panel, name, choices, driver)
    try:
        return dialog.choice if dialog.exec() else None
    finally:
        dialog.deleteLater()


def attach(table, open_default, choose_app, enabled):
    """Use the clicked row, even when another row was selected before the menu."""

    def menu_at(point):
        index = table.indexAt(point)
        if not index.isValid():
            return
        table.clearSelection()
        table.selectRow(index.row())
        if not enabled():
            return
        menu = QMenu(table)
        menu.addAction("Open", open_default)
        menu.addAction("Open with…", choose_app)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(table.viewport().mapToGlobal(point))

    table.setContextMenuPolicy(Qt.CustomContextMenu)
    table.customContextMenuRequested.connect(menu_at)
    table.doubleClicked.connect(lambda _: open_default() if enabled() else None)
