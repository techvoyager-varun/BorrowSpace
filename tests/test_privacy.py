"""Regression checks for the offline desktop contract."""

import ast
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl

from borrowspace.widgets import dropped_path


def test_drop_requires_one_local_path_before_filesystem_access(tmp_path):
    local = QUrl.fromLocalFile(str(tmp_path))
    assert Path(dropped_path([local])) == tmp_path
    for inputs in (
        [],
        [local, local],
        [QUrl("https://example.invalid/download")],
        [QUrl("file://example.invalid/share")],
        [QUrl("file:////example.invalid/share")],
    ):
        assert dropped_path(inputs) is None


def test_no_network_libraries_in_offline_core():
    banned = {
        "socket",
        "urllib",
        "http",
        "requests",
        "ftplib",
        "webbrowser",
        "httpx",
        "aiohttp",
        "smtplib",
        "ssl",
        "websockets",
        "PySide6.QtNetwork",
        "PySide6.QtWebEngineCore",
    }
    source = Path(__file__).parents[1] / "src" / "borrowspace"
    for file in source.rglob("*.py"):
        if file.parent == source / "wireless" or file in (
            source / "pool" / "download.py",
            source / "release_check.py",
        ):
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("wireless"):
                if file.parent == source / "pool":
                    if node.module == "wireless.peer":
                        assert file.name == "dialog.py" and [n.name for n in node.names] == [
                            "PoolPeer"
                        ]
                        continue
                    assert node.module in {
                        "wireless.access",
                        "wireless.library",
                        "wireless.dialog",
                    }
                else:
                    if file.name == "native_access.py":
                        assert node.module == "wireless.dav"
                    else:
                        assert file.name in {"window.py", "__main__.py"}
            if isinstance(node, ast.Import):
                names = [m.name for m in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{m.name}" for m in node.names]
            else:
                continue
            assert not any(n == b or n.startswith(b + ".") for n in names for b in banned), (
                file.name
            )


def test_startup_sample_and_local_round_trip_do_not_request_sockets():
    # Observe the Python interpreter in a fresh process so this assertion cannot
    # affect unrelated tests. This is a regression test, not an OS firewall.
    script = """
import sys
events = []
def observe(event, args):
    if event.startswith("socket."):
        events.append(event)
sys.addaudithook(observe)
from borrowspace.__main__ import main
assert main() == 0
assert 'borrowspace.wireless.peer' not in sys.modules
assert 'borrowspace.wireless.access' not in sys.modules
assert 'borrowspace.pool.download' not in sys.modules
assert 'borrowspace.release_check' not in sys.modules
assert 'borrowspace.pool.mount' not in sys.modules
assert events == [], events
"""
    root = Path(__file__).parents[1]
    subprocess.run(
        [sys.executable, "-c", script, "--smoke-test"],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root / "src"), "BORROWSPACE_TEST_POOL_MOUNT": "0"},
        check=True,
        timeout=60,
    )
