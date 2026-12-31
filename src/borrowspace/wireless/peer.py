"""Explicit, single-use TLS pairing and an opaque, local object store.

The private invitation carries the certificate pin and a one-time bearer secret.
Only send that secret after checking the pin. All wire fields are fixed-width
except the explicitly sized upload and range response. No paths cross the wire.

Only a virtual drive negotiates pool mode via TLS ALPN. Its authenticated V
request exchanges the invitation for a rotating, memory-only reconnect token.
A lost connection gives that borrower a short window to reconnect. Normal
close (Q), Stop sharing and expiry end the session. Opt-in trusted sharing
uses a separate mutual TLS listener. It never reuses an invitation or token.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import os
import re
import secrets
import socket
import ssl
import struct
import tempfile
import threading
import time
from collections.abc import Iterable
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .. import storage, transfer
from .trust import BORROWER, HOST, MAX_CERT, PORT, Pairing

_NETWORKS = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_INVITE = struct.Struct("!4sH32s16s")
_U64 = struct.Struct("!Q")
_RANGE = struct.Struct("!QI")
_MAX_READ = 8 * 1024**2
_RESERVE = 64 * 1024**2
_LIFETIME = 600
_POOL_ALPN = "borrowspace-pool/1"
_POOL_V2 = "borrowspace-pool/2"
_TRUST_ALPN = "borrowspace-trusted/1"
_POOLS = (_POOL_V2, _POOL_ALPN)
_EXTENDED = (_POOL_V2, _TRUST_ALPN)
_U16 = struct.Struct("!H")
_RECONNECT_GRACE = 30
_REFRESH_TIMEOUT = 8
_PAIR_TIMEOUT = 8
# A silent host must leave time for reconnect and a healthy replica before
# the browser bridge drops the request. This is an idle limit, not a cap on
# a transfer that keeps making progress.
_READ_IDLE = 8
_DIAL_DELAYS = (0.2, 0.5, 1.0, 2.0, 2.0)
_UPGRADE = "Update Borrow Space on the sharing computer to use a wireless virtual drive."
_TIMEOUT = 30
_FOLDER = "BorrowSpace Wireless"


def _address(value, loopback):
    try:
        if isinstance(value, str):
            ip = ipaddress.IPv4Address(value)
            if any(ip in net for net in _NETWORKS) or (loopback and ip.is_loopback):
                return ip
    except ValueError:
        pass
    raise ValueError("Choose a private local IPv4 address.")


def _hex(value, length):
    if not isinstance(value, str) or len(value) != length or not re.fullmatch("[0-9a-f]+", value):
        raise ValueError("Invalid wireless object identifier or checksum.")
    return bytes.fromhex(value)


def _invitation(ip, port, pin, token):
    data = base64.urlsafe_b64encode(_INVITE.pack(ip.packed, port, pin, token)).decode()
    return "BS1." + ".".join(data[i : i + 12] for i in range(0, len(data), 12))


def _parse(invite, loopback):
    if not isinstance(invite, str) or len(invite) > 160:
        raise ValueError("Invalid wireless invitation.")
    code = "".join(invite.split())
    if not re.fullmatch(r"BS1(?:\.[A-Za-z0-9_-]{12}){6}", code):
        raise ValueError("Invalid wireless invitation.")
    ip, port, pin, token = _INVITE.unpack(base64.urlsafe_b64decode(code[4:].replace(".", "")))
    if not port:
        raise ValueError("Invalid wireless invitation.")
    return str(_address(socket.inet_ntoa(ip), loopback)), port, pin, token


def _server_tls():
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "BorrowSpace")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(seconds=_LIFETIME))
        .sign(key, hashes.SHA256())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.num_tickets = 0
    if ssl.HAS_ALPN:
        context.set_alpn_protocols(list(_POOLS))
    _load_chain(context, key, cert)
    return context, cert.fingerprint(hashes.SHA256())


def _load_chain(context, key, cert):
    # ssl requires a filename. Only an encrypted key briefly touches disk.
    password = secrets.token_hex(32).encode()
    with tempfile.TemporaryDirectory() as folder:
        pem = Path(folder) / "server.pem"
        with _exclusive(pem) as file:
            file.write(cert.public_bytes(serialization.Encoding.PEM))
            file.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.BestAvailableEncryption(password),
                )
            )
        context.load_cert_chain(pem, password=password)


def _exclusive(path):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags, 0o600), "wb")


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Wireless request timed out.")
    return remaining


def _recv(sock, size, *, deadline=None, stopped=None):
    # On Windows shutdown wakes the remote peer, but a local SSL read may
    # otherwise remain blocked indefinitely. Poll only there, keeping the
    # original idle timeout for each read and the hard pairing deadline.
    poll = os.name == "nt" and stopped is not None
    timeout = sock.gettimeout()
    idle = timeout if poll and deadline is None else None
    if poll:
        sock.settimeout(min(0.25, timeout or 0.25))
        if idle:
            deadline = time.monotonic() + idle
    data = bytearray(size)
    view = memoryview(data)
    try:
        while view:
            if stopped is not None and stopped.is_set():
                raise OSError("Wireless connection closed.")
            if deadline is not None:
                remaining = _remaining(deadline)
                if not poll or remaining < 0.25:
                    sock.settimeout(remaining)
            try:
                n = sock.recv_into(view)
            except TimeoutError:
                if poll:
                    continue
                raise
            if not n:
                raise OSError("Wireless connection closed.")
            view = view[n:]
            if idle and view:
                deadline = time.monotonic() + idle
        return bytes(data)
    finally:
        if poll:
            sock.settimeout(timeout)


def _pool_keepalive(sock):
    # A borrower can vanish while the host is idle, without a TCP close.
    # Ask the OS to detect this before the next block read times out. Some
    # platforms only support the default SO_KEEPALIVE set at accept time.
    idle = getattr(socket, "TCP_KEEPIDLE", getattr(socket, "TCP_KEEPALIVE", None))
    interval = getattr(socket, "TCP_KEEPINTVL", None)
    count = getattr(socket, "TCP_KEEPCNT", None)
    for option, value in ((idle, 10), (interval, 3), (count, 3)):
        if option is not None:
            with suppress(OSError):
                sock.setsockopt(socket.IPPROTO_TCP, option, value)


def _interrupt(sock):
    # Never close a handle under an active SSL read. On Windows this can
    # terminate the process. Shutdown wakes its owner, who closes it on exit.
    if sock is not None:
        with suppress(OSError):
            socket.socket.shutdown(sock, socket.SHUT_RDWR)


class _Vault:
    def __init__(self, directory, stopped, limit=None):
        storage.validate_path(directory)
        if not directory.is_dir() or storage.in_storage(directory):
            raise ValueError("Choose an existing folder outside wireless storage.")
        self.root = directory / _FOLDER
        self.stopped = stopped
        self.key = storage.volume_key(directory)
        self.marker = self.root / "vault-id"
        storage.validate_path(self.root)
        try:
            self.root.mkdir(mode=0o700)
        except FileExistsError:
            pass  # Never adopt an unrelated directory without a valid marker.
        else:
            with _exclusive(self.marker) as f:
                f.write(secrets.token_hex(16).encode())
                transfer.sync_file(f)
            transfer._sync_dir(self.root)
            transfer._sync_dir(directory)
        self.identity = self.root.lstat()
        if os.name != "nt" and (
            self.identity.st_uid != os.geteuid() or self.identity.st_mode & 0o077
        ):
            raise ValueError("Choose a private wireless storage folder.")
        self.vault_id = self._id()
        self.limit = limit
        self.used = 0
        self._usage_dirty = True
        self.target = None
        self.pending = None
        self.free()

    @property
    def requested_bytes(self):
        target = self.target
        return max(0, self.used - target) if target is not None else 0

    def _id(self):
        with transfer._read(self.marker) as (stream, info):
            value = stream.read(33).decode("ascii")
            transfer._unchanged(self.marker, stream, info)
            return _hex(value, 32)

    def _disk(self):
        storage.validate_path(self.root)
        disk = storage.volume(self.root)
        if (
            disk.key != self.key
            or not os.path.samestat(self.identity, self.root.lstat())
            or self._id() != self.vault_id
        ):
            raise OSError("Wireless storage changed or stopped.")
        return disk

    def free(self, needed=0):
        if self.stopped.is_set():
            raise OSError("Wireless storage stopped.")
        disk = self._disk()
        if self._usage_dirty:
            # Count only at startup and after an uncertain publication. Unlike
            # glob, iterdir propagates enumeration failures. Never offer a
            # partial count or a count taken across a storage replacement.
            used = sum(
                p.lstat().st_size for p in self.root.iterdir() if p.name.lower().endswith(".bsw")
            )
            disk = self._disk()
            self.used = used
            self._usage_dirty = False
        available = max(0, disk.free - _RESERVE)
        if self.limit is not None:
            available = min(available, max(0, self.limit - self.used))
        target = self.target
        if target is not None:
            available = min(available, max(0, target - self.used))
        if needed > available or (disk.max_file and needed > disk.max_file):
            raise OSError("Insufficient wireless storage.")
        return available

    def _pulse(self, sock):
        # Long disk read-backs can exceed a network timeout, even on healthy disks.
        last = time.monotonic()

        def progress(_):
            nonlocal last
            if self.stopped.is_set():
                raise OSError("Wireless storage stopped.")
            if time.monotonic() - last > 5:
                sock.sendall(b".")
                last = time.monotonic()

        return progress

    def _put(self, sock, path, size):
        tmp = self.root / f".bs-{secrets.token_hex(16)}.partial"
        digest = hashlib.sha256()
        created = None
        try:
            # Upload admission preceded the network acknowledgement. Check
            # again on both sides of open before writing any payload.
            self._disk()
            with _exclusive(tmp) as out:
                self._disk()
                created = os.fstat(out.fileno()).st_ino
                remaining = size
                while remaining:
                    data = _recv(sock, min(remaining, transfer.CHUNK), stopped=self.stopped)
                    if out.write(data) != len(data):
                        raise OSError("Incomplete wireless write.")
                    digest.update(data)
                    remaining -= len(data)
                    if (size - remaining) % (16 * 1024**2) == 0:
                        self.free(remaining)
                # Commit only once the sender finished iterating successfully.
                if not secrets.compare_digest(
                    _recv(sock, 32, stopped=self.stopped), digest.digest()
                ):
                    raise OSError("Incomplete wireless transfer.")
                transfer.sync_file(out)
            self.free()
            if storage.validate_file(tmp).st_ino != created:
                raise OSError("Wireless storage changed.")
            # A failed parent-directory sync can leave a published object.
            # Recount on reconnect unless both publication and readback finish.
            self._usage_dirty = True
            transfer.publish(tmp, path)
            created = None
            verified = transfer.inspect_copy(path, digest.hexdigest(), self._pulse(sock))
            self.used += size
            self._usage_dirty = False
            sock.sendall(b"+" + _U64.pack(self.free()) + bytes.fromhex(verified))
        finally:
            if created is not None:
                with suppress(OSError, ValueError):
                    self._disk()
                    if tmp.lstat().st_ino == created:
                        tmp.unlink()

    def _remove(self, sock, path, expected):
        with transfer._read(path, retire=True) as (file, info):
            digest = transfer._stream(file, self._pulse(sock))
            if not secrets.compare_digest(digest, expected.hex()):
                raise ValueError("Wireless object changed.")
            self.free()
            transfer._unchanged(path, file, info)
            transfer._retire(path, file, original=info)
        self.used = max(0, self.used - info.st_size)
        transfer._sync_dir(self.root)

    def serve(self, sock, resume=None):
        protocol = sock.selected_alpn_protocol()
        extra = protocol in _EXTENDED
        requested = _U64.pack(self.requested_bytes) if extra else b""
        sock.sendall(b"+" + self.vault_id + _U64.pack(self.free()) + (resume or b"") + requested)
        while not self.stopped.is_set():
            sock.settimeout(None)  # An authenticated peer may stay idle between operations.
            op = _recv(sock, 1, stopped=self.stopped)
            sock.settimeout(_TIMEOUT)
            if resume is not None and op == b"Q":
                with suppress(OSError):
                    sock.sendall(b"+")
                return
            if resume is not None and op == b"F":
                try:
                    available = self.free()
                except (OSError, ValueError):
                    sock.sendall(b"-")
                else:
                    requested = _U64.pack(self.requested_bytes) if extra else b""
                    sock.sendall(b"+" + _U64.pack(available) + requested)
                continue
            if resume is not None and protocol == _POOL_V2 and op == b"T":
                (length,) = _U16.unpack(_recv(sock, 2, stopped=self.stopped))
                if not 1 <= length <= MAX_CERT:
                    return
                cert = _recv(sock, length, stopped=self.stopped)
                if self.pending is not None:
                    sock.sendall(b"-")
                    continue
                try:
                    self.free()
                    pending = Pairing.offer(self.vault_id.hex(), cert)
                except (OSError, ValueError):
                    sock.sendall(b"-")
                    continue
                self.pending = pending
                sock.sendall(b"+" + _U16.pack(len(pending.own)) + pending.own)
                continue
            if op not in (b"P", b"R", b"D"):
                return
            path = self.root / (_recv(sock, 16, stopped=self.stopped).hex() + ".bsw")
            args = _recv(sock, {b"P": 8, b"R": 12, b"D": 32}[op], stopped=self.stopped)
            try:
                if op == b"P":
                    (size,) = _U64.unpack(args)
                    self.free(size)
                    if os.path.lexists(path):
                        raise FileExistsError
                    data = b""
                elif op == b"R":
                    offset, length = _RANGE.unpack(args)
                    self.free()
                    with transfer._read(path) as (file, info):
                        if length > _MAX_READ or offset + length > info.st_size:
                            raise ValueError
                        file.seek(offset)
                        data = file.read(length)
                        transfer._unchanged(path, file, info)
                        if len(data) != length:
                            raise OSError
                else:
                    self.free()
                    # Pool publication tracks planned blocks before upload.
                    # A lost acknowledgement may leave no object to retire.
                    # Preserve the whole-file protocol's strict missing error.
                    try:
                        path.lstat()
                    except FileNotFoundError:
                        if resume is None:
                            raise
                        # An interrupted deletion may have removed the name
                        # but failed its flush. Repeat it before acknowledging.
                        transfer._sync_dir(self.root)
                    else:
                        self._remove(sock, path, args)
                    data = _U64.pack(self.free())
            except (OSError, ValueError):
                sock.sendall(b"-")
                continue
            # Once streaming has begun an error must close the socket. A second
            # status message could be misinterpreted as part of the response.
            sock.sendall(b"+" + data)
            if op == b"P":
                self._put(sock, path, size)


class Host:
    """An explicitly started invitation or one unlocked, pinned borrower."""

    def __init__(self, directory: Path, address: str, *, loopback=False, limit=None, pairing=None):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("Choose a positive storage limit.")
        self.limit = limit
        self._directory = directory
        self._ip = _address(address, loopback)
        self._loopback = loopback
        self._stopped = threading.Event()
        self._lock = threading.Lock()
        self._listener = self._active = None
        self._pairing = pairing
        self._trusted_pin = None
        self._vault = None
        self.extended = False
        self.invite = ""
        self.port = 0
        self.vault_id = ""
        self.status = "Stopped"

    @property
    def trusted(self):
        return self._trusted_pin is not None

    @property
    def address(self):
        return str(self._ip)

    @property
    def pending(self):
        if self._vault is not None and self.status == "Connected":
            return self._vault.pending
        return None

    @property
    def used(self):
        return self._vault.used if self._vault else 0

    @property
    def requested_bytes(self):
        return self._vault.requested_bytes if self._vault else 0

    @property
    def return_target(self):
        return self._vault.target if self._vault else None

    def request_return(self, size):
        """Lower this session's allocation ceiling. Only the borrower can relocate data."""
        if not self.extended or self.status != "Connected":
            raise ValueError("Connect an updated virtual drive to request space.")
        if type(size) is not int or not 0 <= size <= self.used:
            raise ValueError("Request an amount within the space currently in use.")
        self._vault.target = self.used - size if size else None

    def request_all(self):
        """Set a zero ceiling even if storage changed while confirming the request."""
        if not self.extended or self.status != "Connected":
            raise ValueError("Connect an updated virtual drive to request space.")
        self._vault.target = 0

    def start(self):
        with self._lock:
            if self.port or self._stopped.is_set():
                raise ValueError("Start a new wireless host.")
            pairing = self._pairing
            if pairing and not (self._directory / _FOLDER / "vault-id").exists():
                raise ValueError("Choose the original trusted storage folder.")
            vault = _Vault(self._directory, self._stopped, self.limit)
            self._vault = vault
            if pairing:
                if pairing.vault_id != vault.vault_id.hex():
                    raise ValueError("Choose the original trusted storage folder.")
                context = pairing.context(HOST)
                self._trusted_pin = pairing.pin
                self._pairing = None
                token = None
            else:
                context, pin = _server_tls()
                token = secrets.token_bytes(16)
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                port = PORT if self.trusted and not self._loopback else 0
                if self.trusted and os.name != "nt":
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                listener.bind((str(self._ip), port))
                listener.listen(1)
                listener.settimeout(0.25)
                self.port = listener.getsockname()[1]
                self.vault_id = vault.vault_id.hex()
                self._listener = listener
                if not pairing:
                    self.invite = _invitation(self._ip, self.port, pin, token)
                self.status = "Waiting"
                threading.Thread(
                    target=self._run, args=(vault, context, token), daemon=True
                ).start()
            except Exception:
                listener.close()
                self.invite = ""
                self.status = "Stopped"
                raise
        return self

    def _run(self, vault, context, token):
        deadline = float("inf") if self.trusted else time.monotonic() + _LIFETIME
        reconnecting = False
        final = "Disconnected"
        try:
            while not self._stopped.is_set():
                if time.monotonic() >= deadline:
                    if not reconnecting:
                        final = "Expired"
                    return
                try:
                    raw, (address, _) = self._listener.accept()
                except TimeoutError:
                    continue
                authenticated = False
                try:
                    with raw:
                        _address(address, self._loopback)
                        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                        with self._lock:
                            if self._stopped.is_set():
                                return
                            conn = context.wrap_socket(
                                raw, server_side=True, do_handshake_on_connect=False
                            )
                            self._active = conn
                        with conn:
                            until = min(deadline, time.monotonic() + 8)
                            conn.settimeout(max(0.01, until - time.monotonic()))
                            conn.do_handshake()
                            protocol = conn.selected_alpn_protocol()
                            pooled = self.trusted or protocol in _POOLS
                            if reconnecting and not pooled:
                                continue
                            if self.trusted:
                                if protocol != _TRUST_ALPN or not secrets.compare_digest(
                                    hashlib.sha256(conn.getpeercert(True)).digest(),
                                    self._trusted_pin,
                                ):
                                    continue
                            elif not secrets.compare_digest(
                                _recv(conn, 16, deadline=until, stopped=self._stopped), token
                            ):
                                continue
                            with self._lock:
                                if self._stopped.is_set() or time.monotonic() >= deadline:
                                    continue
                                if not pooled:
                                    self._listener.close()
                                self.invite = ""
                                self.extended = protocol in _EXTENDED
                                self.status = "Connected"
                            authenticated = True
                            token = None  # Never accept a previously used credential.
                            if pooled:
                                if _recv(conn, 1, deadline=until, stopped=self._stopped) != b"V":
                                    return
                                _pool_keepalive(conn)
                                token = secrets.token_bytes(16)
                            conn.settimeout(_TIMEOUT)
                            vault.serve(conn, token)
                            if self.trusted:
                                with self._lock:
                                    if not self._stopped.is_set():
                                        self.status = "Waiting"
                                continue
                            return
                except (OSError, ValueError):
                    if not authenticated:
                        continue
                    if token is None and not self.trusted:
                        return
                    # Only a dropped pool connection may reconnect. Keep the
                    # same listener, pin, vault and deadlines for failed attempts.
                    vault.free()
                    with self._lock:
                        if self._stopped.is_set():
                            return
                        self.status = "Waiting" if self.trusted else "Reconnecting"
                        if not self.trusted:
                            deadline = time.monotonic() + _RECONNECT_GRACE
                        reconnecting = True
                finally:
                    with self._lock:
                        self._active = None
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                self._listener.close()
                self._active = None
                vault.pending = None
                self.invite = ""
                if not self._stopped.is_set():
                    self.status = final

    def close(self):
        with self._lock:
            self._stopped.set()
            self.invite = ""
            self._pairing = None
            if self._vault:
                self._vault.pending = None
            self.status = "Stopped"
            if self._listener is not None:
                self._listener.close()
            _interrupt(self._active)


