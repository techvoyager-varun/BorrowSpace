"""Qt controls for temporary local advertisements and explicit approval."""

import time

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QListWidget,
    QVBoxLayout,
)

from ..widgets import button, line, row, text
from . import nearby
from .peer import _address


def adapters():
    flags = QNetworkInterface.InterfaceFlag
    for device in QNetworkInterface.allInterfaces():
        if not device.flags() & flags.IsUp or device.flags() & flags.IsLoopBack:
            continue
        for entry in device.addressEntries():
            address = entry.ip().toString()
            prefix = entry.prefixLength()
            try:
                _address(address, False)
            except ValueError:
                continue
            if 0 < prefix <= 32:
                yield nearby.Adapter(address, prefix), device.humanReadableName()


def display_name(label):
    return f"{label[:4]} {label[4:8]}"


def compare(parent, code):
    from .dialog import confirm

    return confirm(
        parent,
        "Do all eight groups match?",
        f"{code}\n\nCheck this code directly on both screens. Choose Yes only if all "
        "eight groups match and you requested this connection. Approval grants access "
        "for one session. If the codes differ, stop discovery.",
    )


class Visible:
    """Run the host control inside the existing Wireless screen."""

    def __init__(self, parent, layout):
        self.parent = parent
        self.offer = self.prompt = None
        self.explain = text("", "muted", True)
        self.code = text("", "strong", True)
        self.toggle = button("Make visible", self.toggle_offer)
        self.approve = button("Compare codes", self.confirm_request, "dark")
        self.deny = button("Decline", self.decline)
        self.controls = row((self.code, 1), self.deny, self.approve)
        layout.addWidget(self.explain)
        layout.addWidget(self.controls)
        self.reset()

    def toggle_offer(self):
        from .dialog import confirm

        if self.offer:
            self.reset()
            return
        host = self.parent.host
        if not host or not confirm(
            self.parent,
            "Be visible for two minutes?",
            "Use a trusted private network. People on this adapter can see a temporary "
            "number and your network address. Your name, invitation and files stay private.\n\n"
            + (
                "Only your saved borrower can connect."
                if host.trusted
                else "Compare codes on both screens before approving one nearby connection."
            ),
        ):
            return
        adapter = next((a for a, _ in adapters() if a.address == host.address), None)
        if adapter is None:
            self.parent.parent().warn("The selected adapter changed. Start sharing again.")
            return
        try:
            self.offer = nearby.Offer(host, adapter).start()
        except (OSError, ValueError):
            self.parent.parent().warn(
                "Discovery is unavailable. Check your network adapter or use the private invitation."
            )
            return
        self.toggle.setText("Stop discovery")
        self.update()

    def confirm_request(self):
        prompt = self.prompt
        if not prompt or prompt.accepted.is_set():
            return
        code = prompt.code
        if not compare(self.parent, code):
            prompt.close()
            return
        if prompt is self.prompt:
            prompt.confirm(code)

    def decline(self):
        if self.prompt:
            self.prompt.close()

    def reset(self):
        if self.offer:
            self.offer.close()
        self.offer = self.prompt = None
        self.code.clear()
        self.explain.clear()
        self.controls.hide()
        self.explain.hide()
        self.toggle.setText("Make visible")

    def update(self):
        host = self.parent.host
        waiting = bool(host and host.status == "Waiting")
        self.toggle.setVisible(waiting)
        if not waiting:
            if self.offer or self.explain.text():
                self.reset()
            return
        if not self.offer:
            return
        if self.offer.stopped.is_set():
            message = self.offer.message or "Visibility ended. Choose Make visible to try again."
            self.reset()
            self.explain.setText(message)
            self.explain.show()
            return
        remaining = max(0, int(self.offer.deadline - time.monotonic()))
        name = display_name(self.offer.label)
        self.explain.setText(
            f"Visible as {name}  ·  {remaining}s remaining  ·  Choose Find nearby on the borrower."
        )
        self.explain.show()
        prompt = self.offer.approval
        self.prompt = prompt if prompt and prompt.code else None
        self.controls.setVisible(bool(self.prompt))
        if self.prompt:
            approved = self.prompt.accepted.is_set()
            self.approve.setVisible(not approved)
            self.code.setText(
                self.prompt.code + ("\nWaiting for the other screen." if approved else "")
            )


