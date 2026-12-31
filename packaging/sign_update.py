"""Sign the final release checksum list offline using the maintainer's Windows account."""

import argparse
import ctypes
import hashlib
import os
from ctypes import wintypes
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class _Blob(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _account_protect(data, *, decrypt=False):
    """Use Windows DPAPI for the current user. No machine-wide key or UI fallback."""
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.addressof(buffer))
    dest = _Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(dest.data, dest.length)
    finally:
        ctypes.memset(dest.data, 0, dest.length)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("directory", nargs="?", type=Path)
    args = parser.parse_args()
    if os.name != "nt" or args.initialize == bool(args.directory):
        parser.error("Use --initialize once or specify the assembled release folder on Windows.")
    keyfile = Path(os.environ["LOCALAPPDATA"]) / "Borrow Space Release" / "updates-v1.dpapi"
    if args.initialize:
        keyfile.parent.mkdir(exist_ok=True)
        generated = Ed25519PrivateKey.generate()
        with keyfile.open("xb") as file:
            file.write(_account_protect(generated.private_bytes_raw()))
    key = Ed25519PrivateKey.from_private_bytes(_account_protect(keyfile.read_bytes(), decrypt=True))
    public = key.public_key().public_bytes_raw()
    if args.initialize:
        print("Public verification key:", public.hex())
        return

    from borrowspace import __version__
    from borrowspace.release_check import PUBLIC_KEY, names, verify_manifest

    if public != PUBLIC_KEY:
        raise SystemExit("The local signing identity does not match this checkout.")
    folder = args.directory
    records = bytearray()
    for name in names(__version__):
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise SystemExit(f"Missing release package {name}")
        with path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        records.extend(f"{digest}  {name}\n".encode("ascii"))
    if bytes(records) != (folder / "SHA256SUMS.txt").read_bytes():
        raise SystemExit("The manifest must match all four packages exactly.")
    signature = key.sign(bytes(records))
    verify_manifest(__version__, bytes(records), signature)
    with (folder / "SHA256SUMS.txt.sig").open("xb") as out:
        out.write(signature)
    print("Verified all four downloads and signed SHA256SUMS.txt.")


if __name__ == "__main__":
    main()
