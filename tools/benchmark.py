"""Time whole-file transfers between disposable folders on two local volumes."""

import argparse
import hashlib
import platform
import random
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from borrowspace import storage
from borrowspace.engine import RESERVE, Engine, preview
from borrowspace.journal import Journal

MIB = 1024**2
CASES = {
    "small": [16 * 1024] * 500,
    "large": [n * MIB for n in (8, 16, 24, 48)],
}


def generate(folder, sizes):
    rng = random.Random(42)
    expected = {}
    for index, size in enumerate(sizes):
        path = folder / f"batch-{index // 50:02}" / f"sample-{index:04}.bin"
        path.parent.mkdir(exist_ok=True)
        digest = hashlib.sha256()
        with path.open("xb") as stream:
            remaining = size
            while remaining:
                data = rng.randbytes(min(remaining, MIB))
                stream.write(data)
                digest.update(data)
                remaining -= len(data)
        expected[path] = digest.digest()
    return expected


def benchmark(source, spare, name):
    sizes = CASES[name]
    total = sum(sizes)
    with (
        TemporaryDirectory(dir=source, prefix="bsbench-") as local,
        TemporaryDirectory(dir=spare, prefix="bsbench-") as remote,
    ):
        folder = Path(local) / "data"
        folder.mkdir()
        expected = generate(folder, sizes)
        journal = Journal(Path(local) / "sessions.sqlite")
        engine = Engine(journal)

        start = perf_counter()
        scan = storage.scan(folder)
        scan_time = perf_counter() - start
        if scan.truncated or scan.skipped or set(scan.files) != set(expected):
            raise RuntimeError("The scan did not include exactly the generated files.")
        files = sorted(scan.files)
        start = perf_counter()
        job = preview(folder, files, [Path(remote)], total, additional=True)
        preview_time = perf_counter() - start
        if job.size != total or len(job.moves) != len(files):
            raise RuntimeError("The plan does not cover the entire workload.")

        start = perf_counter()
        engine.start(job)
        parked = engine.run()
        move_time = perf_counter() - start
        if parked.phase != "parked" or parked.errors or any(p.exists() for p in expected):
            raise RuntimeError("Move incomplete. Check volume capacity and permissions.")

        start = perf_counter()
        restored = engine.run(restore=True)
        restore_time = perf_counter() - start
        if restored.phase != "done" or restored.errors or any(Path(remote).iterdir()):
            raise RuntimeError("Restore or cleanup incomplete.")
        for path, digest in expected.items():
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").digest() != digest:
                    raise RuntimeError("Restored data failed the independent SHA-256 check.")

        print(
            f"{name} files={len(sizes)} bytes={total} scan={scan_time:.3f}s "
            f"preview={preview_time:.3f}s move={move_time:.3f}s restore={restore_time:.3f}s "
            "verified=yes",
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.cwd(), help="Default: current folder")
    parser.add_argument("--spare", type=Path, required=True, help="Folder on a separate volume")
    parser.add_argument("--case", choices=[*CASES, "both"], default="both")
    args = parser.parse_args()
    source, spare = args.source.absolute(), args.spare.absolute()
    for root in (source, spare):
        storage.validate_path(root)
        if not root.is_dir():
            raise RuntimeError("Choose two existing directories.")
    a, b = storage.volume(source), storage.volume(spare)
    if a.key == b.key:
        raise RuntimeError("Select two different local volumes.")
    cases = list(CASES) if args.case == "both" else [args.case]
    if min(a.free, b.free) < max(sum(CASES[name]) for name in cases) + RESERVE:
        raise RuntimeError("Insufficient free space on a benchmark volume.")
    # On Windows, tempfile can repeatedly retry a denied mkdir as a name collision.
    # Check once with an exclusive, empty directory before generating any data.
    for root in (source, spare):
        probe = root / f"bsbench-probe-{uuid4().hex}"
        probe.mkdir(mode=0o700)
        probe.rmdir()
    print(
        f"{platform.system()} {platform.machine()} Python {platform.python_version()} "
        f"{a.fs} -> {b.fs}",
        flush=True,
    )
    for name in cases:
        benchmark(source, spare, name)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        sys.exit(str(error))
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"Benchmark failed: {type(error).__name__}, errno={getattr(error, 'errno', None)}")
