"""Opt-in, one-link advertisements. Never advertise invitations or saved identities.

A nearby address is only a hint. To avoid copying an invitation by hand, both
people must compare fresh TLS certificate fingerprints and approve. Saved
pairings bypass this handoff and use their existing pinned TLS connection.
"""

from __future__ import annotations

import hashlib
import ipaddress
import secrets
import select
import socket
import struct
import threading
import time
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass

from .peer import _address, _interrupt, _parse, _recv, _remaining
from .trust import BORROWER, HOST, MAX_CERT, PORT, _generate, mutual_context

_GROUP = "239.255.86.83"
_UDP_PORT = 48621
_MAGIC = b"BS-Near\x01"
_PACKET = struct.Struct("!8s8sBH")
_LENGTH = struct.Struct("!H")
_PROTOCOL = "borrowspace-nearby/1"
_LIFETIME = 120
_EXPIRE = 6
_MAX_ROWS = 32
_HANDSHAKE = 8
_REVIEW = 60
_ERROR = "Could not confirm this computer. Try again or use a private invitation."


@dataclass(frozen=True)
class Adapter:
    address: str
    prefix: int
    loopback: bool = False  # Only for local transport tests.

    def accepts(self, source):
        try:
            local = _address(self.address, self.loopback)
            remote = _address(source, self.loopback)
            subnet = ipaddress.IPv4Network((local, self.prefix), strict=False)
            return (
                1 <= self.prefix <= 32
                and remote in subnet
                and (
                    self.prefix >= 31
                    or remote not in (subnet.network_address, subnet.broadcast_address)
                )
                and (self.loopback or remote != local)
            )
        except ValueError:
            return False


@dataclass(frozen=True)
class Announcement:
    address: str
    port: int
    label: str
    trusted: bool


class Roster:
    """Only listen while the picker is open. No probes, DNS or saved records."""

    def __init__(self, adapter, trusted):
        self.adapter = adapter
        self.trusted = trusted
        self.entries = {}
        self.sock = None

    def start(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", _UDP_PORT))
            group = socket.inet_aton(_GROUP) + socket.inet_aton(self.adapter.address)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, group)
            sock.setblocking(False)
        except BaseException:
            sock.close()
            raise
        self.sock = sock
        return self

    def record(self, data, source, now):
        if len(data) != _PACKET.size or not self.adapter.accepts(source):
            return
        magic, tag, kind, port = _PACKET.unpack(data)
        if magic != _MAGIC or kind != int(self.trusted):
            return
        if (self.trusted and port != PORT) or not 1024 <= port <= 65535:
            return
        item = Announcement(source, port, tag.hex().upper(), self.trusted)
        if item in self.entries or len(self.entries) < _MAX_ROWS:
            self.entries[item] = now

    def poll(self):
        now = time.monotonic()
        for item, last in list(self.entries.items()):
            if now - last > _EXPIRE:
                del self.entries[item]
        if self.sock:
            # A noisy local network must not monopolize the Qt event loop.
            for _ in range(_MAX_ROWS):
                try:
                    data, (address, _) = self.sock.recvfrom(_PACKET.size + 1)
                except BlockingIOError:
                    break
                except OSError as exc:
                    if getattr(exc, "winerror", None) == 10040:  # oversized datagram
                        continue
                    raise
                self.record(data, address, now)
        return list(self.entries)

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None
        self.entries.clear()


class Approval:
    """One ephemeral TLS session. The UI can approve only this exact code."""

    def __init__(self):
        self.code = ""
        self.accepted = threading.Event()
        self.cancelled = threading.Event()
        self.sock = None

    def confirm(self, code):
        if not code or self.code != code or self.cancelled.is_set():
            return False
        self.accepted.set()
        return True

    def close(self):
        self.cancelled.set()
        _interrupt(self.sock)

    @contextmanager
    def exchange(self, raw, role, expires, label):
        host = role == HOST
        self.sock = raw
        until = min(expires, time.monotonic() + _HANDSHAKE)
        raw.settimeout(_remaining(until))
        if self.cancelled.is_set():
            raise OSError(_ERROR)
        preface = _MAGIC + bytes.fromhex(label)
        if host:
            if _recv(raw, len(preface), deadline=until, stopped=self.cancelled) != preface:
                raise ValueError(_ERROR)
        else:
            raw.sendall(preface)
        # Only short-lived public certificates cross this unauthenticated step.
        key, own = _generate(role)
        raw.sendall(_LENGTH.pack(len(own)) + own)
        length = _LENGTH.unpack(_recv(raw, 2, deadline=until, stopped=self.cancelled))[0]
        if not 0 < length <= MAX_CERT:
            raise ValueError(_ERROR)
        other = _recv(raw, length, deadline=until, stopped=self.cancelled)
        context = mutual_context(role, key, own, other, _PROTOCOL)
        with context.wrap_socket(raw, server_side=host, do_handshake_on_connect=False) as conn:
            self.sock = conn
            conn.settimeout(_remaining(until))
            conn.do_handshake()
            if (
                conn.selected_alpn_protocol() != _PROTOCOL
                or not secrets.compare_digest(conn.getpeercert(True), other)
                or self.cancelled.is_set()
            ):
                raise ValueError(_ERROR)
            # Both screens identify *both* TLS endpoints. A network label alone
            # never authorizes an invitation or replaces a saved identity.
            pair = own + other if host else other + own
            fingerprint = hashlib.sha256(pair).hexdigest()[:32].upper()
            self.code = " ".join(fingerprint[i : i + 4] for i in range(0, 32, 4))
            deadline = min(expires, time.monotonic() + _REVIEW)
            sent = received = False
            while not (sent and received):
                if self.cancelled.is_set():
                    raise OSError(_ERROR)
                conn.settimeout(_remaining(deadline))
                if not sent and self.accepted.is_set():
                    conn.sendall(b"+")
                    sent = True
                if not received and (conn.pending() or select.select([conn], [], [], 0.10)[0]):
                    if _recv(conn, 1, deadline=deadline, stopped=self.cancelled) != b"+":
                        raise OSError(_ERROR)
                    received = True
                elif received and not sent:
                    self.accepted.wait(0.10)
            if self.cancelled.is_set():
                raise OSError(_ERROR)
            yield conn, deadline


