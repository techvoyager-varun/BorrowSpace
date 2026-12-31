"""Read-only folder snapshots. The index and payload travel as one ordinary pool item.

v1 = magic, index length (4 bytes, big endian), SHA-256 of index, UTF-8 JSON
[[relative_path, size_or_null], ...], then each file's bytes and SHA-256 digest.
Directories have null size. There is no executable metadata, decompression,
path resolution, or separate mapping file to lose on catalog recovery.
"""

import hashlib
import json
import os
import secrets
import stat
import unicodedata
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

from .. import storage, transfer
from ..wireless.library import _safe_name, _write_file
from . import jobs
from .blocks import BLOCK, MAX_SIZE, RESERVE
from .store import Item

MAGIC = b"Borrow Space folder v1\n"
EXTENSION = ".bsfolder"
HEADER = len(MAGIC) + 4 + 32
MAX_INDEX = 16 * 1024**2
MAX_ENTRIES = 50_000
MAX_DEPTH = 64
SMALL = BLOCK // 4
WORKERS = 4


def _ignore(stage, done, total):
    pass


@dataclass(frozen=True, slots=True)
class Entry:
    path: str
    size: int | None
    offset: int


@dataclass(frozen=True)
class Snapshot:
    entries: tuple[Entry, ...]
    index_digest: bytes
    size: int
    files: int
    payload: int
    local_identity: tuple | None = None


def _name(value):
    _safe_name(value)
    if storage._unsafe_name(value) or storage._storage_name(value):
        raise ValueError("Choose ordinary folders outside app and synced storage.")


def _parse(data, size):
    try:
        rows = json.loads(data.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("Cannot read this folder index.") from exc
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ENTRIES:
        raise ValueError("Invalid folder entry count.")
    offset = HEADER + len(data)
    names = set()
    folders = set()
    entries = []
    files = payload = 0
    for row in rows:
        if type(row) is not list or len(row) != 2 or not isinstance(row[0], str):
            raise ValueError("Invalid folder entry.")
        path, length = row
        parent, _, leaf = path.rpartition("/")
        if (
            len(path.encode()) > 4096
            or path.count("/") >= MAX_DEPTH
            or (not entries and ("/" in path or length is not None))
            or (entries and parent not in folders)
        ):
            raise ValueError("Invalid nested path in folder snapshot.")
        # Parent names have already passed validation with exactly this spelling.
        _name(leaf)
        folded = unicodedata.normalize("NFC", path).casefold()
        if folded in names:
            raise ValueError(f"Names would collide on another drive. Check {leaf}.")
        names.add(folded)
        entries.append(Entry(path, length, offset))
        if length is None:
            folders.add(path)
        elif type(length) is int and 0 <= length <= MAX_SIZE:
            files += 1
            payload += length
            offset += length + 32
        else:
            raise ValueError("Invalid file size in folder snapshot.")
    if size != offset or size > MAX_SIZE:
        raise ValueError("Folder snapshot has missing or unexpected data.")
    return Snapshot(tuple(entries), hashlib.sha256(data).digest(), size, files, payload)


def _scan(root, tick):
    storage.validate_path(root)
    if root.is_mount() or storage.in_storage(root) or not root.is_dir():
        raise ValueError("Choose a folder inside a local drive outside Borrow Space storage.")
    volume = storage.volume_key(root)
    device = storage._entry_info(root).st_dev
    rows = []
    identities = []
    budget = 0

    def visit(path, relative, depth):
        nonlocal budget
        if len(rows) >= MAX_ENTRIES or depth > MAX_DEPTH:
            raise ValueError("Folder too large or deeply nested. Import smaller folders.")
        tick("Checking folder", len(rows) + 1, 0)
        try:
            _name(path.name)
        except ValueError as exc:
            raise ValueError(f"Unsupported name in the source folder. Check {relative}.") from exc
        info = storage._entry_info(path)
        if (
            info.st_dev != device
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN
        ):
            raise ValueError(f"Hidden item or different volume in {relative}.")
        directory = stat.S_ISDIR(info.st_mode)
        # Opening a file for import applies the full stream and attribute
        # policy. Inventory only needs to reject links and non-regular files.
        if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError(f"Choose ordinary files with no links. Check {relative}.")
        budget += len(relative.encode()) + 8
        if budget > MAX_INDEX or len(relative.encode()) > 4096:
            raise ValueError("Folder paths are too long. Import smaller folders.")
        rows.append([relative, None if directory else info.st_size])
        identities.append(transfer._identity(info))
        if directory:
            storage.validate_path(path)
            if path.is_mount() or storage.volume_key(path) != volume:
                raise ValueError(f"Nested drives cannot be imported. Check {relative}.")
            children = []
            with os.scandir(path) as entries:
                for child in entries:
                    if len(children) + len(rows) >= MAX_ENTRIES:
                        raise ValueError("Too many files. Import smaller folders.")
                    children.append(child.name)
            for name in sorted(children):
                visit(path / name, f"{relative}/{name}", depth + 1)

    visit(root, root.name, 1)
    if storage.volume_key(root) != volume:
        raise transfer.Conflict("The source drive changed.")
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    if len(data) > MAX_INDEX:
        raise ValueError("The folder index exceeds 16 MiB. Import smaller folders.")
    return data, identities, volume


def _file_chunks(path, entry, identity):
    digest = hashlib.sha256()
    with transfer._read(path) as (stream, info):
        if transfer._identity(info) != identity:
            raise transfer.Conflict(f"File changed before import. Check {entry.path}.")
        left = entry.size
        while left:
            chunk = stream.read(min(left, BLOCK))
            if not chunk:
                raise transfer.Conflict(f"File ended early. Check {entry.path}.")
            digest.update(chunk)
            left -= len(chunk)
            yield chunk
        transfer._unchanged(path, stream, info)
    yield digest.digest()


def _stream(root, snapshot, data, identities, tick):
    yield MAGIC + len(data).to_bytes(4, "big") + snapshot.index_digest + data
    pending = deque()
    done = 0

    def finish_small():
        nonlocal done
        packed = pending.popleft().result()
        done += len(packed) - 32
        tick("Reading files", done, snapshot.payload)
        return packed

    with ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="folder-read") as workers:
        for entry, identity in zip(snapshot.entries, identities, strict=True):
            if entry.size is None:
                continue
            path = root.parent / entry.path
            chunks = _file_chunks(path, entry, identity)
            if entry.size <= SMALL:
                pending.append(workers.submit(b"".join, chunks))
                if len(pending) == WORKERS:
                    yield finish_small()
            else:
                while pending:
                    yield finish_small()
                yield from chunks
                done += entry.size
        while pending:
            yield finish_small()


