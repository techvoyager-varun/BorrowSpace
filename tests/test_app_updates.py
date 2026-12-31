"""Exercise the entire update path without requesting or executing a remote file."""

import hashlib
import json
import plistlib
import sys
import tarfile
import time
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
    def response(url, **options):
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


def test_default_launch_notifies_without_downloading_and_honors_opt_out(qtbot, tmp_path, service):
    w = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(w)
    state = w.updates
    state.start()
    qtbot.waitUntil(lambda: state.job is None)
    assert not state.path.exists() and state.automatic and not state.auto_download
    assert state.release and not state.work
    assert "11.10.9" in w.update_banner.title.text()
    assert not w.update_banner.isHidden()
    w.guide()
    assert not w.update_banner.isHidden()
    dialog = UpdateDialog(state)
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.auto.isChecked() and not dialog.downloads.isChecked()
    w.update_banner.later.click()
    assert w.update_banner.isHidden() and state.release
    dialog.auto.click()
    fresh = Updates(w)
    fresh.start()
    assert not fresh.automatic and not fresh.job
    assert state.request_close()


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
    state.update_now()
    qtbot.waitUntil(lambda: state.job is None)
    assert state.work is None
    assert dialog.go.text() == "Check now"
    assert window.guide_button.text() == "Guide"
    dialog.go.click()
    qtbot.waitUntil(lambda: state.job is None)
    assert dialog.go.text() in ("Update now", "Open Setup")


def test_close_waits_for_worker_and_discards_late_results(qtbot, monkeypatch, tmp_path, service):
    w = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.show()
    hold = Event()
    original = check.latest
    monkeypatch.setattr(check, "latest", lambda cancel: hold.wait(3) and original())
    w.updates.check()
    assert not w.close()
    assert not w.base.isEnabled() and not w.updates.daily.isActive()
    hold.set()
    qtbot.waitUntil(lambda: not w.isVisible())
    assert not w.updates.job and not w.updates.work and not w.updates.release