class Offer:
    """Publish a temporary random label on one private adapter for two minutes."""

    def __init__(self, host, adapter):
        if host.address != adapter.address or host.status != "Waiting":
            raise ValueError("Start sharing on this adapter before enabling discovery.")
        _address(host.address, adapter.loopback)
        self.host = host
        self.adapter = adapter
        self.label = secrets.token_hex(8).upper()
        self.port = PORT
        self.deadline = time.monotonic() + _LIFETIME
        self.stopped = threading.Event()
        self.approval = None
        self.message = ""
        self.listener = None

    @property
    def packet(self):
        return _PACKET.pack(_MAGIC, bytes.fromhex(self.label), self.host.trusted, self.port)

    def start(self):
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            udp.bind((self.adapter.address, 0))
            udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
            udp.setsockopt(
                socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(self.adapter.address)
            )
            if not self.host.trusted:
                self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.listener.bind((self.adapter.address, 0))
                self.listener.listen(1)
                self.listener.settimeout(0.25)
                self.port = self.listener.getsockname()[1]
            threading.Thread(target=self._serve, args=(udp,), daemon=True).start()
        except BaseException:
            udp.close()
            self.close()
            raise
        return self

    def _serve(self, udp):
        next_packet = 0
        try:
            with closing(udp):
                while (
                    not self.stopped.is_set()
                    and time.monotonic() < self.deadline
                    and self.host.status == "Waiting"
                ):
                    if time.monotonic() >= next_packet:
                        udp.sendto(self.packet, (_GROUP, _UDP_PORT))
                        next_packet = time.monotonic() + 1.5
                    if not self.listener:
                        self.stopped.wait(0.5)
                        continue
                    try:
                        raw, (address, _) = self.listener.accept()
                    except TimeoutError:
                        continue
                    with raw:
                        if not self.adapter.accepts(address) or self.stopped.is_set():
                            continue
                        request = self.approval = Approval()
                        try:
                            with request.exchange(raw, HOST, self.deadline, self.label) as (
                                channel,
                                deadline,
                            ):
                                invite = self.host.invite
                                if (
                                    self.stopped.is_set()
                                    or not invite
                                    or self.host.status != "Waiting"
                                ):
                                    return
                                data = invite.encode("ascii")
                                channel.settimeout(_remaining(deadline))
                                channel.sendall(_LENGTH.pack(len(data)) + data)
                                self.message = "Invitation delivered. Waiting for the borrower."
                                return
                        except (ValueError, OSError):
                            self.stopped.wait(0.3)
                        finally:
                            request.close()
                            self.approval = None
        except (ValueError, OSError):
            self.message = "Discovery stopped. Check your adapter or use the private invitation."
        finally:
            self.close()

    def close(self):
        self.stopped.set()
        if self.listener:
            with suppress(OSError):
                self.listener.close()
        pending = self.approval
        if pending:
            pending.close()


class Request:
    """Receive one in-memory invitation after both people approve the TLS pair."""

    def __init__(self, adapter, device):
        if (
            device.trusted
            or not adapter.accepts(device.address)
            or not 1024 <= device.port <= 65535
        ):
            raise ValueError(_ERROR)
        self.adapter = adapter
        self.device = device
        self.approval = Approval()
        self.done = threading.Event()
        self.invite = ""

    def start(self):
        threading.Thread(target=self._request, daemon=True).start()
        return self

    def _request(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
                self.approval.sock = raw
                raw.settimeout(_HANDSHAKE)
                raw.bind((self.adapter.address, 0))
                if self.approval.cancelled.is_set():
                    return
                raw.connect((self.device.address, self.device.port))
                expires = time.monotonic() + _REVIEW + _HANDSHAKE
                with self.approval.exchange(raw, BORROWER, expires, self.device.label) as (
                    channel,
                    deadline,
                ):
                    cancelled = self.approval.cancelled
                    header = _recv(channel, 2, deadline=deadline, stopped=cancelled)
                    size = _LENGTH.unpack(header)[0]
                    if not 0 < size <= 160:
                        return
                    raw_invite = _recv(channel, size, deadline=deadline, stopped=cancelled)
                    value = raw_invite.decode("ascii")
                    address, *_ = _parse(value, self.adapter.loopback)
                    if not self.approval.cancelled.is_set() and address == self.device.address:
                        self.invite = value
        except (ValueError, OSError):
            pass
        finally:
            self.done.set()

    def close(self):
        self.approval.close()
        self.invite = ""