class _Input:
    """Pack tiny files together and present at most one pool block per read."""

    def __init__(self, chunks):
        self.chunks = chunks
        self.tail = memoryview(b"")

    def read(self, n):
        result = bytearray()
        while len(result) < n:
            if not self.tail:
                self.tail = memoryview(next(self.chunks, b""))
                if not self.tail:
                    break
            take = min(n - len(result), len(self.tail))
            result.extend(self.tail[:take])
            self.tail = self.tail[take:]
        return result


@contextmanager
def snapshot_stream(root, progress=None):
    """Rebuild the same byte stream for a checkpoint, without caching private paths."""
    tick = progress or _ignore
    data, identities, volume = _scan(root, tick)
    size = HEADER + len(data) + sum(n + 32 for _, n in json.loads(data) if n is not None)
    snapshot = _parse(data, size)
    # File IDs and timestamps include files beyond the saved prefix. The
    # durable volume key replaces transient POSIX device numbers after reboot.
    identity = hashlib.sha256(MAGIC + snapshot.index_digest + volume.encode())
    for entry in identities:
        stable = entry if os.name == "nt" else (*entry[:3], entry[4])
        identity.update(repr(stable).encode("ascii"))

    def recheck():
        def progress_entry(stage, done, total):
            tick("Rechecking folder", done, len(identities))

        if _scan(root, progress_entry) != (data, identities, volume):
            raise transfer.Conflict("Folder changed during import. Check the original folder.")

    with closing(_stream(root, snapshot, data, identities, tick)) as chunks:
        yield size, identity.digest(), _Input(chunks), recheck


def import_folder(pool, root, tick=_ignore, *, name=None):
    """Keep a private checkpoint until the entire snapshot passes verification."""
    root = Path(root)
    name = name if name is not None else root.name + EXTENSION
    if not name.casefold().endswith(EXTENSION):
        raise ValueError("Save the folder with the .bsfolder extension.")
    return jobs.start_folder(
        pool, root, name, lambda n, t: tick("Storing folder", n, t), progress=tick
    )


