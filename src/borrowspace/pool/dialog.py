"""Manage local and wireless storage separately from ordinary move and restore sessions."""

import errno
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSignalBlocker, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
)

from .. import APP_NAME
from ..transfer import Halt
from ..views import GB
from ..widgets import amount, box, button, line, row, text
from ..window import Gigabytes, Worker, picture, short
from ..wireless.access import _INLINE, Access
from ..wireless.dialog import confirm
from ..wireless.library import _safe_name
from ..wireless.mount import Mount
from .store import Pool, file_capacity


class _Rows(QAbstractTableModel):
    """Keep selection tied to the records on screen, even with large libraries."""

    def __init__(self, owner, columns, describe):
        super().__init__(owner)
        self.columns = columns
        self.describe = describe
        self.records = []

    def replace(self, records):
        self.beginResetModel()
        self.records = records
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.records)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[section]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        record = self.records[index.row()]
        if role == Qt.DisplayRole:
            return self.describe(record)[index.column()]
        if role == Qt.ForegroundRole and index.column() == len(self.columns) - 1:
            return QColor("#15684d" if record.online else "#ad3516")


class _Table(QTableView):
    def __init__(self, name, columns, describe):
        super().__init__()
        self.setAccessibleName(name)
        self.setModel(_Rows(self, columns, describe))
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setTextElideMode(Qt.ElideMiddle)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(38)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setResizeContentsPrecision(60)
        header.setSectionResizeMode(0, QHeaderView.Stretch)

    def selected(self):
        rows = self.selectionModel().selectedRows()
        if rows:
            return self.model().records[rows[0].row()]


