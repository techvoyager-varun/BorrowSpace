"""Shared desktop chooser for Virtual drive and Wireless."""

import hashlib
import os
import sqlite3
import sys
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QVBoxLayout,
)

from . import storage, transfer, viewers
from .file_mount import FileMount, WindowsView
from .local_files import _safe_name, _write_file
from .pool.blocks import BLOCK, RESERVE
from .widgets import button, row, text


class FileMethod(Enum):
    """Expose one read-only file. Only Direct stream starts a browser bridge."""

    DRIVER = auto()
    WINDOWS = auto()
    WEBDAV = auto()

    @property
    def notice(self):
        if self is FileMethod.WINDOWS:
            return (
                "Windows provides a temporary read-only file. It may cache part or all of "
                "it on disk. Close the app and end access to clear the temporary file."
            )
        if self is FileMethod.WEBDAV:
            return (
                "The local WebDAV link can appear in system mount information. Other apps "
                "on this computer may see it. The system may cache the entire file and "
                "fill the disk. Close the file before ending access."
            )
        return ""

    def mount(self, file):
        if self is FileMethod.WINDOWS:
            return WindowsView(file).start()
        if self is FileMethod.WEBDAV:
            from .native_access import NativeFileMount

            return NativeFileMount(file).start()
        return FileMount(file).start()


@dataclass(frozen=True)
class Choice:
    viewer: viewers.Viewer
    remember: bool | None = None
    method: FileMethod = FileMethod.DRIVER
    copy_to: Path | None = None

    def save(self, file, tick, *, expected=None):
        """Only the explicit Save and open action writes a lasting copy."""
        if self.copy_to is None or self.viewer.streams:
            raise ValueError("Choose where to save the copy first.")
        target = self.copy_to / _safe_name(file.name)
        storage.validate_path(target)
        if storage.volume(target.parent).free < file.size + RESERVE:
            raise ValueError("Choose a folder with room for this file and 64 MiB free.")
        digest = hashlib.sha256()

        def chunks():
            tick(0, file.size)
            for offset in range(0, file.size, BLOCK):
                size = min(BLOCK, file.size - offset)
                data = file.read(offset, size)
                if len(data) != size:
                    raise OSError("Incomplete file. Reconnect the storage and try again.")
                digest.update(data)
                yield data
                tick(offset + size, file.size)
            if expected is not None and expected != digest.hexdigest():
                raise transfer.Conflict("The file failed verification. No copy was opened.")

        def verify(path):
            progress = (lambda n: tick(n, file.size)) if path != target else (lambda n: None)
            transfer.inspect_copy(path, digest.hexdigest(), progress)

        _write_file(target, chunks(), verify)
        return target

    def open_saved(self, panel, path, *, stopped=False):
        # A Stop during the final read-back comes too late to undo publication.
        # Identify the saved copy and honour the request to skip the viewer.
        if stopped:
            panel.note.setText(f"Verified copy saved to {path}. The viewer was not opened.")
            return
        panel.note.setText("Verified copy saved. Edits to this copy stay separate.")
        try:
            viewers.launch_copy(self.viewer, path)
        except Exception:
            panel.parent().warn(
                "The verified copy was saved, but the selected app could not open it."
            )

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


def _windows_available():
    if sys.platform != "win32":
        return False
    from .windows_file import available

    return available()


def file_method():
    """Prefer an existing driver over creating a local OS cache."""
    if _driver_detected():
        return FileMethod.DRIVER
    if _windows_available():
        return FileMethod.WINDOWS
    if sys.platform in {"win32", "darwin"}:
        return FileMethod.WEBDAV
    return None


def folder_method(panel, confirm):
    method = file_method()
    if not method:
        panel.parent().warn(
            "A read-only folder is unavailable. Choose Open with to stream the file "
            "or save a verified copy."
        )
        return None
    if method.notice and not confirm(panel, "Open a read-only folder?", method.notice):
        return None
    return method


class AppPicker(QDialog):
    def __init__(self, panel, name, choices, method):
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
        self.method = method
        self.choice = None
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(11)
        self.badge = text("Read only", "pill")
        box.addWidget(row(text("Open with", "section"), None, self.badge))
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
        self.copy = QCheckBox("Save a full copy in a folder I choose")
        self.copy.toggled.connect(self.update_mode)
        box.addWidget(self.copy)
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
                method is not FileMethod.DRIVER and not item.streams,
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
        self.copy.setVisible(bool(item and not item.data(Qt.UserRole).streams))
        self.copy.setEnabled(bool(self.method))
        self.copy.setChecked(not self.method)
        if not item:
            self.hint.setText(
                "No matching apps found. Choose a trusted viewer installed on this computer."
            )
            return
        app = item.data(Qt.UserRole)
        self.always.setChecked(app == self.preferred)
        self.update_mode()

    def update_mode(self):
        item = self.list.currentItem()
        if not item:
            return
        app = item.data(Qt.UserRole)
        copying = not app.streams and self.copy.isChecked()
        self.always.setEnabled(bool(self.suffix and not copying))
        self.open.setText("Save and open…" if copying else "Open")
        self.badge.setText("Separate copy" if copying else "Read only")
        if app.browser:
            hint = (
                "A private local link opens in this browser. It may keep history, cache "
                "or download the file. Close access when finished."
            )
        elif app.streams:
            hint = (
                "The player receives a temporary local link. Other programs on this computer "
                "may see it. Close access when finished."
            )
        elif copying:
            hint = (
                "Choose a private folder with space for the entire file. The verified, "
                "unencrypted copy stays there. Edits do not change the stored file."
            )
        elif self.method and self.method.notice:
            hint = self.method.notice
        elif self.suffix in viewers._ARCHIVES:
            hint = (
                "Choose an archive viewer to browse entries. Extract to a different folder. "
                "Some apps automatically extract the whole archive."
            )
        else:
            hint = (
                "Only this file is mounted. The app may read or cache "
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
            copy_to = None
            if self.copy.isChecked() and not app.streams:
                folder = QFileDialog.getExistingDirectory(
                    self, "Save and open a full copy", options=QFileDialog.DontResolveSymlinks
                )
                if not folder:
                    return
                copy_to = Path(folder)
                save = None
            self.choice = Choice(app, save, self.method or FileMethod.DRIVER, copy_to)
            super().accept()


def choose(panel, name, *, automatic=False):
    name = name.rsplit("/", 1)[-1]
    choices = viewers.options(panel.parent().db, name)
    method = file_method()
    if automatic:
        viewer = choices.automatic(Path(name).suffix.lower())
        if viewer and (viewer.streams or method is FileMethod.DRIVER):
            return Choice(viewer)
        if viewer and viewer == choices.preferred and method:
            return Choice(viewer, method=method)
    dialog = AppPicker(panel, name, choices, method)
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
        table.selectionModel().setCurrentIndex(
            index.siblingAtColumn(0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows
        )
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