def resume_folder(pool, record, root, tick=_ignore):
    """Compare saved bytes against the source, then append only the remaining blocks."""
    if not record.folder:
        raise ValueError("Choose a paused folder import.")

    def report(done, total):
        checking = record.done and done <= record.done
        tick("Checking saved blocks" if checking else "Storing folder", done, total)

    return jobs.resume(pool, record.id, Path(root), report, progress=tick)


@contextmanager
def _source(pool, source, *, prefetch_window=None):
    if isinstance(source, Path):
        if storage.in_storage(source) or source.suffix.casefold() != EXTENSION:
            raise ValueError("Choose an exported .bsfolder file outside pool storage.")
        with transfer._read(source) as (stream, info):

            def read(offset, length):
                stream.seek(offset)
                result = stream.read(length)
                transfer._unchanged(source, stream, info)
                return result

            yield read, info.st_size, transfer._identity(info)
    else:
        with closing(pool.reader(source)) as reader:
            if prefetch_window is not None:
                reader.prefetch_window = prefetch_window
            yield reader.read, source.size, None


def _index(read, size):
    header = read(0, HEADER)
    if len(header) != HEADER or not header.startswith(MAGIC):
        raise ValueError("Choose a Borrow Space folder snapshot.")
    count = int.from_bytes(header[len(MAGIC) : -32], "big")
    if not 0 < count <= min(size - HEADER, MAX_INDEX):
        raise ValueError("Invalid folder index size.")
    data = read(HEADER, count)
    if len(data) != count or hashlib.sha256(data).digest() != header[-32:]:
        raise ValueError("Folder index verification failed.")
    return _parse(data, size)


def browse(pool, source):
    """Read just the index of a pool item or a standalone exported .bsfolder."""
    with _source(pool, source, prefetch_window=(0, 0)) as (read, size, identity):
        return replace(_index(read, size), local_identity=identity)


@dataclass(frozen=True)
class SnapshotFile:
    """A single selection to reopen on the virtual drive's access worker."""

    source: Item | Path
    snapshot: Snapshot
    entry: Entry

    @property
    def name(self):
        return self.entry.path.rsplit("/", 1)[-1]

    @property
    def size(self):
        return self.entry.size

    @property
    def online(self):
        return isinstance(self.source, Path) or self.source.online

    def reader(self, pool):
        if self.size is None:
            raise ValueError("Select a file in the snapshot.")
        window = self.entry.offset, self.entry.offset + self.size
        with ExitStack() as stack:
            read, size, identity = stack.enter_context(
                _source(pool, self.source, prefetch_window=window)
            )
            current = _index(read, size)
            if (
                identity != self.snapshot.local_identity
                or current.index_digest != self.snapshot.index_digest
                or self.entry not in current.entries
            ):
                raise transfer.Conflict("This folder changed. Open it again.")
            return _EntryReader(self.entry, read, stack.pop_all())


class _EntryReader:
    """Keep concurrent seeks and shutdown serialized for a shared local stream."""

    def __init__(self, entry, read, stack):
        self._entry = entry
        self._read = read
        self._stack = stack
        self._lock = Lock()

    @property
    def expected(self):
        """Read the checksum immediately following this file's payload."""
        return self._exact(self._entry.offset + self._entry.size, 32).hex()

    def verify(self, tick):
        # Snapshots have a single checksum per entry. Verify this entry only,
        # in bounded reads, before giving any unrelated app a handle or URL.
        size = self._entry.size
        digest = hashlib.sha256()
        tick(0, size)
        for offset in range(0, size, BLOCK):
            data = self.read(offset, BLOCK)
            digest.update(data)
            tick(offset + len(data), size)
        if digest.hexdigest() != self.expected:
            raise transfer.Conflict("The selected file failed snapshot verification.")

    def read(self, offset, length):
        if type(offset) is not int or type(length) is not int or min(offset, length) < 0:
            raise ValueError("Invalid file range.")
        count = max(0, min(length, self._entry.size - offset))
        return self._exact(self._entry.offset + offset, count)

    def _exact(self, offset, count):
        with self._lock:
            if self._read is None:
                raise ValueError("This file is closed.")
            if not count:
                return b""
            data = self._read(offset, count)
            if len(data) != count:
                raise transfer.Conflict("Folder snapshot ended early.")
            return data

    def close(self):
        with self._lock:
            self._read = None
            self._stack.close()


