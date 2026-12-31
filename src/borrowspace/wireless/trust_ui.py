"""Opt-in pairing. Discovered addresses never replace the pinned certificate."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from ..widgets import amount, button, line, row, text
from .nearby_ui import find_nearby
from .peer import Host, PoolPeer
from .trust import BORROWER, HOST, Pairing, TrustStore

_GB = 10**9


def request_hint(drive):
    size = getattr(drive.peer, "requested_bytes", 0) if drive.online else 0
    return f" · Host requests {amount(size)} back" if size else ""


def _unlock(parent, create):
    prompt = (
        "Choose a local pairing password · 12 characters minimum"
        if create
        else ("Enter the pairing password you set on this computer")
    )
    password, ok = QInputDialog.getText(parent, "Trusted computer", prompt, QLineEdit.Password)
    if not ok:
        return None
    if create:
        check, ok = QInputDialog.getText(
            parent, "Trusted computer", "Repeat your local pairing password", QLineEdit.Password
        )
        if not ok:
            return None
        if password != check or len(password) < 12:
            parent.parent().warn("Enter the same password twice with at least 12 characters.")
            return None
    return password


def _confirm(parent, title, message):
    from .dialog import confirm

    return confirm(parent, title, message)


class _Chooser(QDialog):
    def __init__(self, parent, hosting, saved, drives):
        super().__init__(parent)
        self.hosting = hosting
        self.saved = saved
        self.drives = drives
        self.action = ""
        self.setWindowTitle("Trusted computers")
        self.setObjectName("trustedComputers")
        self.setStyleSheet("""
            QDialog#trustedComputers { background: #f6f6f2; }
            QComboBox, QLineEdit {
                background: white; color: #22241f; border: 1px solid #d6d9d2;
                border-radius: 8px; padding: 7px; selection-background-color: #ab310b;
            }
            QComboBox QAbstractItemView { background: white; color: #22241f; }
        """)
        self.setMinimumWidth(430)
        self.resize(500, 360)
        form = QVBoxLayout(self)
        form.setContentsMargins(22, 20, 22, 20)
        form.setSpacing(12)
        form.addWidget(text("Trusted sharing" if hosting else "Trusted computers", "section"))
        form.addWidget(
            text(
                "Choose the storage you lent. Sharing starts only after you select its "
                "original folder and unlock the pairing."
                if hosting
                else "One pairing per shared folder. Each computer sets its own pairing password. "
                "The sharing computer must approve the same code.",
                "body",
                True,
            )
        )
        self.device = QComboBox()
        self.device.setAccessibleName("Storage ID")
        selected = parent.locations.selected() if not hosting else None
        for vault in sorted(set(drives).union(saved)):
            connected = vault in drives and drives[vault].online
            status = "Remembered" if vault in saved else "Invitation only"
            if connected:
                status += " · Connected"
            self.device.addItem(f"Storage ID {vault[:8]}  ·  {status}", vault)
            self.device.setItemData(self.device.count() - 1, vault, Qt.ToolTipRole)
            if selected and selected.vault_id == vault:
                self.device.setCurrentIndex(self.device.count() - 1)
        form.addWidget(self.device)
        self.info = text("", "muted", True)
        form.addWidget(self.info)
        self.address = QLineEdit()
        self.address.setMaxLength(15)
        self.address.setPlaceholderText("Optional · new private IPv4 address")
        self.address.setAccessibleName("New address if the host's address changed")
        self.find = button("Find nearby", self.find_host)
        self.address_row = row((self.address, 1), self.find)
        form.addWidget(self.address_row)
        self.automatic = button("Enable automatic reconnect", lambda: self.choose("enable"))
        self.resume = button("Resume automatic reconnect", lambda: self.choose("resume"))
        self.disable = button("Turn off automatic reconnect", lambda: self.choose("disable"))
        form.addWidget(self.automatic)
        form.addWidget(self.resume)
        form.addWidget(self.disable)
        form.addStretch()
        form.addWidget(line())
        self.forget = button("Forget", lambda: self.choose("forget"), "outline")
        close = button("Cancel", self.reject)
        self.primary = button("Remember", lambda: self.choose(self.mode), "dark")
        form.addWidget(row(self.forget, None, close, self.primary))
        self.device.currentIndexChanged.connect(self.update_choice)
        self.update_choice()

    def find_host(self):
        address = find_nearby(self, trusted=True)
        if address:
            self.address.setText(address)

    def update_choice(self):
        vault = self.device.currentData()
        saved = vault in self.saved
        drive = self.drives.get(vault)
        self.device.setVisible(self.device.count() > 0)
        self.forget.setVisible(saved)
        self.address.clear()
        self.address_row.setVisible(False)
        controller = None if self.hosting else self.parent().reconnect
        enabled = active = False
        if controller and saved:
            active = vault in controller.active
            try:
                enabled = active or controller.store.asks(vault)
            except (ValueError, OSError):
                enabled = True  # Permit clearing an invalid preference.
        self.automatic.setVisible(bool(controller and saved and drive and not enabled))
        self.disable.setVisible(enabled)
        self.resume.setVisible(bool(enabled and not active and drive))
        self.mode = ""
        if self.hosting:
            if saved:
                self.mode = "share"
                message = (
                    "Only the paired borrower can connect. The selected storage limit applies."
                )
            else:
                message = (
                    "No saved borrowers. Start with Share space. On your other computer, use "
                    "Virtual drive → Storage → Add computer, then Tools → Trusted computers "
                    "→ Remember."
                )
        elif drive is None:
            message = "Use Storage → Add computer to register a shared folder first."
        elif not saved and drive.online:
            self.mode = "remember"
            message = (
                "Request permission to reconnect without a new invitation. Compare the code "
                "on both computers before saving on the host."
            )
        elif saved and not drive.online:
            self.mode = "connect"
            self.address_row.setVisible(True)
            message = (
                "On the other computer, open Wireless → Trusted sharing → Share again. "
                "Use Find nearby if the address changed and the host chose Make visible."
            )
        elif saved:
            message = (
                "Saved here. The owner needs to approve pairing as well. Forget disconnects "
                "this computer and removes its local pairing."
            )
        else:
            message = "Reconnect with a fresh invitation before remembering this computer."
        if active:
            message = (
                "Automatic reconnect is on for this session. Turn it off to disconnect and "
                "stop future prompts."
            )
            offline = drive is not None and not drive.online
            self.mode = "retry" if offline else ""
            self.address_row.setVisible(offline)
            if offline:
                message = (
                    "Automatic reconnect is on. If the host moved, find it nearby or "
                    "enter its new private address for this session. Your pairing stays the same."
                )
        elif enabled and drive:
            message += " Automatic reconnect is paused until you unlock it."
        if drive:
            limit = amount(drive.limit) if drive.limit else "All available"
            message = f"{amount(drive.used)} used  ·  Limit {limit}\n{message}"
        self.info.setText(message)
        self.primary.setVisible(bool(self.mode))
        self.primary.setText(
            {
                "connect": "Connect",
                "share": "Share again",
                "remember": "Remember",
                "retry": "Retry now",
            }.get(self.mode, "")
        )

    def choose(self, action):
        if action:
            self.action = action
            self.accept()


def manage_computer(parent):
    """Open from the virtual drive's Tools page."""
    _manage(parent, hosting=False)


def manage_host(parent):
    """Open from Wireless, even without a network, so a pairing can be revoked."""
    _manage(parent, hosting=True)


def _manage(parent, hosting):
    if parent.job is not None:
        return
    role = HOST if hosting else BORROWER
    store = TrustStore(parent.parent().db.path.parent)
    try:
        saved = store.saved(role)
    except (OSError, ValueError):
        parent.parent().warn("Check the trusted computer folder in the app data directory.")
        return
    drives = {} if hosting else {d.vault_id: d for d in parent.drives if d.wireless}
    dialog = _Chooser(parent, hosting, saved, drives)
    try:
        if dialog.exec() != QDialog.Accepted:
            return
        action = dialog.action
        vault = dialog.device.currentData()
        override = dialog.address.text().strip()
    finally:
        dialog.deleteLater()
    if not vault or not action:
        return
    drive = drives.get(vault)

    if not hosting and action == "retry":
        try:
            parent.reconnect.retry(vault, override)
        except ValueError:
            parent.parent().warn("Use the private IPv4 address shown by the sharing computer.")
        return

    if not hosting and action in ("enable", "resume"):
        if action == "enable" and not _confirm(
            parent,
            "Enable automatic reconnect?",
            f"While Virtual drive is open, check Storage ID {vault[:8]} and retry its "
            "private address when offline. Only enable this for a trusted network. "
            "Each time you reopen Virtual drive, unlock this pairing or cancel to stay offline. "
            "Your password is never saved.",
        ):
            return
        parent.reconnect.unlock(vault, override, enable=action == "enable")
        return

    if not hosting and action == "disable":
        if not _confirm(
            parent,
            "Turn off automatic reconnect?",
            f"Disconnect Storage ID {vault[:8]} and stop retrying or prompting. "
            "Files and the saved pairing stay in place.",
        ):
            return
        parent.reconnect.pause(vault)

        def disable(tick):
            if drive and drive.online:
                parent.pool.disconnect(drive.id)
            store.set_prompt(vault, False)

        parent.work(
            "Turning off automatic reconnect",
            disable,
            lambda _: parent.refresh("Automatic reconnect is off. Files are unchanged."),
        )
        return

    if action == "forget":
        if not _confirm(
            parent,
            "Forget this computer?",
            f"Remove this computer’s pairing for Storage ID {vault[:8]}? "
            "Any current connection will end. Files and recovery keys stay in place. "
            "To pair again, start with a new invitation.",
        ):
            return
        if not hosting:
            parent.reconnect.pause(vault)

        def forget(tick):
            if drive and drive.online:
                parent.pool.disconnect(drive.id)
            store.forget(role, vault)

        message = "Pairing removed. Stored files are unchanged."
        parent.work(
            "Removing pairing",
            forget,
            lambda _: parent.note.setText(message) if hosting else parent.refresh(message),
        )
        return

    if action == "share":
        address = parent.network.currentData()
        if not address:
            parent.parent().warn("Select a private network adapter before sharing.")
            return
        folder = QFileDialog.getExistingDirectory(
            parent, "Choose the original shared folder", "", QFileDialog.DontResolveSymlinks
        )
        if not folder:
            return
        password = _unlock(parent, False)
        if not password:
            return
        limit = parent.limit.value() * _GB
        parent.host_folder.setText(str(Path(folder) / "BorrowSpace Wireless"))

        def share(tick):
            identity = store.load(HOST, vault, password)
            tick(0, 0)
            return Host(Path(folder), address, limit=limit, pairing=identity).start()

        parent.work("Starting trusted sharing", share, parent.host_started)
        return

    password = _unlock(parent, action == "remember")
    if not password:
        return
    if action == "connect":

        def connect(tick):
            identity = store.load(BORROWER, vault, password)
            tick(0, 0)
            try:
                peer = PoolPeer.connect_trusted(identity, override)
            except OSError:
                raise OSError(
                    "Could not connect to the trusted computer. Check Trusted sharing, "
                    "the original folder and the private address on the other computer."
                ) from None
            try:
                tick(0, 0)
                return parent.pool.reconnect(drive.id, peer)
            except BaseException:
                peer.close()
                raise

        parent.work(
            "Connecting to trusted computer",
            connect,
            lambda _: parent.refresh("Trusted computer connected.", drive_id=drive.id),
            cancellable=True,
        )
        return

    def remember(tick):
        pairing = Pairing.request(drive.peer)
        store.save(pairing, password)
        return pairing.code

    def ready(code):
        QMessageBox.information(
            parent,
            "Compare pairing codes",
            f"{code}\n\nCheck that this code matches on the sharing computer. "
            "Choose Approve pairing there only if it matches. "
            "Each device keeps its own password. Do not send either password.",
        )
        parent.refresh("Saved here. Complete approval on the sharing computer.", drive_id=drive.id)

    parent.work("Requesting a trusted pairing", remember, ready)


def approve_host(parent):
    host = parent.host
    pairing = host.pending if host else None
    if not pairing:
        return
    if not _confirm(
        parent,
        "Approve this borrower?",
        f"Compare this code on both computers.\n\n{pairing.code}\n\n"
        "Approve only if they match. When you start Trusted sharing, this computer can "
        "access and remove stored objects it knows in this folder. Store files separately "
        "if you have another borrower.",
    ):
        return
    password = _unlock(parent, True)
    if not password:
        return
    store = TrustStore(parent.parent().db.path.parent)

    def save(tick):
        tick(0, 0)
        if host.pending is not pairing:
            raise ValueError("This pairing request ended. Use a fresh invitation.")
        store.save(pairing, password)

    def ready(_):
        parent.approved = True
        parent.stop.setText("Stop sharing")
        parent.poll()

    parent.work("Saving trusted borrower", save, ready)


def request_space(parent, *, all_used=False):
    host = parent.host
    if not host:
        return
    if host.return_target is not None:
        if _confirm(parent, "Cancel return request?", "Restore the original storage limit?"):
            try:
                host.request_return(0)
            except ValueError as exc:
                parent.parent().warn(str(exc))
        return
    used = host.used
    if not used:
        return
    if all_used:
        if _confirm(
            parent,
            "Request all space back?",
            f"Ask for all {amount(used)} back and stop accepting new writes. "
            "The borrower must move their files. Nothing will be deleted.",
        ):
            try:
                host.request_all()
            except ValueError as exc:
                parent.parent().warn(str(exc))
        return
    size, ok = QInputDialog.getDouble(
        parent,
        "Request space back",
        f"{amount(used)} in use. Request up to this amount in GB.\n"
        "The borrower must refresh storage and move the data. No files will be deleted.\n"
        "This request lasts until you stop sharing or cancel it.",
        ((used + 999999) // 1000000) / 1000,
        0.001,
        ((used + 999999) // 1000000) / 1000,
        3,
    )
    if ok:
        try:
            host.request_return(min(used, round(size * _GB)))
        except ValueError as exc:
            parent.parent().warn(str(exc))
