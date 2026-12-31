"""Optional virtual drive identities. Each private key stays on the device that made it.

An invited session exchanges public certificates only. Later trusted sessions
use TLS 1.3 mutual authentication against those specific certificates. Both
sides must independently save and unlock their own encrypted local record.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID

from .. import storage, transfer
from .library import _backup_cipher, _write_file

# A single explicitly enabled trusted listener per adapter. Never used for invitations.
PORT = 48620
HOST = "host"
BORROWER = "borrower"
_MAX_RECORD = 16384
MAX_CERT = 1024
_MAGIC = b"Borrow Space trusted computer v1\n"
_PROMPT = b"Ask before reconnecting\n"
_ERROR = "Could not unlock this pairing. Check the password or use a new invitation."


def _check(role, vault_id):
    if role not in (HOST, BORROWER) or not re.fullmatch("[0-9a-f]{32}", vault_id):
        raise ValueError("Invalid trusted storage identity.")


def _purpose(role):
    return ExtendedKeyUsageOID.SERVER_AUTH if role == HOST else ExtendedKeyUsageOID.CLIENT_AUTH


def _certificate(der: bytes, role: str) -> x509.Certificate:
    if not 1 <= len(der) <= MAX_CERT:
        raise ValueError("Invalid computer certificate.")
    cert = x509.load_der_x509_certificate(der)
    try:
        if not isinstance(cert.public_key(), ec.EllipticCurvePublicKey):
            raise ValueError("Unsupported computer certificate.")
        constraints = cert.extensions.get_extension_for_class(x509.BasicConstraints).value
        purpose = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    except (x509.ExtensionNotFound, x509.DuplicateExtension, UnsupportedAlgorithm):
        raise ValueError("Invalid computer certificate.") from None
    if constraints.ca or list(purpose) != [_purpose(role)]:
        raise ValueError("Invalid computer certificate role.")
    if not cert.not_valid_before_utc <= datetime.now(UTC) < cert.not_valid_after_utc:
        raise ValueError("Computer certificate expired. Pair again using a new invitation.")
    return cert


def _generate(role):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, f"Borrow Space {role}")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([_purpose(role)]), critical=True)
        .sign(key, hashes.SHA256())
    )
    return key, cert.public_bytes(serialization.Encoding.DER)


@dataclass(frozen=True, repr=False)
class Pairing:
    """A local private identity plus the other device's pinned public certificate."""

    role: str
    vault_id: str
    key: ec.EllipticCurvePrivateKey
    own: bytes
    other: bytes
    address: str = ""

    @classmethod
    def offer(cls, vault_id, borrower_cert):
        _certificate(borrower_cert, BORROWER)
        key, own = _generate(HOST)
        return cls(HOST, vault_id, key, own, borrower_cert)

    @classmethod
    def request(cls, peer):
        key, own = _generate(BORROWER)
        reply = peer.enroll(own)
        _certificate(reply, HOST)
        return cls(BORROWER, peer.vault_id, key, own, reply, peer.address)

    @property
    def code(self):
        # Display the same abbreviated borrower certificate fingerprint on both computers.
        borrower_cert = self.own if self.role == BORROWER else self.other
        digest = hashlib.sha256(borrower_cert).hexdigest().upper()
        return " ".join(digest[i : i + 4] for i in range(0, 16, 4))

    @property
    def pin(self):
        return hashlib.sha256(self.other).digest()

    def context(self, role):
        from .peer import _TRUST_ALPN

        if self.role != role or not ssl.HAS_ALPN:
            raise ValueError("Trusted connection unavailable. Use a new invitation.")
        _check(role, self.vault_id)
        return mutual_context(role, self.key, self.own, self.other, _TRUST_ALPN)


def mutual_context(role, key, local_der, remote_der, protocol):
    """Use the same certificate checks for saved identities and nearby approvals."""
    from .peer import _load_chain

    if role not in (HOST, BORROWER) or not ssl.HAS_ALPN:
        raise ValueError("Mutual TLS unavailable.")
    own = _certificate(local_der, role)
    other = _certificate(remote_der, BORROWER if role == HOST else HOST)
    if role == HOST:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.num_tickets = 0
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Identity is an exact certificate, independent of local network address.
        context.check_hostname = False
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=other.public_bytes(serialization.Encoding.PEM).decode())
    context.set_alpn_protocols([protocol])
    _load_chain(context, key, own)
    return context