class _Rejected(OSError):
    """Request declined before the next frame. The connection remains usable."""


def _ack(sock, stopped=None, *, deadline=None):
    while (code := _recv(sock, 1, stopped=stopped, deadline=deadline)) == b".":
        pass
    if code == b"-":
        raise _Rejected("Wireless storage refused this operation. Check the drive and free space.")
    if code != b"+":
        raise OSError("Invalid wireless response.")


class Peer:
    def __init__(self, sock, *, stopped=None, deadline=None):
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._sock = sock
        protocol = sock.selected_alpn_protocol()
        self._pooled = protocol in _POOLS or protocol == _TRUST_ALPN
        self.requested_bytes = 0
        _ack(sock, stopped, deadline=deadline)
        self.vault_id = _recv(sock, 16, stopped=stopped, deadline=deadline).hex()
        (self.free,) = _U64.unpack(_recv(sock, 8, stopped=stopped, deadline=deadline))

    @property
    def closed(self) -> bool:
        """True after local close or an observed connection failure, without polling."""
        return self._closed.is_set()

    @classmethod
    def connect(cls, invite: str, *, loopback=False):
        return cls._dial(*_parse(invite, loopback))

    @classmethod
    def _dial(cls, address, port, pin, token, *, pool=None, deadline=None):
        trusted = pool is not None and pool._trusted_context is not None
        if trusted:
            context = pool._trusted_context
        else:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.minimum_version = ssl.TLSVersion.TLSv1_3
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE  # The out-of-band pin is the trust anchor.
        if pool is not None and not trusted:
            if not ssl.HAS_ALPN:
                raise OSError("This installation needs TLS ALPN support for wireless drives.")
            context.set_alpn_protocols(list(_POOLS))
        # On network transitions the route may disappear for a few seconds.
        # Retry only TCP establishment for a dropped pool session, before
        # sending any bytes. Never repeat an invitation or a failed handshake.
        resuming = pool is not None and pool._peer is not None
        delays = iter(_DIAL_DELAYS)
        while True:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
                if pool is not None:
                    pool._track(raw)
                timeout = 8 if deadline is None else _remaining(deadline)
                raw.settimeout(min(1.5, timeout) if resuming else timeout)
                raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                try:
                    raw.connect((address, port))
                except OSError:
                    delay = next(delays, None)
                    if not resuming or delay is None or delay >= _remaining(deadline):
                        raise
                    if pool._closed.wait(delay):
                        raise OSError("Wireless connection closed.") from None
                    continue
                sock = context.wrap_socket(raw, do_handshake_on_connect=False)
                break
        try:
            if pool is not None:
                pool._track(sock)
                sock.settimeout(_remaining(deadline))
            sock.do_handshake()
            if not secrets.compare_digest(hashlib.sha256(sock.getpeercert(True)).digest(), pin):
                raise OSError("The wireless host does not match this invitation.")
            if pool is not None:
                protocols = (_TRUST_ALPN,) if trusted else _POOLS
                if sock.selected_alpn_protocol() not in protocols:
                    raise OSError(_UPGRADE)
                sock.settimeout(_remaining(deadline))
                sock.sendall(b"V" if trusted else token + b"V")
                return cls(sock, stopped=pool._closed, deadline=deadline)
            sock.settimeout(_TIMEOUT)
            sock.sendall(token)
            return cls(sock)
        except BaseException:
            sock.close()
            raise

    @contextmanager
    def _request(self, request, *, deadline=None, idle=None):
        try:
            with self._lock:
                if self._closed.is_set():
                    raise OSError("Wireless connection closed.")
                try:
                    if deadline is not None:
                        self._sock.settimeout(_remaining(deadline))
                    elif idle is not None:
                        self._sock.settimeout(idle)
                    self._sock.sendall(request)
                    _ack(self._sock, self._closed, deadline=deadline)
                    yield self._sock
                except _Rejected:
                    raise
                except BaseException:
                    self._closed.set()
                    raise
                finally:
                    if (deadline is not None or idle is not None) and not self.closed:
                        self._sock.settimeout(_TIMEOUT)
        finally:
            if self._closed.is_set():
                self._sock.close()

    def put(self, oid: str, size: int, chunks: Iterable[bytes]) -> str:
        if type(size) is not int or not 0 <= size < 2**63:
            raise ValueError("Invalid wireless object size.")
        with self._request(b"P" + _hex(oid, 32) + _U64.pack(size)) as sock:
            digest = hashlib.sha256()
            for data in chunks:
                if not isinstance(data, bytes) or len(data) > size:
                    raise ValueError("Unexpected wireless upload data.")
                sock.sendall(data)
                digest.update(data)
                size -= len(data)
            if size:
                raise ValueError("Incomplete wireless upload.")
            sock.sendall(digest.digest())
            _ack(sock, self._closed)
            (self.free,) = _U64.unpack(_recv(sock, 8, stopped=self._closed))
            verified = _recv(sock, 32, stopped=self._closed)
            if not secrets.compare_digest(verified, digest.digest()):
                raise OSError("Wireless verification failed.")
            return verified.hex()

    def read(self, oid: str, offset: int, length: int) -> bytes:
        if (
            type(offset) is not int
            or type(length) is not int
            or not 0 <= offset < 2**63
            or not 0 <= length <= _MAX_READ
        ):
            raise ValueError("Invalid wireless read range.")
        request = b"R" + _hex(oid, 32) + _RANGE.pack(offset, length)
        with self._request(request, idle=_READ_IDLE if self._pooled else None) as sock:
            return _recv(sock, length, stopped=self._closed)

    def remove(self, oid: str, digest: str):
        with self._request(b"D" + _hex(oid, 32) + _hex(digest, 64)) as sock:
            (self.free,) = _U64.unpack(_recv(sock, 8, stopped=self._closed))

    def _refresh(self, deadline):
        with self._request(b"F", deadline=deadline) as sock:
            (self.free,) = _U64.unpack(_recv(sock, 8, stopped=self._closed, deadline=deadline))
            self._read_request(deadline)
            return self.free

    def _read_request(self, deadline):
        if self._sock.selected_alpn_protocol() in _EXTENDED:
            (self.requested_bytes,) = _U64.unpack(
                _recv(self._sock, 8, stopped=self._closed, deadline=deadline)
            )

    def close(self):
        self._closed.set()
        _interrupt(self._sock)
        if self._lock.acquire(blocking=False):
            try:
                self._sock.close()
            finally:
                self._lock.release()


