"""Explicit wireless sessions with optional nearby approval and background hosting."""

from __future__ import annotations

import time
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import APP_NAME, open_with
from ..widgets import amount, box, button, line, row, text
from ..window import Worker, short
from .access import _INLINE, Access
from .background import Background
from .background import hide_while_sharing as hide_while_sharing
from .library import Library, Reader
from .nearby_ui import Visible, find_nearby
from .peer import Host, Peer, _address
from .reconnect import Reconnect as Reconnect
from .trust import HOST, TrustStore
from .trust_ui import approve_host, manage_host, request_space
from .trust_ui import manage_computer as manage_computer
from .trust_ui import request_hint as request_hint


def interfaces():
    """Consult only the local interface table. No probes or lookup service."""
    found = {}
    flags = QNetworkInterface.InterfaceFlag
    for device in QNetworkInterface.allInterfaces():
        if not device.flags() & flags.IsUp or device.flags() & flags.IsLoopBack:
            continue
        for entry in device.addressEntries():
            addr = entry.ip().toString()
            try:
                _address(addr, False)
            except ValueError:
                continue
            found[addr] = device.humanReadableName()
    return found


def confirm(owner, title, body):
    msg = QMessageBox(owner)
    msg.setTextFormat(Qt.PlainText)
    msg.setWindowTitle(title)
    msg.setText(body)
    msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    msg.setDefaultButton(QMessageBox.No)
    return msg.exec() == QMessageBox.Yes


def password(owner, repeat=False):
    value, ok = QInputDialog.getText(
        owner, "Wireless keys", "Recovery password · at least 12 characters", QLineEdit.Password
    )
    if not ok:
        return None
    if repeat:
        other, ok = QInputDialog.getText(
            owner, "Wireless keys", "Repeat your recovery password", QLineEdit.Password
        )
        if not ok:
            return None
        if value != other or len(value) < 12:
            owner.parent().warn("Enter the same password twice, with at least 12 characters.")
            return None
    return value


def show_wireless(window):
    """Opening Wireless brings any background host back under foreground control."""
    dialog = Wireless(window)
    session = getattr(window, "background_sharing", None)
    try:
        if session and session.host:
            session.resume(dialog)
        dialog.exec()
    finally:
        dialog.deleteLater()


