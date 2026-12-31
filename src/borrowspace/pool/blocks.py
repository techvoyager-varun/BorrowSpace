"""Immutable, authenticated blocks, with one private directory on each member volume."""

import errno
import hashlib
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import storage, transfer

# Part of the version 1 on-disk format.
BLOCK = 1024 * 1024
OVERHEAD = 12 + 16
RESERVE = 64 * 1024**2
MAX_SIZE = 2**63 - 1
WIRELESS = "wireless:"


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{32}", value):
        raise ValueError("Invalid virtual drive identifier.")
    return value


def space_error():
    return OSError(
        errno.ENOSPC, "Insufficient space for a verified write. Add another drive or raise a limit."
    )


@dataclass(frozen=True)
class Drive:
    id: str
    folder: Path | None
    limit: int
    used: int
    free: int
    online: bool
    volume: str
    peer: object | None = field(default=None, repr=False, compare=False)

    @property
    def wireless(self):
        return self.volume.startswith(WIRELESS)

    @property
    def vault_id(self):
        return check_id(self.volume[len(WIRELESS) :]) if self.wireless else ""

    @property
    def label(self):
        if self.wireless:
            return "Computer · " + self.vault_id[:8]
        return str(self.folder)

    @property
    def root(self):
        if self.wireless or self.folder is None:
            raise ValueError("Wireless members have no local folder.")
        return self.folder / ("BorrowSpace-pool-" + check_id(self.id))

    def check(self):
        if self.wireless:
            if not self.peer or self.peer.closed or self.peer.vault_id != self.vault_id:
                raise OSError("Reconnect the computer sharing this storage folder.")
            return
        # Never use an empty mount point or a replacement drive at a reused letter.
        marker = self.root / "member.id"
        if storage.volume_key(self.root) != self.volume:
            raise OSError("Drive changed. Reconnect the original storage folder.")
        with transfer._read(marker) as (stream, info):
            if info.st_size != 32 or stream.read(33) != self.id.encode("ascii"):
                raise OSError("Unexpected virtual drive folder. Reconnect the original drive.")
            transfer._unchanged(marker, stream, info)

    def block_path(self, blob):
        return self.root / (check_id(blob) + ".bsc")


def discover(ident, folder, limit, volume, used, *, peers=None, measure=True):
    check_id(ident)
    if not isinstance(volume, str) or not 0 <= limit <= MAX_SIZE:
        raise ValueError("Invalid drive record.")
    if volume.startswith(WIRELESS):
        if folder != "":
            raise ValueError("Invalid wireless storage record.")
        vault_id = check_id(volume[len(WIRELESS) :])
        peer = (peers or {}).get(vault_id)
        online = bool(peer and not peer.closed and peer.vault_id == vault_id)
        free = min(MAX_SIZE, peer.free) if online and measure else 0
        if limit:
            free = min(free, limit - used)
        return Drive(ident, None, limit, used, max(0, free), online, volume, peer)
    folder = Path(folder)
    if not folder.is_absolute() or storage.in_storage(folder):
        raise ValueError("Invalid drive record.")
    offline = Drive(ident, folder, limit, used, 0, False, volume)
    try:
        # On minimal Linux systems 0.6.1 sometimes recorded the reusable
        # XFS device number. Only the original folder and an exact member
        # marker can associate that record with a live UUID.
        if re.fullmatch(r"xfs:[0-9]+", volume):
            current = storage.volume(offline.root)
            if current.fs != "xfs":
                return offline
            volume = current.key
        drive = Drive(ident, folder, limit, used, 0, False, volume)
        drive.check()
        if not measure:
            return Drive(ident, folder, limit, used, 0, True, volume)
        disk = storage.volume(drive.root)
        if disk.key != volume:
            return offline
    except (OSError, ValueError):
        return offline
    available = max(0, disk.free - RESERVE)
    if limit:
        available = max(0, min(limit - used, available))
    return Drive(ident, folder, limit, used, available, True, volume)


def initialize(drive):
    storage.validate_path(drive.root)
    drive.root.mkdir(mode=0o700)
    marker = drive.root / "member.id"
    with marker.open("xb") as stream:
        stream.write(drive.id.encode("ascii"))
        transfer.sync_file(stream)
    transfer._sync_dir(drive.root)
    transfer._sync_dir(drive.folder)
    drive.check()


