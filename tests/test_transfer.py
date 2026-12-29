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
