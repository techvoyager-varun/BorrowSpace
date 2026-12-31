"""Desktop registry, native launch and argument handling for Open with."""

import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from borrowspace import viewers_unix as viewers


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_missing_desktop_service_preserves_manual_choice(monkeypatch, platform):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform=platform))
    fail = Mock(side_effect=OSError("unavailable"))
    monkeypatch.setattr(viewers, "_gio", fail)
    monkeypatch.setattr(viewers, "_objc", fail)
    assert viewers.handlers("report.pdf") == []
    assert viewers.default_handler("report.pdf") is None
    assert fail.call_count == 2


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_script_suggestions_are_text_viewers_only(monkeypatch, platform):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform=platform))
    registry = Mock(return_value=[("viewer", "Text viewer")])
    monkeypatch.setattr(viewers, "_linux_handlers", registry)
    monkeypatch.setattr(viewers, "_mac_handlers", registry)
    for extension in ("py", "desktop", "COMMAND"):
        filename = "document." + extension
        assert viewers.default_handler(filename) is None
        assert viewers.handlers(filename) == [("viewer", "Text viewer")]
        registry.assert_called_with("document.txt", False)
    assert viewers.handlers("file.AppImage") == []
    assert viewers.default_handler("package.pkg") is None
    assert registry.call_count == 3


@pytest.mark.parametrize(
    "item",
    ["archive.zip", "/tmp/chosen.desktop", "../local.desktop", ".desktop", "x\0a.desktop"],
)
def test_only_registered_linux_desktop_ids(item, monkeypatch, tmp_path):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform="linux"))
    gio = Mock()
    monkeypatch.setattr(viewers, "_gio", gio)
    path = tmp_path / "archive.zip"
    path.touch()
    with pytest.raises(OSError, match="choose another"):
        viewers.launch(item, path)
    gio.assert_not_called()


def test_refuse_an_unmounted_path_or_missing_application(monkeypatch, tmp_path):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform="linux"))
    gio = Mock()
    gio.g_desktop_app_info_new.return_value = None
    monkeypatch.setattr(viewers, "_gio", lambda: gio)
    name = "missing.desktop"
    path = tmp_path / "test.pdf"
    for item in [Path("test.pdf"), tmp_path, path]:
        with pytest.raises(OSError):
            viewers.launch(name, item)
    gio.g_desktop_app_info_new.assert_not_called()
    path.touch()
    with pytest.raises(OSError):
        viewers.launch(name, path)
    gio.g_desktop_app_info_new.assert_called_once_with(name.encode())
    gio.g_app_info_launch.assert_not_called()


def test_mac_suggests_bundles_by_extension_before_mounting(monkeypatch):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(viewers, "Path", PurePosixPath)
    monkeypatch.setattr(viewers, "_objc", lambda: Mock())
    bundle = b"/Applications/Reader.app"
    calls = []

    def send(receiver, selector, *args, **kwargs):
        calls.append(selector)
        if selector == b"stringWithUTF8String:":
            assert args == (b"pdf",)
        if selector == b"objectAtIndex:":
            return [bundle, b"/bin/unrelated", bundle][args[0]]
        if selector in (b"path", b"UTF8String"):
            return receiver
        if selector == b"URLForApplicationToOpenContentType:":
            return bundle
        return 3

    monkeypatch.setattr(viewers, "_message", send)
    assert viewers.handlers("private report.pdf") == [(bundle.decode(), "Reader")]
    assert viewers.default_handler("report.pdf") == bundle.decode()
    assert calls.count(b"drain") == 2
    assert viewers.handlers("README") == []