class Part(NamedTuple):
    number: int
    disk: str
    blob: str
    length: int
    digest: str

    def header(self, file_id):
        return (
            b"Borrow Space pool v1\0"
            + bytes.fromhex(check_id(file_id))
            + self.number.to_bytes(8, "big")
            + bytes.fromhex(check_id(self.disk))
            + bytes.fromhex(check_id(self.blob))
            + self.length.to_bytes(4, "big")
        )


def seal(cipher, file_id, number, drive, data):
    part = Part(number, drive.id, secrets.token_hex(16), len(data), "")
    nonce = secrets.token_bytes(12)
    raw = nonce + cipher.encrypt(nonce, data, part.header(file_id))
    return part._replace(digest=hashlib.sha256(raw).hexdigest()), raw


def read_block(cipher: AESGCM, file_id: str, part: Part, drive: Drive) -> bytes:
    if not drive.online or drive.id != part.disk:
        raise OSError("Reconnect the drive containing this file.")
    try:
        if not 0 < part.length <= BLOCK:
            raise ValueError("Unexpected block size.")
        size = part.length + OVERHEAD
        if drive.wireless:
            drive.check()
            raw = drive.peer.read(check_id(part.blob), 0, size)
        else:
            path = drive.block_path(part.blob)
            if storage.volume_key(drive.root) != drive.volume:
                raise OSError("The storage volume changed.")
            with transfer._read(path) as (stream, info):
                if info.st_size != size:
                    raise ValueError("Unexpected block size.")
                raw = stream.read(size + 1)
                transfer._unchanged(path, stream, info)
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != part.digest:
            raise ValueError("Changed block.")
        return cipher.decrypt(raw[:12], raw[12:], part.header(file_id))
    except (InvalidTag, ValueError, FileNotFoundError) as exc:
        raise OSError("Missing or damaged file data. Check all drives and your backup.") from exc


def _discard_interrupted_write(drive, target, created, raw):
    """Only the writer can recognize its own partial prefix after a disk error."""
    try:
        drive.check()
        with transfer._read(target, retire=True) as (stream, info):
            if not created or info.st_ino != created or info.st_size > len(raw):
                return
            if stream.read(info.st_size + 1) != raw[: info.st_size]:
                return
            transfer._unchanged(target, stream, info)
            drive.check()
            transfer._retire(target, stream, original=info)
        transfer._sync_dir(drive.root)
    except (OSError, ValueError):
        # Keep the original exception. Uncertain files stay protected by
        # the normal digest checks on resume or cleanup.
        pass


def write_block(drive, part, raw):
    drive.check()
    if drive.wireless:
        digest = drive.peer.put(check_id(part.blob), len(raw), [raw])
        if digest != part.digest:
            raise OSError("The computer could not verify this block.")
        drive.check()
        return
    target = drive.block_path(part.blob)
    storage.validate_path(target)
    volume = storage.volume(drive.root)
    if volume.key != drive.volume or volume.free < len(raw) + RESERVE:
        raise space_error()
    # Only the catalog publishes an object. Never replace a block in place.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    created = None
    try:
        with os.fdopen(os.open(target, flags, 0o600), "wb") as out:
            created = os.fstat(out.fileno()).st_ino
            if out.write(raw) != len(raw):
                raise OSError("Incomplete block write.")
            transfer.sync_file(out)
    except OSError:
        if created:
            _discard_interrupted_write(drive, target, created, raw)
        raise
    transfer._sync_dir(drive.root)
    transfer.inspect_copy(target, part.digest)
    drive.check()


def retire_block(drive, blob, digest):
    """Only retire known bytes in a validated pool folder. Preserve any changed file."""
    drive.check()
    if drive.wireless:
        drive.peer.remove(check_id(blob), digest)
        return
    target = drive.block_path(blob)
    try:
        with transfer._read(target, retire=True) as (stream, info):
            if (
                info.st_size > BLOCK + OVERHEAD
                or hashlib.sha256(stream.read(BLOCK + OVERHEAD + 1)).hexdigest() != digest
            ):
                raise OSError("Obsolete block changed. Left in place.")
            transfer._unchanged(target, stream, info)
            drive.check()
            transfer._retire(target, stream, original=info)
    except FileNotFoundError:
        drive.check()