class TrustStore:
    """One approved computer per role and storage ID. No trust in library backups."""

    def __init__(self, profile: Path):
        self.root = Path(profile) / "trusted"

    def _file(self, role, vault_id):
        _check(role, vault_id)
        return self.root / f"{role}-{vault_id}.bst"

    def _validate(self):
        storage.validate_path(self.root)
        if storage.in_storage(self.root):
            raise ValueError("Use a private local folder for trusted computers.")
        if os.name != "nt" and self.root.exists():
            info = self.root.lstat()
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise ValueError("The trusted computer folder must be private.")

    def saved(self, role):
        self._validate()
        return sorted(
            f.stem.removeprefix(f"{role}-")
            for f in self.root.glob(f"{role}-*.bst")
            if re.fullmatch(rf"{role}-[0-9a-f]{{32}}\.bst", f.name)
        )

    def asks(self, vault_id):
        """A non-secret preference may trigger an unlock prompt, never a connection."""
        self._validate()
        record = self._file(BORROWER, vault_id)
        if not record.is_file():
            return False
        try:
            with transfer._read(record.with_suffix(".ask")) as (stream, _):
                return stream.read(len(_PROMPT) + 1) == _PROMPT
        except FileNotFoundError:
            return False

    def set_prompt(self, vault_id, enabled):
        self._validate()
        record = self._file(BORROWER, vault_id)
        prompt = record.with_suffix(".ask")
        if enabled:
            if not record.is_file():
                raise ValueError("Remember this computer first.")
            if not self.asks(vault_id):
                digest = hashlib.sha256(_PROMPT).hexdigest()
                _write_file(prompt, [_PROMPT], lambda p: transfer.inspect_copy(p, digest))
        elif os.path.lexists(prompt):
            with transfer._read(prompt, retire=True) as (stream, info):
                transfer._unchanged(prompt, stream, info)
                transfer._retire(prompt, stream, original=info)
            transfer._sync_dir(self.root)

    def save(self, pairing, password):
        role, vault_id = pairing.role, pairing.vault_id
        path = self._file(role, vault_id)
        self._validate()
        self.root.mkdir(mode=0o700, exist_ok=True)
        self._validate()
        if os.path.lexists(path):
            raise ValueError("Forget the existing trusted computer for this storage first.")
        if role == BORROWER:
            self.set_prompt(vault_id, False)
        private = pairing.key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        data = json.dumps([private.hex(), pairing.own.hex(), pairing.other.hex(), pairing.address])
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        cipher = _backup_cipher(password, salt)
        encrypted = cipher.encrypt(nonce, data.encode(), _MAGIC + path.name.encode())
        encoded = _MAGIC + salt + nonce + encrypted
        digest = hashlib.sha256(encoded).hexdigest()
        _write_file(path, [encoded], lambda f: transfer.inspect_copy(f, digest))

    def load(self, role, vault_id, password):
        path = self._file(role, vault_id)
        self._validate()
        with transfer._read(path) as (stream, info):
            data = stream.read(_MAX_RECORD + 1)
            transfer._unchanged(path, stream, info)
        if len(data) > _MAX_RECORD or not data.startswith(_MAGIC):
            raise ValueError(_ERROR)
        body = data[len(_MAGIC) :]
        try:
            cipher = _backup_cipher(password, body[:16])
            plain = cipher.decrypt(body[16:28], body[28:], _MAGIC + path.name.encode())
            private, own, other, address = json.loads(plain)
            key = serialization.load_der_private_key(bytes.fromhex(private), password=None)
            if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(address, str):
                raise ValueError(_ERROR)
            return Pairing(role, vault_id, key, bytes.fromhex(own), bytes.fromhex(other), address)
        except (InvalidTag, ValueError, TypeError, RecursionError):
            raise ValueError(_ERROR) from None

    def forget(self, role, vault_id):
        self._validate()
        path = self._file(role, vault_id)
        with transfer._read(path, retire=True) as (stream, info):
            transfer._unchanged(path, stream, info)
            transfer._retire(path, stream, original=info)
        transfer._sync_dir(self.root)
        if role == BORROWER:
            self.set_prompt(vault_id, False)
