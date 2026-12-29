"""Fault injection uses independent journal connections and disposable local files."""

from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from borrowspace import engine, storage, transfer
from borrowspace.journal import Journal

DATA = b"original recording"
OTHER = b"X" * len(DATA)


@dataclass
class Rig:
    journal: Path
    src: Path
    dst: Path
    spare: Path
    disks: dict[Path, storage.Volume]

    def restart(self):
        return engine.Engine(Journal(self.journal))

    def park(self):
        parked = self.restart().run()
        assert parked.phase == "parked", parked.errors
        assert not self.src.exists() and self.dst.read_bytes() == DATA

    def restore(self):
        result = self.restart().run(restore=True)
        assert result.phase == "done", result.errors
        assert self.src.read_bytes() == DATA
        assert not self.restart().db.get()


@pytest.fixture
def rig(tmp_path_factory, monkeypatch):
    # Leave room for the parked folder and staging filename on MAX_PATH systems.
    tmp_path = tmp_path_factory.mktemp("r")
    pc, usb = tmp_path / "computer", tmp_path / "usb"
    src = pc / "photos" / "video.mp4"
    src.parent.mkdir(parents=True)
    src.write_bytes(DATA)
    usb.mkdir()
    disks = {
        p: storage.Volume(p, p.name, p.name, engine.RESERVE + 100, 2**32, "test") for p in (pc, usb)
    }

    def identify(path):
        for root, disk in disks.items():
            if path.is_relative_to(root):
                return disk
        raise OSError("Device unavailable")

    monkeypatch.setattr(storage, "volume", identify)
    monkeypatch.setattr(storage, "volume_key", lambda p: identify(p).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: list(disks.values()))
    job = engine.preview(src.parent, [src], [usb], disks[pc].free + len(DATA))
    rig = Rig(tmp_path / "session.db", src, Path(job.moves[0].dst), usb, disks)
    rig.restart().start(job)
    return rig


def test_corrupt_parked_file_same_length(rig):
    rig.park()
    rig.dst.write_bytes(OTHER)
    result = rig.restart().run(restore=True)
    assert result.errors and result.phase == "restoring"
    assert rig.dst.read_bytes() == OTHER and not rig.src.exists()
    assert not list(rig.src.parent.iterdir())
    rig.dst.write_bytes(DATA)
    rig.restore()


def test_new_file_at_original_path_survives_restore_attempt(rig):
    rig.park()
    rig.src.write_bytes(OTHER)
    assert rig.restart().run(restore=True).errors
    assert rig.src.read_bytes() == OTHER and rig.dst.read_bytes() == DATA
    rig.src.rename(rig.src.with_name("other.mp4"))
    rig.restore()


def test_different_drive_at_old_letter_and_reattach_elsewhere(rig):
    rig.park()
    original = rig.disks.pop(rig.spare)
    new_root = rig.spare.rename(rig.spare.with_name("reattached"))
    # A different disk at the old mount even has the same path and same bytes.
    rig.dst.parent.mkdir(parents=True)
    rig.dst.write_bytes(DATA)
    rig.disks[rig.spare] = replace(original, key="wrong-disk")
    assert rig.restart().run(restore=True).errors
    assert not rig.src.exists()
    rig.disks[new_root] = replace(original, root=new_root)
    rig.restore()
    assert rig.dst.read_bytes() == DATA
    assert not (new_root / rig.dst.relative_to(rig.spare)).exists()


def test_source_replaced_after_preview(rig):
    rig.src.rename(rig.src.with_name("earlier.mp4"))
    rig.src.write_bytes(OTHER)
    result = rig.restart().run()
    assert result.errors and not result.moves[0].digest
    assert not rig.dst.exists()
    assert rig.restart().run(restore=True).phase == "done"
    assert rig.src.read_bytes() == OTHER


def test_undo_does_not_claim_a_missing_unstarted_source_was_restored(rig):
    renamed = rig.src.rename(rig.src.with_name("other.mp4"))
    assert rig.restart().run().errors
    result = rig.restart().run(restore=True)
    assert result.phase == "done"
    assert result.moves[0].state == "untouched"
    assert not rig.src.exists() and renamed.read_bytes() == DATA