class _Buffer:
    """Bound memory while avoiding one database lookup for every tiny file."""

    def __init__(self, read, size):
        self.read = read
        self.size = size
        self.start = 0
        self.chunk = b""

    def take(self, offset, count):
        while count:
            if not self.start <= offset < self.start + len(self.chunk):
                self.start = offset
                self.chunk = self.read(offset, min(BLOCK, self.size - offset))
                if not self.chunk:
                    raise transfer.Conflict("Folder snapshot ended early.")
            i = offset - self.start
            data = self.chunk[i : i + count]
            offset += len(data)
            count -= len(data)
            yield data


def _contents(entry, buffer, tick):
    digest = hashlib.sha256()
    for data in buffer.take(entry.offset, entry.size):
        tick(len(data))
        digest.update(data)
        yield data
    expected = b"".join(buffer.take(entry.offset + entry.size, 32))
    if digest.digest() != expected:
        raise transfer.Conflict(f"Contents do not match the snapshot. Check {entry.path}.")


def _save(path, content):
    digest = hashlib.sha256()

    def chunks():
        for data in content:
            digest.update(data)
            yield data

    _write_file(path, chunks(), lambda file: transfer.inspect_copy(file, digest.hexdigest()))


def export_folder(pool, source, directory, tick=_ignore, *, selected=None, expected=None):
    """Publish a new verified copy only. Never merge into an existing tree."""
    directory = Path(directory)
    storage.validate_path(directory)
    if not directory.is_dir() or storage.in_storage(directory):
        raise ValueError("Choose an existing private folder outside Borrow Space storage.")
    with _source(pool, source) as (read, size, _):
        snapshot = _index(read, size)
        if expected is not None and snapshot.index_digest != expected:
            raise transfer.Conflict("This folder changed. Open it again.")
        key = snapshot.entries[0].path if selected is None else selected
        entries = [e for e in snapshot.entries if e.path == key or e.path.startswith(key + "/")]
        if not entries or entries[0].path != key:
            raise ValueError("Select a file or folder in this snapshot.")
        first = entries[0]
        target = directory / first.path.split("/")[-1]
        storage.validate_path(target)
        if target.exists():
            raise FileExistsError(f"{target.name} already exists. Choose another folder.")
        disk = storage.volume(directory)
        total = sum(e.size or 0 for e in entries)
        if disk.free < total + RESERVE or (
            disk.max_file and any((e.size or 0) > disk.max_file for e in entries)
        ):
            raise ValueError("Choose a drive with room for the files and the 64 MiB reserve.")
        buffer = _Buffer(read, size)
        done = 0

        def report(delta):
            nonlocal done
            done += delta
            tick("Saving and verifying", done, total)

        report(0)
        if first.size is not None:
            _save(target, _contents(first, buffer, report))
            return target

        # Partial exports stay clearly separate. Do not recursively delete a tree
        # after an interruption, since the user may have added other files.
        stage = directory / ("Incomplete folder " + secrets.token_hex(8))
        stage.mkdir(mode=0o700)
        identity = stage.stat()
        try:
            pending = deque()
            with ThreadPoolExecutor(
                max_workers=WORKERS, thread_name_prefix="folder-save"
            ) as workers:
                for entry in entries[1:]:
                    report(0)
                    path = stage / entry.path[len(key) + 1 :]
                    storage.validate_path(path)
                    if (
                        not os.path.samestat(identity, stage.lstat())
                        or storage.volume_key(stage) != disk.key
                    ):
                        raise transfer.Conflict("Destination folder changed during export.")
                    if entry.size is None:
                        path.mkdir(mode=0o700)
                        transfer._sync_dir(path.parent)
                    elif entry.size <= SMALL:
                        # Consume the shared reader on one thread, then flush and
                        # verify up to four independent files concurrently.
                        chunks = tuple(_contents(entry, buffer, report))
                        pending.append(workers.submit(_save, path, chunks))
                        if len(pending) == WORKERS:
                            pending.popleft().result()
                    else:
                        while pending:
                            pending.popleft().result()
                        _save(path, _contents(entry, buffer, report))
                while pending:
                    pending.popleft().result()
            report(0)
            storage.validate_path(stage)
            if (
                not os.path.samestat(identity, stage.lstat())
                or storage.volume_key(stage) != disk.key
            ):
                raise transfer.Conflict("The destination drive changed.")
            transfer.publish(stage, target)
        except transfer.Halt:
            raise
        except (OSError, ValueError) as exc:
            raise transfer.Conflict(f"{exc} Check {stage.name} for partial results.") from exc
    return target
