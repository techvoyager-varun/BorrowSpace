"""Plan and run a reversible storage session. No GUI or network dependency."""

import json
import os
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from . import storage
from .journal import Journal, Move, Session
from .planner import plan
from .transfer import Conflict, Halt, inspect_copy, publish, relocate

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
        raise ValueError("Choose a folder outside BorrowSpace storage.")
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
        raise ValueError("Unrecognized recovery map version. Use the matching BorrowSpace release.")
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
                f.flush()
                os.fsync(f.fileno())
            publish(tmp, index)
        finally:
            if marker is not None and _stat(tmp) and tmp.lstat().st_ino == marker:
                tmp.unlink()
    if index.stat().st_size != len(data) or index.read_bytes() != data:
        raise Conflict(f"The recovery map in {home} differs from this session.")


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

    def run(self, *, restore=False, cancel=lambda: False, progress=lambda event: None) -> Session:
        with _exclusive(self.db.path), self.db.transfer_connection():
            return self._run(restore, cancel, progress)

    def _run(self, restore, cancel, progress):
        job = self.db.get()
        if not job:
            raise ValueError("There is no active transfer.")
        if not restore and job.phase in {"restoring", "parked"}:
            raise ValueError("Only Restore is available for this session.")
        self.db.change(job.id, "restoring" if restore else "parking")
        ready = set()
        total = job.size
        done = 0
        last = 0.0
        for i, initial in enumerate(job.moves):
            m = initial
            if m.state in {"home", "untouched"} or (not restore and m.state == "parked"):
                done += m.size
                continue

            def save(**updates):
                nonlocal m
                m = replace(m, **updates)
                self.db.record(job.id, i, m)

            def tick(stage, n):
                nonlocal last
                _check(cancel)
                now = time.monotonic()
                if now - last > 0.075 or n == m.size:
                    fraction = n // 2 if stage in ("Copying", "Comparing") else (m.size + n) // 2
                    progress(
                        Progress(
                            stage,
                            Path(m.src).name,
                            done + fraction,
                            total,
                            i + 1,
                            len(job.moves),
                        )
                    )
                    last = now

            try:
                _check(cancel)
                if restore and m.state == "pending" and not m.digest:
                    # No final copy was ever published. No need to touch this file.
                    save(state="untouched", issue="")
                    done += m.size
                    continue
                src = _location(m.src, job.source_mount, job.source_volume)
                dst = _location(m.dst, m.mount, m.volume)
                if (
                    job.source_volume == m.volume
                    or dst.parent.parent.name != "BorrowSpace-" + job.id
                ):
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

                if not restore and m.volume not in ready:
                    _prepare(job, m.volume, dst.parent.parent)
                    ready.add(m.volume)
                a, b = (dst, src) if restore else (src, dst)
                if not _stat(a):
                    if not m.digest or not _stat(b):
                        raise Conflict(f"Missing file. Check both locations for {src.name}.")
                    inspect_copy(b, m.digest, lambda n: tick("Verifying", n))
                else:
                    if restore and not m.digest:
                        raise Conflict("No verification record. Inspect the parked copy manually.")
                    if not restore:
                        b.parent.mkdir(mode=0o700, exist_ok=True)
                    if not b.parent.is_dir():
                        raise Conflict(
                            f"Original folder unavailable. Recreate {b.parent} to resume."
                        )
                    if not _stat(b) and storage.volume(b.parent).free < m.size + (
                        0 if restore else RESERVE
                    ):
                        raise Conflict(f"Free more space on {b.anchor} before retrying.")
                    relocate(
                        a,
                        b,
                        size=m.size,
                        expected=m.digest,
                        checkpoint=lambda h: save(digest=h, issue=""),
                        original=None if restore else (m.inode, m.mtime),
                        restore_mtime=m.mtime if restore else None,
                        check_volumes=recheck,
                        tick=tick,
                    )
                save(state="home" if restore else "parked", issue="")
            except Halt:
                break
            except (ValueError, OSError) as exc:
                save(issue=str(exc) or type(exc).__name__)
            done += m.size
        result = self.db.get(job.id)
        final = {"home", "untouched"} if restore else {"parked"}
        if all(m.state in final and not m.issue for m in result.moves):
            if restore:
                _cleanup(job)
                return self.db.complete(result)
            self.db.change(job.id, "parked")
            return replace(result, phase="parked")
        return result
