"""Transfer primitives. Keep a readable copy through every interruption point."""

import hashlib
import os
import stat
import sys
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from uuid import uuid4

from .storage import validate_file, validate_path

CHUNK = 2 * 1024 * 1024


class Halt(Exception):
    """The user requested a pause."""


class Conflict(ValueError):
    """Something changed or a transfer failed integrity checks."""


@cache
def _file_api():
    """Resolve the Windows calls once. Never cache paths, handles or attributes."""
    import ctypes
    from ctypes import wintypes as w

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    kernel.SetFileInformationByHandle.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.MoveFileExW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    return kernel


def _guarded_reader(path, retire, *, durable=False):
    # Reconciliation may need to flush a matching file created by another app.
    # Windows requires write access for FlushFileBuffers. Never truncate it.
    flags = os.O_RDWR if durable else os.O_RDONLY
    if sys.platform != "win32":
        fd = os.open(path, flags | os.O_NOFOLLOW)
        return os.fdopen(fd, "rb")

    import ctypes
    import msvcrt
    from ctypes import wintypes as w

    kernel = _file_api()
    # Withhold write and delete sharing until the verified transfer ends.
    access = 0x80000000 | (0x10000 if retire else 0)  # GENERIC_READ | DELETE
    if durable:
        access |= 0x40000000  # GENERIC_WRITE
    handle = kernel.CreateFileW(str(path), access, 1, None, 3, 0x00200000, None)
    if handle == w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, flags | os.O_BINARY)
    except Exception:
        kernel.CloseHandle(w.HANDLE(handle))
        raise
    return os.fdopen(fd, "rb")


def _identity(st):
    identity = st.st_ino, st.st_size, st.st_mtime_ns
    # Windows stat and fstat can encode st_dev differently. The coordinator
    # compares Windows volume GUIDs separately before retiring a source.
    return identity if os.name == "nt" else (*identity, st.st_dev, st.st_ctime_ns)


def _unchanged(path, f, start, *, parent_fd=None):
    opened = os.fstat(f.fileno())
    current = (
        path.lstat()
        if parent_fd is None
        else os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
    )
    if _identity(current) != _identity(start) or _identity(opened) != _identity(start):
        raise Conflict(f"File changed during transfer: {path.name}")
    if current.st_nlink != 1 or not stat.S_ISREG(current.st_mode):
        raise Conflict(f"Unexpected link at {path.name}")


@contextmanager
def _read(path, retire=False, *, durable=False):
    info = validate_file(path)
    with _guarded_reader(path, retire, durable=durable) as f:
        if retire and os.name == "posix":
            import fcntl

            # Advisory only. Recheck the snapshot for writers that ignore the lock.
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Conflict(f"Close applications using {path.name} and retry.") from exc
        _unchanged(path, f, info)
        yield f, info


