"""Detach a failed Linux FUSE mount only when its owner requests close."""

import errno
import os
import subprocess
import sys
from pathlib import Path


def mount_id(path: Path) -> str | None:
    """O_PATH can still identify the same kernel mount after its worker dies."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        fd = os.open(path, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines():
                if line.startswith("mnt_id:"):
                    return line
        finally:
            os.close(fd)
    except OSError:
        pass
    return None


def detach_failed(path: Path, expected: str | None) -> None:
    # Never auto-unmount on crash. Keep the mount inaccessible until explicit
    # close so a sync tool cannot mistake a failed drive for an empty folder.
    if expected is None or mount_id(path) != expected:
        return
    try:
        # rclone can leave a valid cached stat for a second after a crash.
        # statvfs asks the filesystem itself instead of reading cached attrs.
        os.statvfs(path)
        return
    except OSError as exc:
        if exc.errno != errno.ENOTCONN or mount_id(path) != expected:
            return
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
