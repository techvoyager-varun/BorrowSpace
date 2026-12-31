"""Exercise the entire update path without requesting or executing a remote file."""

import hashlib
import json
import plistlib
import sys
import tarfile
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from threading import Event

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtCore import QStandardPaths

from borrowspace import APP_ID, APP_NAME, __version__, update_install
from borrowspace import release_check as check
from borrowspace.app_updates import UpdateDialog, Updates
from borrowspace.journal import Journal
from borrowspace.window import Window


@pytest.fixture
def service(monkeypatch):
    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(check, "PUBLIC_KEY", key.public_key().public_bytes_raw())
    version = "11.10.9"
    base = check.RELEASES + "/download/v" + version + "/"
    data = b"Test package" * 61000
    digest = hashlib.sha256(data).hexdigest()
    manifest = "".join(f"{digest}  {name}\n" for name in check.names(version)).encode()
    server = {base + "SHA256SUMS.txt": manifest, base + "SHA256SUMS.txt.sig": key.sign(manifest)}
    package = f"BorrowSpace-{version}-{check.TARGETS[sys.platform]}"
    server[base + package] = data
    server[check.LATEST] = json.dumps(
        dict(
            tag_name="v" + version,
            draft=False,
            prerelease=False,
            assets=[
                dict(
                    name=package,
                    state="uploaded",
                    size=len(data),
                    digest="sha256:" + digest,
                    browser_download_url=base + package,
                )
            ],
        )
    ).encode()

    @contextmanager
    def response(url):
        with BytesIO(server[url]) as stream:
            yield stream

    monkeypatch.setattr(check, "_response", response)
    return server, base, key


@pytest.mark.parametrize(
    "corrupt",
    ["signature", "manifest", "tag", "stale", "digest", "url", "draft", "prerelease", "size"],
)
def test_only_signed_version_bound_assets(service, corrupt):
    server, base, key = service
    meta = json.loads(server[check.LATEST])
    asset = meta["assets"][0]
    if corrupt == "signature":
        server[base + "SHA256SUMS.txt.sig"] = bytes(64)
    if corrupt == "manifest":
        server[base + "SHA256SUMS.txt"] += b"\n"
    if corrupt == "tag":
        meta["tag_name"] = "v12.0.0-beta"
    if corrupt == "stale":
        server[base + "SHA256SUMS.txt"] = other = server[base + "SHA256SUMS.txt"].replace(
            b"11.10.9", b"10.0.0"
        )
        server[base + "SHA256SUMS.txt.sig"] = key.sign(other)
    if corrupt == "digest":
        asset["digest"] += "1"
    if corrupt == "url":
        asset["browser_download_url"] = "https://example.invalid/app"
    if corrupt in ("draft", "prerelease"):
        meta[corrupt] = True
    if corrupt == "size":
        asset["size"] = check.MAX_SIZE + 1
    server[check.LATEST] = json.dumps(meta).encode()
    with pytest.raises(ValueError):
        check.latest()


def test_no_downgrade_or_reinstall(service):
    server, _, _ = service
    for version in ("0.0.1", __version__):
        server[check.LATEST] = json.dumps(
            dict(tag_name="v" + version, draft=False, prerelease=False)
        ).encode()
        assert check.latest() is None


def test_download_verification_cancellation_and_cleanup(service, tmp_path, monkeypatch):
    server, _, _ = service
    release = check.latest()
    original = server[release.url]
    progress = []
    with check.download(release, lambda: False, progress.append) as folder:
        assert progress[-1] == len(original)
        assert (Path(folder) / release.filename).read_bytes() == original
    assert not Path(folder).exists()
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(InterruptedError):
        check.download(release, lambda: True, progress.append)
    for damaged in (original[:-1], original + b"!", b"X" + original[1:]):
        server[release.url] = damaged
        with pytest.raises((ValueError, OSError)):
            check.download(release, lambda: False, progress.append)
        assert not list(tmp_path.iterdir())


def test_update_control_starts_off_daily_download_never_runs_installer(qtbot, tmp_path, service):
    w = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(w)
    state = w.updates
    state.start()
    assert not state.path.exists() and not state.job and not state.automatic
    w.guide()
    dialog = UpdateDialog(state)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.auto.click()
    qtbot.waitUntil(lambda: state.job is None)
    assert state.automatic and state.work and not state.installing
    assert "verified" in dialog.status.text()
    fresh = Updates(w)
    fresh.start()
    assert fresh.automatic and not fresh.job
    temp = Path(state.work.name)
    dialog.auto.click()
    assert not Updates(w).automatic
    assert state.request_close() and not temp.exists()


