"""Explicit, single-use TLS pairing and an opaque, local object store.

The private invitation carries the certificate pin and a one-time bearer secret.
Only send that secret after checking the pin. All wire fields are fixed-width
except the explicitly sized upload and range response. No paths cross the wire.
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

_NETWORKS = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_INVITE = struct.Struct("!4sH32s16s")
_U64 = struct.Struct("!Q")
_RANGE = struct.Struct("!QI")
_MAX_READ = 8 * 1024**2
_RESERVE = 64 * 1024**2
_LIFETIME = 600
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
    return context, cert.fingerprint(hashes.SHA256())


def _exclusive(path):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags, 0o600), "wb")


def _recv(sock, size, *, deadline=None):
    data = bytearray(size)
    view = memoryview(data)
    while view:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            sock.settimeout(remaining)
        n = sock.recv_into(view)
        if not n:
            raise OSError("Wireless connection closed.")
        view = view[n:]
    return bytes(data)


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
        self.used = sum(p.lstat().st_size for p in self.root.glob("*.bsw"))
        self.free()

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
        available = max(0, disk.free - _RESERVE)
        if self.limit is not None:
            available = min(available, max(0, self.limit - self.used))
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
            with _exclusive(tmp) as out:
                created = os.fstat(out.fileno()).st_ino
                remaining = size
                while remaining:
                    data = _recv(sock, min(remaining, transfer.CHUNK))
                    if out.write(data) != len(data):
                        raise OSError("Incomplete wireless write.")
                    digest.update(data)
                    remaining -= len(data)
                    if (size - remaining) % (16 * 1024**2) == 0:
                        self.free(remaining)
                # Commit only once the sender finished iterating successfully.
                if not secrets.compare_digest(_recv(sock, 32), digest.digest()):
                    raise OSError("Incomplete wireless transfer.")
                transfer.sync_file(out)
            self.free()
            if storage.validate_file(tmp).st_ino != created:
                raise OSError("Wireless storage changed.")
            transfer.publish(tmp, path)
            self.used += size
            created = None
            verified = transfer.inspect_copy(path, digest.hexdigest(), self._pulse(sock))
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
            transfer._retire(path, file)
        self.used = max(0, self.used - info.st_size)
        transfer._sync_dir(self.root)

    def serve(self, sock):
        sock.sendall(b"+" + self.vault_id + _U64.pack(self.free()))
        while not self.stopped.is_set():
            sock.settimeout(None)  # An authenticated peer may stay idle between operations.
            op = _recv(sock, 1)
            sock.settimeout(_TIMEOUT)
            if op not in (b"P", b"R", b"D"):
                return
            path = self.root / (_recv(sock, 16).hex() + ".bsw")
            args = _recv(sock, {b"P": 8, b"R": 12, b"D": 32}[op])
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
    """A single explicitly started invitation. Create a new host to pair again."""

    def __init__(self, directory: Path, address: str, *, loopback=False, limit=None):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("Choose a positive storage limit.")
        self.limit = limit
        self._directory = directory
        self._ip = _address(address, loopback)
        self._loopback = loopback
        self._stopped = threading.Event()
        self._lock = threading.Lock()
        self._listener = self._active = None
        self.invite = ""
        self.port = 0
        self.status = "Stopped"

    def start(self):
        with self._lock:
            if self.port or self._stopped.is_set():
                raise ValueError("Start a new wireless host.")
            vault = _Vault(self._directory, self._stopped, self.limit)
            context, pin = _server_tls()
            token = secrets.token_bytes(16)
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                listener.bind((str(self._ip), 0))
                listener.listen(1)
                listener.settimeout(0.25)
                self.port = listener.getsockname()[1]
                self._listener = listener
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
        deadline = time.monotonic() + _LIFETIME
        final = "Disconnected"
        try:
            while not self._stopped.is_set():
                if time.monotonic() >= deadline:
                    final = "Expired"
                    return
                try:
                    raw, (address, _) = self._listener.accept()
                except TimeoutError:
                    continue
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
                            if not secrets.compare_digest(_recv(conn, 16, deadline=until), token):
                                continue
                            with self._lock:
                                if self._stopped.is_set() or time.monotonic() >= deadline:
                                    continue
                                self._listener.close()
                                self.invite = ""
                                self.status = "Connected"
                            conn.settimeout(_TIMEOUT)
                            vault.serve(conn)
                            return
                except (OSError, ValueError):
                    if self.status == "Connected":
                        return
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                self._listener.close()
                self._active = None
                self.invite = ""
                if not self._stopped.is_set():
                    self.status = final

    def close(self):
        with self._lock:
            self._stopped.set()
            self.invite = ""
            self.status = "Stopped"
            if self._listener is not None:
                self._listener.close()
            _interrupt(self._active)


class _Rejected(OSError):
    """Request declined before the next frame. The connection remains usable."""


def _ack(sock):
    while (code := _recv(sock, 1)) == b".":
        pass
    if code == b"-":
        raise _Rejected("Wireless storage refused this operation. Check the drive and free space.")
    if code != b"+":
        raise OSError("Invalid wireless response.")


class Peer:
    def __init__(self, sock):
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._sock = sock
        _ack(sock)
        self.vault_id = _recv(sock, 16).hex()
        (self.free,) = _U64.unpack(_recv(sock, 8))

    @property
    def closed(self) -> bool:
        """True after local close or an observed connection failure, without polling."""
        return self._closed.is_set()

    @classmethod
    def connect(cls, invite: str, *, loopback=False):
        address, port, pin, token = _parse(invite, loopback)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # The out-of-band pin is the trust anchor.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(8)
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            raw.connect((address, port))
            sock = context.wrap_socket(raw, do_handshake_on_connect=False)
        try:
            sock.do_handshake()
            if not secrets.compare_digest(hashlib.sha256(sock.getpeercert(True)).digest(), pin):
                raise OSError("The wireless host does not match this invitation.")
            sock.settimeout(_TIMEOUT)
            sock.sendall(token)
            return cls(sock)
        except BaseException:
            sock.close()
            raise

    @contextmanager
    def _request(self, op, oid, args):
        request = op + _hex(oid, 32) + args
        try:
            with self._lock:
                if self._closed.is_set():
                    raise OSError("Wireless connection closed.")
                try:
                    self._sock.sendall(request)
                    _ack(self._sock)
                    yield self._sock
                except _Rejected:
                    raise
                except BaseException:
                    self._closed.set()
                    raise
        finally:
            if self._closed.is_set():
                self._sock.close()

    def put(self, oid: str, size: int, chunks: Iterable[bytes]) -> str:
        if type(size) is not int or not 0 <= size < 2**63:
            raise ValueError("Invalid wireless object size.")
        with self._request(b"P", oid, _U64.pack(size)) as sock:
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
            _ack(sock)
            (self.free,) = _U64.unpack(_recv(sock, 8))
            verified = _recv(sock, 32)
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
        with self._request(b"R", oid, _RANGE.pack(offset, length)) as sock:
            return _recv(sock, length)

    def remove(self, oid: str, digest: str):
        with self._request(b"D", oid, _hex(digest, 64)) as sock:
            (self.free,) = _U64.unpack(_recv(sock, 8))

    def close(self):
        self._closed.set()
        _interrupt(self._sock)
        if self._lock.acquire(blocking=False):
            try:
                self._sock.close()
            finally:
                self._lock.release()
