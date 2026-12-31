"""Detach a failed Linux FUSE mount only when its owner requests close."""

import errno
import os
import secrets
import subprocess
import sys
from pathlib import Path


def source_name() -> str:
    # Identify this launch even when the worker dies before signalling ready.
    if sys.platform.startswith("linux"):
        return "BorrowSpace-" + secrets.token_hex(12)
    return "BorrowSpace"


def mount_id(path: Path, source: str) -> int | None:
    """Match the exact Linux mount without opening a disconnected filesystem."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        target = os.fsencode(path.parent.resolve(strict=True) / path.name)
        for char in (b"\\", b" ", b"\t", b"\n"):
            target = target.replace(char, b"\\%03o" % char[0])
        found = None
        with Path("/proc/self/mountinfo").open("rb") as entries:
            for entry in entries:
                header, _, filesystem = entry.partition(b" - ")
                fields = header.split()
                if len(fields) < 6 or fields[4] != target:
                    continue
                # Refuse stacked, unrelated and replacement mounts.
                details = filesystem.split()
                if (
                    found is not None
                    or fields[3] != b"/"
                    or len(details) < 3
                    or details[0] not in (b"fuse", b"fuse.rclone")
                    or details[1] != os.fsencode(source)
                    or not fields[0].isdigit()
                ):
                    return None
                found = int(fields[0])
        return found
    except OSError:
        return None


def detach_failed(path: Path, expected: int | None, source: str) -> None:
    # Never auto-unmount on crash. Keep the mount inaccessible until explicit
    # close so a sync tool cannot mistake a failed drive for an empty folder.
    if not sys.platform.startswith("linux"):
        return
    current = mount_id(path, source)
    try:
        # rclone can leave a valid cached stat for a second after a crash.
        # statvfs asks the filesystem itself instead of reading cached attrs.
        os.statvfs(path)
        return
    except FileNotFoundError:
        return
    except OSError as exc:
        if (
            exc.errno != errno.ENOTCONN
            or current is None
            or (expected is not None and current != expected)
            or mount_id(path, source) != current
        ):
            raise OSError(
                errno.EBUSY, "Cannot confirm the failed mount. Retry unmounting."
            ) from None
    try:
        # No lazy or forced unmount. A live descriptor must allow retry later.
        subprocess.run(
            ["fusermount3", "-u", str(path)],
            env={"PATH": os.defpath},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        raise OSError(errno.EBUSY, "Close open files, then retry unmounting.") from None
