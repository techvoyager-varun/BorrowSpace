"""Verify stable GitHub releases before offering an update."""

import hashlib
import http.client
import json
import re
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import __version__
from .pool.download import _tls

PUBLIC_KEY = bytes.fromhex("7ad58fc22d9d685ce78c30737291d6c218fc3e95dccd86b37b4500f269e17eb9")
PROJECT = "techvoyager-varun/BorrowSpace"
RELEASES = f"https://github.com/{PROJECT}/releases"
LATEST = f"https://api.github.com/repos/{PROJECT}/releases/latest"
MAX_SIZE = 256 * 1024**2
TARGETS = {
    "win32": "windows-x64-setup.exe",
    "darwin": "macos-universal2.zip",
    "linux": "linux-x64.tar.gz",
}


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", value
    ):
        raise ValueError("Expected a stable release.")
    return tuple(map(int, value.split(".")))


def names(version):
    _version(version)
    return sorted(
        f"BorrowSpace-{version}-{suffix}" for suffix in (*TARGETS.values(), "windows-x64.zip")
    )


def verify_manifest(version, manifest, signature):
    """Verify the unchanged release file before parsing any of its entries."""
    if not 0 < len(manifest) <= 1024 or len(signature) != 64:
        raise ValueError("Invalid release metadata.")
    try:
        Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(signature, manifest)
    except InvalidSignature:
        raise ValueError("The update signature did not match.") from None
    lines = manifest.decode("ascii").splitlines(keepends=True)
    expected = names(version)
    if len(lines) != len(expected):
        raise ValueError("Incomplete package list.")
    result = {}
    for name, line in zip(expected, lines, strict=True):
        if not re.fullmatch(r"[0-9a-f]{64}  " + re.escape(name) + "\n", line):
            raise ValueError("Unexpected package or release version.")
        result[name] = line[:64]
    return result


@contextmanager
def _response(url, *, timeout=15, cancel=None):
    # Only a fixed API endpoint and canonical public asset URLs are requested.
    # Do not use cookies, credentials, proxy environment settings or saved links.
    for _ in range(4):
        if cancel and cancel():
            raise InterruptedError
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc
            not in {
                "api.github.com",
                "github.com",
                "release-assets.githubusercontent.com",
                "objects.githubusercontent.com",
            }
            or parsed.fragment
        ):
            raise ValueError("Unrecognized download destination.")
        conn = http.client.HTTPSConnection(parsed.netloc, timeout=timeout, context=_tls())
        try:
            target = parsed.path + ("?" + parsed.query if parsed.query else "")
            conn.request(
                "GET",
                target,
                headers={"User-Agent": "BorrowSpace-update", "Accept-Encoding": "identity"},
            )
            res = conn.getresponse()
            if res.status in (301, 302, 303, 307, 308):
                url = res.getheader("Location", "")
                if urlsplit(url).netloc not in {
                    "release-assets.githubusercontent.com",
                    "objects.githubusercontent.com",
                }:
                    raise ValueError("Unexpected release redirect.")
                continue
            if res.status != 200 or res.getheader("Content-Encoding", "identity") != "identity":
                raise OSError("Release service unavailable.")
            yield res
            return
        finally:
            conn.close()
    raise OSError("Too many redirects.")


def _small(url, limit, cancel):
    with _response(url, timeout=5, cancel=cancel) as response:
        data = response.read(limit + 1)
        if not 0 < len(data) <= limit:
            raise ValueError("Invalid release response.")
        return data


@dataclass(frozen=True)
class Release:
    version: str
    filename: str
    size: int
    digest: str

    @property
    def url(self):
        return f"{RELEASES}/download/v{self.version}/{self.filename}"


def latest(cancel=None):
    release = json.loads(_small(LATEST, 512 * 1024, cancel))
    tag = release["tag_name"]
    if (
        release["draft"] is not False
        or release["prerelease"] is not False
        or not tag.startswith("v")
    ):
        raise ValueError("Expected a published stable release.")
    version = tag[1:]
    if _version(version) <= _version(__version__):
        return None
    base = f"{RELEASES}/download/{tag}/"
    hashes = verify_manifest(
        version,
        _small(base + "SHA256SUMS.txt", 1024, cancel),
        _small(base + "SHA256SUMS.txt.sig", 64, cancel),
    )
    name = f"BorrowSpace-{version}-{TARGETS[sys.platform]}"
    matches = [a for a in release["assets"] if a["name"] == name]
    if len(matches) != 1:
        raise ValueError("No unique download for this computer.")
    asset = matches[0]
    size = asset["size"]
    if (
        type(size) is not int
        or not 0 < size <= MAX_SIZE
        or asset.get("state") != "uploaded"
        or asset.get("digest") != "sha256:" + hashes[name]
        or asset.get("browser_download_url") != base + name
    ):
        raise ValueError("The release and verified package list disagree.")
    return Release(version, name, size, hashes[name])


def verify_file(release, path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != release.size:
        raise ValueError("The update file is incomplete.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != release.digest:
            raise ValueError("Update verification failed.")


def download(release, cancel, progress):
    """Only expose a verified, complete package in an isolated local directory."""
    expected = f"BorrowSpace-{release.version}-{TARGETS[sys.platform]}"
    if _version(release.version) <= _version(__version__) or release.filename != expected:
        raise ValueError("Unexpected release.")
    work = TemporaryDirectory(prefix="bs-update-")
    try:
        path = Path(work.name) / expected
        deadline = monotonic() + 900
        with _response(release.url, cancel=cancel) as res, path.open("xb") as output:
            received = 0
            while True:
                if cancel() or monotonic() >= deadline:
                    raise InterruptedError
                block = res.read(min(512 * 1024, release.size + 1 - received))
                if not block:
                    break
                received += len(block)
                if received > release.size or output.write(block) != len(block):
                    raise OSError("Unexpected download size.")
                progress(received)
        verify_file(release, path)
        return work
    except BaseException:
        work.cleanup()
        raise
