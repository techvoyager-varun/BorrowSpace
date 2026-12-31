"""Authenticated, seekable objects. A host only needs random names and ciphertext."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
from collections import OrderedDict
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import _database, storage
from ..transfer import (
    Conflict,
    _read,
    _retire,
    _sync_dir,
    _unchanged,
    inspect_copy,
    publish,
    sync_file,
)

BLOCK = 256 * 1024
TAG = 16
CACHE_BLOCKS = 32
MAGIC = b"BorrowSpace keys v1\n"
MAX_BACKUP = 32 * 1024 * 1024
RESERVE = 64 * 1024 * 1024


def wire_size(size):
    return size + ((size + BLOCK - 1) // BLOCK) * TAG


def _safe_name(name):
    if (
        not isinstance(name, str)
        or not name
        or name.startswith((".", "~$"))
        or name.endswith((" ", "."))
        or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069\ud800-\udfff]', name)
        or re.fullmatch(
            r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0].rstrip(), re.I
        )
        or len(name.encode()) > 255
        or Path(name).suffix.lower()
        in storage._APP_EXTENSIONS | {".bsw", ".bskeys", ".bsc", ".bspool"}
    ):
        raise ValueError("Choose an ordinary file with a portable name.")
    return name


def _check_source(path):
    if storage.in_storage(path):
        raise ValueError("Keep files inside Borrow Space storage in place.")
    _safe_name(path.name)
    info = storage.validate_file(path)
    if info.st_size < 1:
        raise ValueError("Choose a nonempty file.")
    return info


@dataclass(frozen=True)
class Item:
    vault: str
    oid: str
    name: str
    size: int
    key: bytes = field(repr=False)
    digest: str
    sealed: str
    mtime: int
    source: str = field(default="", repr=False)
    inode: str = ""
    volume: str = ""
    backed_up: bool = False

    def __post_init__(self):
        _safe_name(self.name)
        for value, n in ((self.oid, 32), (self.vault, 32), (self.digest, 64), (self.sealed, 64)):
            if (
                not isinstance(value, str)
                or len(value) != n
                or not re.fullmatch("[a-f0-9]+", value)
            ):
                raise ValueError("Invalid wireless file record.")
        if (
            type(self.size) is not int
            or not 0 < self.size < 2**62
            or type(self.mtime) is not int
            or not -(2**63) < self.mtime < 2**63
            or not isinstance(self.key, bytes)
            or len(self.key) != 32
        ):
            raise ValueError("Invalid wireless file details.")

    def backup(self):
        # A recovery file must never supply a path that can authorize a local deletion.
        return [
            self.oid,
            self.name,
            self.size,
            self.key.hex(),
            self.digest,
            self.sealed,
            self.mtime,
        ]


def _aad(oid, size):
    return b"BorrowSpace/v1" + bytes.fromhex(oid) + size.to_bytes(8, "big")


def _match(peer, item):
    if peer.vault_id != item.vault:
        raise Conflict("Reconnect the host to the original storage folder.")


class Reader:
    """One read-only view with an 8 MiB maximum plaintext cache in memory."""

    def __init__(self, peer, item, *, streaming=True):
        _match(peer, item)
        self.peer = peer
        self.item = item
        self.aead = AESGCM(item.key)
        self.cache = OrderedDict()
        self.lock = threading.Lock()
        self.closed = False
        self._streaming = streaming
        self._last_end = None
        self._run = 0

    def close(self):
        # Never hold up the UI while a browser read is waiting for the host.
        # The active reader owns cleanup until it leaves the lock.
        self.closed = True
        if not self.lock.locked():
            self.cache.clear()

    @contextmanager
    def _reading(self):
        try:
            with self.lock:
                if self.closed or self.peer.closed:
                    raise ValueError("This file is closed.")
                yield
                if self.closed:
                    raise ValueError("This file is closed.")
        finally:
            if self.closed:
                self.cache.clear()

    def read(self, offset, length):
        with self._reading():
            if offset < 0 or length < 0 or length > 4 * 1024**2 or offset + length > self.item.size:
                raise ValueError("Read outside the file.")
            if not length:
                return b""
            sequential = self._streaming and self._last_end == offset
            self._run = self._run + length if sequential else 0
            self._last_end = None
            start, end = offset // BLOCK, (offset + length - 1) // BLOCK
            i = start
            while i <= end:
                if i in self.cache:
                    self.cache.move_to_end(i)
                    i += 1
                    continue
                last = i
                while last < end and last + 1 not in self.cache:
                    last += 1
                if last == end and sequential:
                    # Coalesce sequential reads, retain space for recent seeks
                    # and stay below the protocol's 8 MiB request maximum.
                    ahead = min(8, self._run // BLOCK)
                    ceiling = min((self.item.size - 1) // BLOCK, end + ahead)
                    while last < ceiling and last + 1 not in self.cache:
                        last += 1
                try:
                    self._fetch(i, last, end)
                except OSError:
                    if last <= end or self.closed or self.peer.closed:
                        raise
                    # The host may reject a combined read if the file was
                    # shortened. Request only the required range once.
                    self._fetch(i, end, end)
                i = last + 1
            result = b"".join(self.cache[n] for n in range(start, end + 1))
            self._last_end = offset + length
            return result[offset % BLOCK : offset % BLOCK + length]

    def _fetch(self, first, last, required):
        item = self.item
        start = first * (BLOCK + TAG)
        stop = min(wire_size(item.size), (last + 1) * (BLOCK + TAG))
        data = self.peer.read(item.oid, start, stop - start)
        if self.closed:
            raise ValueError("This file is closed.")
        if len(data) != stop - start:
            raise Conflict("The wireless read stopped early.")
        aad = _aad(item.oid, item.size)
        for i in range(first, last + 1):
            pos = (i - first) * (BLOCK + TAG)
            try:
                chunk = self.aead.decrypt(i.to_bytes(12, "big"), data[pos : pos + BLOCK + TAG], aad)
            except InvalidTag as exc:
                # Ignore a failed speculative block only. Never cache it or
                # serve its bytes, and fail if it is subsequently requested.
                if i > required:
                    break
                raise Conflict("Wireless file verification failed. Keep your backup.") from exc
            self.cache[i] = chunk
            # Keep the same bound on partial, failed and successful reads.
            if len(self.cache) > CACHE_BLOCKS:
                self.cache.popitem(last=False)


def _verified_chunks(peer, item, tick):
    """Read the full, authenticated object for a restore or explicit local removal."""
    reader = Reader(peer, item, streaming=False)
    digest = hashlib.sha256()
    for offset in range(0, item.size, 4 * 1024**2):
        data = reader.read(offset, min(item.size - offset, 4 * 1024**2))
        digest.update(data)
        yield data
        tick(offset + len(data), item.size)
    if digest.hexdigest() != item.digest:
        raise Conflict("The wireless copy does not match the stored checksum.")


def _write_file(path, chunks, verify):
    """Stage beside a new destination. Never replace a pre-existing name."""
    storage.validate_path(path)
    if storage.in_storage(path) or path.exists() or not path.parent.is_dir():
        raise ValueError(
            "Choose a new name in a private local folder outside Borrow Space storage."
        )
    volume = storage.volume_key(path.parent)
    tmp = path.with_name(".bs-" + secrets.token_hex(16) + ".partial")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(tmp, flags, 0o600), "wb") as stream:
        inode = os.fstat(stream.fileno()).st_ino
        try:
            for data in chunks:
                if stream.write(data) != len(data):
                    raise OSError("Incomplete write.")
            sync_file(stream)
            stream.close()
            verify(tmp)
            if storage.volume_key(path.parent) != volume:
                raise Conflict("The destination drive changed.")
            publish(tmp, path)
        finally:
            stream.close()
            try:
                if tmp.lstat().st_ino == inode:
                    tmp.unlink()
            except FileNotFoundError:
                pass
    verify(path)
    if storage.volume_key(path.parent) != volume:
        raise Conflict("The destination drive changed.")


def _backup_cipher(password, salt):
    if len(password) < 12:
        raise ValueError("Use a recovery password of at least 12 characters.")
    return AESGCM(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000, dklen=32))


def _ignore(*args):
    pass


class Library:
    """The borrowing computer holds the only index and per-file keys."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS items(
                vault TEXT, oid TEXT PRIMARY KEY, name TEXT, size INTEGER, key BLOB,
                digest TEXT, sealed TEXT, mtime INTEGER, source TEXT, inode TEXT,
                volume TEXT, backed_up INTEGER)""")
        _database.persist_directory(self.path)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path)) as db:
            _database.configure(db)
            with db:
                yield db

    def items(self, vault):
        with self.db() as db:
            return [
                Item(*row)
                for row in db.execute(
                    "SELECT * FROM items WHERE vault=? ORDER BY rowid DESC", (vault,)
                )
            ]

    def _require(self, peer, item):
        _match(peer, item)
        with self.db() as db:
            row = db.execute("SELECT * FROM items WHERE oid=?", (item.oid,)).fetchone()
        if not row or Item(*row) != item:
            raise Conflict("The library has changed. Refresh the file list.")

    @staticmethod
    def _insert(db, item):
        db.execute(
            "INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                item.vault,
                item.oid,
                item.name,
                item.size,
                item.key,
                item.digest,
                item.sealed,
                item.mtime,
                item.source,
                item.inode,
                item.volume,
                int(item.backed_up),
            ),
        )

    def store(self, peer, path, tick=_ignore):
        """Copy first. Releasing space requires a separate decision after key backup."""
        path = Path(path)
        _check_source(path)
        volume = storage.volume_key(path)
        oid = secrets.token_hex(16)
        # Each object gets a fresh independent key, including retries. Blocks never repeat a nonce.
        key = AESGCM.generate_key(bit_length=256)
        aead = AESGCM(key)
        plain, sealed = hashlib.sha256(), hashlib.sha256()
        with _read(path) as (source, info):
            size = info.st_size
            if not size:
                raise ValueError("The source is empty.")
            aad = _aad(oid, size)

            def chunks():
                for i, offset in enumerate(range(0, size, BLOCK)):
                    count = min(BLOCK, size - offset)
                    data = source.read(count)
                    if len(data) != count:
                        raise Conflict("The file changed during transfer.")
                    plain.update(data)
                    encrypted = aead.encrypt(i.to_bytes(12, "big"), data, aad)
                    sealed.update(encrypted)
                    yield encrypted
                    tick(offset + count, size)

            remote = peer.put(oid, wire_size(size), chunks())
            if remote != sealed.hexdigest() or source.tell() != size:
                raise Conflict("The host did not confirm this copy. Your original is unchanged.")
            _unchanged(path, source, info)
            if storage.volume_key(path) != volume:
                raise Conflict("The source drive changed.")
        item = Item(
            peer.vault_id,
            oid,
            path.name,
            size,
            key,
            plain.hexdigest(),
            remote,
            info.st_mtime_ns,
            str(path),
            str(info.st_ino),
            volume,
        )
        with self.db() as db:
            self._insert(db, item)
        return item

    def free_local(self, peer, item, tick=_ignore):
        self._require(peer, item)
        if not item.source or not item.backed_up:
            raise Conflict("Back up the wireless keys before freeing space.")
        path = Path(item.source)
        _check_source(path)
        if storage.volume_key(path) != item.volume:
            raise Conflict("The source volume changed.")
        with _read(path, retire=True) as (source, info):
            if (str(info.st_ino), info.st_size, info.st_mtime_ns) != (
                item.inode,
                item.size,
                item.mtime,
            ):
                raise Conflict("The local file changed. It was kept.")
            for data in _verified_chunks(peer, item, tick):
                if source.read(len(data)) != data:
                    raise Conflict("Local and wireless files differ. Both were kept.")
            # The last read may have completed before a long progress
            # callback or disconnect. Confirm the host still has this object.
            end = wire_size(item.size)
            peer.read(item.oid, end, 0)
            if storage.volume_key(path) != item.volume:
                raise Conflict("The source drive changed.")
            _unchanged(path, source, info)
            _retire(path, source, original=info)
        _sync_dir(path.parent)
        with self.db() as db:
            db.execute("UPDATE items SET source='', inode='', volume='' WHERE oid=?", (item.oid,))

    def save(self, peer, item, folder, *, finish=False, tick=_ignore):
        self._require(peer, item)
        target = Path(folder) / _safe_name(item.name)
        storage.validate_path(target)
        if storage.volume(target.parent).free < item.size + RESERVE:
            raise ValueError("Choose a drive with room for the file and 64 MiB free.")
        _write_file(
            target, _verified_chunks(peer, item, tick), lambda p: inspect_copy(p, item.digest)
        )
        if finish:
            self.release(peer, item, target)
        return target

    def release(self, peer, item, local):
        """Return host capacity only after independently checking a local copy."""
        self._require(peer, item)
        path = Path(local)
        _check_source(path)
        volume = storage.volume_key(path)
        with _read(path, durable=True) as (stream, info):
            if (
                info.st_size != item.size
                or hashlib.file_digest(stream, "sha256").hexdigest() != item.digest
            ):
                raise Conflict("The local file does not match. The wireless copy was kept.")
            sync_file(stream)
            _sync_dir(path.parent)
            if storage.volume_key(path) != volume:
                raise Conflict("The local drive changed. The wireless copy was kept.")
            _unchanged(path, stream, info)
            peer.remove(item.oid, item.sealed)
        with self.db() as db:
            db.execute("DELETE FROM items WHERE oid=?", (item.oid,))

    def backup(self, vault, target, password):
        items = self.items(vault)
        if not items:
            raise ValueError("Store a file before backing up keys.")
        data = json.dumps([vault, [it.backup() for it in items]], separators=(",", ":")).encode()
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        cipher = _backup_cipher(password, salt)
        encoded = MAGIC + salt + nonce + cipher.encrypt(nonce, data, MAGIC)
        if len(encoded) > MAX_BACKUP:
            raise ValueError("Key backup exceeds the size limit.")
        digest = hashlib.sha256(encoded).hexdigest()
        _write_file(Path(target), [encoded], lambda p: inspect_copy(p, digest))
        with self.db() as db:
            db.executemany("UPDATE items SET backed_up=1 WHERE oid=?", [(it.oid,) for it in items])

    def recover(self, vault, path, password):
        with _read(Path(path)) as (stream, info):
            if info.st_size > MAX_BACKUP or info.st_size < len(MAGIC) + 44:
                raise ValueError("Choose a Borrow Space key backup.")
            if stream.read(len(MAGIC)) != MAGIC:
                raise ValueError("Invalid key backup.")
            salt, nonce = stream.read(16), stream.read(12)
            try:
                decoded = _backup_cipher(password, salt).decrypt(
                    nonce, stream.read(MAX_BACKUP), MAGIC
                )
                stored, rows = json.loads(decoded)
                if stored != vault or not isinstance(rows, list):
                    raise ValueError
                imported = [
                    Item(
                        vault,
                        oid,
                        name,
                        size,
                        bytes.fromhex(key),
                        digest,
                        sealed,
                        mtime,
                        backed_up=True,
                    )
                    for oid, name, size, key, digest, sealed, mtime in rows
                ]
            except (InvalidTag, TypeError, RecursionError, ValueError) as exc:
                raise ValueError("Check the password, backup and host folder.") from exc
        added = 0
        with self.db() as db:
            for item in imported:
                old = db.execute("SELECT * FROM items WHERE oid=?", (item.oid,)).fetchone()
                if old:
                    if Item(*old).backup() != item.backup():
                        raise Conflict("A different record already exists for this file.")
                else:
                    self._insert(db, item)
                    added += 1
        return added
