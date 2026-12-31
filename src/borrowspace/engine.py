"""Plan and run a reversible storage session. No GUI or network dependency."""

import json
import os
import time
from collections import defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4

from . import storage, transfer
from .journal import Journal, Move, Session
from .planner import plan
from .transfer import Conflict, Halt, copy_for_use, inspect_copy, publish, relocate, sync_file

RESERVE = 64 * 1024**2
INDEX = "RESTORE.json"


@dataclass(frozen=True)
class Progress:
    stage: str
    file: str
    completed: int
    total: int
    index: int
    count: int


def _check(cancel):
    if cancel():
        raise Halt("Transfer paused")


def _stat(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _drive(base: str, key: str) -> Path:
    try:
        if storage.volume_key(Path(base)) == key:
            return Path(base)
    except (ValueError, OSError):
        pass
    matches = [v.root for v in storage.list_volumes() if v.key == key]
    if len(matches) != 1:
        raise Conflict(f"Reconnect the original drive ({base}) and retry.")
    return matches[0]


def _location(path, old, key):
    root = _drive(old, key)
    current = root / Path(path).relative_to(old)
    storage.validate_path(current)
    if storage.volume_key(current.parent if current.parent.exists() else root) != key:
        raise Conflict("The volume changed. Reconnect the original drive.")
    return current


def preview(
    folder: Path,
    files: list[Path],
    destinations: list[Path],
    target: int,
    cancel=lambda: False,
    *,
    additional=False,
) -> Session:
    """Plan from one free-space snapshot. By default target is total free space."""
    storage.validate_path(folder)
    src = storage.volume(folder)
    if additional:
        target += src.free
    if not folder.is_dir() or folder == src.root:
        raise ValueError("Choose a source folder inside your drive.")
    if target <= src.free:
        raise ValueError("There is already enough free space for this goal.")
    if target > src.total:
        raise ValueError("Your goal exceeds the drive's capacity.")
    if not destinations:
        raise ValueError("Choose at least one spare drive.")
    disks = []
    for p in destinations:
        storage.validate_path(p)
        v = storage.volume(p)
        if not p.is_dir() or v.key == src.key or any(d.key == v.key for d in disks):
            raise ValueError("Use separate local volumes for the source and each spare drive.")
        disks.append(v)
    candidates = []
    seen = set()
    source_device = folder.stat().st_dev
    if any(part.casefold().startswith(("borrowspace-", ".borrowspace")) for part in folder.parts):
        raise ValueError("Choose a folder outside Borrow Space storage.")
    for f in files:
        _check(cancel)
        if not f.is_relative_to(folder) or any(
            p.casefold().startswith(("borrowspace-", ".borrowspace"))
            for p in f.relative_to(folder).parts[:-1]
        ):
            raise ValueError("A file is outside the selected folder or already parked.")
        meta = storage.validate_file(f)
        signature = (meta.st_dev, meta.st_ino) if meta.st_ino else f
        if signature in seen or meta.st_dev != source_device:
            raise ValueError("A file was selected twice or belongs to a different drive.")
        seen.add(signature)
        candidates.append(meta)
    assigned = plan(
        [f.st_size for f in candidates],
        [max(0, d.free - RESERVE) for d in disks],
        target - src.free,
        max_sizes=[d.max_file for d in disks],
    )
    session = Session.new(folder, src, target, [])
    moves = []
    for n, (i, d) in enumerate(sorted(assigned.items())):
        v = disks[d]
        path = files[i]
        info = candidates[i]
        dest = destinations[d] / ("BorrowSpace-" + session.id) / f"{n:05}" / path.name
        storage.validate_path(dest)
        moves.append(
            Move(
                str(path),
                str(dest),
                v.key,
                str(v.root),
                info.st_size,
                info.st_mtime_ns,
                str(info.st_ino),
            )
        )
    return replace(session, moves=tuple(moves))


def _manifest(job, key):
    # Existing recovery maps are compared byte for byte, including the original label.
    if job.map_version == 2:
        data = {
            "version": 2,
            "session": job.id,
            "instructions": "Use BorrowSpace to restore. For manual recovery copy each stored file into a new folder using its relative path. Never overwrite another file.",
            "files": [
                {
                    "relative": Path(m.src).relative_to(job.folder).as_posix(),
                    "stored": "/".join(Path(m.dst).parts[-2:]),
                    "bytes": m.size,
                }
                for m in job.moves
                if m.volume == key
            ],
        }
        return (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode()
    if job.map_version != 1:
        raise ValueError(
            "Unrecognized recovery map version. Use the matching Borrow Space release."
        )
    # Preserve the original byte format so 0.1.0 sessions can resume and clean up.
    data = {
        "version": 1,
        "session": job.id,
        "original_volume": job.source_volume,
        "instructions": "Open BorrowSpace on your computer to restore. If the computer or its journal was lost, copy each file back manually to the original path. Do not overwrite a newer file.",
        "files": [
            {"original": m.src, "stored": "/".join(Path(m.dst).parts[-2:]), "bytes": m.size}
            for m in job.moves
            if m.volume == key
        ],
    }
    return (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode()


def _prepare(job, key, home):
    storage.validate_path(home)
    home.mkdir(mode=0o700, exist_ok=True)
    # A flush inside a new directory does not persist its name in the parent.
    # Repeat on retry in case the preceding mkdir succeeded but the flush failed.
    transfer._sync_dir(home.parent)
    index = home / INDEX
    storage.validate_path(index)
    data = _manifest(job, key)
    if not _stat(index):
        tmp = home / f".bs-{uuid4().hex}.partial"
        marker = None
        try:
            with tmp.open("xb") as f:
                marker = os.fstat(f.fileno()).st_ino
                f.write(data)
                sync_file(f)
            publish(tmp, index)
        finally:
            if marker is not None and _stat(tmp) and tmp.lstat().st_ino == marker:
                tmp.unlink()
    else:
        # The recovery map may have been published just before an interruption.
        transfer._sync_dir(home)
    info = index.lstat()
    if info.st_size != len(data) or index.read_bytes() != data:
        raise Conflict(f"The recovery map in {home} differs from this session.")
    return transfer._identity(info)


def _cleanup(job):
    # Remove only the matching map. rmdir preserves unrelated files and nonempty folders.
    locations = defaultdict(list)
    for m in job.moves:
        locations[m.volume].append(m)
    for key, group in locations.items():
        try:
            file = _location(group[0].dst, group[0].mount, key)
            home = file.parent.parent
            for m in group:
                d = home / Path(m.dst).parent.name
                storage.validate_path(d)
                try:
                    d.rmdir()
                except OSError:
                    pass
            index = home / INDEX
            storage.validate_path(index)
            expected = _manifest(job, key)
            if index.stat().st_size == len(expected) and index.read_bytes() == expected:
                index.unlink()
                home.rmdir()
        except (OSError, ValueError):
            pass


@contextmanager
def _exclusive(path):
    # Lock ownership ends on handle close, including abnormal process exits.
    with path.with_suffix(".run.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Conflict("A transfer is already running.") from exc
        yield


class Engine:
    def __init__(self, journal: Journal):
        self.db = journal

    def start(self, job):
        self.db.begin(job)

    def save_copy(self, index, directory, *, cancel=lambda: False, progress=lambda event: None):
        """Save one working copy without changing the durable session or recovery maps."""
        with _exclusive(self.db.path):
            _check(cancel)
            job = self.db.get()
            if not job or job.phase != "parked" or not 0 <= index < len(job.moves):
                raise Conflict("Select a file after the move has finished.")
            m = job.moves[index]
            source = _location(m.dst, m.mount, m.volume)
            if (
                m.state != "parked"
                or not m.digest
                or m.issue
                or source.parent.parent.name != "BorrowSpace-" + job.id
                or source.parent.name != f"{index:05}"
                or source.name != Path(m.src).name
            ):
                raise Conflict("The selected file needs attention before it can be copied.")
            directory = Path(directory)
            storage.validate_path(directory)
            if not directory.is_dir() or any(
                name.casefold().startswith(("borrowspace-", ".borrowspace"))
                for name in directory.parts
            ):
                raise Conflict("Choose a separate working folder outside Borrow Space storage.")
            disk = storage.volume(directory)
            target = directory / source.name
            storage.validate_path(target)
            if disk.key == job.source_volume:
                relative = str(target.relative_to(disk.root)).casefold()
                if any(
                    str(Path(item.src).relative_to(job.source_mount)).casefold() == relative
                    for item in job.moves
                ):
                    raise Conflict(
                        "Keep the original location free for restore. Choose another folder."
                    )
            if _stat(target):
                raise Conflict(f"A file named {target.name} already exists. Choose another folder.")
            if disk.free < m.size + RESERVE or (disk.max_file and m.size > disk.max_file):
                raise Conflict("Choose a drive with room for the file and the 64 MiB reserve.")

            def recheck():
                _check(cancel)
                if (
                    storage.volume_key(source.parent) != m.volume
                    or storage.volume_key(directory) != disk.key
                ):
                    raise Conflict("A drive changed while saving the copy.")

            def tick(stage, n):
                _check(cancel)
                step = {"Copying": 0, "Checking copy": 1, "Verifying": 2}[stage]
                done = (step * m.size + n) // 3
                progress(Progress(stage, source.name, done, m.size, 1, 1))
                _check(cancel)

            copy_for_use(
                source,
                target,
                size=m.size,
                expected=m.digest,
                mtime=m.mtime,
                tick=tick,
                check_volumes=recheck,
            )
            return target

    def run(self, *, restore=False, cancel=lambda: False, progress=lambda event: None) -> Session:
        with _exclusive(self.db.path), self.db.transfer_connection():
            return self._run(restore, cancel, progress)

    def restore_selected(
        self, session, indices, *, cancel=lambda: False, progress=lambda event: None
    ):
        """Return chosen parked files, retaining the entire journal until all are home."""
        indices = frozenset(indices)
        with _exclusive(self.db.path), self.db.transfer_connection():
            job = self.db.get()
            if job is None or job != session or job.phase not in {"parked", "restoring"}:
                raise Conflict("This session changed. Refresh before restoring selected files.")
            if not indices or any(
                type(i) is not int
                or not 0 <= i < len(job.moves)
                or job.moves[i].state != "parked"
                or not job.moves[i].digest
                for i in indices
            ):
                raise Conflict("Select only files that still need to be restored.")
            return self._run(True, cancel, progress, indices=indices)

    def _run(self, restore, cancel, progress, indices=None):
        job = self.db.get()
        if not job:
            raise ValueError("There is no active transfer.")
        if not restore and job.phase in {"restoring", "parked"}:
            raise ValueError("Only Restore is available for this session.")
        self.db.change(job.id, "restoring" if restore else "parking")
        transfer = _Transfer(job, restore, cancel, progress, indices)
        with ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="copy") as pool:
            for indices in transfer.groups():
                if transfer.cancelled():
                    break
                changes = _run_group(pool, indices, transfer, self.db)
                transfer.advance(changes)
        result = self.db.get(job.id)
        final = {"home", "untouched"} if restore else {"parked"}
        if all(m.state in final and not m.issue for m in result.moves):
            if restore:
                _cleanup(job)
                return self.db.complete(result)
            self.db.change(job.id, "parked")
            return replace(result, phase="parked")
        return result


# Bound open handles and the number of files to reconcile after an interruption.
WORKERS = 8
SMALL = 1024 * 1024


def _run_group(pool, indices, transfer, db):
    """Only the coordinator writes SQLite. Workers keep their file locks through commit."""
    sid = transfer.job.id
    if len(indices) == 1:
        i = indices[0]
        result = transfer.one(i, lambda m: db.record(sid, i, m))
        db.record(sid, i, result)
        return [result]

    # Every worker either reaches the checkpoint with a flushed copy, or
    # completes without staging anything (e.g. a conflict or a resumed file).
    # The pool must be large enough for ALL participants to reach the gate.
    if len(indices) > WORKERS:
        raise ValueError("Transfer group exceeds the number of workers.")
    release = Future()
    arrivals = [Future() for _ in indices]

    def work(i, arrival):
        def checkpoint(move):
            arrival.set_result((i, move))
            if not release.result():
                raise Halt("Checkpoint failed.")
            # save() must adopt the committed digest before honoring Pause.

        try:
            return transfer.one(i, checkpoint)
        finally:
            if not arrival.done():
                arrival.set_result(None)

    committed = False
    try:
        jobs = [pool.submit(work, i, slot) for i, slot in zip(indices, arrivals, strict=True)]
        staged = [entry for slot in arrivals if (entry := slot.result()) is not None]
        db.record_many(sid, staged)
        committed = True
    finally:
        # Even an I/O error or Ctrl+C in the journal must unblock all workers.
        release.set_result(committed)
    results = [j.result() for j in jobs]
    db.record_many(sid, list(zip(indices, results, strict=True)))
    return results


class _Transfer:
    def __init__(self, job, restore, cancel, progress, indices=None):
        self.job = job
        self.restore = restore
        self.cancel = cancel
        self.progress = progress
        self.total = job.size
        self.finished = {"home", "untouched"}
        if not restore:
            self.finished.add("parked")
        # Include trailing completed files even when the last live pair fills a
        # group and reports progress before the iterator reaches the end.
        self.done = sum(m.size for m in job.moves if m.state in self.finished)
        self.positions = None
        if indices is not None:
            # Keep original journal indices, including on a sorted table.
            # Only progress labels use compact, selection-relative positions.
            self.positions = {i: pos for pos, i in enumerate(sorted(indices), 1)}
            self.total = sum(job.moves[i].size for i in indices)
            self.done = 0
        self.reported = 0
        self.last = 0.0
        self.partial = {}
        self.maps = {}
        self.budgets = {}
        self.lock = Lock()
        self.map_lock = Lock()
        self.stopped = Event()

    def cancelled(self):
        if self.stopped.is_set() or self.cancel():
            self.stopped.set()
            return True
        return False

    def groups(self):
        """Keep plan order. Share the source drive between at most two large files."""
        pending = []
        for i, m in enumerate(self.job.moves):
            if self.positions is not None and i not in self.positions:
                continue
            if m.state in self.finished:
                continue
            large = m.size > SMALL
            if pending:
                previous = self.job.moves[pending[-1]]
                # On restore the two spares are the readers. The destination
                # still uses the shared free-space budget in _claim.
                if large != (previous.size > SMALL) or (large and previous.volume == m.volume):
                    yield pending
                    pending = []
            pending.append(i)
            limit = min(2, WORKERS) if large else WORKERS
            if len(pending) == limit:
                yield pending
                pending = []
        if pending:
            yield pending

    def advance(self, changes):
        self.done += sum(
            m.size
            for m in changes
            if m.state in ({"home", "untouched"} if self.restore else {"parked"})
        )
        self.partial.clear()
        self.budgets.clear()

    def _report(self, i, stage, n):
        m = self.job.moves[i]
        _check(self.cancelled)
        with self.lock:
            now = time.monotonic()
            n = min(n, m.size)  # A source growing mid-copy still fails verification.
            fraction = n // 2 if stage in ("Copying", "Comparing") else (m.size + n) // 2
            self.partial[i] = max(self.partial.get(i, 0), fraction)
            if now - self.last > 0.075 or n == m.size:
                # A late error can leave verified bytes out of the next
                # group's success total. Keep the display monotonic only.
                self.reported = max(self.reported, self.done + sum(self.partial.values()))
                self.progress(
                    Progress(
                        stage,
                        Path(m.src).name,
                        self.reported,
                        self.total,
                        self.positions[i] if self.positions is not None else i + 1,
                        len(self.positions) if self.positions is not None else len(self.job.moves),
                    )
                )
                self.last = now
        _check(self.cancelled)

    def _ensure_map(self, key, home):
        with self.map_lock:
            if key not in self.maps:
                try:
                    self.maps[key] = _prepare(self.job, key, home)
                except (OSError, ValueError) as exc:
                    self.maps[key] = str(exc) or type(exc).__name__
            if isinstance(self.maps[key], str):
                raise Conflict(self.maps[key])
            return self.maps[key]

    def _claim(self, target, size, key):
        disk = storage.volume(target.parent)
        if disk.key != key:
            raise Conflict("The destination volume changed during transfer.")
        free = disk.free - (0 if self.restore else RESERVE)
        with self.lock:
            # Multiple workers may observe the same free space. Cap all claims
            # by the first observation as well as rechecking each new write.
            budget = self.budgets.setdefault(key, free)
            if min(budget, free) < size:
                raise Conflict(f"Free more space on {target.anchor} before retrying.")
            self.budgets[key] -= size

    def one(self, i, checkpoint):
        job = self.job
        m = job.moves[i]
        restore = self.restore

        def tick(stage, n):
            self._report(i, stage, n)

        def save(digest):
            nonlocal m
            _check(self.cancelled)
            changed = replace(m, digest=digest, issue="")
            checkpoint(changed)
            m = changed
            _check(self.cancelled)

        try:
            _check(self.cancelled)
            if restore and m.state == "pending" and not m.digest:
                return replace(m, state="untouched", issue="")
            src = _location(m.src, job.source_mount, job.source_volume)
            dst = _location(m.dst, m.mount, m.volume)
            if job.source_volume == m.volume or dst.parent.parent.name != "BorrowSpace-" + job.id:
                raise Conflict("Invalid session paths.")
            if (
                not Path(m.src).is_relative_to(job.folder)
                or dst.name != src.name
                or dst.parent.name != f"{i:05}"
            ):
                raise Conflict("Inconsistent file record.")

            def recheck():
                if (
                    storage.volume_key(src.parent) != job.source_volume
                    or storage.volume_key(dst.parent) != m.volume
                ):
                    raise Conflict("A drive changed during transfer.")
                if not restore:
                    # Keep the full map comparison once per volume, but catch
                    # removal or replacement before retiring each original.
                    info = _stat(dst.parent.parent / INDEX)
                    if info is None or transfer._identity(info) != map_identity:
                        raise Conflict("The recovery map changed during transfer. Check the drive.")

            if not restore:
                map_identity = self._ensure_map(m.volume, dst.parent.parent)
            a, b = (dst, src) if restore else (src, dst)
            if not _stat(a):
                if not m.digest or not _stat(b):
                    raise Conflict(f"Missing file. Check both locations for {src.name}.")
                inspect_copy(b, m.digest, lambda n: tick("Verifying", n))
                # A failed flush after unlink leaves only the destination. Do
                # not finalize that deletion until its directory is durable.
                if _stat(a.parent):
                    transfer._sync_dir(a.parent)
                recheck()
            else:
                if restore and not m.digest:
                    raise Conflict("No verification record. Inspect the parked copy manually.")
                if not restore:
                    b.parent.mkdir(mode=0o700, exist_ok=True)
                    transfer._sync_dir(b.parent.parent)
                if not b.parent.is_dir():
                    raise Conflict(f"Original folder unavailable. Recreate {b.parent} to resume.")
                if not _stat(b):
                    self._claim(b, m.size, job.source_volume if restore else m.volume)
                relocate(
                    a,
                    b,
                    size=m.size,
                    expected=m.digest,
                    checkpoint=save,
                    original=None if restore else (m.inode, m.mtime),
                    restore_mtime=m.mtime if restore else None,
                    check_volumes=recheck,
                    tick=tick,
                )
            return replace(m, state="home" if restore else "parked", issue="")
        except Halt:
            self.stopped.set()
            return m
        except (ValueError, OSError) as exc:
            return replace(m, issue=str(exc) or type(exc).__name__)