class Download(QDialog):
    """Explicit consent for a direct request. Never persist a URL or credentials."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Download to virtual drive")
        self.resize(518, 300)
        form = QVBoxLayout(self)
        form.setContentsMargins(24, 20, 24, 20)
        form.setSpacing(10)
        form.addWidget(text("Download a file", "section"))
        form.addWidget(
            text(
                "Use a public HTTPS link to a file with a known size. The site receives your request. "
                "Borrow Space does not use browser cookies.",
                "muted",
                True,
            )
        )
        self.link = QLineEdit()
        self.link.setMaxLength(16_385)
        self.link.setEchoMode(QLineEdit.Password)
        self.link.setAccessibleName("Direct HTTPS link")
        self.link.setPlaceholderText("Paste a direct HTTPS link")
        form.addWidget(self.link)
        self.host = text("Only the destination host will be shown.", "muted", True)
        form.addWidget(self.host)
        self.filename = QLineEdit()
        self.filename.setAccessibleName("Save as")
        self.filename.setPlaceholderText("File name including extension")
        form.addWidget(text("Save as", "strong"))
        form.addWidget(self.filename)
        self.submit = button("Download", self.accept, "dark")
        self.submit.setEnabled(False)
        self.submit.setAutoDefault(False)
        cancel = button("Cancel", self.reject)
        cancel.setAutoDefault(False)
        form.addWidget(row(None, cancel, self.submit))
        self.link.textChanged.connect(self.changed)
        self.filename.textChanged.connect(self.changed)

    def changed(self):
        link = QUrl(self.link.text().strip())
        host = (
            link.host()
            if link.isValid() and link.scheme() == "https" and not link.userInfo()
            else ""
        )
        self.host.setText("Request to " + host if host else "Enter a public HTTPS link.")
        self.submit.setEnabled(
            bool(self.filename.text().strip() and host and len(self.link.text()) <= 16_384)
        )


class Invitation(QDialog):
    """Collect one invitation without saving it or echoing it in the interface."""

    def __init__(self, parent, *, vault="", limit=0, recovering=False):
        super().__init__(parent)
        title = "Reconnect computer" if vault else "Add computer"
        self.setWindowTitle(title)
        self.resize(508, 318)
        form = QVBoxLayout(self)
        form.setContentsMargins(24, 20, 24, 20)
        form.setSpacing(12)
        form.addWidget(row(text(title, "section"), None, text("Private Wi-Fi", "pill")))
        form.addWidget(
            text(
                "On the other computer, open Wireless → Share space. "
                + (
                    "Choose the original folder, then check that its Storage ID matches."
                    if vault
                    else "Choose a private folder and keep both apps open on the same trusted network."
                ),
                "body",
                True,
            )
        )
        if vault:
            form.addWidget(text(f"Storage ID {vault[:8]}", "strong"))
        else:
            cap = amount(limit) if limit else "All available"
            form.addWidget(
                text(f"Your limit  ·  {cap}   /   The host’s limit also applies.", "strong", True)
            )
        self.code = QLineEdit()
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setMaxLength(160)
        self.code.setAccessibleName("Private invitation")
        self.code.setPlaceholderText("Paste a fresh BS1 invitation")
        form.addWidget(self.code)
        form.addWidget(
            text(
                "Use an invitation from the original computer for each shared folder. "
                "Recovery checks every file before saving the library."
                if recovering
                else "The other computer stores encrypted parts. Closing Virtual drive ends "
                "the connection. Reconnecting needs a new invitation.",
                "muted",
                True,
            )
        )
        self.submit = button("Continue" if recovering else "Connect", self.accept, "dark", "lock")
        self.submit.setEnabled(False)
        self.submit.setAutoDefault(False)
        cancel = button("Cancel", self.reject)
        cancel.setAutoDefault(False)
        form.addWidget(row(None, cancel, self.submit))
        self.code.textChanged.connect(lambda value: self.submit.setEnabled(bool(value.strip())))
        self.code.returnPressed.connect(self.submit.click)
        self.code.setFocus()


def _connect(code, vault):
    """Called only on a worker after an explicit connection request."""
    from ..wireless.peer import PoolPeer

    try:
        peer = PoolPeer.connect(code)
    except Exception:
        raise OSError(
            "Could not connect. Check both computers are on the same private network, "
            "then request a new invitation from the host."
        ) from None
    if vault and peer.vault_id != vault:
        peer.close()
        raise ValueError(
            f"Wrong shared folder. Ask for a new invitation from Storage ID {vault[:8]}."
        )
    return peer


class VirtualDrive(QDialog):
    """Drive management, encrypted imports and verified reads on the same library."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("virtualDrive")
        self.setStyleSheet("""
            QDialog#virtualDrive, QDialog#virtualDrive QDialog {background:#f6f6f2;}
            QDoubleSpinBox {font-size:15px;}
            QPushButton#dark:disabled {background:#e3e6df;color:#767b74;}
            QPushButton#delete {color:#9d310f;}
            QPushButton#delete:disabled {color:#858882;}
            QPushButton#delete:hover {background:#ffe8dc;}
        """)
        self.setWindowTitle(f"Virtual drive · {APP_NAME}")
        self.resize(962, 676)
        self.setMinimumSize(802, 588)
        self.pool = Pool(parent.db.path.with_name("pool.sqlite"))
        self.job = self.mount = self.bridge = self.reader = None
        self.items = []
        self.drives = []
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.poll)
        self.clock.setInterval(120)
        self.read_error = Event()

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 20, 26, 18)
        root.setSpacing(14)
        self.capacity = text("Checking drives…", "pill")
        root.addWidget(row(text("Virtual drive", "title"), None, self.capacity))
        self.controls, layout = box(gap=15)
        root.addWidget(self.controls, 1)
        self.pages = QStackedWidget()
        self.tabs = QButtonGroup(self)
        actions = []
        for index, label in enumerate(("Files", "Storage", "Recovery")):
            tab = button(label, lambda i=index: self.pages.setCurrentIndex(i), "tab")
            tab.setCheckable(True)
            self.tabs.addButton(tab, index)
            actions.append(tab)
        self.pages.currentChanged.connect(lambda i: self.tabs.button(i).setChecked(True))
        self.mount_button = button("Mount drive", self.mount_drive, "dark", "disk")
        self.mount_button.setToolTip("Open the virtual drive in your file manager")
        self.refresh_button = button("Refresh", self.check_storage, "mini", "refresh")
        self.refresh_button.setToolTip("Check drives and refresh connected computers’ free space")
        layout.addWidget(
            row(
                *actions,
                None,
                self.refresh_button,
                self.mount_button,
                gap=6,
            )
        )
        layout.addWidget(self.pages, 1)
        self.files_page()
        self.storage_page()
        self.recovery_page()
        root.addWidget(line())
        self.note = text("", "muted", True)
        self.note.setAccessibleName("Virtual drive status")
        self.stop = button("Close", self.stop_or_close)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)
        root.addWidget(row((self.note, 1), self.stop))
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.mount_button.setEnabled(False)
        self.pages.setEnabled(False)
        self.refresh(initial=True)

    def files_page(self):
        page, layout = box(gap=10)
        self.pages.addWidget(page)
        self.summary = text("", "section")
        self.query = QLineEdit()
        self.query.setMaximumWidth(260)
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText("Find a file")
        self.query.setAccessibleName("Find a file")
        self.query.textChanged.connect(self.display_files)
        self.download_button = button("Download", self.download, "outline")
        self.import_button = button("Add files", self.add_files, "main", "plus")
        layout.addWidget(
            row((self.summary, 1), self.query, self.download_button, self.import_button)
        )
        self.files = _Table(
            "Virtual drive files",
            ["File", "Size", "Parts", "Drives", "Status"],
            lambda f: (
                f.name,
                amount(f.size),
                str(f.parts),
                str(f.drives),
                "Ready" if f.online else "Offline",
            ),
        )
        self.files.selectionModel().selectionChanged.connect(self.select)
        layout.addWidget(self.files, 1)
        self.detail = text("", "muted", True)
        layout.addWidget(self.detail)
        self.browser = button("Open in browser", self.open_browser, "dark", "open")
        self.folder = button("Open as folder", self.open_folder)
        self.folder.setToolTip("Read-only folder for one file. Requires rclone and a mount driver.")
        self.save = button("Save a copy", self.save_copy)
        self.check = button("Verify", self.verify)
        self.remove = button("Delete", self.delete, "delete")
        layout.addWidget(
            row(self.browser, self.folder, None, self.save, self.check, self.remove, gap=6)
        )

    def storage_page(self):
        page, layout = box(gap=12)
        self.pages.addWidget(page)
        panel, add = box(role="panel", gap=10, pad=18)
        add.addWidget(text("Combine drives and computers", "section"))
        add.addWidget(
            text(
                "Set a limit before adding storage. Keep every drive and computer holding part of a file connected.",
                "muted",
                True,
            )
        )
        self.limit = Gigabytes()
        self.limit.setAccessibleName("Storage limit in GB")
        self.limit.setDecimals(3)
        self.limit.setRange(0, 999999)
        self.limit.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.limit.setSuffix(" GB")
        self.limit.setSpecialValueText("All available")
        self.limit.setValue(10)
        self.limit.setMinimumWidth(156)
        self.add = button("Add folder", self.add_drive, "dark", "plus")
        self.computer = button("Add computer", self.add_computer, "outline", "lock")
        self.computer.setToolTip("Use encrypted storage on a computer on your private network")
        add.addWidget(
            row(
                text("Limit", "strong"),
                self.limit,
                text("0 uses available space", "tiny"),
                None,
                self.add,
                self.computer,
            )
        )
        layout.addWidget(panel)
        self.locations = _Table(
            "Storage locations",
            ["Location", "Limit", "Used", "Available", "Status"],
            lambda d: (
                d.label,
                amount(d.limit) if d.limit else "All available",
                amount(d.used),
                amount(d.free) if d.online else "—",
                ("Connected" if d.wireless else "Online") if d.online else "Offline",
            ),
        )
        self.locations.selectionModel().selectionChanged.connect(self.select_drive)
        layout.addWidget(self.locations, 1)
        intro, content = box(gap=10)
        content.addStretch()
        content.addWidget(text("Choose where to store your files", "section"))
        content.addWidget(
            text(
                "Add a folder on this computer or an external drive. To use another computer "
                "over Wi-Fi, choose Wireless → Share space there and Add computer here.",
                "body",
                True,
            )
        )
        content.addWidget(
            text(
                "Leave extra room for encryption and filesystem overhead. Each drive keeps a 64 MiB reserve.",
                "muted",
                True,
            )
        )
        content.addStretch()
        self.intro = row(picture(156), (intro, 1), gap=23)
        layout.addWidget(self.intro, 1)
        self.change_limit = button("Change limit", self.set_limit)
        self.detach = button("Remove empty drive", self.remove_drive)
        self.connection = button("Reconnect", self.connection_action, "outline")
        self.drive_hint = text("Select a drive to manage it.", "muted", True)
        self.manage = row(
            (self.drive_hint, 1),
            self.connection,
            self.change_limit,
            self.detach,
        )
        layout.addWidget(self.manage)
        self.cleanup_button = button("Retry cleanup", self.cleanup, "outline", "refresh")
        self.pending = text("", "muted", True)
        self.cleanup_row = row((self.pending, 1), self.cleanup_button)
        self.cleanup_row.hide()
        layout.addWidget(self.cleanup_row)

    def recovery_page(self):
        page, layout = box(gap=15)
        self.pages.addWidget(page)
        panel, content = box(role="panel", gap=12, pad=20)
        content.addWidget(text("Keep a recovery kit", "section"))
        content.addWidget(
            text(
                "Save the library and encryption keys with a password on separate storage. "
                "Make a fresh backup after changing files or drives. Keep the password safe.",
                "body",
                True,
            )
        )
        self.back_up = button("Back up library", self.backup, "dark", "shield")
        content.addWidget(row(self.back_up, None))
        content.addWidget(line())
        content.addWidget(text("Recover an empty library", "section"))
        content.addWidget(
            text(
                "Connect the original drives and select a trusted .bspool backup. "
                "For wireless storage, get a fresh invitation from each original folder.",
                "muted",
                True,
            )
        )
        self.restore = button("Recover library", self.recover, "outline", "restore")
        content.addWidget(row(self.restore, None))
        layout.addWidget(row((panel, 1), picture(185), gap=20), 1)
        layout.addWidget(
            text(
                "The recovery kit does not contain your files. Keep a separate copy of your data. "
                "A lost drive can make a whole file unreadable.",
                "notice",
                True,
            )
        )

    def check_storage(self):
        """Only an explicit refresh contacts idle peers, never opening the window."""
        if not self.pool.peers:
            self.refresh()
            return

        def check(tick):
            peers = [peer for peer in self.pool.peers.values() if not peer.closed]
            busy = False
            for index, peer in enumerate(peers, 1):
                tick(0, 0, index, len(peers))
                try:
                    peer.refresh()
                except TimeoutError:
                    # A timeout waiting behind an active transfer leaves the peer usable.
                    if not peer.closed:
                        busy = True
                except OSError:
                    # One unavailable host must not block access to the remaining drives.
                    peer.close()
            return "A computer is busy. Refresh again after the transfer ends." if busy else ""

        self.work("Checking computers", check, self.refresh, cancellable=True)

    def refresh(self, message="", *, initial=False, select_id=None, drive_id=None):
        previous = self.locations.selected()
        if drive_id is None and previous:
            drive_id = previous.id

        def loaded(snapshot):
            self.drives, self.items, pending = snapshot
            self.pages.setEnabled(True)
            available = sum(d.free for d in self.drives if d.online)
            offline = sum(not d.online for d in self.drives)
            status = f"{amount(available)} available"
            status += (
                f"   ·   {offline} offline" if offline else f"   ·   {len(self.drives)} online"
            )
            self.capacity.setText(status)
            maximum = file_capacity(d.free for d in self.drives if d.online)
            hint = (
                f"One new file can use up to {maximum:,} bytes after encryption and block "
                "overhead. Leave extra room for the filesystem."
            )
            self.capacity.setToolTip(hint)
            self.capacity.setAccessibleDescription(hint)
            self.mount_button.setEnabled(any(d.online for d in self.drives))
            self.back_up.setEnabled(bool(self.drives))
            self.restore.setEnabled(not self.drives and not self.items)
            self.import_button.setEnabled(maximum > 0)
            self.download_button.setEnabled(maximum > 0)
            self.summary.setText(
                f"{len(self.items):,} file" + ("" if len(self.items) == 1 else "s")
            )
            self.locations.model().replace(self.drives)
            for index, drive in enumerate(self.drives):
                if drive.id == drive_id or (
                    drive_id is None and drive.wireless and not drive.online
                ):
                    self.locations.selectRow(index)
                    break
            self.locations.setVisible(bool(self.drives))
            self.manage.setVisible(bool(self.drives))
            self.intro.setVisible(not self.drives)
            self.query.setVisible(bool(self.items))
            if select_id or not self.items:
                with QSignalBlocker(self.query):
                    self.query.clear()
            self.display_files(self.query.text(), select_id)
            self.tabs.button(1).setText("Storage •" if pending else "Storage")
            self.pending.setText(
                f"Obsolete parts awaiting cleanup · {pending:,}. Reconnect drives before retrying."
            )
            self.cleanup_row.setVisible(bool(pending))
            self.select_drive()
            if initial or (not self.drives and self.pages.currentIndex() != 2):
                self.pages.setCurrentIndex(0 if self.drives else 1)
            if initial:
                self.tabs.button(self.pages.currentIndex()).setFocus()
            if select_id:
                self.pages.setCurrentIndex(0)
            note = message
            if not note and offline:
                affected = sum(not item.online for item in self.items)
                status = (
                    f"{affected:,} file" + ("" if affected == 1 else "s") + " offline"
                    if affected
                    else "Storage offline"
                )
                note = f"{status}. Reconnect in Storage or attach the original drive and refresh."
            self.note.setText(
                note
                or "Imports leave originals in place. Back up your files and library separately."
            )

        self.work(
            "Checking drives",
            lambda tick: (self.pool.drives(), self.pool.items(), self.pool.pending_cleanup()),
            loaded,
            refresh_on_error=False,
        )

    def display_files(self, query, select_id=None):
        selected = self.files.selected()
        if not select_id and selected:
            select_id = selected.id
        query = query.strip().casefold()
        records = [f for f in self.items if query in f.name.casefold()] if query else self.items
        self.files.model().replace(records)
        if records:
            index = (
                next((i for i, f in enumerate(records) if f.id == select_id), 0) if select_id else 0
            )
            self.files.selectRow(index)
        self.select()

    def select(self):
        item = self.files.selected()
        ready = bool(item and item.online)
        for b in (self.folder, self.save, self.check, self.remove):
            b.setEnabled(ready)
        self.browser.setEnabled(ready and Path(item.name).suffix[1:].lower() in _INLINE)
        if not self.drives:
            info = "Add a folder or computer in Storage to get started."
        elif not self.items:
            info = "Choose Add files to import copies, or Download to store directly from an HTTPS link."
        elif not self.files.model().records:
            info = "No files match this search."
        elif not item:
            info = "Select a file to open, verify or save it."
        elif not ready:
            info = "Part of this file is offline. Open Storage to reconnect the original drives or computers."
        else:
            info = short(item.name, 65) + "   ·   " + amount(item.size)
        self.detail.setText(info)

    def select_drive(self):
        drive = self.locations.selected()
        wireless = bool(drive and drive.wireless)
        self.connection.setVisible(wireless)
        if wireless:
            self.connection.setText("Disconnect" if drive.online else "Reconnect")
            self.drive_hint.setText(f"Storage ID {drive.vault_id[:8]}")
        elif drive:
            self.drive_hint.setText(
                "You can remove an empty drive."
                if drive.online
                else "Reconnect the original drive, then choose Refresh."
            )
        else:
            self.drive_hint.setText("Select a drive to manage it.")
        self.change_limit.setEnabled(bool(drive and drive.online))
        self.detach.setEnabled(bool(drive and not drive.used))

    def set_limit(self):
        drive = self.locations.selected()
        if not drive:
            return
        limit, ok = QInputDialog.getDouble(
            self,
            "Change drive limit",
            "Limit in GB · 0 uses all available space",
            drive.limit / GB,
            0,
            999999,
            3,
        )
        if ok:
            self.work(
                "Changing drive limit",
                lambda tick: self.pool.set_limit(drive.id, round(limit * GB)),
                lambda _: self.refresh("Limit updated. Create a fresh backup in Recovery."),
            )

    def cleanup(self):
        self.work(
            "Cleaning up obsolete parts",
            lambda tick: self.pool.cleanup(),
            lambda n: self.refresh(
                "Some parts could not be removed." if n else "Cleanup complete."
            ),
        )

    def add_drive(self):
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose a private folder on a local drive",
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if path:
            limit = round(self.limit.value() * GB)
            self.work(
                "Adding folder",
                lambda tick: self.pool.add_drive(Path(path), limit),
                lambda drive: self.refresh(
                    "Folder added. Add another drive or open Files to get started.",
                    drive_id=drive.id,
                ),
            )

    def invitation(self, **options):
        form = Invitation(self, **options)
        try:
            if form.exec() == QDialog.Accepted:
                return form.code.text().strip()
        finally:
            form.code.clear()
            form.deleteLater()

    def add_computer(self, drive=None):
        vault = drive.vault_id if drive else ""
        limit = drive.limit if drive else round(self.limit.value() * GB)
        code = self.invitation(vault=vault, limit=limit)
        if not code:
            return

        def connect(tick):
            tick(0, 0)
            peer = _connect(code, vault)
            try:
                tick(0, 0)
                if drive:
                    return self.pool.reconnect(drive.id, peer)
                return self.pool.add_wireless(peer, limit)
            except Exception:
                peer.close()
                raise

        self.work(
            "Connecting to computer",
            connect,
            lambda member: self.refresh(
                "Reconnected. Choose Verify to check any interrupted file."
                if drive
                else "Computer connected. Back up your updated library in Recovery.",
                drive_id=member.id,
            ),
            cancellable=True,
        )

    def connection_action(self):
        drive = self.locations.selected()
        if not drive or not drive.wireless:
            return
        if not drive.online:
            self.add_computer(drive)
            return

        def review(files):
            count = f"{len(files):,} file" + ("" if len(files) == 1 else "s")
            if not confirm(
                self,
                "Disconnect this computer?",
                f"{count} will need this computer to open. Encrypted parts stay on the host. "
                f"Ask for a new invitation from Storage ID {drive.vault_id[:8]} to reconnect.",
            ):
                self.note.setText("Still connected.")
                return
            self.work(
                "Disconnecting",
                lambda tick: self.pool.disconnect(drive.id),
                lambda _: self.refresh(
                    "Disconnected. Select Reconnect to use this computer again."
                ),
            )

        self.work("Checking affected files", lambda tick: self.pool.affected(drive.id), review)

    def remove_drive(self):
        drive = self.locations.selected()
        if (
            drive
            and not drive.used
            and confirm(
                self, "Remove this drive?", f"Stop using this storage location?\n\n{drive.label}"
            )
        ):
            self.work(
                "Removing storage",
                lambda tick: self.pool.remove_drive(drive.id),
                lambda _: self.refresh("Storage location removed."),
            )

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add copies of local files",
            "",
            "Files (*)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if not paths:
            return

        def store(tick):
            for i, path in enumerate(paths, 1):

                def progress(n, total, index=i):
                    tick(n, total, index, len(paths))

                progress(0, 0)
                item = self.pool.store(Path(path), tick=progress)
            return item

        self.work("Adding files", store, self.added, cancellable=True)

    def added(self, item):
        self.refresh("File added. Create a fresh backup in Recovery.", select_id=item.id)

    def download(self):
        dialog = Download(self)
        try:
            if dialog.exec() != QDialog.Accepted:
                return
            url = dialog.link.text().strip()
            name = _safe_name(dialog.filename.text().strip())
        except ValueError as error:
            self.parent().warn(error)
            return
        finally:
            dialog.link.clear()
            dialog.deleteLater()
        self.work(
            "Downloading",
            lambda tick: self.pool.download(url, name, tick=tick),
            self.added,
            cancellable=True,
            private=True,
        )

    def save_copy(self):
        item = self.files.selected()
        if not item:
            return
        folder = QFileDialog.getExistingDirectory(
            self,
            "Choose a folder for the verified copy",
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if folder:
            self.work(
                "Saving a copy",
                lambda tick: self.pool.save(
                    item,
                    Path(folder),
                    tick=tick,
                    checking=lambda done, size, published: tick(
                        done,
                        size,
                        phase="Checking saved file" if published else "Checking copy",
                        committed=published,
                    ),
                ),
                lambda path: self.refresh("Saved a verified copy · " + short(str(path), 70)),
                cancellable=True,
            )

    def verify(self):
        item = self.files.selected()
        if item:
            self.work(
                "Verifying",
                lambda tick: self.pool.verify(item, tick=tick),
                lambda _: self.note.setText("Verified all parts · " + short(item.name, 65)),
                cancellable=True,
            )

    def delete(self):
        item = self.files.selected()
        if item and confirm(
            self,
            "Delete this virtual file?",
            f"Delete every stored part of {item.name} ({amount(item.size)})? "
            "This cannot be undone. Your library backup cannot restore deleted files.",
        ):
            self.work(
                "Deleting",
                lambda tick: self.pool.delete(item),
                lambda _: self.refresh("Deleted the virtual file. Update your library backup."),
            )

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save a library backup on separate storage",
            datetime.now().strftime("Virtual drive %Y-%m-%d %H-%M-%S.bspool"),
            "Virtual drive backup (*.bspool)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if not path:
            return
        if not path.lower().endswith(".bspool"):
            path += ".bspool"
        key, ok = QInputDialog.getText(
            self, "Back up library", "Password · at least 12 characters", QLineEdit.Password
        )
        if not ok:
            return
        repeat, ok = QInputDialog.getText(
            self, "Back up library", "Repeat the password", QLineEdit.Password
        )
        if ok:
            if len(key) < 12 or key != repeat:
                self.parent().warn("Enter matching passwords of at least 12 characters.")
                return
            self.work(
                "Backing up library",
                lambda tick: self.pool.backup(Path(path), key),
                lambda _: self.note.setText("Library saved. Keep this file and password safe."),
            )

    def recover(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a trusted backup",
            "",
            "Virtual drive backup (*.bspool)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if not path:
            return
        key, ok = QInputDialog.getText(
            self, "Recover library", "Backup password", QLineEdit.Password
        )
        if not ok:
            return

        def inspect(tick):
            vaults = self.pool.recovery_vaults(Path(path), key)
            tick(0, 0)
            return vaults

        self.work(
            "Checking backup",
            inspect,
            lambda vaults: self.recover_vaults(Path(path), key, vaults),
            cancellable=True,
        )

    def recover_vaults(self, path, key, vaults):
        # Collect all invitations before spending any of these one-use codes.
        codes = {}
        for vault in vaults:
            code = self.invitation(vault=vault, recovering=True)
            if not code:
                self.note.setText("Recovery cancelled. No connections started.")
                return
            codes[vault] = code

        def recover(tick):
            with ExitStack() as rollback:
                peers = {}
                for index, vault in enumerate(vaults, 1):
                    tick(0, 0, index, len(vaults), phase="Connecting computers")
                    peer = _connect(codes.pop(vault), vault)
                    rollback.callback(peer.close)
                    peers[vault] = peer
                tick(0, 0)
                count = self.pool.recover(path, key, tick=tick, peers=peers)
                rollback.pop_all()
                return count

        self.work(
            "Recovering library",
            recover,
            lambda _: self.refresh("Library recovered.", initial=True),
            cancellable=True,
        )

    def open_browser(self):
        if confirm(
            self,
            "Open a temporary local link?",
            "The browser may keep history or cached data. Anyone with this link on this computer "
            "can read the file until you close the link. Continue?",
        ):
            self.open_file(as_folder=False)

    def open_folder(self):
        self.open_file(as_folder=True)

    def open_file(self, *, as_folder):
        item, pool, failed = self.files.selected(), self.pool, self.read_error
        if not item or not item.online:
            return
        failed.clear()

        def start(tick):
            with ExitStack() as rollback:
                reader = pool.reader(item)
                rollback.callback(reader.close)

                def read(offset, length):
                    try:
                        return reader.read(offset, length)
                    except Exception:
                        failed.set()
                        raise

                bridge = Access(item.name, item.size, read).start()
                rollback.callback(bridge.close)
                mount = Mount(bridge.root_url).start() if as_folder else None
                rollback.pop_all()
                return bridge, mount, reader

        self.work(
            "Opening a read-only folder" if as_folder else "Opening a local link",
            start,
            self.access_ready,
        )

    def mount_drive(self):
        warning = ""
        if any(not d.online for d in self.drives):
            warning = (
                "Only online storage is available. Files marked Offline cannot be opened or "
                "changed. Unmount before reconnecting.\n\n"
            )
        if not confirm(
            self,
            "Mount for reading and writing?",
            warning
            + "Apps can change or permanently delete your files on this drive. Keep a separate "
            "backup. It supports individual files only. Some apps need folders or replace files "
            "when saving and may fail. Close files before unmounting. Continue?",
        ):
            return

        def start(tick):
            from .mount import DriveMount

            return None, DriveMount(self.pool).start(), None

        self.work("Mounting drive", start, self.access_ready)

    def access_ready(self, access):
        self.bridge, self.mount, self.reader = access
        self.controls.setEnabled(False)
        self.stop.setText("Unmount" if self.mount else "Close link")
        self.clock.start()
        if self.mount:
            mode = "Read-only folder" if self.bridge else "Writable drive"
            self.note.setText(f"{mode} · {self.mount.path}\nClose open files before unmounting.")
            self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.mount.path))):
                self.parent().warn("Open the displayed location in your file manager.")
        elif QDesktopServices.openUrl(QUrl.fromEncoded(self.bridge.url.encode())):
            self.note.setText("Keep this window open while reading. Close link ends access.")
        else:
            self.end_access()
            self.parent().warn("Could not start your default browser.")

    def end_access(self, result=None):
        mount, bridge, reader = self.mount, self.bridge, self.reader

        def close(tick):
            if mount:
                mount.close()
            try:
                if bridge:
                    bridge.close()
            finally:
                if reader:
                    reader.close()

        def closed(_):
            self.mount = self.bridge = self.reader = None
            self.note.setTextInteractionFlags(Qt.NoTextInteraction)
            self.controls.setEnabled(True)
            self.stop.setText("Close")
            if result is not None:
                self.done(result)
            else:
                self.refresh("Access closed. Update your library backup if you changed any files.")

        self.work("Unmounting" if mount else "Closing link", close, closed, refresh_on_error=False)

    def work(self, title, fn, done, *, cancellable=False, refresh_on_error=True, private=False):
        if self.job:
            return
        self.after = done
        self.operation = title
        self.refresh_on_error = refresh_on_error
        self.private = private
        self.note.setText(title + "…")
        self.controls.setEnabled(False)
        self.stop.setText("Stop" if cancellable else "Please wait")
        self.stop.setEnabled(cancellable)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.clock.start()

        def run(cancel, report):
            def tick(done, total, index=1, count=1, *, phase="", committed=False):
                if not committed and cancel():
                    raise Halt
                report((done, total, index, count, phase, committed))

            return fn(tick)

        self.job = Worker(run)
        self.job.finished.connect(self.finished_job, Qt.QueuedConnection)
        self.job.start()

    @Slot()
    def finished_job(self):
        job, self.job = self.job, None
        callback, self.after = self.after, None
        self.bar.hide()
        self.clock.stop()
        self.stop.setEnabled(True)
        self.stop.setText("Close")
        self.controls.setEnabled(True)
        # Do not retain invitation, URL or password references in a worker traceback.
        job.work = None
        error, job.error = job.error, None
        job.deleteLater()
        if not error:
            callback(job.result)
            return
        if self.mount or self.bridge:
            self.controls.setEnabled(False)
            self.stop.setText("Unmount" if self.mount else "Close link")
            self.note.setText("Could not disconnect. Close apps using these files, then retry.")
            self.clock.start()
            self.parent().warn(self.note.text())
            return
        stopped = isinstance(error, Halt)
        message = (
            "Stopped. " if stopped else "Could not finish. "
        ) + "Check completed files before continuing."
        if not stopped:
            if self.private and getattr(error, "errno", None) == errno.ENOSPC:
                detail = (
                    "Not enough room for this download. Add storage or raise a limit. "
                    "Leave extra space for encryption and the filesystem."
                )
            elif self.private:
                detail = (
                    "Download failed. Check the direct HTTPS link, file name, size and free space."
                )
            elif isinstance(error, (OSError, ValueError)):
                detail = str(error)
            else:
                detail = "Could not finish. Check your storage and try again."
            self.parent().warn(detail)
        if self.refresh_on_error:
            self.refresh(message)
        else:
            self.pages.setEnabled(False)
            self.mount_button.setEnabled(False)
            self.capacity.setText("Storage unavailable")
            self.capacity.setToolTip("")
            self.capacity.setAccessibleDescription("")
            self.note.setText("Could not check storage. Reconnect the drives and choose Refresh.")

    def poll(self):
        if self.job:
            progress = self.job.take_progress()
            if progress:
                done, total, index, count, phase, committed = progress
                if committed:
                    self.stop.setEnabled(False)
                    self.stop.setText("Please wait")
                elif self.job.stop.is_set():
                    return
                position = f"   ·   {index} of {count}" if count > 1 else ""
                size = "   ·   " + amount(done) if done or total else ""
                if total:
                    self.bar.setRange(0, 1000)
                    self.bar.setValue(min(1000, 1000 * done // total))
                    size += " of " + amount(total)
                self.note.setText(f"{phase or self.operation}{position}{size}")
        elif self.bridge and self.read_error.is_set():
            self.note.setText(
                "A read failed. Close access, reconnect all drives and verify the file."
            )
        elif self.mount and not self.bridge and not self.mount.running:
            self.note.setText("Drive disconnected. Choose Unmount before reconnecting.")

    def stop_or_close(self):
        if self.job:
            if self.stop.isEnabled():
                self.job.stop.set()
                self.stop.setEnabled(False)
                self.note.setText("Stopping after the current step…")
        elif self.mount or self.bridge:
            self.end_access()
        else:
            self.reject()

    def done(self, result):
        if self.job:
            self.stop_or_close()
        elif self.mount or self.bridge:
            self.end_access(result)
        elif self.pool.peers:
            self.work(
                "Disconnecting computers",
                lambda tick: self.pool.close(),
                lambda _: self.done(result),
            )
        else:
            self.clock.stop()
            super().done(result)
