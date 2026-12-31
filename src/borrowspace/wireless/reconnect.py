"""Opt-in reconnection of individually unlocked, trusted virtual drive locations."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from time import monotonic

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit

from .peer import PoolPeer, _address, _interrupt
from .trust import BORROWER, Pairing, TrustStore


@dataclass
class _Grant:
    identity: Pairing = field(repr=False)
    address: str = field(repr=False)
    due: float = 0
    delay: int = 2


class _Attempt:
    """Never touch widgets or change the live library from the retry thread."""

    def __init__(self, vault, grant, peer):
        self.vault = vault
        self.peer = peer
        self.candidate = None
        self.changed = self.invalid = False
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.cancelled = False
        self.socket = None
        threading.Thread(
            target=self._run, args=(grant,), name="trusted-reconnect", daemon=True
        ).start()

    def watch(self, sock):
        with self.lock:
            if self.cancelled:
                raise OSError("Connection cancelled.")
            self.socket = sock

    def cancel(self):
        with self.lock:
            self.cancelled = True
            _interrupt(self.socket)
            peer, self.candidate = self.candidate, None
        if peer:
            peer.close()

    def _run(self, grant):
        candidate = None
        try:
            if self.peer:
                before = self.peer.free, self.peer.requested_bytes
                self.peer.refresh()
                self.changed = before != (self.peer.free, self.peer.requested_bytes)
            else:
                candidate = PoolPeer.connect_trusted(
                    grant.identity, grant.address, watch=self.watch
                )
        except TimeoutError:
            # Waiting behind an active transfer can time out on a healthy peer.
            pass
        except OSError:
            # A host can refuse the probe after its drive is unplugged while
            # the socket is still alive. Match the manual Refresh behavior.
            if self.peer:
                self.peer.close()
        except Exception:
            # Malformed addresses, expired credentials and unexpected failures
            # need user intervention. Never log credentials or retry an unsafe fallback.
            self.invalid = True
        finally:
            with self.lock:
                self.socket = None
                if not self.cancelled:
                    self.candidate, candidate = candidate, None
            if candidate:
                candidate.close()
            self.done.set()


class Reconnect(QObject):
    """Keep automatic connections scoped to one visible Virtual drive session."""

    def __init__(self, parent):
        super().__init__(parent)
        self.panel = parent
        self.store = TrustStore(parent.parent().db.path.parent)
        self.active = {}
        self.asked = set()
        self.pending = []
        self.attempt = None
        self.stopped = False
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.tick)

    def update(self, drives):
        if self.stopped:
            return
        registered = {d.vault_id for d in drives if d.wireless}
        for vault in (set(self.active) | set(self.pending)) - registered:
            self.pause(vault)
        for vault in sorted(registered - self.asked):
            self.asked.add(vault)
            try:
                if self.store.asks(vault):
                    self.pending.append(vault)
            except (OSError, ValueError):
                # A missing or unreadable preference must never authorize a dial.
                continue
        if self.pending and not self.timer.isActive():
            self.timer.start()

    def unlock(self, vault, override="", *, enable=False):
        self.pause(vault)
        password, accepted = QInputDialog.getText(
            self.panel,
            "Automatic reconnect",
            f"Storage ID {vault[:8]} · Enter your local pairing password to reconnect "
            "automatically while Virtual drive is open. Cancel to skip this session.",
            QLineEdit.Password,
        )
        if not accepted or not password or self.stopped:
            return

        def unlock(tick):
            identity = self.store.load(BORROWER, vault, password)
            address = str(_address(override or identity.address, False))
            identity.context(BORROWER)
            if enable:
                self.store.set_prompt(vault, True)
            return _Grant(identity, address)

        def unlocked(grant):
            if not self.stopped:
                self.active[vault] = grant
                self.timer.start()
                self.panel.note.setText(
                    f"Automatic reconnect on for {vault[:8]}. Start Trusted sharing on the host."
                )

        self.panel.work("Unlocking trusted computer", unlock, unlocked)

    def tick(self):
        panel = self.panel
        if (
            self.stopped
            or not panel.isVisible()
            or panel.job
            or panel.mount
            or panel.bridge
            or QApplication.activeModalWidget() not in (None, panel)
        ):
            return
        if self.attempt:
            if self.attempt.done.is_set():
                current, self.attempt = self.attempt, None
                self._finish(current)
            return
        if self.pending:
            self.unlock(self.pending.pop(0))
            return
        now = monotonic()
        for vault, grant in sorted(self.active.items(), key=lambda row: row[1].due):
            if grant.due > now:
                break
            peer = panel.pool.peers.get(vault)
            self.attempt = _Attempt(vault, grant, peer if peer and not peer.closed else None)
            break

    def _finish(self, attempt):
        vault = attempt.vault
        grant = self.active.get(vault)
        panel = self.panel
        drive = next((d for d in panel.drives if d.vault_id == vault), None)
        if self.stopped or grant is None or not drive:
            attempt.cancel()
            return
        if attempt.invalid:
            self.pause(vault)
            panel.refresh("Automatic reconnect paused. Check the pairing in Trusted computers.")
            return
        now = monotonic()
        grant.due = now + 20
        if attempt.peer:
            if attempt.peer.closed:
                grant.due = now
                panel.refresh(f"Storage {vault[:8]} disconnected. Automatic reconnect is on.")
            elif attempt.changed:
                panel.refresh()
            return
        if not attempt.candidate:
            grant.due = now + grant.delay
            grant.delay = min(60, 2 * grant.delay)
            if drive.online:
                panel.refresh(f"Storage {vault[:8]} disconnected. Automatic reconnect is on.")
            return
        existing = panel.pool.peers.get(vault)
        if existing and not existing.closed:
            attempt.cancel()
            return
        grant.delay = 2

        def attach(tick):
            try:
                return panel.pool.reconnect(drive.id, attempt.candidate)
            except BaseException:
                attempt.cancel()
                raise

        panel.work(
            "Reconnecting trusted computer",
            attach,
            lambda member: panel.refresh("Trusted computer reconnected.", drive_id=member.id),
        )

    def pause(self, vault):
        self.active.pop(vault, None)
        self.asked.add(vault)
        if vault in self.pending:
            self.pending.remove(vault)
        if self.attempt is not None and self.attempt.vault == vault:
            self.attempt.cancel()
            self.attempt = None
        if not self.active and not self.pending:
            self.timer.stop()

    def retry(self, vault, override):
        """Change only the temporary endpoint of an already unlocked pairing."""
        grant = self.active.get(vault)
        if self.stopped or not grant:
            return
        address = str(_address(override or grant.address, False))
        # Cancel an old in-flight dial before it can attach or restore its backoff.
        self.pause(vault)
        self.active[vault] = _Grant(grant.identity, address)
        self.timer.start()
        self.panel.note.setText(f"Retrying {vault[:8]} with the unlocked pairing.")

    def stop(self):
        self.stopped = True
        self.timer.stop()
        for vault in list(self.active):
            self.pause(vault)
        self.pending.clear()
