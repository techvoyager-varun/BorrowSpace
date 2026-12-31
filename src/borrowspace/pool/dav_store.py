"""The WebDAV namespace and streaming writes for a virtual drive."""

import errno
import secrets
import sqlite3
from collections import Counter
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
from itertools import batched

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import folders, layout, store, tree
from .blocks import BLOCK, MAX_SIZE, OVERHEAD, space_error


@dataclass(frozen=True, slots=True)
class Item:
    id: str
    name: str
    size: int
    mtime_ns: int
    revision: int
    online: bool
    directory: bool
    _file: store.Item | None = None

    @classmethod
    def file(cls, item):
        return cls(
            item.id, item.name, item.size, item.mtime_ns, item.revision, item.online, False, item
        )


def _lookup(pool, db, name, drives=None):
    folded = tree.key(name)
    folder = db.execute(
        "SELECT rowid,name,mtime FROM directories WHERE folded=?", (folded,)
    ).fetchone()
    if folder:
        row, path, mtime = folder
        return Item(f"d-{row}", path, 0, mtime, mtime, True, True)
    row = db.execute("SELECT id FROM files WHERE folded=?", (folded,)).fetchone()
    if row:
        if drives is None:
            drives = store._read_members(db, pool.peers, row[0])
        return Item.file(store._get(db, drives, row[0], pool._availability))


def _check(item, expected, *, required=False):
    if expected is not None and (
        not item
        or item.id != expected.id
        or item.revision != expected.revision
        or item.name != expected.name
    ):
        raise OSError(errno.ESTALE, "The selection changed. Refresh and try again.")
    if required and not item:
        raise FileNotFoundError(errno.ENOENT, "The selected item no longer exists.")
    if item and not item.online:
        raise OSError(errno.EIO, "Reconnect the storage holding this file.")


def _replaceable(db, item):
    if item.directory:
        raise IsADirectoryError(errno.EISDIR, "Expected a file.")
    if item.name.casefold().endswith(folders.EXTENSION):
        raise OSError(errno.EROFS, "Folder snapshots are read-only.")
    if db.execute("SELECT 1 FROM copies WHERE file_id=? LIMIT 1", (item.id,)).fetchone():
        raise OSError(errno.EROFS, "Release offline copies before editing this file.")


def _verify(pool, db, item):
    for _ in pool._chunks(db, item._file, store._ignore):
        pass


def _blocks(stream, size):
    # A fixed-length HTTP request ends at Content-Length. Probing for EOF can
    # block forever or consume the next request on a persistent connection.
    while size is None or size:
        count = BLOCK if size is None else min(size, BLOCK)
        data = bytearray()
        while len(data) < count:
            wanted = count - len(data)
            chunk = stream.read(wanted)
            if not isinstance(chunk, (bytes, bytearray)) or len(chunk) > wanted:
                raise OSError(errno.EIO, "Invalid upload data.")
            if not chunk:
                if size is not None:
                    raise OSError(errno.EIO, "Upload ended early.")
                if data:
                    yield bytes(data)
                return
            data.extend(chunk)
        yield bytes(data)
        if size is not None:
            size -= count


def _stage(db, drives, ident, key, retired, stream, size):
    blocks = _blocks(stream, size)
    if size is not None:
        parts = store._stage(db, drives, ident, key, 0, size, retired, blocks, store._ignore)
        return size, parts

    # A chunked body has no final size until the decoder confirms EOF. Give
    # each bounded batch the unspent budget, crediting old blocks only once.
    remaining = store._Placement(drives, retired, 0).left
    parts = []
    size = 0
    for batch in batched(blocks, 4):
        size += sum(map(len, batch))
        if size > MAX_SIZE:
            raise space_error()
        targets = {
            disk: replace(drive, free=remaining.get(disk, 0)) for disk, drive in drives.items()
        }
        staged = store._stage(
            db, targets, ident, key, len(parts), size, Counter(), batch, store._ignore
        )
        for part in staged:
            remaining[part.disk] -= part.length + OVERHEAD
        parts.extend(staged)
    return size, parts


@contextmanager
def _writer(pool):
    committed = False
    try:
        with pool._writer() as db:
            yield db
            committed = True
    except (OSError, ValueError, sqlite3.Error):
        # The catalog has already committed by the time _writer runs cleanup.
        # A failed cleanup leaves its garbage records for a later retry.
        if not committed:
            raise


@contextmanager
def _change(pool, db):
    try:
        with pool._verified_change(db):
            yield
    except OSError:
        # Kit publication can fail *after* commit. The pool holds cleanup
        # and blocks further edits until a fresh kit is saved.
        if not (pool.kit_error and layout.cleanup_held(db)):
            raise


class _TreeWriter:
    """Run tree operations under the same writer lock as their preconditions."""

    def __init__(self, db, drives):
        self.db = db
        self.members = drives

    def _writer(self):
        return nullcontext(self.db)

    def drives(self):
        return self.members.values()

    def items(self):
        return store._items(self.db, self.members)


