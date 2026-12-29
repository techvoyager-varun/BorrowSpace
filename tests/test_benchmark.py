"""Use real temporary files and a disposable journal, with simulated local volumes."""

import hashlib
import random
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from borrowspace import storage


@pytest.fixture(scope="module")
def bench():
    script = Path(__file__).resolve().parents[1] / "tools" / "benchmark.py"
    spec = spec_from_file_location("borrowspace_benchmark", script)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def volumes(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("b")
    source, spare = base / "source", base / "spare"
    disks = []
    for root in (source, spare):
        root.mkdir()
        disks.append(storage.Volume(root, root.name, root.name, 2**30, 2**31, "test"))

    def volume(path):
        return next(disk for disk in disks if path.is_relative_to(disk.root))

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: disks)
    return source, spare


def run(bench, volumes, *options):
    source, spare = volumes
    bench.main(["--source", str(source), "--spare", str(spare), *options])


def test_fixed_workloads_and_custom_small_count(bench, volumes, monkeypatch):
    workloads = []
    monkeypatch.setattr(
        bench, "benchmark", lambda source, spare, name, sizes: workloads.append((name, sizes))
    )
    large = ("large", tuple(n * 1024**2 for n in (8, 16, 24, 48)))
    run(bench, volumes)
    assert workloads == [("small", (16384,) * 500), large]
    workloads.clear()
    run(bench, volumes, "--case", "small", "--files", "2048")
    run(bench, volumes, "--case", "large", "--files", "2048")
    assert workloads == [("small", (16384,) * 2048), large]


@pytest.mark.parametrize("count", ["0", "-2", "1.5", str(storage.MAX_FILES + 1)])
def test_invalid_file_count_is_rejected_before_generating_data(bench, volumes, count):
    with pytest.raises(SystemExit) as result:
        run(bench, volumes, "--files", count)
    assert result.value.code == 2
    assert all(not list(root.iterdir()) for root in volumes)


def test_seed_and_batch_boundary_match_historical_workload(bench, tmp_path):
    generated = bench.generate(tmp_path, [16384] * 51)
    rng = random.Random(42)
    for index in range(51):
        batch = "batch-00" if index < 50 else "batch-01"
        path = tmp_path / batch / f"sample-{index:04}.bin"
        data = rng.randbytes(16384)
        assert path.read_bytes() == data
        assert generated[path] == (16384, hashlib.sha256(data).digest())


def test_roundtrip_uses_new_journal_and_excludes_independent_checks(
    bench, volumes, monkeypatch, capsys
):
    clock = 0
    journals = []
    journal, verify = bench.Journal, bench.verify

    def tick():
        nonlocal clock
        clock += 1
        return clock

    def open_journal(path):
        nonlocal clock
        clock += 10
        journals.append(journal(path))
        return journals[-1]

    def slow_verify(*args, **kwargs):
        nonlocal clock
        clock += 10
        verify(*args, **kwargs)

    monkeypatch.setattr(bench, "perf_counter", tick)
    monkeypatch.setattr(bench, "Journal", open_journal)
    monkeypatch.setattr(bench, "verify", slow_verify)
    run(bench, volumes, "--case", "small", "--files", "3")
    assert len(journals) == 2 and journals[0].path == journals[1].path
    assert clock == 48  # Eight counter reads, two journal opens and two independent checks.
    output = capsys.readouterr().out
    assert "small files=3 bytes=49152" in output
    assert "move=1.000s restore=1.000s" in output
    assert "move_files_per_s=3.00 restore_files_per_s=3.00 verified=yes" in output
    assert all(str(root) not in output and not list(root.iterdir()) for root in volumes)


@pytest.mark.parametrize("restoring", [False, True], ids=["parked", "restored"])
@pytest.mark.parametrize("change", ["rename", "resize", "same-size"])
def test_tampering_fails_independent_checks(bench, volumes, monkeypatch, capsys, restoring, change):
    engine_run = bench.Engine.run

    def tamper(self, *, restore=False):
        result = engine_run(self, restore=restore)
        if restore == restoring:
            move = result.moves[-1]
            path = Path(move.src if restore else move.dst)
            if change == "rename":
                path.rename(path.with_suffix(".changed"))
            elif change == "resize":
                path.write_bytes(b"short")
            else:
                data = bytearray(path.read_bytes())
                data[-1] ^= 1
                path.write_bytes(data)
        return result

    monkeypatch.setattr(bench.Engine, "run", tamper)
    with pytest.raises(RuntimeError, match="Restored" if restoring else "Parked") as caught:
        run(bench, volumes, "--case", "small", "--files", "2")
    assert "verified=yes" not in capsys.readouterr().out
    assert all(str(root) not in str(caught.value) and not list(root.iterdir()) for root in volumes)
