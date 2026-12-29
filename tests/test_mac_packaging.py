"""Check universal build inputs without downloading packages or requiring a Mac."""

import hashlib
import zipfile
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


@pytest.fixture
def build(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "packaging" / "build.py"
    spec = spec_from_file_location("borrowspace_build", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    return module


@pytest.mark.parametrize("change", ["none", "size", "digest", "version"])
def test_locked_arm_wheel(build, tmp_path, monkeypatch, change):
    member = "cryptography/hazmat/bindings/_rust.abi3.so"
    archive = tmp_path / "source.whl"
    with zipfile.ZipFile(archive, "w") as wheel:
        wheel.writestr(member, b"arm slice")
    data = archive.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    size = len(data)
    if change == "size":
        size += 1
    if change == "digest":
        digest = "0" * 64
    url = "https://files.pythonhosted.org/packages/pkg/cryptography-50.0.0-"
    lock = (
        '[[package]]\nname = "cryptography"\nversion = "50.0.0"\nwheels = [\n'
        + "".join(
            f'{{url = "{url}{tag}-abi3-macosx_11_0_arm64.whl", '
            f'size = {size}, hash = "sha256:{digest}"}},\n'
            for tag in ("cp39", "cp311")
        )
        + "]\n"
    )
    (tmp_path / "uv.lock").write_text(lock, encoding="utf-8")
    version = "50.0.1" if change == "version" else "50.0.0"
    monkeypatch.setattr(build.metadata, "version", lambda package: version)

    def download(args, *, check):
        assert check and args[-1] == url + "cp311-abi3-macosx_11_0_arm64.whl"
        args[-2].write_bytes(data)

    monkeypatch.setattr(build.subprocess, "run", download)
    args = tmp_path, "cryptography", "cp311-abi3", "arm64", member
    if change == "none":
        assert build.locked_wheel(*args).read_bytes() == b"arm slice"
    else:
        with pytest.raises(RuntimeError, match="locked macOS|differs from uv.lock"):
            build.locked_wheel(*args)
        assert not (tmp_path / "cryptography-arm64.so").exists()


@pytest.mark.parametrize("external", [False, True])
def test_universal_crypto(build, tmp_path, monkeypatch, external):
    from cryptography.hazmat.bindings import _rust

    intel = tmp_path / "installed" / "_rust.abi3.so"
    arm = tmp_path / "arm64.so"
    monkeypatch.setattr(_rust, "__file__", str(intel))
    monkeypatch.setattr(build.platform, "machine", lambda: "x86_64")
    links = f"{intel}:\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)\n"
    if external:
        links += "\t/usr/local/opt/openssl@3/lib/libssl.3.dylib (compatibility version 3.0.0)\n"
    monkeypatch.setattr(build.subprocess, "check_output", lambda *a, **kw: links)
    monkeypatch.setattr(build, "locked_wheel", lambda *a: arm)
    calls = []
    monkeypatch.setattr(build.subprocess, "run", lambda args, check: calls.append(args[1:]))
    if external:
        with pytest.raises(RuntimeError, match="OPENSSL_STATIC"):
            build.universal_crypto(tmp_path)
        assert not calls
        return
    result = build.universal_crypto(tmp_path)
    assert result == tmp_path / intel.name
    assert calls == [
        [intel, "-verify_arch", "x86_64"],
        [arm, "-verify_arch", "arm64"],
        ["-create", intel, arm, "-output", result],
        [result, "-verify_arch", "x86_64", "arm64"],
    ]