class DavStore:
    def __init__(self, pool):
        self.pool = pool

    def info(self, name):
        with self.pool._db() as db:
            return _lookup(self.pool, db, name)

    def children(self, name):
        with self.pool._db() as db:
            names = tree.children(self.pool, name)
            drives = store._members(db, self.pool.peers)
            prefix = name + "/" if name else ""
            return [
                item
                for leaf in names
                if (item := _lookup(self.pool, db, prefix + leaf, drives)) is not None
            ]

    def open_reader(self, name, *, expected=None):
        item = self.info(name)
        _check(item, expected, required=True)
        if item.directory:
            raise IsADirectoryError(errno.EISDIR, "Select a file.")
        return self.pool.reader(item._file)

    def space(self):
        online = [drive for drive in self.pool.drives() if drive.online]
        free = sum(drive.free for drive in online)
        return free + sum(drive.used for drive in online), free

    def put(self, name, stream, size, *, overwrite=True, expected=None):
        if size is not None:
            store._size(size)
        with _writer(self.pool) as db:
            drives = store._members(db, self.pool.peers)
            old = _lookup(self.pool, db, name, drives)
            _check(old, expected)
            if old and not overwrite:
                raise FileExistsError(errno.EEXIST, "That name is already in use.")
            retired = Counter()
            if old:
                _replaceable(db, old)
                ident, name = old.id, old.name
                key = store._require(db, drives, old._file)
                for part in store._parts(db, old._file):
                    retired[part.disk] += part.length + OVERHEAD
            else:
                name = tree.destination(db, name)
                if name.casefold().endswith(folders.EXTENSION):
                    raise OSError(errno.EROFS, "Import folder snapshots through Tools → Folders.")
                store._new_name(db, name, nested=True)
                ident, key = secrets.token_hex(16), AESGCM.generate_key(bit_length=256)
            size, parts = _stage(db, drives, ident, key, retired, stream, size)
            if old:
                # A long upload can outlive one of the original locations
                # even when its replacement blocks land on other drives.
                current = store._read_members(db, self.pool.peers, old.id)
                store._require(db, current, old._file)
            result = store._publish(
                db,
                drives,
                ident,
                name,
                size,
                key,
                parts,
                old=old._file if old else None,
                end=old._file.parts if old else None,
                change=_change(self.pool, db),
            )
            return Item.file(result)

    def mkdir(self, name):
        with _writer(self.pool) as db:
            drives = store._members(db, self.pool.peers)
            tree.mkdir(_TreeWriter(db, drives), name)
            return _lookup(self.pool, db, name, drives)

    def delete(self, name, *, expected=None):
        with _writer(self.pool) as db:
            drives = store._members(db, self.pool.peers)
            item = _lookup(self.pool, db, name, drives)
            _check(item, expected, required=True)
            if item.directory:
                tree.rmdir(_TreeWriter(db, drives), name)
                return
            _verify(self.pool, db, item)
            with _change(self.pool, db):
                store._retire(db, item.id, 0, item._file.parts)
                db.execute("DELETE FROM files WHERE id=?", (item.id,))

    def move(self, old, new, *, overwrite, expected=None, expected_destination=None):
        with _writer(self.pool) as db:
            drives = store._members(db, self.pool.peers)
            source = _lookup(self.pool, db, old, drives)
            _check(source, expected, required=True)
            target = _lookup(self.pool, db, new, drives)
            _check(target, expected_destination)
            new = tree.destination(db, new, directory=source.directory)
            if target and target.id == source.id:
                if new == source.name:
                    return source
                target = None  # Case-only rename.
            if target and not overwrite:
                raise FileExistsError(errno.EEXIST, "Destination already exists.")
            if source.directory:
                if target:
                    if not target.directory:
                        raise NotADirectoryError(errno.ENOTDIR, "Expected a folder.")
                    if tree.children(self.pool, new):
                        raise OSError(errno.ENOTEMPTY, "Destination folder is not empty.")
                    # tree.move_directory commits this removal with the rename.
                    db.execute("DELETE FROM directories WHERE folded=?", (tree.key(new),))
                tree.move_directory(_TreeWriter(db, drives), old, new)
                return _lookup(self.pool, db, new, drives)

            if target:
                _replaceable(db, target)
                # Do not retire a healthy destination for a damaged upload.
                _verify(self.pool, db, source)
            if source.name.casefold().endswith(folders.EXTENSION):
                if not new.casefold().endswith(folders.EXTENSION):
                    raise OSError(errno.EROFS, "Keep the folder snapshot extension.")
            elif new.casefold().endswith(folders.EXTENSION):
                folders._index(
                    lambda offset, n: self.pool.read(source._file, offset, n), source.size
                )
            with _change(self.pool, db):
                if target:
                    store._retire(db, target.id, 0, target._file.parts)
                    db.execute("DELETE FROM files WHERE id=?", (target.id,))
                folded = store._new_name(db, new, source.id, nested=True)
                tree.keep_access_checks(db, source.id)
                db.execute(
                    "UPDATE files SET name=?,folded=?,version=version+1 WHERE id=?",
                    (new, folded, source.id),
                )
                return Item.file(store._get(db, drives, source.id))
