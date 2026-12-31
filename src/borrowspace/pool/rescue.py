"""Read-only salvage of independent files from an authenticated recovery map."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .. import transfer
from ..wireless.library import _safe_name, _write_file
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

    def _read(self, ident):
        _, size, key = self.files[ident]
        cipher = AESGCM(key)
        if len(self.groups[ident]) != (size + BLOCK - 1) // BLOCK:
            raise OSError("Incomplete block map")
        for group in self.groups[ident]:
            absent = []
            for part in group:
                d = self.drives[part.disk]
                if not d.online:
                    absent.append(d.label)
                    continue
                try:
                    data = read_block(cipher, ident, part, d)
                except (ValueError, OSError):
                    continue
                yield data
                break
            else:
                if absent:
                    raise OSError("Needs " + " or ".join(absent))
                raise OSError("Damaged or unreadable data")

    def inspect(self, tick=_ignore):
        results = []
        total = sum(row[1] for row in self.files.values())
        done = 0
        for ident, (name, size, _) in self.files.items():
            tick(done, total)
            count = 0
            status = "Verified"
            for_it = iter(self._read(ident))
            while True:
                try:
                    data = next(for_it)
                except StopIteration:
                    break
                except OSError as exc:
                    status = str(exc)
                    break
                count += len(data)
                tick(done + count, total)
            done += size
            results.append(Finding(ident, name, size, status, status == "Verified"))
        return results

    def export(self, ident, folder, tick=_ignore):
        name, size, _ = self.files[ident]
        _safe_name(name)
        target = Path(folder) / name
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