def test_spare_fills_after_preview(rig):
    original = rig.disks[rig.spare]
    rig.disks[rig.spare] = replace(original, free=engine.RESERVE + len(DATA) - 1)
    assert rig.restart().run().errors
    assert rig.src.read_bytes() == DATA and not rig.dst.exists()
    rig.disks[rig.spare] = original
    rig.park()


def test_foreign_file_created_during_publish(rig, monkeypatch):
    publish = transfer.publish

    def race(staging, target):
        if target == rig.dst:
            target.write_bytes(OTHER)
        publish(staging, target)

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "publish", race)
        assert rig.restart().run().errors
    assert rig.restart().run().errors
    assert rig.src.read_bytes() == DATA and rig.dst.read_bytes() == OTHER
    rig.dst.rename(rig.dst.with_name("foreign.mp4"))
    rig.park()
    rig.restore()
    assert rig.dst.with_name("foreign.mp4").read_bytes() == OTHER


class PowerLoss(BaseException):
    """Escape the engine's normal per-file error handling like an abrupt exit."""


@pytest.mark.parametrize("restoring", [False, True])
def test_crash_after_source_removed_before_state_saved(rig, monkeypatch, restoring):
    if restoring:
        rig.park()
    worker = rig.restart()
    record = worker.db.record

    def power_loss(sid, index, move):
        if move.state == ("home" if restoring else "parked"):
            raise PowerLoss()
        record(sid, index, move)

    monkeypatch.setattr(worker.db, "record", power_loss)
    with pytest.raises(PowerLoss):
        worker.run(restore=restoring)
    assert rig.src.exists() == restoring and rig.dst.exists() != restoring
    assert rig.restart().db.get().moves[0].digest
    # A checkpoint is not proof the surviving copy is intact. Retry verifies it.
    surviving = rig.src if restoring else rig.dst
    surviving.write_bytes(OTHER)
    assert rig.restart().run(restore=restoring).errors
    assert surviving.read_bytes() == OTHER
    surviving.write_bytes(DATA)
    if not restoring:
        rig.park()
    rig.restore()


def test_drive_swapped_at_last_progress_callback(rig):
    original = rig.disks[rig.spare]

    def swap(event):
        if event.stage == "Verified":
            rig.disks[rig.spare] = replace(original, key="replacement")

    result = rig.restart().run(progress=swap)
    assert result.errors and rig.src.read_bytes() == DATA
    rig.disks[rig.spare] = original
    rig.park()


def test_second_engine_cannot_finish_active_copy(rig):
    attempts = []

    def compete(event):
        if event.stage == "Copying" and not attempts:
            attempts.append(event)
            with pytest.raises(transfer.Conflict, match="already running"):
                rig.restart().run(restore=True)

    result = rig.restart().run(progress=compete)
    assert attempts and result.phase == "parked"
    rig.restore()


def test_manifest_publish_failure_leaves_no_partial(rig, monkeypatch):
    def unplug(staging, target):
        raise OSError("Failed to publish recovery map")

    with monkeypatch.context() as patch:
        patch.setattr(engine, "publish", unplug)
        assert rig.restart().run().errors
    assert rig.src.read_bytes() == DATA and not rig.dst.exists()
    assert not list(rig.spare.rglob("*.partial"))
    rig.park()
    rig.restore()


def test_unrecognized_recovery_map_is_never_overwritten_or_cleaned_up(rig):
    manifest = rig.dst.parent.parent / engine.INDEX
    manifest.parent.mkdir()
    manifest.write_bytes(OTHER)
    assert rig.restart().run().errors
    assert rig.src.read_bytes() == DATA and not rig.dst.exists()
    rig.restore()
    assert manifest.read_bytes() == OTHER


def test_checkpoint_without_publish_does_not_prove_original_is_intact(rig, monkeypatch):
    def interrupted(staging, target):
        assert target == rig.dst
        raise OSError("Interrupted before publishing the parked copy")

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "publish", interrupted)
        result = rig.restart().run()
    assert result.errors and result.moves[0].digest
    assert not rig.dst.exists() and rig.src.read_bytes() == DATA
    rig.src.write_bytes(OTHER)
    assert rig.restart().run(restore=True).errors
    assert rig.src.read_bytes() == OTHER
    rig.src.write_bytes(DATA)
    rig.restore()