def test_mac_uses_only_selected_application_and_one_path(monkeypatch, tmp_path):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform="darwin"))
    run = Mock()
    monkeypatch.setattr(viewers.subprocess, "run", run)
    monkeypatch.setattr(viewers, "launch_env", lambda: {"EXAMPLE": "1"})
    app = tmp_path / "My Reader.app"
    app.mkdir()
    path = tmp_path / "quo'te & (七) 100%.txt"
    path.touch()
    for wrong in ("TextEdit.app", str(tmp_path), str(path)):
        with pytest.raises(OSError):
            viewers.launch(wrong, path)
    run.assert_not_called()
    viewers.launch(str(app), path)
    assert run.call_args.args[0] == ["/usr/bin/open", "-a", str(app), str(path)]
    assert run.call_args.kwargs["env"] == {"EXAMPLE": "1"}
    assert not run.call_args.kwargs.get("shell", False)
    run.side_effect = subprocess.CalledProcessError(1, [str(app), str(path)])
    with pytest.raises(OSError) as error:
        viewers.launch(str(app), path)
    assert str(path) not in str(error.value)


@pytest.mark.skipif(sys.platform != "darwin", reason="Launch Services")
def test_macos_native_content_type_lookup():
    choices = viewers.handlers("example.pdf")
    assert choices
    assert all(Path(key).is_absolute() and key.endswith(".app") and label for key, label in choices)
    assert viewers.default_handler("example.pdf") in dict(choices)


def _check_viewer_read(path, *, receipt_dir=None):
    # Launch returns once the process starts. Wait for its actual read.
    result = (receipt_dir or path.parent) / "result"
    until = time.monotonic() + 12
    while not result.exists() and time.monotonic() < until:
        time.sleep(0.025)
    assert path.samefile(result.read_text())


@pytest.mark.skipif(
    sys.platform != "darwin" or os.getenv("GITHUB_ACTIONS") != "true",
    reason="Launch a temporary AppKit viewer only on macOS CI",
)
def test_macos_native_launch(tmp_path):
    # A windowless recipient for the real Launch Services open-document event.
    # No declared document types, installation or changes to default apps.
    bundle = tmp_path / "Sample Reader.app"
    binary = bundle / "Contents/MacOS/Reader"
    binary.parent.mkdir(parents=True)
    (bundle / "Contents/Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleExecutable": "Reader",
                "CFBundleIdentifier": "org.example.BorrowSpaceReaderTest",
                "CFBundleName": "Sample Reader",
                "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1",
                "LSUIElement": True,
            }
        )
    )
    source = tmp_path / "viewer.m"
    source.write_text("""
#import <AppKit/AppKit.h>
@interface Reader : NSObject <NSApplicationDelegate>
@end
@implementation Reader
- (BOOL)application:(NSApplication *)app openFile:(NSString *)path {
    NSFileHandle *file = [NSFileHandle fileHandleForReadingAtPath:path];
    unsigned long long size = [file seekToEndOfFile];
    if (size < 3) return NO;
    [file seekToFileOffset:size - 3];
    NSData *tail = [file readDataOfLength:3];
    [file closeFile];
    if (![tail isEqualToData:[@"end" dataUsingEncoding:NSUTF8StringEncoding]]) return NO;
    NSString *dir = [[[NSBundle mainBundle] bundlePath] stringByDeletingLastPathComponent];
    [app performSelector:@selector(terminate:) withObject:nil afterDelay:0.1];
    return [path writeToFile:[dir stringByAppendingPathComponent:@"result"]
                  atomically:YES encoding:NSUTF8StringEncoding error:NULL];
}
@end
int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        app.delegate = [Reader new];
        [app performSelector:@selector(terminate:) withObject:nil afterDelay:10];
        [app run];
    }
    return 0;
}
""")
    subprocess.run(
        ["/usr/bin/clang", source, "-framework", "AppKit", "-o", binary], check=True, timeout=60
    )
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", bundle], check=True, timeout=15)
    path = tmp_path / "quo'te & (七) 100%.txt"
    path.write_bytes(b"content-end")
    viewers.launch(str(bundle), path)
    _check_viewer_read(path)


