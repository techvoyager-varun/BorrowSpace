"""Simulated mount lifecycle, plus an opt-in real mount over loopback TLS."""

import os
import random
import subprocess
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import Mock

import pytest

from borrowspace.wireless import access, mount

URL = "http://127.0.0.1:49876/fixture_token/"


@pytest.fixture
def tools(tmp_path, monkeypatch):
    folder = tmp_path / "programs"
    folder.mkdir()
    exe = folder / ("rclone.exe" if mount._WINDOWS else "rclone")
    exe.touch(mode=0o700)
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setenv("RCLONE_LOG_FILE", "ignored")
    monkeypatch.setenv("RCLONE_CONFIG", "ignored")
    monkeypatch.setenv("HTTP_PROXY", "ignored")
    monkeypatch.setenv("https_proxy", "ignored")
    monkeypatch.setattr(mount.tempfile, "tempdir", str(tmp_path))
    process = Mock()
    process.poll.return_value = None
    launch = Mock(return_value=process)
    monkeypatch.setattr(mount.subprocess, "Popen", launch)
    return exe, launch, process


def test_lifecycle_and_private_environment(tools):
    exe, launch, process = tools
    item = mount.Mount(URL)

    def start(args, **options):
        assert item.path.exists() is not mount._WINDOWS
        item.path.mkdir(exist_ok=True)
        (item.path / "example.txt").touch()
        return process

    launch.side_effect = start
    assert item.start() is item
    args = launch.call_args.args[0]
    options = launch.call_args.kwargs
    assert args[:4] == [str(exe), "mount", ":http:", str(item.path)]
    assert URL not in repr(args)
    timeout = next(arg for arg in args if arg.startswith("--timeout="))
    assert int(timeout.removeprefix("--timeout=").removesuffix("s")) > access._TIMEOUT
    assert {"--config=", "--read-only", "--vfs-cache-mode=off", "--buffer-size=0"} <= set(args)
    assert not options["shell"] and options["stdout"] == options["stderr"] == subprocess.DEVNULL
    if os.name == "nt":
        assert options["creationflags"] == subprocess.CREATE_NO_WINDOW
    env = options["env"]
    assert env["RCLONE_HTTP_URL"] == URL
    assert all("PROXY" not in key.upper() for key in env)
    assert not any(flag.startswith("--max-buffer-memory") for flag in args)
    assert {key: env[key] for key in env if key.startswith("RCLONE_")} == {
        "RCLONE_HTTP_URL": URL,
        "RCLONE_MAX_BUFFER_MEMORY": "8M",
    }
    assert (item.path / "example.txt").is_file()
    process.terminate.side_effect = lambda: (item.path / "example.txt").unlink()
    item.close()
    item.close()
    process.terminate.assert_called_once()
    process.wait.assert_called_once()
    assert not item.path.parent.exists()


def test_ignores_working_directory_and_relative_path(tools, tmp_path, monkeypatch):
    exe, launch, _ = tools
    monkeypatch.chdir(exe.parent)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", str(exe.parent), "../programs"]))
    monkeypatch.setattr(mount, "_MAC", False)
    with pytest.raises(OSError, match="Install rclone"):
        mount.Mount(URL).start()
    launch.assert_not_called()


@pytest.mark.parametrize("failure", ["exited", "timeout", "spawn"])
def test_start_failure_cleans_up_and_redacts_link(tools, failure, monkeypatch):
    _, launch, process = tools
    if failure == "exited":
        process.poll.return_value = 1
    elif failure == "timeout":
        monkeypatch.setattr(mount, "_START_TIMEOUT", 0)
        process.wait.side_effect = [subprocess.TimeoutExpired("rclone", 3), 1]
    else:
        launch.side_effect = OSError(URL)
    item = mount.Mount(URL)
    with pytest.raises(OSError, match="rclone") as exc:
        item.start()
    assert URL not in str(exc.value)
    assert mount._DRIVER in str(exc.value)
    item.close()
    assert not item.path.parent.exists()
    assert process.kill.called == (failure == "timeout")


def test_cleanup_preserves_unexpected_files(tools):
    _, launch, process = tools

    def start(args, **options):
        path = Path(args[3])
        path.mkdir(exist_ok=True)
        (path / "keep").write_bytes(b"preserve me")
        return process

    launch.side_effect = start
    item = mount.Mount(URL).start()
    item.close()
    assert (item.path / "keep").read_bytes() == b"preserve me"


