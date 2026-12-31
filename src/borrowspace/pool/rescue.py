"""Read-only salvage of independent files from an authenticated recovery map."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import storage, transfer
from ..wireless.library import _safe_name, _write_file
from . import tree
from .blocks import BLOCK, Part, check_id, read_block
from .recovery import _INVALID, _check_copies, _digest, _drives, _files, _integer, _snapshot
from .store import _ignore


@dataclass(frozen=True)
class Finding:
    ident: str
    name: str
    size: int
    status: str
    verified: bool
    missing: tuple[tuple[str, ...], ...] = ()
    unreadable: tuple[str, ...] = ()

    @property
    def category(self):
        if self.verified:
            return "Verified"
        return "Needs storage" if self.missing and not self.unreadable else "Unreadable"


class Rescue:
    def __init__(self, path, password, peers=None):
        members, files, parts, *rest = _snapshot(Path(path), password)
        self.drives = _drives(members, peers or {}, partial=True)
        self.files = {}
        self.groups = defaultdict(list)
        seen = set()
        blobs = set()
        for ident, name, folded, size, _, secret, _ in _files(files):
            if ident in self.files or folded in seen:
                raise ValueError(_INVALID)
            self.files[ident] = (name, size, secret)
            seen.add(folded)
        for ident, n, disk, blob, length, digest in parts:
            check_id(ident)
            check_id(disk)
            check_id(blob)
            if (
                ident not in self.files
                or disk not in self.drives
                or not _integer(n)
                or n != len(self.groups[ident])
                or not _integer(length, 1)
                or length != min(BLOCK, self.files[ident][1] - n * BLOCK)
                or not _digest(digest)
                or blob in blobs
            ):
                raise ValueError(_INVALID)
            blobs.add(blob)
            self.groups[ident].append([Part(n, disk, blob, length, digest)])
        if rest:
            _check_copies(self.drives, parts, rest[0])
            for ident, n, disk, blob, length, digest in rest[0]:
                self.groups[ident][n].append(Part(n, disk, blob, length, digest))

    def _try_group(self, ident, cipher, group):
        absent = set()
        damaged = set()
        for part in group:
            drive = self.drives[part.disk]
            if not drive.online:
                absent.add(drive.label)
                continue
            try:
                return read_block(cipher, ident, part, drive), (), ()
            except (ValueError, OSError):
                try:
                    drive.check()
                except (ValueError, OSError):
                    absent.add(drive.label)
                else:
                    damaged.add(drive.label)
        return None, tuple(sorted(absent)), tuple(sorted(damaged))

    @staticmethod
    def _status(missing, unreadable):
        parts = []
        if missing:
            parts.append(
                "Needs "
                + " and ".join(
                    "(" + " or ".join(group) + ")" if len(group) > 1 else group[0]
                    for group in sorted(missing)
                )
            )
        if unreadable:
            parts.append("Unreadable on " + ", ".join(sorted(unreadable)))
        return " · ".join(parts) or "Verified"

    def _read(self, ident):
        _, size, key = self.files[ident]
        cipher = AESGCM(key)
        if len(self.groups[ident]) != (size + BLOCK - 1) // BLOCK:
            raise OSError("Incomplete block map")
        for group in self.groups[ident]:
            data, absent, damaged = self._try_group(ident, cipher, group)
            if data is None:
                raise OSError(self._status([absent] if absent else [], damaged))
            yield data

    def inspect(self, tick=_ignore):
        results = []
        total = sum(row[1] for row in self.files.values())
        done = 0
        for ident, (name, size, key) in self.files.items():
            tick(done, total)
            if len(self.groups[ident]) != (size + BLOCK - 1) // BLOCK:
                results.append(Finding(ident, name, size, "Incomplete block map", False))
                done += size
                continue
            cipher = AESGCM(key)
            missing = set()
            unreadable = set()
            # Check every group so a second unavailable disk is visible up front.
            for group in self.groups[ident]:
                data, absent, damaged = self._try_group(ident, cipher, group)
                if data is None:
                    if absent:
                        missing.add(absent)
                    unreadable.update(damaged)
                done += group[0].length
                tick(done, total)
            results.append(
                Finding(
                    ident,
                    name,
                    size,
                    self._status(missing, unreadable),
                    not missing and not unreadable,
                    tuple(sorted(missing)),
                    tuple(sorted(unreadable)),
                )
            )
        return results

    def export(self, ident, folder, tick=_ignore):
        name, size, _ = self.files[ident]
        # Keep duplicate leaf names distinct. Only validated, portable catalog
        # components may become directories inside the chosen export folder.
        target = Path(folder)
        storage.validate_path(target)
        if not target.is_dir() or storage.in_storage(target):
            raise ValueError("Choose an existing folder outside Borrow Space storage.")
        leaf = tree.export_name(name)
        for component in name.split("/")[:-1]:
            target /= _safe_name(component)
            storage.validate_path(target)
            if storage.in_storage(target):
                raise ValueError("Choose a folder outside Borrow Space storage.")
            target.mkdir(mode=0o700, exist_ok=True)
            storage.validate_path(target)
        target /= leaf
        digest = hashlib.sha256()

        def chunks():
            done = 0
            for data in self._read(ident):
                digest.update(data)
                done += len(data)
                tick(done, size)
                yield data

        _write_file(target, chunks(), lambda p: transfer.inspect_copy(p, digest.hexdigest()))
        return target