def _linux_registry(tmp_path):
    # GIO caches XDG paths, so isolate the test registry in a fresh process.
    apps = tmp_path / "applications"
    apps.mkdir()
    app = apps / "demo-reader.desktop"
    fixture = tmp_path / "viewer.py"
    fixture.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "assert len(sys.argv) == 2\n"
        "with Path(sys.argv[1]).open('rb') as stream:\n"
        "    stream.seek(-3, 2)\n"
        "    assert stream.read(3) == b'end'\n"
        "temp = Path(__file__).with_name('pending')\n"
        "temp.write_text(sys.argv[1])\n"
        "temp.rename(temp.with_name('result'))\n"
    )
    app.write_text(
        "[Desktop Entry]\nType=Application\nName=Sample Reader\n"
        f'Exec="{sys.executable}" "{fixture}" %F\n'
        "MimeType=text/plain;\n"
    )
    (apps / "mimeinfo.cache").write_text(f"[MIME Cache]\ntext/plain={app.name};\n")
    (tmp_path / "mimeapps.list").write_text(f"[Default Applications]\ntext/plain={app.name};\n")
    return app.name, {
        **os.environ,
        "PYTHONPATH": str(Path(viewers.__file__).resolve().parents[1]),
        "XDG_DATA_HOME": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path),
        "XDG_CURRENT_DESKTOP": "",
        "QT_QPA_PLATFORM": "offscreen",
    }


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="GIO desktop app registry")
def test_linux_native_lookup_and_launch(tmp_path):
    name, env = _linux_registry(tmp_path)
    path = tmp_path / "quo'te & (七) 100%.txt"
    path.write_bytes(b"content-end")
    script = """
import sys
from pathlib import Path
from borrowspace import viewers_unix as viewers

name, file = sys.argv[1], Path(sys.argv[2])
assert (name, "Sample Reader") in viewers.handlers(file.name)
assert name == viewers.default_handler(file.name)
viewers.launch(name, file)
"""
    subprocess.run([sys.executable, "-c", script, name, str(path)], env=env, timeout=15, check=True)
    _check_viewer_read(path)


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.getenv("BORROWSPACE_TEST_POOL_MOUNT") != "1",
    reason="Requires GIO and FUSE3 on Linux.",
)
def test_linux_qt_open_with_hands_the_mounted_file_to_the_viewer(tmp_path):
    name, env = _linux_registry(tmp_path)
    subprocess.run([sys.executable, __file__, tmp_path, name], env=env, check=True, timeout=60)


def _qt_open_with(root, desktop):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from borrowspace import open_with, viewers
    from borrowspace.file_mount import FileMount
    from borrowspace.journal import Journal
    from borrowspace.pool.dialog import VirtualDrive
    from borrowspace.window import Window

    app = QApplication([])
    window = Window(Journal(root / "sessions.sqlite"), animate=False)
    errors = []
    window.warn = errors.append
    panel = VirtualDrive(window)
    panel.show()

    def finish():
        until = time.monotonic() + 20
        while panel.job and time.monotonic() < until:
            QTest.qWait(20)
        assert not panel.job and not errors, errors

    def select_app():
        picker = app.activeModalWidget()
        if isinstance(picker, open_with.AppPicker):
            item = picker.list.currentItem()
            if item and item.data(Qt.UserRole).key == desktop:
                picker.always.click()
                picker.open.click()
            else:
                picker.reject()  # Never launch a different installed desktop app.

    finish()
    source = root / "quo'te & (七) 100%.txt"
    with source.open("xb") as stream:
        stream.write(b"x" * (8 * 1024 * 1024) + b"end")
    panel.pool.add_drive(root)
    item = panel.pool.store(source)
    source.unlink()
    panel.refresh(select_id=item.id)
    finish()
    panel.pool._read_range = Mock(wraps=panel.pool._read_range)
    QTimer.singleShot(0, select_app)
    panel.open_with_button.click()
    finish()
    try:
        assert isinstance(panel.mount, FileMount) and panel.mount.running
        assert panel.bridge._server is None
        mounted = panel.mount.path / item.name
        _check_viewer_read(mounted, receipt_dir=root)
        assert 0 < sum(c.args[2] for c in panel.pool._read_range.call_args_list) < item.size
        assert viewers.options(window.db, source.name).preferred.key == desktop
    finally:
        panel.stop.click()
        finish()
    assert panel.mount is None and not mounted.exists() and not source.exists()
    panel.close()
    window.close()


if __name__ == "__main__":
    _qt_open_with(Path(sys.argv[1]), sys.argv[2])