def _retire(path, stream, *, original):
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes as w

        # FileDispositionInfo operates on the open file, never a replacement at the old path.
        fn = _file_api().SetFileInformationByHandle
        flag = w.BOOL(True)
        if not fn(
            msvcrt.get_osfhandle(stream.fileno()), 4, ctypes.byref(flag), ctypes.sizeof(flag)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        # Pin the parent so a remount cannot redirect the unlink to a new
        # directory. POSIX has no atomic compare-and-unlink for a path.
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            _unchanged(path, stream, original, parent_fd=parent)
            os.unlink(path.name, dir_fd=parent)
        finally:
            os.close(parent)


def _sync_dir(directory):
    if os.name != "nt":
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _publish_posix(staging: Path, target: Path):
    """Use a single exclusive rename, avoiding a crash window with two hard links."""
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(staging), os.fsencode(target)
    if sys.platform == "darwin":
        rename = libc.renamex_np
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        result = rename(src, dst, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        rename.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        # AT_FDCWD and RENAME_NOREPLACE. A filesystem without support fails closed.
        result = rename(-100, src, -100, dst, 1)
    else:
        raise OSError("Exclusive rename is unavailable on this system.")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)


def sync_file(stream):
    stream.flush()
    os.fsync(stream.fileno())
    if sys.platform == "darwin":
        import fcntl

        # Ask macOS to flush the device cache as well as the filesystem buffers.
        fcntl.fcntl(stream.fileno(), fcntl.F_FULLFSYNC)


def publish(staging: Path, target: Path):
    """Publish on the same volume. Never replace another file."""
    validate_path(target)
    if os.name == "nt":
        import ctypes

        move = _file_api().MoveFileExW
        if not move(str(staging), str(target), 8):  # MOVEFILE_WRITE_THROUGH, no replacement
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        _publish_posix(staging, target)
    _sync_dir(target.parent)


def _stream(reader, tick, writer=None):
    h = hashlib.sha256()
    size = 0
    while chunk := reader.read(CHUNK):
        if writer is not None:
            if writer.write(chunk) != len(chunk):
                raise OSError("Incomplete write")
        h.update(chunk)
        size += len(chunk)
        tick(size)
    return h.hexdigest()


def inspect_copy(path, expected, tick=lambda n: None):
    with _read(path) as (f, start):
        digest = _stream(f, tick)
        _unchanged(path, f, start)
        if not expected or expected != digest:
            raise Conflict(f"Verification failed for {path.name}. Both locations were left alone.")
        return digest


def _stage(reader, info, target, expected, checkpoint, tick, restore_mtime, verify_tmp=None):
    validate_path(target)
    tmp = target.with_name(f".bs-{uuid4().hex}.partial")
    created = None
    try:
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(tmp, flags, 0o600), "wb") as out:
            created = os.fstat(out.fileno()).st_ino
            digest = _stream(reader, lambda n: tick("Copying", n), out)
            if expected and expected != digest:
                raise Conflict("The stored file has changed. The original path was left untouched.")
            if os.name != "nt":
                os.fchmod(out.fileno(), stat.S_IMODE(info.st_mode) & 0o777)
            # Finish buffered writes before setting the timestamp and persist
            # both in the same flush. Windows utime needs the file name.
            out.flush()
            mtime = info.st_mtime_ns if restore_mtime is None else restore_mtime
            os.utime(tmp if os.name == "nt" else out.fileno(), ns=(info.st_atime_ns, mtime))
            sync_file(out)
        # A new file can inherit unsupported attributes such as NTFS compression.
        # Reject it while it is still disposable and before recording its digest.
        if validate_file(tmp).st_size != info.st_size:
            raise Conflict("Incomplete copy. Check the source file and retry.")
        if verify_tmp:
            verify_tmp(tmp, digest)
        checkpoint(digest)
        publish(tmp, target)
        return digest
    finally:
        if created is not None:
            try:
                if tmp.lstat().st_ino == created:
                    tmp.unlink()
            except OSError:
                pass


def copy_for_use(source, target, *, size, expected, mtime, tick, check_volumes):
    """Leave the parked file intact. Verify the saved file at its final location."""
    if not expected or target.exists():
        raise Conflict("Choose a new location. A saved checksum and an unused name are required.")
    check_volumes()
    with _read(source) as (reader, info):
        if info.st_size != size:
            raise Conflict("The parked file has changed. Check your backup.")

        def staged(path, digest):
            inspect_copy(path, digest, lambda n: tick("Checking copy", n))

        def ready(digest):
            check_volumes()
            _unchanged(source, reader, info)

        _stage(reader, info, target, expected, ready, tick, mtime, verify_tmp=staged)
        try:
            inspect_copy(target, expected, lambda n: tick("Verifying", n))
            check_volumes()
        except (Halt, OSError, ValueError) as exc:
            raise Conflict(
                f"Could not confirm the saved copy at {target}. Leave it aside and retry "
                "in a new folder. The parked file is unchanged."
            ) from exc


def relocate(
    source: Path,
    target: Path,
    *,
    size: int,
    expected: str,
    checkpoint,
    tick,
    original=None,
    restore_mtime: int | None = None,
    check_volumes=lambda: None,
):
    """Verified copy then release, or reconcile a copy already published by this job."""
    check_volumes()
    validate_path(target)
    with _read(source, retire=True) as (src, info):
        if info.st_size != size or (original and (str(info.st_ino), info.st_mtime_ns) != original):
            raise Conflict(f"{source.name} changed after planning. Refresh the plan.")
        existing = target.exists()
        if existing:
            if not expected:
                raise Conflict(f"Name already taken: {target}")
            if _stream(src, lambda n: tick("Comparing", n)) != expected:
                raise Conflict(f"The contents of {source.name} have changed.")
            digest = expected
        else:

            def ready(digest):
                # A concurrent edit while staging must not leave the journal
                # pointing at a stale copy or make a safe Undo impossible.
                _unchanged(source, src, info)
                checkpoint(digest)

            digest = _stage(src, info, target, expected, ready, tick, restore_mtime)
        with _read(target, durable=existing) as (dest, final):
            if final.st_size != size or _stream(dest, lambda n: tick("Verifying", n)) != digest:
                raise Conflict(f"Different contents at {target}. No file was overwritten.")
            if existing:
                # The destination may be a manual copy still in the OS cache,
                # or publication may have failed to flush its directory.
                sync_file(dest)
                _sync_dir(target.parent)
            tick("Verified", size)
            check_volumes()
            _unchanged(source, src, info)
            _unchanged(target, dest, final)
            _retire(source, src, original=info)
    _sync_dir(source.parent)
    return digest