def test_missing_update_can_be_downloaded_again_without_restart(
    qtbot, monkeypatch, tmp_path, service
):
    from PySide6.QtWidgets import QMessageBox

    window = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(window)
    state = window.updates
    state.release = check.latest()
    state.download()
    qtbot.waitUntil(lambda: state.job is None)
    assert state.work
    (Path(state.work.name) / state.release.filename).unlink()
    dialog = UpdateDialog(state)
    qtbot.addWidget(dialog)
    dialog.setModal(True)
    dialog.show()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    state.install(dialog)
    qtbot.waitUntil(lambda: state.job is None)
    assert state.work is None
    assert dialog.go.text() == "Check now"
    assert window.guide_button.text() == "Guide"
    dialog.go.click()
    qtbot.waitUntil(lambda: state.job is None)
    assert dialog.go.text() == "Download update"


def test_close_waits_for_worker_and_discards_late_results(qtbot, monkeypatch, tmp_path, service):
    w = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.show()
    hold = Event()
    original = check.latest
    monkeypatch.setattr(check, "latest", lambda: hold.wait(3) and original())
    w.updates.check()
    assert not w.close()
    hold.set()
    qtbot.waitUntil(lambda: not w.isVisible())
    assert not w.updates.job and not w.updates.work and not w.updates.release


@pytest.mark.skipif(sys.platform == "win32", reason="Windows uses the Setup program")
def test_native_atomic_swap_preserves_original_and_fails_closed(tmp_path, monkeypatch, service):
    mac = sys.platform == "darwin"
    name = APP_NAME + (".app" if mac else "")
    current = tmp_path.resolve() / name
    release = check.latest()
    exe = Path("Contents/MacOS" if mac else ".") / APP_NAME

    def build(root, version):
        notices = root / "Contents/Resources" if mac else root
        notices.mkdir(parents=True)
        for entry in ("LICENSE.txt", "THIRD-PARTY-NOTICES.txt"):
            (notices / entry).touch()
        (root / exe).parent.mkdir(parents=True, exist_ok=True)
        (root / exe).write_text(version)
        (root / exe).chmod(0o755)
        if mac:
            (root / "Contents/Info.plist").write_bytes(
                plistlib.dumps(
                    dict(
                        CFBundleIdentifier=APP_ID,
                        CFBundleVersion=version,
                        CFBundleExecutable=APP_NAME,
                    )
                )
            )
        else:
            icon = root / "_internal/borrowspace/assets/icon.png"
            icon.parent.mkdir(parents=True)
            icon.touch()

    build(current, __version__)
    (current / "my notes").write_text("keep")
    monkeypatch.setattr(sys, "executable", str(current / exe))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    with check.download(release, lambda: False, lambda _: None) as tmp:
        path = Path(tmp) / release.filename
        with pytest.raises(Exception) as failure:
            update_install.install(release, path)
        assert isinstance(failure.value, (tarfile.ReadError, update_install.zipfile.BadZipFile))
        assert (current / exe).read_text() == __version__
        monkeypatch.setattr(
            update_install, "_unpack", lambda path, work, name: build(work / name, release.version)
        )
        old = update_install.install(release, path)
        assert (old / exe).read_text() == __version__
        assert (old / "my notes").read_text() == "keep"
        assert (current / exe).read_text() == release.version
        assert not (current / "my notes").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Setup handoff")
def test_setup_handoff_uses_unique_downloads_folder(tmp_path, monkeypatch, service):
    release = check.latest()
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda *_: str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    old = tmp_path / release.filename
    old.write_bytes(b"keep")
    with check.download(release, lambda: False, lambda _: None) as folder:
        path = Path(folder) / release.filename
        setup = update_install.install(release, path)
        assert setup.parent.parent == tmp_path and setup.read_bytes() == path.read_bytes()
        path.write_bytes(b"changed")
        with pytest.raises(ValueError):
            update_install.install(release, path)
    assert old.read_bytes() == b"keep"
    check.verify_file(release, setup)