def test_deferred_close_cannot_cancel_a_new_transfer(qtbot, tmp_path, monkeypatch, service):
    from types import SimpleNamespace

    w = Window(Journal(tmp_path / "sessions.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.show()
    waiting, resume = Event(), Event()

    def stalled(cancel):
        waiting.set()
        resume.wait(5)

    monkeypatch.setattr(check, "latest", stalled)
    w.updates.start()
    qtbot.waitUntil(waiting.is_set)
    assert not w.close() and not w.base.isEnabled()
    # Model a transfer already queued before the UI was disabled.
    w.task_page("Copying files")
    w.worker = SimpleNamespace(stop=Event())
    resume.set()
    qtbot.waitUntil(lambda: w.updates.job is None)
    assert w.isVisible() and not w.worker.stop.is_set()
    assert w.base.isEnabled() and w.updates.daily.isActive() and not w.updates.closing
    w.busy, w.worker = False, None


@pytest.fixture
def app_builder():
    mac = sys.platform == "darwin"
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
        return exe

    return build


@pytest.mark.skipif(sys.platform == "win32", reason="Windows uses the Setup program")
def test_native_atomic_swap_preserves_original_and_fails_closed(
    tmp_path, monkeypatch, service, app_builder
):
    name = APP_NAME + (".app" if sys.platform == "darwin" else "")
    current = tmp_path.resolve() / name
    release = check.latest()

    exe = app_builder(current, __version__)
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
            update_install,
            "_unpack",
            lambda path, work, name: app_builder(work / name, release.version),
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


@pytest.mark.parametrize("pref", ["off 0", "daily -5", "broken", "unknown 8", "x" * 50])
def test_saved_opt_out_or_invalid_setting_avoids_network(qtbot, tmp_path, monkeypatch, pref):
    (tmp_path / "update-check").write_text(pref)
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    monkeypatch.setattr(w.updates, "check", lambda: pytest.fail("unexpected release check"))
    w.updates.start()
    w.updates.due()
    assert not w.updates.automatic and not w.updates.auto_download
    assert w.update_banner.isHidden()


def test_daily_opt_in_still_checks_each_launch_without_repeated_downloads(
    qtbot, monkeypatch, tmp_path, service
):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    path = tmp_path / "update-check"
    path.write_text(f"daily {int(time.time())}")
    for first in (True, False):
        w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
        qtbot.addWidget(w)
        controller = w.updates
        assert controller.automatic and controller.auto_download
        controller.start()
        controller.start()
        qtbot.waitUntil(lambda: controller.job is None)
        assert controller.release.version == "11.10.9"
        assert bool(controller.work) == first
        assert not controller.installing
        if first:
            work = Path(controller.work.name)
        assert controller.request_close() and not work.exists()


def test_clock_rollback_does_not_repeat_a_download(qtbot, monkeypatch, tmp_path, service):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    (tmp_path / "update-check").write_text(f"download {int(time.time()) + 3600}")
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.updates.start()
    qtbot.waitUntil(lambda: w.updates.job is None)
    assert w.updates.auto_download and w.updates.release and not w.updates.work


def test_busy_check_retries_when_idle(qtbot, tmp_path, service):
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    state = w.updates
    w.busy = True
    state.start()
    assert not state.job and state.daily.interval() == 60_000
    w.busy = False
    state.daily.timeout.emit()
    qtbot.waitUntil(lambda: state.job is None)
    assert state.release and state.daily.interval() == 86_400_000


def test_update_preference_changes_are_persistent_and_independent(
    qtbot, tmp_path, service, monkeypatch
):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    d = UpdateDialog(w.updates)
    qtbot.addWidget(d)
    d.auto.click()
    assert not d.downloads.isEnabled() and not Updates(w).automatic
    d.auto.click()
    qtbot.waitUntil(lambda: w.updates.job is None)
    assert Updates(w).automatic and not Updates(w).auto_download
    d.downloads.click()
    qtbot.waitUntil(lambda: w.updates.job is None)
    assert Updates(w).auto_download and w.updates.work
    d.downloads.click()
    assert Updates(w).automatic and not Updates(w).auto_download
    assert w.updates.request_close()


def test_one_click_updates_only_after_verification(
    qtbot, tmp_path, service, monkeypatch, app_builder
):
    from borrowspace import windows_update

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(windows_update, "installed", lambda: True)
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.show()
    state = w.updates
    verified = []
    verify = update_install.verify_file

    def record(release, package):
        verify(release, package)
        verified.append(package)

    monkeypatch.setattr(update_install, "verify_file", record)
    if sys.platform == "win32":
        monkeypatch.setattr(QStandardPaths, "writableLocation", lambda *_: str(tmp_path))
    else:
        current = tmp_path.resolve() / (APP_NAME + (".app" if sys.platform == "darwin" else ""))
        exe = current / app_builder(current, __version__)
        monkeypatch.setattr(sys, "executable", str(exe))
        monkeypatch.setattr(
            update_install, "_unpack", lambda path, work, name: app_builder(work / name, "11.10.9")
        )
    finished = []
    monkeypatch.setattr(windows_update, "launch", lambda path: finished.append(path) or True)
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "information", lambda *args: finished.append(args[1]))
    state.start()
    qtbot.waitUntil(lambda: state.job is None)
    assert not verified and state.work is None
    release = state.release
    assert w.update_banner.isVisible() and w.update_banner.go.text() == "Update now"
    w.update_banner.go.click()
    qtbot.waitUntil(lambda: not w.isVisible())
    assert len(finished) == 1 and verified and not verified[0].exists()
    assert not state.work and not state.job
    if sys.platform == "win32":
        assert len(verified) == 2 and finished[0] == verified[1]
        assert finished[0].read_bytes() == service[0][release.url]
    else:
        assert exe.read_text() == release.version


@pytest.mark.parametrize(
    "interruption", ["busy", "sharing", "modal", "mount", "bridge", "cancel", "close dialog"]
)
def test_change_during_one_click_never_forces_install(
    qtbot, tmp_path, service, monkeypatch, interruption
):
    from PySide6.QtWidgets import QDialog

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.show()
    state = w.updates
    state.start()
    qtbot.waitUntil(lambda: state.job is None)
    downloaded = Event()
    proceed = Event()
    actual = check.download

    def wait_for_user(*args):
        work = actual(*args)
        downloaded.set()
        proceed.wait(5)
        return work

    called = []
    monkeypatch.setattr(check, "download", wait_for_user)
    monkeypatch.setattr(update_install, "install", lambda *_: called.append(True))
    if interruption == "close dialog":
        dialog = UpdateDialog(state)
        qtbot.addWidget(dialog)
        dialog.setModal(True)
        dialog.show()
        dialog.go.click()
    else:
        w.update_banner.go.click()
    try:
        qtbot.waitUntil(downloaded.is_set)
        if interruption == "busy":
            w.busy = True
        elif interruption == "sharing":
            w.background_sharing = object()
        elif interruption in ("mount", "bridge"):
            panel = QDialog(w)
            qtbot.addWidget(panel)
            setattr(panel, interruption, object())
        elif interruption == "modal":
            modal = QDialog(w)
            qtbot.addWidget(modal)
            modal.setModal(True)
            modal.show()
        elif interruption == "close dialog":
            dialog.close()
        else:
            w.update_banner.go.click()
    finally:
        proceed.set()
    qtbot.waitUntil(lambda: state.job is None)
    assert not called and not state.installing and not state.pending_install
    assert w.isVisible()
    assert bool(state.work) == (interruption in ("busy", "sharing", "modal", "mount", "bridge"))
    w.busy = False
    w.background_sharing = None
    assert state.request_close()


def test_offline_launch_retries_without_downgrading_preferences(
    qtbot, tmp_path, service, monkeypatch
):
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    state = w.updates
    with monkeypatch.context() as m:

        def offline(*args, **kwargs):
            raise OSError("Offline")

        m.setattr(check, "_response", offline)
        state.start()
        qtbot.waitUntil(lambda: state.job is None)
        assert w.update_banner.isHidden() and state.automatic and not state.work
    state.daily.timeout.emit()
    qtbot.waitUntil(lambda: state.job is None)
    assert state.release and not state.work


def test_bad_signature_never_shows_notice(qtbot, tmp_path, service):
    server, base, _ = service
    server[base + "SHA256SUMS.txt.sig"] = bytes(64)
    w = Window(Journal(tmp_path / "journal.sqlite"), animate=False)
    qtbot.addWidget(w)
    w.updates.start()
    qtbot.waitUntil(lambda: not w.updates.job)
    assert not w.updates.release and not w.updates.work and w.update_banner.isHidden()
    assert "verify" in w.updates.message