class Picker(QDialog):
    """An announcement never initiates a connection. The user picks one entry."""

    def __init__(self, parent, trusted):
        super().__init__(parent)
        self.setWindowTitle("Find nearby")
        self.setMinimumWidth(480)
        self.resize(555, 425)
        self.roster = self.request = self.result_value = None
        self.trusted = trusted
        self.timer = QTimer(self)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.poll)
        self.until = 0
        form = QVBoxLayout(self)
        form.setSpacing(11)
        form.setContentsMargins(22, 20, 22, 20)
        form.addWidget(text("Find nearby", "section"))
        self.help = text(
            "On the lender, choose Wireless → Trusted sharing → Share again, then Make visible. "
            "The saved pairing will check its identity when you connect."
            if trusted
            else "On the lender, choose Wireless → Share space → Make visible. Select the number "
            "shown there. Check the codes before agreeing to a connection.",
            "body",
            True,
        )
        form.addWidget(self.help)
        self.network = QComboBox()
        self.network.setAccessibleName("Listen on a private adapter")
        self.network.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        form.addWidget(self.network)
        self.network.currentIndexChanged.connect(self.listen)
        self.devices = QListWidget()
        self.devices.setAccessibleName("Nearby sharing computers")
        self.devices.currentRowChanged.connect(self.update_button)
        form.addWidget(self.devices, 1)
        self.code = text("", "strong", True)
        self.code.hide()
        form.addWidget(self.code)
        self.note = text("", "muted", True)
        form.addWidget(self.note)
        form.addWidget(line())
        self.next = button(
            "Use address" if trusted else "Request access", self.request_access, "dark"
        )
        self.refresh = button("Listen again", self.refresh_networks)
        self.refresh.hide()
        self.cancel = button("Cancel", self.reject)
        form.addWidget(row(self.refresh, None, self.cancel, self.next))
        for action in (self.next, self.refresh, self.cancel):
            action.setAutoDefault(False)
        self.refresh_networks()

    def refresh_networks(self):
        # A laptop can leave Wi-Fi or receive a different address while the
        # picker is open. Do not reuse an adapter snapshot from the last try.
        previous = self.network.currentData()
        with QSignalBlocker(self.network):
            self.network.clear()
            for adapter, label in adapters():
                self.network.addItem(f"{label[:32]} · {adapter.address}", adapter)
                if adapter == previous:
                    self.network.setCurrentIndex(self.network.count() - 1)
        self.listen()

    def listen(self):
        self.stop()
        self.refresh.hide()
        self.devices.clear()
        self.next.setEnabled(False)
        self.next.setText("Use address" if self.trusted else "Request access")
        self.next.show()
        adapter = self.network.currentData()
        if not adapter:
            self.note.setText("No private IPv4 adapter found. Check Wi-Fi and try again.")
            self.refresh.show()
            return
        try:
            self.roster = nearby.Roster(adapter, self.trusted).start()
        except OSError:
            self.note.setText(
                "Could not listen on this adapter. Try another network or connect manually."
            )
            self.refresh.show()
            return
        self.note.setText(
            "Listening for two minutes. You can still connect manually if Wi-Fi blocks discovery."
        )
        self.until = time.monotonic() + nearby._LIFETIME
        self.timer.start()

    def update_button(self):
        self.next.setEnabled(self.devices.currentRow() >= 0)

    def poll(self):
        if self.request:
            request = self.request
            if request.done.is_set():
                if request.invite:
                    self.result_value = request.invite
                    self.accept()
                else:
                    self.stop()
                    self.devices.clear()
                    self.devices.setEnabled(True)
                    self.network.setEnabled(True)
                    self.code.clear()
                    self.code.hide()
                    self.next.hide()
                    self.refresh.show()
                    self.note.setText(
                        "Request ended. Choose Listen again or use a fresh private invitation."
                    )
                return
            code = request.approval.code
            if code:
                self.code.setText(code)
                self.code.show()
                if request.approval.accepted.is_set():
                    self.note.setText("Waiting for approval on the other computer.")
                    self.next.hide()
                else:
                    self.note.setText("Only approve if all eight groups match on both screens.")
                    self.next.setText("Compare codes")
                    self.next.setEnabled(True)
            return

        if not self.roster:
            return
        try:
            entries = self.roster.poll()
            if time.monotonic() >= self.until:
                raise TimeoutError
        except OSError:
            self.stop()
            self.devices.clear()
            self.next.setEnabled(False)
            self.refresh.show()
            self.note.setText(
                "Listening stopped. Check that the sharing computer is still visible."
            )
            return
        current = [self.devices.item(n).data(Qt.UserRole) for n in range(self.devices.count())]
        if current != entries:
            selected = self.devices.currentItem()
            old = selected.data(Qt.UserRole) if selected else None
            self.devices.clear()
            for i, device in enumerate(entries):
                self.devices.addItem(f"{display_name(device.label)}   ·   {device.address}")
                self.devices.item(i).setData(Qt.UserRole, device)
                if old == device:
                    self.devices.setCurrentRow(i)
            self.update_button()

    def request_access(self):
        if self.request:
            request = self.request
            code = request.approval.code
            if code and not request.approval.accepted.is_set():
                if not compare(self, code):
                    self.reject()
                elif self.request is request:
                    request.approval.confirm(code)
                    self.next.setEnabled(False)
            return
        # Expire stale announcements even if the user clicks immediately after
        # waking the computer, before the next scheduled poll.
        self.poll()
        selected = self.devices.currentItem()
        if not selected or not self.roster:
            return
        entry = selected.data(Qt.UserRole)
        if entry not in self.roster.entries:
            return
        if self.trusted:
            self.result_value = entry.address
            self.accept()
            return
        self.roster.close()
        self.roster = None
        self.network.setEnabled(False)
        self.devices.setEnabled(False)
        self.next.setEnabled(False)
        self.note.setText("Connecting to the selected computer…")
        self.request = nearby.Request(self.network.currentData(), entry).start()

    def stop(self):
        self.timer.stop()
        if self.roster:
            self.roster.close()
            self.roster = None
        if self.request:
            self.request.close()
            self.request = None

    def done(self, result):
        self.stop()
        super().done(result)


def find_nearby(parent, *, trusted=False):
    form = Picker(parent, trusted)
    try:
        if form.exec() == QDialog.Accepted:
            return form.result_value
    finally:
        form.stop()
        form.result_value = None
        form.deleteLater()