@pytest.mark.parametrize(
    "invalid",
    [
        "http://localhost:8080/token/",
        "https://127.0.0.1:1234/token/",
        "http://127.0.0.1:65536/token/",
        "http://127.0.0.1:1234/",
        URL + "another/",
        URL + "?query",
        URL + "file.txt",
        "file:///test/",
    ],
)
def test_requires_scoped_loopback_url(invalid):
    with pytest.raises(ValueError, match="local"):
        mount.Mount(invalid)


@pytest.mark.skipif(
    os.environ.get("BORROWSPACE_TEST_MOUNT") != "1",
    reason="Set BORROWSPACE_TEST_MOUNT=1 with rclone and a mount driver installed.",
)
def test_real_mount_seeks_over_loopback_tls_and_disconnects(tmp_path, monkeypatch):
    from borrowspace.wireless.access import Access
    from borrowspace.wireless.library import Library, Reader
    from borrowspace.wireless.peer import Host, Peer

    host_folder = tmp_path / "host"
    host_folder.mkdir()
    original = tmp_path / "Generated & shared #1.bin"
    mib = 1024**2
    rng = random.Random(123)
    with original.open("xb") as output:
        for _ in range(48):
            output.write(rng.randbytes(mib))
        output.write(rng.randbytes(173))

    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(host_folder, "127.0.0.1", loopback=True).start()))
        peer = stack.enter_context(closing(Peer.connect(host.invite, loopback=True)))
        assert peer._sock.version() == "TLSv1.3"
        item = Library(tmp_path / "library.sqlite").store(peer, original)
        reads = []
        read = peer.read

        def observe(oid, offset, length):
            reads.append(length)
            return read(oid, offset, length)

        monkeypatch.setattr(peer, "read", observe)
        reader = stack.enter_context(closing(Reader(peer, item)))
        bridge = stack.enter_context(closing(Access(item.name, item.size, reader.read).start()))
        drive = stack.enter_context(closing(mount.Mount(bridge.root_url).start()))
        process = drive._process
        mounted = drive.path / original.name
        assert list(drive.path.iterdir()) == [mounted]
        assert mounted.stat().st_size == original.stat().st_size
        with mounted.open("rb") as view, original.open("rb") as expected:
            for offset in (0, 19 * mib - 31, item.size - 4096, 5 * mib + 17):
                view.seek(offset)
                expected.seek(offset)
                assert view.read(4096) == expected.read(4096)
        assert 0 < sum(reads) < item.size
        with pytest.raises(OSError):
            (drive.path / "write-test.txt").write_bytes(b"must be read-only")

        # Simulate a user disconnect while the folder is still mounted.
        peer.close()
        assert peer.closed

    assert process.poll() is not None
    assert not drive.path.exists() and not drive.path.parent.exists()
    assert reader.closed and not reader.cache


@pytest.mark.skipif(
    os.environ.get("BORROWSPACE_TEST_MOUNT") != "1",
    reason="Set BORROWSPACE_TEST_MOUNT=1 with rclone and a mount driver installed.",
)
def test_read_only_folder_for_one_mixed_virtual_file(tmp_path):
    from borrowspace.pool.blocks import BLOCK, OVERHEAD
    from borrowspace.pool.store import Pool
    from borrowspace.wireless.access import Access
    from borrowspace.wireless.peer import Host, PoolPeer

    root = tmp_path.resolve()
    pool = Pool(root / "index.sqlite")
    pool.add_drive(root, limit=BLOCK + OVERHEAD)
    data = os.urandom(3 * BLOCK + 27)
    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(root, "127.0.0.1", loopback=True).start()))
        peer = stack.enter_context(closing(PoolPeer.connect(host.invite, loopback=True)))
        pool.add_wireless(peer)
        item = pool.write(pool.create("First trip #1.mp4"), 0, data)
        assert item.drives == 2
        reader = stack.enter_context(closing(pool.reader(item)))
        link = stack.enter_context(closing(Access(item.name, item.size, reader.read).start()))
        folder = stack.enter_context(closing(mount.Mount(link.root_url).start()))
        with (folder.path / item.name).open("rb") as file:
            for offset in (item.size - 128, BLOCK - 51, 0, 2 * BLOCK):
                file.seek(offset)
                assert file.read(128) == data[offset : offset + 128]
        with pytest.raises(OSError):
            (folder.path / item.name).write_bytes(b"read only")
        pool.verify(item)
    assert not folder.path.exists() and not reader.cache
