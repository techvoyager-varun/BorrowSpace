"""Measure virtual-drive ingestion and verification with a generated in-memory source."""

import argparse
import hashlib
import random
import tempfile
from contextlib import ExitStack, nullcontext
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from borrowspace.pool import download
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool


class Source:
    """Generate a stream without needing an extra file the size of the input."""

    def __init__(self, size):
        self.size = size
        self.done = 0
        self.digest = hashlib.sha256()
        self.pattern = random.Random(93).randbytes(BLOCK)

    def read(self, n):
        n = min(n, self.size - self.done)
        data = (self.done.to_bytes(8, "big") + self.pattern[8:])[:n]
        self.done += n
        self.digest.update(data)
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folders", type=Path, nargs="+", help="Existing folders on distinct volumes"
    )
    parser.add_argument("--bytes", type=int, default=64 * BLOCK + 175)
    args = parser.parse_args()
    if len(args.folders) < 2 or args.bytes <= BLOCK:
        parser.error("Use at least two folders and more than 1 MiB.")
    with ExitStack() as stack:
        bases = [
            Path(stack.enter_context(tempfile.TemporaryDirectory(dir=p))).resolve()
            for p in args.folders
        ]
        pool = Pool(bases[0] / "pool.sqlite")
        for folder in bases:
            member = pool.add_drive(folder)
            if member.free < (args.bytes // len(bases) // BLOCK + 2) * (BLOCK + OVERHEAD):
                raise SystemExit("Insufficient available space for the benchmark.")
        source = Source(args.bytes)

        def progress(done, total):
            if done == total or done % (256 * BLOCK) == 0:
                print(f"{done:,} of {total:,} bytes · {perf_counter() - start:.2f} s", flush=True)

        start = perf_counter()
        with patch.object(download, "download", return_value=nullcontext(source)):
            item = pool.download("https://example.invalid/benchmark", "test.bin", tick=progress)
        stored = perf_counter() - start
        print("Encrypted bytes per drive:", [d.used for d in pool.drives()], flush=True)
        if item.drives < 2 or item.size != source.size:
            raise RuntimeError("Unexpected placement.")
        pool = Pool(pool.path)
        digest = hashlib.sha256()
        start = perf_counter()
        for offset in range(0, item.size, 16 * BLOCK):
            block = pool.read(item, offset, 16 * BLOCK)
            digest.update(block)
            progress(offset + len(block), item.size)
        elapsed = perf_counter() - start
        if digest.digest() != source.digest.digest():
            raise RuntimeError("Contents differ after reopening the catalog.")
        print(
            f"Verified {item.size:,} bytes in {item.parts:,} blocks. "
            f"Store {item.size / BLOCK / stored:.2f} MiB/s. Read {item.size / BLOCK / elapsed:.2f} MiB/s."
        )


if __name__ == "__main__":
    main()
