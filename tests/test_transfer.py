import os

import pytest

from borrowspace import transfer


def move(a, b, expected="", checkpoint=lambda h: None, tick=lambda *_: None, **kwargs):
    return transfer.relocate(
        a, b, size=a.stat().st_size, expected=expected, checkpoint=checkpoint, tick=tick, **kwargs
    )


@pytest.fixture
def pair(tmp_path):
    a, b = tmp_path / "Résumé 森.mp4", tmp_path / "spare.mp4"
    a.write_bytes(b"hello" * 900000)
    return a, b


def test_roundtrip(pair):
    a, b = pair
    data = a.read_bytes()
    timestamp = a.stat().st_mtime_ns
    h = move(a, b)
    assert not a.exists() and b.read_bytes() == data
    move(b, a, h)
    assert a.read_bytes() == data and not b.exists()
    assert a.stat().st_mtime_ns == timestamp


def test_restore_uses_recorded_mtime_when_spare_loses_precision(pair):
    a, b = pair
    timestamp = a.stat().st_mtime_ns
    digest = move(a, b)
    # Simulate a spare filesystem that stores modification times in two-second steps.
    rounded = timestamp - timestamp % 2_000_000_000
    if rounded == timestamp:
        rounded -= 2_000_000_000
    os.utime(b, ns=(b.stat().st_atime_ns, rounded))
    assert b.stat().st_mtime_ns != timestamp

    move(b, a, digest, restore_mtime=timestamp)
    assert a.stat().st_mtime_ns == timestamp
    assert not b.exists()


def test_restore_leaves_existing_identical_file_metadata_alone(pair):
    a, b = pair
    timestamp = a.stat().st_mtime_ns
    digest = move(a, b)
    a.write_bytes(b.read_bytes())
    os.utime(a, ns=(timestamp, timestamp - 10_000_000_000))
    existing = a.stat().st_mtime_ns

    move(b, a, digest, restore_mtime=timestamp)
    assert a.stat().st_mtime_ns == existing


def test_unsupported_staging_file_is_discarded_before_checkpoint(pair, monkeypatch):
    a, b = pair
    original = a.read_bytes()
    recorded = []
    validate = transfer.validate_file

    def reject_staged_copy(path):
        if path.suffix == ".partial":
            raise ValueError("Inherited compression")
        return validate(path)

    monkeypatch.setattr(transfer, "validate_file", reject_staged_copy)
    with pytest.raises(ValueError, match="Inherited compression"):
        move(a, b, checkpoint=recorded.append)
    assert not recorded
    assert a.read_bytes() == original
    assert list(a.parent.iterdir()) == [a]


def test_cancel_during_copy(pair):
    a, b = pair

    def pause(*_):
        raise transfer.Halt

    with pytest.raises(transfer.Halt):
        move(a, b, tick=pause)
    assert a.exists() and not b.exists()
    assert len(list(a.parent.iterdir())) == 1


def test_publish_race(pair):
    a, b = pair
    with pytest.raises(OSError):
        move(a, b, checkpoint=lambda _: b.write_bytes(b"somebody else"))
    assert a.exists() and b.read_bytes() == b"somebody else"


def test_disk_full(pair, monkeypatch):
    a, b = pair

    def fail(*_):
        raise OSError("full")

    monkeypatch.setattr(transfer.os, "fsync", fail)
    with pytest.raises(OSError, match="full"):
        move(a, b)
    assert a.exists() and not b.exists()


def test_changed_source(pair):
    a, b = pair
    with pytest.raises(transfer.Conflict):
        move(a, b, original=("other", a.stat().st_mtime_ns))
    assert a.exists() and not b.exists()


@pytest.mark.skipif(os.name == "nt", reason="Unix permissions")
def test_private_file_permissions_survive_both_directions(pair):
    a, b = pair
    a.chmod(0o600)
    digest = move(a, b)
    assert b.stat().st_mode & 0o777 == 0o600
    move(b, a, digest)
    assert a.stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(os.name == "nt", reason="Unix exclusive rename")
def test_publish_uses_a_single_rename_without_leaving_hard_links(pair, monkeypatch):
    a, b = pair
    monkeypatch.setattr(os, "link", lambda *a, **k: pytest.fail("Unexpected hard link"))
    transfer.publish(a, b)
    assert not a.exists() and b.stat().st_nlink == 1
    a.write_bytes(b"new contents")
    with pytest.raises(FileExistsError):
        transfer.publish(a, b)
    assert b.read_bytes() == b"hello" * 900000 and a.read_bytes() == b"new contents"


def test_cancel_at_verification_and_retry(pair):
    a, b = pair
    recorded = []

    def pause(phase, n):
        if phase == "Verifying":
            raise transfer.Halt

    with pytest.raises(transfer.Halt):
        move(a, b, tick=pause, checkpoint=recorded.append)
    assert a.read_bytes() == b.read_bytes()
    move(a, b, expected=recorded[0])
    assert not a.exists()
    b.write_bytes(b"edited")
    with pytest.raises(transfer.Conflict):
        move(b, a, expected=recorded[0])
    assert not a.exists() and b.read_bytes() == b"edited"


@pytest.mark.skipif(os.name != "nt", reason="Windows sharing")
def test_lock_content_while_copying(pair):
    a, b = pair

    def attempt_edit(phase, n):
        if phase == "Copying":
            with pytest.raises(PermissionError):
                a.open("r+b").close()

    move(a, b, tick=attempt_edit)