class Wireless(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("wireless")
        self.setStyleSheet("""
            QDialog#wireless { background:#f6f6f2; }
            QComboBox, QSpinBox, QPlainTextEdit {
                background:white; color:#22241f; border:1px solid #d6d9d2;
                border-radius:8px; padding:7px; selection-background-color:#ab310b;
            }
            QComboBox QAbstractItemView { background:white; color:#22241f; }
            QPlainTextEdit { font-family:Consolas, Menlo, monospace; }
        """)
        self.setWindowTitle(f"Wireless storage · {APP_NAME}")
        self.resize(938, 656)
        self.setMinimumSize(756, 555)
        self.peer = self.host = self.job = self.library = None
        self.approved = False
        self.bridge = self.mount = self.reader = None
        self.items = []
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.poll)
        self.clock.start(100)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 18, 26, 18)
        layout.setSpacing(12)
        self.badge = text("Not connected", "pill")
        layout.addWidget(row(text("Wireless", "title"), None, self.badge))
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.start_page()
        self.host_page()
        self.library_page()
        self.read_page()
        layout.addWidget(line())
        self.note = text("Use two trusted computers on the same private network.", "muted", True)
        self.stop = button("Close", self.stop_or_close)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        layout.addWidget(self.bar)
        layout.addWidget(row((self.note, 1), self.stop))
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.refresh_interfaces()

    def start_page(self):
        page, content = box(gap=16)
        self.pages.addWidget(page)
        content.addWidget(
            text(
                "Lend unused space on this computer or borrow space from another one. "
                "Both computers must stay awake.",
                "muted",
                True,
            )
        )
        host, offer = box(role="panel", pad=21, gap=12)
        offer.addWidget(text("This computer has space", "section"))
        offer.addWidget(
            text(
                "Choose a private local folder to hold encrypted data from your other computer.",
                "body",
                True,
            )
        )
        self.network = QComboBox()
        self.network.setMinimumHeight(36)
        self.network.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.network.setAccessibleName("Private network adapter")
        offer.addWidget(text("Local network adapter", "strong"))
        offer.addWidget(row((self.network, 1), button("Refresh", self.refresh_interfaces, "mini")))
        self.limit = QSpinBox()
        self.limit.setRange(1, 1_000_000)
        self.limit.setSuffix(" GB")
        self.limit.setValue(10)
        self.limit.setAccessibleName("Storage limit in GB")
        offer.addWidget(row(text("Storage limit", "strong"), None, self.limit))
        offer.addWidget(
            text(
                "Existing files count toward the limit. Keep invitations private.",
                "muted",
                True,
            )
        )
        offer.addStretch()
        self.share = button("Share space", self.choose_host, "dark")
        self.trusted = button("Trusted sharing", lambda: manage_host(self), "outline")
        offer.addWidget(row((self.share, 1), self.trusted))
        guest, take = box(role="panel", pad=21, gap=12)
        take.addWidget(text("This computer needs space", "section"))
        take.addWidget(
            text(
                "Use a private invitation for whole files. For split files, use Virtual drive.",
                "body",
                True,
            )
        )
        self.code = QLineEdit()
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setMaxLength(160)
        self.code.setAccessibleName("Private invitation")
        self.code.setPlaceholderText("Paste the BS1 invitation")
        self.code.textChanged.connect(lambda value: self.join.setEnabled(bool(value.strip())))
        take.addWidget(text("Private invitation", "strong"))
        take.addWidget(self.code)
        take.addWidget(
            text(
                "You keep the file names and keys. Make a separate backup before freeing "
                "space on this computer.",
                "muted",
                True,
            )
        )
        take.addStretch()
        self.join = button("Connect", self.connect_peer, "main")
        self.join.setEnabled(False)
        self.code.returnPressed.connect(self.join.click)
        self.find = button("Find nearby", self.find_host)
        take.addWidget(row(self.find, (self.join, 1)))
        content.addWidget(row((host, 1), (guest, 1), gap=16), 1)
        content.addWidget(
            text(
                "Discovery is off by default. Closing Wireless ends access unless you choose Keep sharing.",
                "tiny",
                True,
            )
        )

    def find_host(self):
        invitation = find_nearby(self)
        if invitation:
            self.code.setText(invitation)
            self.connect_peer()

    def host_page(self):
        page, layout = box(role="panel", pad=21, gap=9)
        self.pages.addWidget(page)
        layout.addWidget(text("Share space", "section"))
        self.host_folder = text("", "strong", True)
        layout.addWidget(self.host_folder)
        layout.addWidget(line())
        self.host_info = text("", "body", True)
        layout.addWidget(self.host_info)
        self.invite = QLineEdit()
        self.invite.setReadOnly(True)
        self.invite.setAccessibleName("Single-use invitation")
        self.invite.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        layout.addWidget(self.invite)
        self.invite_note = text(
            "Keep the code private. Use a trusted way to transfer it. Clipboard managers "
            "and synced clipboards can keep a copy. Never post it in a report.",
            "muted",
            True,
        )
        layout.addWidget(self.invite_note)
        self.nearby = Visible(self, layout)
        self.background = button("Keep sharing", self.keep_sharing)
        layout.addWidget(row(self.nearby.toggle, None, self.background))
        self.trust_note = text("", "strong", True)
        self.approve = button("Approve pairing", lambda: approve_host(self), "dark")
        self.forget_host = button("Revoke pairing", self.revoke_host)
        self.return_space = button("Request space back", lambda: request_space(self))
        self.return_all = button("Request all", lambda: request_space(self, all_used=True))
        layout.addWidget(self.trust_note)
        layout.addWidget(
            row(self.approve, self.forget_host, None, self.return_all, self.return_space)
        )
        self.approve.hide()
        self.forget_host.hide()
        self.return_space.hide()
        self.return_all.hide()
        self.trust_note.hide()
        layout.addStretch()
        layout.addWidget(
            text(
                "The storage limit includes existing files. The drive keeps a 64 MiB reserve. "
                "Keep this computer awake. Stopping sharing leaves stored files in place.",
                "body",
                True,
            )
        )

    def library_page(self):
        page, layout = box(gap=10)
        self.pages.addWidget(page)
        self.summary = text("", "section")
        layout.addWidget(
            row(
                self.summary,
                None,
                button("Import keys", self.import_keys, "mini"),
                button("Back up keys", self.export_keys, "outline"),
                button("Store files", self.choose_files, "dark"),
            )
        )
        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName("Stored wireless files")
        self.table.setHorizontalHeaderLabels(["File", "Size", "Local original"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(38)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(2, 210)
        self.table.itemSelectionChanged.connect(self.select)
        layout.addWidget(self.table, 1)
        self.detail = text("", "muted", True)
        self.open_with_button = button("Open with…", self.choose_app, "dark", "open")
        open_with.attach(
            self.table,
            lambda: self.choose_app(automatic=True),
            self.choose_app,
            self.open_with_button.isEnabled,
        )
        layout.addWidget(self.detail)
        self.open_button = button("Read", self.open_reader)
        self.free_button = button("Free space", self.free_space)
        self.save_button = button("Save a copy", lambda: self.save(False))
        self.finish_button = button("Bring back", lambda: self.save(True))
        self.remove_button = button("Return space", self.release)
        for control in (
            self.open_with_button,
            self.open_button,
            self.free_button,
            self.save_button,
            self.finish_button,
            self.remove_button,
        ):
            control.setStyleSheet("QPushButton {padding:9px 10px;}")
        layout.addWidget(
            row(
                self.open_with_button,
                self.open_button,
                self.free_button,
                None,
                self.save_button,
                self.finish_button,
                self.remove_button,
                gap=6,
            )
        )
        self.select()

    def read_page(self):
        page, layout = box(gap=9)
        self.pages.addWidget(page)
        self.title = text("", "section")
        layout.addWidget(row((self.title, 1), button("Close file", self.close_file, "outline")))
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.body.setLineWrapMode(QPlainTextEdit.NoWrap)
        layout.addWidget(self.body, 1)
        self.position = QLineEdit()
        self.position.setAccessibleName("Go to byte offset")
        self.position.setMaxLength(19)
        self.position.setMaximumWidth(153)
        self.position.returnPressed.connect(self.go)
        self.mode = button("Show text", self.toggle_mode, "mini")
        self.location = text("", "muted")
        layout.addWidget(
            row(
                button("Previous", lambda: self.read_at(self.offset - 4096), "mini"),
                self.position,
                button("Go", self.go, "mini"),
                button("Next", lambda: self.read_at(self.offset + 4096), "mini"),
                None,
                self.location,
                self.mode,
                gap=5,
            )
        )
        self.reader_with_button = button("Open with…", self.choose_app, "dark", "open")
        self.external = button("Open in browser", self.open_browser)
        self.folder_button = button("Open as folder", self.open_folder)
        layout.addWidget(
            row(
                self.reader_with_button,
                self.external,
                self.folder_button,
                None,
                text("Read only  /  4 KiB per page", "tiny"),
            )
        )
        layout.addWidget(
            text(
                "Open as folder shows only this file. Other apps may read or cache the "
                "full file. Close those apps before choosing Close file.",
                "muted",
                True,
            )
        )

    def refresh_interfaces(self):
        self.network.clear()
        for address, label in interfaces().items():
            self.network.addItem(f"{short(label, 22)} · {address}", address)
        self.share.setEnabled(self.network.count() > 0)
        if not self.network.count():
            self.network.addItem("No private IPv4 adapter")

    def choose_host(self):
        path = QFileDialog.getExistingDirectory(
            self, "Choose a private local folder", "", QFileDialog.DontResolveSymlinks
        )
        if not path:
            return
        address = self.network.currentData()
        limit = self.limit.value() * 10**9
        self.host_folder.setText(str(Path(path) / "BorrowSpace Wireless"))
        self.work(
            "Starting private invitation",
            lambda tick: Host(Path(path), address, limit=limit).start(),
            self.host_started,
        )

    def host_started(self, host):
        self.host = host
        self.approved = host.trusted
        self.invite.setText(host.invite)
        self.pages.setCurrentIndex(1)
        self.stop.setText("Stop sharing")
        self.code.clear()
        self.poll()

    def keep_sharing(self):
        host = self.host
        if self.job or not host or not (host.trusted or host.status == "Connected"):
            return
        if not confirm(
            self,
            "Keep sharing after closing the window?",
            "Only this sharing session will stay open. Keep this computer awake. "
            "Discovery will stop. To end access, choose Stop sharing from the Borrow Space "
            "tray icon or the small sharing window. Open Wireless to manage the share. "
            "Quitting the app stops sharing. Nothing starts automatically at login.",
        ):
            return
        if host is not self.host or not (host.trusted or host.status == "Connected"):
            return
        if getattr(self.parent(), "background_sharing", None):
            self.parent().warn("Open Wireless to manage the existing share first.")
            return
        self.nearby.reset()
        Background(self)
        self.accept()

    def revoke_host(self):
        if not self.host or not self.approved:
            return
        vault = self.host.vault_id
        if not confirm(
            self,
            "Revoke pairing and stop sharing?",
            f"Stop access to Storage ID {vault[:8]} and remove the trusted borrower? "
            "Stored files are unchanged. You can still use a new invitation.",
        ):
            return
        self.disconnect_peer()
        store = TrustStore(self.parent().db.path.parent)
        self.work(
            "Revoking trusted borrower",
            lambda tick: store.forget(HOST, vault),
            lambda _: self.note.setText("Sharing stopped and pairing revoked."),
        )

    def connect_peer(self):
        code = self.code.text()
        self.code.clear()
        self.work("Connecting to host", lambda tick: Peer.connect(code), self.connected)

    def connected(self, peer):
        try:
            self.library = Library(self.parent().db.path.with_name("wireless.sqlite"))
        except Exception:
            peer.close()
            raise
        self.peer = peer
        self.badge.setText("Encrypted connection")
        self.stop.setText("Disconnect")
        self.refresh(
            "Choose Store files to send encrypted copies. Originals stay here until Free space."
        )

    def refresh(self, message):
        self.pages.setCurrentIndex(2)
        self.items = self.library.items(self.peer.vault_id)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.items))
        for i, item in enumerate(self.items):
            for col, value in enumerate(
                [
                    item.name,
                    amount(item.size),
                    "Linked"
                    if item.source and item.backed_up
                    else "Back up keys"
                    if item.source
                    else "No link",
                ]
            ):
                self.table.setItem(i, col, QTableWidgetItem(value))
        unit = "file" if len(self.items) == 1 else "files"
        self.summary.setText(f"{len(self.items):,} {unit}  ·  {amount(self.peer.free)} available")
        if self.items:
            self.table.selectRow(0)
        self.select()
        self.note.setText(message)

    def selected(self):
        return [
            self.items[i.row()]
            for i in self.table.selectionModel().selectedRows()
            if i.row() < len(self.items)
        ]

    def select(self):
        items = self.selected()
        single = len(items) == 1
        self.open_button.setEnabled(single)
        self.open_with_button.setEnabled(single)
        self.finish_button.setEnabled(single)
        self.save_button.setEnabled(single)
        self.remove_button.setEnabled(single)
        self.free_button.setEnabled(
            bool(items)
            and all(it.source and it.backed_up for it in items)
            and not self.parent().db.has_active()
        )
        if single:
            item = items[0]
            status = item.source or "Stored wirelessly · no linked local path"
            self.detail.setText(f"{short(status, 76)}   /   ID {item.oid[:8]}")
        elif items:
            self.detail.setText(
                f"{len(items)} files selected  ·  {amount(sum(i.size for i in items))}"
            )
        else:
            self.detail.setText(
                "Your file list is local. If you changed computers, choose Import keys."
            )

    def choose_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Choose ordinary, backed-up files",
            "",
            "Files (*)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if not paths:
            return

        def copy(tick):
            for i, path in enumerate(paths, 1):
                self.library.store(
                    self.peer, Path(path), lambda n, total: tick(n, total, i, len(paths))
                )

        self.work(
            "Storing encrypted copies",
            copy,
            lambda _: self.refresh(
                "Copies checked. Back up keys to a separate private drive before freeing local space."
            ),
        )

    def export_keys(self):
        if not self.items:
            return self.note.setText("Store files first.")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save keys to a separate private drive",
            "Wireless recovery.bskeys",
            f"{APP_NAME} keys (*.bskeys)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if not path:
            return
        key = password(self, True)
        if key:
            vault = self.peer.vault_id
            self.work(
                "Protecting recovery keys",
                lambda tick: self.library.backup(vault, Path(path), key),
                lambda _: self.refresh(
                    "Keep this backup and its password safe. New files need a new backup."
                ),
            )

    def import_keys(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a trusted key backup",
            "",
            f"{APP_NAME} keys (*.bskeys)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if path and (key := password(self)):
            vault = self.peer.vault_id
            self.work(
                "Recovering file records",
                lambda tick: self.library.recover(vault, Path(path), key),
                lambda n: self.refresh(
                    f"Recovered {n} records. Old backups can list files already returned."
                ),
            )

    def free_space(self):
        items = self.selected()
        if not items or self.parent().db.has_active():
            return
        if confirm(
            self,
            "Remove local originals?",
            f"Remove {len(items)} local file(s) after checking every byte against the host? "
            "Each original is removed as soon as its own check passes. Confirm you have "
            "a separate file backup, the protected keys and their password.",
        ):

            def free(tick):
                for i, item in enumerate(items, 1):
                    self.library.free_local(
                        self.peer, item, lambda n, total: tick(n, total, i, len(items))
                    )

            self.work(
                "Verifying before local removal",
                free,
                lambda _: self.refresh(
                    "Local originals removed. Reconnect this host folder to read or bring files back."
                ),
            )

    def save(self, finish):
        (item,) = self.selected()
        folder = QFileDialog.getExistingDirectory(
            self,
            "Choose a folder with no file of the same name",
            "",
            QFileDialog.DontResolveSymlinks,
        )
        if not folder:
            return
        if finish and not confirm(
            self,
            "Bring back this file?",
            "After verifying the local file, remove the encrypted copy from the host?",
        ):
            return
        self.work(
            "Bringing back" if finish else "Saving a copy",
            lambda tick: self.library.save(self.peer, item, Path(folder), finish=finish, tick=tick),
            lambda path: self.refresh("Verified local file · " + short(str(path), 80)),
        )

    def release(self):
        (item,) = self.selected()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a matching local copy",
            item.source,
            "Files (*)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if path and confirm(
            self,
            "Return space to the host?",
            "Remove the wireless copy only if this local file matches exactly?",
        ):
            self.work(
                "Checking local copy",
                lambda tick: self.library.release(self.peer, item, Path(path)),
                lambda _: self.refresh("The local copy was kept. Host space returned."),
            )

    def prepare_reader(self, item):
        self.reader = Reader(self.peer, item)
        self.offset = 0
        self.data = b""
        self.position.setText("0")
        self.location.clear()
        suffix = Path(item.name).suffix.lower()[1:]
        self.external.setEnabled(suffix in _INLINE)
        self.plain = suffix in {"md", "txt", "csv", "json", "log", "xml", "yaml", "toml", "py"}
        self.title.setText(short(item.name, 54) + "  ·  " + amount(item.size))
        self.pages.setCurrentIndex(3)

    def open_reader(self):
        if len(self.selected()) != 1 or self.job or self.reader:
            return
        self.prepare_reader(self.selected()[0])
        self.read_at(0)

    def choose_app(self, *, automatic=False):
        if self.job or not self.peer or self.peer.closed:
            return
        reader, peer = self.reader, self.peer
        if not reader and len(self.selected()) != 1:
            return
        item = reader.item if reader else self.selected()[0]
        choice = open_with.choose(self, item.name, automatic=automatic)
        # Polling can disconnect a host while the picker is visible.
        if not choice or self.peer is not peer or peer.closed or self.reader is not reader:
            return
        if choice.copy_to:

            def save(tick):
                with closing(Reader(peer, item, streaming=False)) as source:
                    file = Access(item.name, item.size, source.read)
                    return choice.save(file, tick, expected=item.digest)

            def saved(path):
                choice.open_saved(self, path, stopped=job.stop.is_set())

            self.work("Saving a verified copy", save, saved)
            job = self.job
            return
        if not reader:
            self.prepare_reader(item)
            self.body.setPlainText("Choose Go to preview bytes here while the file is open.")
            self.mode.setText("Show bytes" if self.plain else "Show text")
        active = self.reader
        existing_bridge, existing_mount = self.bridge, self.mount

        def failed():
            if self.peer is not peer or self.reader is not active:
                return
            if not reader:
                self.close_file()
            elif not existing_bridge:
                self.stop_bridge()

        def opened(mount):
            self.mount = mount
            if self.peer.closed:
                self.disconnect_peer()
                return
            launched = choice.open(self, access, mount)
            if self.peer is not peer or self.reader is not active:
                return
            if not launched:
                if mount and not existing_mount and reader:
                    self._unmount()
                failed()
                return
            self.note.setText(
                f"Read only in {choice.viewer.label}. Close it in the app before choosing Close file."
            )

        try:
            if choice.viewer.streams:
                self.start_bridge()
                access = self.bridge
                opened(self.mount)
            else:
                access = Access(item.name, item.size, self.reader.read)
                if self.mount:
                    if not self.mount.running:
                        self.note.setText(
                            "Folder disconnected. Choose Close file, then reopen the file."
                        )
                        return
                    opened(self.mount)
                else:
                    self.work(
                        "Opening in app",
                        lambda tick: choice.method.mount(access),
                        opened,
                        cleanup=failed,
                    )
        except (OSError, ValueError):
            failed()
            self.parent().warn("Could not open the file. Check your connection and try again.")

    def go(self):
        if self.position.text().isascii() and self.position.text().isdigit():
            self.read_at(int(self.position.text()))

    def read_at(self, offset):
        if self.job:
            return
        if offset >= self.reader.item.size:
            self.note.setText("Enter a byte offset inside the file.")
            self.position.setText(str(self.offset))
            return
        offset = max(0, offset)
        size = min(4096, self.reader.item.size - offset)
        self.position.setText(str(offset))

        def loaded(data):
            self.offset = offset
            self.show_bytes(data)

        self.work("Reading", lambda tick: self.reader.read(offset, size), loaded)

    def toggle_mode(self):
        self.plain = not self.plain
        if not self.data:
            self.read_at(0)
            return
        self.show_bytes(self.data)

    def show_bytes(self, data):
        self.data = data
        self.location.setText(f"Bytes {self.offset:,} – {self.offset + len(data) - 1:,}")
        self.mode.setText("Show bytes" if self.plain else "Show text")
        if self.plain:
            view = data.decode(errors="replace")
        else:
            lines = []
            for n in range(0, len(data), 16):
                group = data[n : n + 16]
                chars = "".join(chr(c) if 32 <= c < 127 else "." for c in group)
                lines.append(f"{self.offset + n:08x}   {group.hex(' '):47}   {chars}")
            view = "\n".join(lines)
        self.body.setPlainText(view)
        self.note.setText(
            "Verified on demand. Go to a byte offset or open the file in a compatible viewer."
        )

    def start_bridge(self):
        if not self.bridge:
            item = self.reader.item
            self.bridge = Access(item.name, item.size, self.reader.read).start()

    def stop_bridge(self):
        if self.bridge:
            self.bridge.close()
            self.bridge = None

    def open_browser(self):
        if not confirm(
            self,
            "Open in your default browser?",
            "The browser receives a temporary local link. It may keep the name or link "
            "in history and cache or download the file. Close the tab before closing this file.",
        ):
            return
        existing = self.bridge
        try:
            self.start_bridge()
            if not QDesktopServices.openUrl(QUrl.fromEncoded(self.bridge.url.encode())):
                raise OSError("No browser could open this file.")
            self.note.setText("Keep this window open. Close file ends the temporary local link.")
        except (OSError, ValueError) as exc:
            if not existing:
                self.stop_bridge()
            self.parent().warn(exc)

    def open_folder(self):
        if self.job or not self.reader:
            return
        if self.mount:
            if self.mount.running:
                self.folder_ready(self.mount)
            else:
                self.note.setText("Folder disconnected. Choose Close file, then reopen the file.")
            return
        reader = self.reader
        method = open_with.folder_method(self, confirm)
        if not method or self.reader is not reader or self.job:
            return

        def start(tick):
            item = reader.item
            return method.mount(Access(item.name, item.size, reader.read))

        self.work("Opening the read-only folder", start, self.folder_ready)

    def folder_ready(self, mount):
        self.mount = mount
        if self.peer and self.peer.closed:
            self.disconnect_peer()
            return
        self.note.setText(
            "This file is read only. Close other apps using it before you disconnect."
        )
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(mount.path))):
            self.note.setText("Open this folder in your file manager · " + str(mount.path))

    def _unmount(self):
        try:
            self.mount.close()
        except OSError:
            # Stop serving data immediately, even if an app still has
            # the disconnected folder open. Keep the mount for retry.
            self.pages.setEnabled(False)
            self.stop.setText("Retry unmount")
            self.note.setText("Close apps using the folder, then choose Retry unmount.")
            self._release_reader()
            return False
        warning = getattr(self.mount, "cleanup_warning", None)
        self.mount = None
        self.pages.setEnabled(True)
        if isinstance(warning, str) and warning:
            self.parent().warn(warning)
        self.stop.setText("Disconnect" if self.peer else "Close")
        return True

    def _release_reader(self):
        self.stop_bridge()
        if self.reader:
            self.reader.close()
        self.reader = None
        self.data = b""
        self.body.clear()

    def end_read(self):
        if self.mount and not self._unmount():
            return False
        self._release_reader()
        return True

    def close_file(self):
        if self.end_read():
            self.refresh("File closed.")

    def work(self, title, fn, done, *, cleanup=None):
        if self.job:
            return
        self.note.setText(title + "…")
        self.started = time.monotonic()
        self.operation = title
        self.after = done
        self.cleanup = cleanup
        self.pages.setEnabled(False)
        self.stop.setText("Stop")
        self.bar.show()
        self.bar.setRange(0, 0)

        def run(cancel, report):
            def tick(n, total, index=1, count=1):
                if cancel():
                    raise InterruptedError("Stopped. Check the library before trying again.")
                report((n, total, index, count))

            return fn(tick)

        self.job = Worker(run)
        self.job.finished.connect(self.finished_job, Qt.QueuedConnection)
        self.job.start()

    @Slot()
    def finished_job(self):
        job, self.job = self.job, None
        callback, self.after = self.after, None
        cleanup, self.cleanup = self.cleanup, None
        self.bar.hide()
        self.pages.setEnabled(True)
        self.stop.setEnabled(True)
        self.stop.setText("Disconnect" if self.peer else ("Stop sharing" if self.host else "Close"))
        job.work = None
        error, job.error = job.error, None
        job.deleteLater()
        try:
            if job.stop.is_set() and hasattr(job.result, "close"):
                if self.reader:
                    # A cancelled folder or viewer can finish mounting before
                    # we see Stop. Own it until unmount succeeds.
                    self.mount = job.result
                    if not self._unmount():
                        return
                else:
                    job.result.close()
                if cleanup:
                    cleanup()
                self.note.setText("Stopped.")
                return
            if error:
                if cleanup:
                    cleanup()
                raise error
            callback(job.result)
        except Exception as exc:
            if self.peer and self.peer.closed:
                self.disconnect_peer()
            elif self.peer and self.pages.currentIndex() == 2:
                self.refresh(
                    "Check completed files before continuing. Reconnect if the host is offline."
                )
            elif self.reader:
                if not (self.bridge or self.mount or getattr(self, "data", None)):
                    self.close_file()
                else:
                    self.position.setText(str(self.offset))
                self.note.setText("Could not finish. Check the connection and retry.")
            else:
                self.note.setText("Check the folder and private invitation, then try again.")
            # Never render exception text as rich text or expose invites.
            self.parent().warn(
                str(exc)
                if isinstance(exc, (OSError, ValueError))
                else "Operation failed. Reconnect and try again."
            )

    def poll(self):
        if self.job:
            event = self.job.take_progress()
            if event:
                n, total, index, count = event
                self.bar.setRange(0, 1000)
                self.bar.setValue(1000 * n // max(total, 1))
                speed = amount(int(n / max(0.1, time.monotonic() - self.started)))
                self.note.setText(
                    f"{self.operation} · {index}/{count} · {amount(n)} of {amount(total)} · {speed}/s"
                )
        elif self.mount and not self.reader:
            # Wait for explicit retry instead of retrying each timer tick.
            return
        elif self.peer and self.peer.closed:
            if self.disconnect_peer():
                self.note.setText(
                    "Connection ended. Reconnect with a new invitation from the same host folder."
                )
        elif self.mount and not self.mount.running:
            self.note.setText("Folder disconnected. Choose Close file, then reopen the file.")
        elif self.host:
            self.badge.setText(self.host.status)
            self.nearby.update()
            self.background.setVisible(self.host.trusted or self.host.status == "Connected")
            if self.invite.text() and not self.host.invite:
                self.invite.clear()
            self.invite.setVisible(bool(self.host.invite))
            self.invite_note.setVisible(bool(self.host.invite))
            storage_id = f"Storage ID {self.host.vault_id[:8]}"
            connected = self.host.status == "Connected"
            pending = self.host.pending
            self.approve.setVisible(bool(pending and not self.approved))
            self.forget_host.setVisible(self.approved)
            target = self.host.return_target
            self.return_space.setVisible(
                connected and self.host.extended and (self.host.used > 0 or target is not None)
            )
            self.return_all.setVisible(
                connected and self.host.extended and self.host.used > 0 and target is None
            )
            self.return_space.setText(
                "Cancel request" if target is not None else "Request space back"
            )
            detail = []
            if self.host.trusted:
                detail.append(f"Trusted sharing  ·  {self.host.address}:{self.host.port}")
            elif self.approved:
                detail.append("Pairing saved. Next time choose Trusted sharing → Share again.")
            elif pending:
                detail.append(f"Pairing request  ·  {pending.code}")
            if connected and self.host.extended:
                detail.append(f"{amount(self.host.used)} in use")
                if target is not None:
                    need = self.host.requested_bytes
                    detail.append(
                        f"Return request  ·  {amount(need)} remaining. Ask the borrower to refresh."
                        if need
                        else "Return complete. The reduced limit applies until you stop sharing."
                    )
            self.trust_note.setVisible(bool(detail))
            self.trust_note.setText("\n".join(detail))
            if self.host.invite:
                self.host_info.setText(
                    "Choose Make visible to compare codes nearby, or share this invitation "
                    "privately within 10 minutes."
                )
                self.note.setText(f"{storage_id} · Waiting for one borrower on a private network.")
            elif self.host.trusted and self.host.status == "Waiting":
                self.host_info.setText(
                    "Waiting for your paired computer. There, open Virtual drive → Tools "
                    "→ Trusted computers and choose Connect."
                )
                self.note.setText(f"{storage_id} · No invitation needed. Stop sharing ends access.")
            elif connected:
                self.host_info.setText(
                    "A borrower is connected. Keep this folder and computer available."
                )
                self.note.setText(f"{storage_id} · Sharing now. Stop sharing ends the connection.")
            elif self.host.status == "Reconnecting":
                self.host_info.setText(
                    "The virtual drive lost its connection. Waiting briefly for the same borrower."
                )
                self.note.setText(f"{storage_id} · Stop sharing prevents reconnection.")
            else:
                self.host_info.setText(
                    "Sharing ended. Use the same folder and a new invitation to reconnect."
                )
                self.note.setText("Files stay encrypted on this computer.")

    def stop_or_close(self):
        if self.job:
            self.job.stop.set()
            self.stop.setEnabled(False)
            self.note.setText("Stopping after the current step…")
            return
        if self.mount and not self.reader and self.peer and not self.peer.closed:
            self.close_file()
        elif self.host or self.peer or self.mount:
            self.disconnect_peer()
        else:
            self.reject()

    def disconnect_peer(self):
        self.nearby.reset()
        if self.host:
            self.host.close()
            self.host = None
        self.approved = False
        if self.peer:
            self.peer.close()
            self.peer = None
        self.end_read()
        self.items = []
        self.table.setRowCount(0)
        self.library = None
        self.invite.clear()
        self.code.clear()
        self.pages.setCurrentIndex(0)
        self.badge.setText("Not connected")
        if self.mount:
            return False
        self.stop.setText("Close")
        self.note.setText("Disconnected. Use the original host folder when reconnecting.")
        return True

    def done(self, result):
        if self.job:
            self.stop_or_close()
            return
        if not self.disconnect_peer():
            return
        self.clock.stop()
        super().done(result)