class PoolPeer:
    """A single pool borrower, preserving the original host and vault on read retry.

    One operation owns the connection across both attempts. A separate state
    lock lets close() interrupt blocked I/O without waiting for that operation.
    Neither the original invitation nor a resume credential is persisted.
    """

    def __init__(
        self, invite: str, *, loopback=False, pairing=None, address=None, port=PORT, watch=None
    ):
        self._trusted_context = None
        self._expected = None
        if pairing is None:
            address, port, pin, token = _parse(invite, loopback)
        else:
            address = str(_address(address or pairing.address, loopback))
            self._trusted_context = pairing.context(BORROWER)
            self._expected = pairing.vault_id
            pin, token = pairing.pin, None
        self._endpoint = (address, port, pin)
        self._operation = threading.Lock()
        self._state = threading.Lock()
        self._closed = threading.Event()
        self._pending = None
        self._resume = None
        self._peer = None
        self._watch = watch
        try:
            self._pair(token)
        finally:
            self._watch = None

    @classmethod
    def connect(cls, invite: str, *, loopback=False):
        return cls(invite, loopback=loopback)

    @classmethod
    def connect_trusted(cls, pairing, address=None, *, loopback=False, port=PORT, watch=None):
        return cls("", pairing=pairing, address=address, loopback=loopback, port=port, watch=watch)

    @property
    def address(self):
        return self._endpoint[0]

    @property
    def requested_bytes(self):
        return self._peer.requested_bytes

    def enroll(self, certificate):
        """Offer only a public certificate. Host approval is always a separate local step."""
        if not 1 <= len(certificate) <= MAX_CERT:
            raise ValueError("Invalid computer certificate.")
        deadline = time.monotonic() + _REFRESH_TIMEOUT
        with self._request(deadline) as connection:
            if connection._sock.selected_alpn_protocol() != _POOL_V2:
                raise ValueError("Use a new invitation from an updated host to remember it.")
            request = b"T" + _U16.pack(len(certificate)) + certificate
            with connection._request(request, deadline=deadline) as sock:
                (length,) = _U16.unpack(_recv(sock, 2, deadline=deadline, stopped=self._closed))
                if not 1 <= length <= MAX_CERT:
                    raise ValueError("Invalid sharing computer certificate.")
                return _recv(sock, length, deadline=deadline, stopped=self._closed)

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    @property
    def free(self) -> int:
        return self._peer.free

    @property
    def vault_id(self) -> str:
        return self._peer.vault_id

    def _track(self, sock):
        with self._state:
            if self.closed:
                raise OSError("Wireless connection closed.")
            self._pending = sock
            if self._watch is not None:
                self._watch(sock)

    def _pair(self, token, *, deadline=None):
        if deadline is None:
            deadline = time.monotonic() + _PAIR_TIMEOUT
        candidate = None
        try:
            candidate = Peer._dial(*self._endpoint, token, pool=self, deadline=deadline)
            if (self._expected is not None and candidate.vault_id != self._expected) or (
                self._peer is not None and candidate.vault_id != self.vault_id
            ):
                raise OSError("Wireless storage changed. Reconnect the original folder.")
            resume = _recv(candidate._sock, 16, stopped=self._closed, deadline=deadline)
            candidate._read_request(deadline)
            candidate._sock.settimeout(_TIMEOUT)
            with self._state:
                if self.closed:
                    raise OSError("Wireless connection closed.")
                self._peer = candidate
                self._pending = None
                self._resume = resume
        except BaseException:
            if candidate is not None:
                candidate.close()
            with self._state:
                self._pending = None
            raise

    @contextmanager
    def _request(self, deadline=None):
        if not self._operation.acquire(timeout=-1 if deadline is None else _remaining(deadline)):
            raise TimeoutError("Another wireless operation is still running.")
        try:
            if self.closed:
                raise OSError("Wireless connection closed.")
            try:
                yield self._peer
            finally:
                # A rejection leaves the protocol aligned. A failed write,
                # failed reconnect or second failed read requires fresh pairing.
                if self._peer.closed:
                    self.close()
        finally:
            self._operation.release()

    def _read_only(self, operation, *, deadline=None):
        with self._request(deadline) as connection:
            try:
                return operation(connection)
            except OSError:
                if not connection.closed:
                    raise
            with self._state:
                if self.closed or self._resume is None:
                    raise OSError("Wireless connection closed.")
                token, self._resume = self._resume, None
            self._pair(token, deadline=deadline)
            return operation(self._peer)

    def read(self, oid: str, offset: int, length: int) -> bytes:
        return self._read_only(lambda connection: connection.read(oid, offset, length))

    def refresh(self) -> int:
        """Explicitly check capacity, sharing one deadline across wait, retry and reply."""
        deadline = time.monotonic() + _REFRESH_TIMEOUT
        return self._read_only(lambda connection: connection._refresh(deadline), deadline=deadline)

    def put(self, oid: str, size: int, chunks: Iterable[bytes]) -> str:
        with self._request() as connection:
            return connection.put(oid, size, chunks)

    def remove(self, oid: str, digest: str):
        with self._request() as connection:
            connection.remove(oid, digest)

    def close(self):
        with self._state:
            if self.closed:
                return
            self._closed.set()
            self._resume = None
            _interrupt(self._pending)
            connection = self._peer
        if self._operation.acquire(blocking=False):
            try:
                if not connection.closed:
                    with suppress(OSError):
                        connection._sock.settimeout(0.5)
                        connection._sock.sendall(b"Q")
                        _recv(connection._sock, 1)
            finally:
                self._operation.release()
        connection.close()
        self._trusted_context = None
