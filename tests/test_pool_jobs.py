"""Interruptions, source changes, capacity and conditional responses for split transfers."""

import errno
import io
import os
import sqlite3
import ssl
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from borrowspace.pool import download, jobs
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.store import Pool
from borrowspace.transfer import Halt
from borrowspace.wireless.peer import Host, PoolPeer

LINK = "https://files.example/video?ticket=secret-link"
TAG = '"unique-private-tag"'
CAP = BLOCK + OVERHEAD


@pytest.fixture
def sample(tmp_path):
    root = tmp_path.resolve()
    source = root / "trip.dat"
    source.write_bytes(os.urandom(BLOCK * 2 + 17))
    pool = Pool(root / "index.sqlite")
    pool.add_drive(root, 4 * CAP)
    try:
        yield pool, source
    finally:
        pool.close()


def pause(done, total):
    if done >= BLOCK:
        raise Halt


def test_pause_reopen_resume_while_keep_original_and_name_reserved(sample):
    pool, source = sample
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (first,) = jobs.pending(pool)
    assert (first.name, first.size, first.done) == (source.name, source.stat().st_size, BLOCK)
    assert pool.items() == [] and pool.drives()[0].used == first.reserved == CAP
    assert pool.cleanup() == 0
    with pytest.raises(FileExistsError, match="transfer"):
        pool.create(source.name.upper())
    with pytest.raises(ValueError, match="Remove all"):
        pool.remove_drive(pool.drives()[0].id)
    with pytest.raises(ValueError, match="large enough"):
        pool.set_limit(pool.drives()[0].id, BLOCK)
    assert str(source).encode() not in pool.path.read_bytes()
    reopened = Pool(pool.path)
    assert jobs.pending(reopened) == [first]
    with pytest.raises(Halt):
        jobs.resume(reopened, first.id, source, pause)
    item = jobs.resume(reopened, first.id, source)
    assert jobs.pending(reopened) == []
    assert reopened.read(item, 0, item.size) == source.read_bytes()
    assert reopened.drives()[0].used == item.size + 3 * OVERHEAD
    with pytest.raises(ValueError, match="no longer"):
        jobs.discard(reopened, first.id)
    assert reopened.items() == [item]


def test_queued_files_survive_restart_and_resume_independently(sample):
    pool, source = sample
    second = source.with_name("notes.txt")
    third = source.with_name("photos.bin")
    second.write_bytes(b"one")
    third.write_bytes(b"two")
    first_id, notes_id, photos_id = jobs.queue_files(pool, [source, second, third])
    assert jobs.count(pool) == 3
    with pytest.raises(Halt):
        jobs.resume(pool, first_id, source, pause)
    reopened = Pool(pool.path)
    rows = {r.id: r for r in jobs.pending(reopened)}
    assert rows[first_id].done == BLOCK
    assert rows[notes_id].done == rows[photos_id].done == 0
    records = [rows[notes_id], rows[photos_id]]
    assert jobs.match_files(records, [third, second]) == [second, third]
    with pytest.raises(ValueError, match="exactly"):
        jobs.match_files(records, [third, third])
    second.write_bytes(b"changed")
    with pytest.raises(ValueError, match="same source"):
        jobs.resume(reopened, notes_id, second)
    item = jobs.resume(reopened, photos_id, third)
    assert reopened.read(item, 0, item.size) == third.read_bytes()
    assert str(second).encode() not in reopened.path.read_bytes()
    with pytest.raises(ValueError, match="no longer"):
        jobs.discard_many(reopened, [first_id, photos_id])
    assert jobs.count(reopened) == 2
    jobs.discard_many(reopened, [first_id, notes_id])
    assert not jobs.pending(reopened)
    assert reopened.items() == [item]


def test_queue_preflight_rolls_back_all_names_and_version(sample):
    pool, source = sample
    with pool._db() as db:
        before = db.execute("PRAGMA user_version").fetchone()[0]
    with pytest.raises(FileExistsError):
        jobs.queue_files(pool, [source, source])

    def cancel(done, total):
        if done:
            raise Halt

    with pytest.raises(Halt):
        jobs.queue_files(pool, [source, source], cancel)
    assert jobs.count(pool) == 0
    with pool._db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == before


def test_local_checkpoint_rechecks_volume_but_accepts_transient_device_change(sample, monkeypatch):
    pool, source = sample
    before = jobs.transfer._identity
    volume_key = jobs.storage.volume_key
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (record,) = jobs.pending(pool)

    def wrong_volume(path):
        return "another-volume" if path == source else volume_key(path)

    monkeypatch.setattr(jobs.storage, "volume_key", wrong_volume)
    with pytest.raises(ValueError, match="same source"):
        jobs.resume(pool, record.id, source)
    monkeypatch.setattr(jobs.storage, "volume_key", volume_key)

    def remounted(info):
        meta = before(info)
        return (*meta[:3], 1234567, *meta[4:])

    monkeypatch.setattr(jobs.transfer, "_identity", remounted)
    item = jobs.resume(pool, record.id, source)
    assert pool.read(item, 0, item.size) == source.read_bytes()


def test_preexisting_local_checkpoint_keeps_its_original_fingerprint(sample):
    pool, source = sample
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (record,) = jobs.pending(pool)
    legacy = jobs._local_id(source, source.stat(), legacy=True)
    with pool._db() as db, db:
        db.execute("UPDATE transfer_jobs SET source_id=? WHERE id=?", (legacy, record.id))
    item = jobs.resume(pool, record.id, source)
    assert pool.read(item, 0, item.size) == source.read_bytes()


def test_pinned_destination_applies_only_to_the_remaining_blocks(sample):
    pool, source = sample
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (record,) = jobs.pending(pool)
    with pytest.raises(OSError, match="selected destination"):
        jobs.resume(pool, record.id, source, destination="missing")
    assert jobs.pending(pool) == [record]
    shared = source.parent / "additional"
    shared.mkdir()
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        extra = pool.add_wireless(PoolPeer.connect(host.invite, loopback=True), CAP)
        with pytest.raises(OSError) as err:
            jobs.resume(pool, record.id, source, destination=extra.id)
        assert err.value.errno == errno.ENOSPC
        assert [d.used for d in pool.drives()] == [CAP, CAP]
        item = jobs.resume(pool, record.id, source, destination=pool.drives()[0].id)
        assert [d.used for d in pool.drives()] == [CAP + 17 + OVERHEAD, CAP]
        assert pool.read(item, 0, item.size) == source.read_bytes()
    finally:
        pool.close()
        host.close()


def test_source_replaced_or_first_block_changed(sample, monkeypatch):
    pool, source = sample
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (record,) = jobs.pending(pool)
    info = source.stat()
    source.write_bytes(b"z" * (record.size - 1))
    with pytest.raises(ValueError, match="same source"):
        jobs.resume(pool, record.id, source)
    # A preserved timestamp cannot substitute for checking the bytes on resume.
    source.write_bytes(b"x" * record.size)
    original = jobs.transfer._identity
    before = original(info)
    monkeypatch.setattr(jobs.transfer, "_identity", lambda *_: before)
    with pytest.raises(ValueError, match="source file changed"):
        jobs.resume(pool, record.id, source)
    assert pool.items() == []
    assert jobs.pending(pool) == [record]
    jobs.discard(pool, record.id)
    assert jobs.pending(pool) == [] and not pool.drives()[0].used
    assert not list(pool.drives()[0].root.glob("*.bsc"))
    assert source.read_bytes() == b"x" * record.size


def test_space_exhaustion_add_computer_for_tail(sample):
    pool, source = sample
    pool.set_limit(pool.drives()[0].id, 2 * CAP)
    with pytest.raises(OSError) as error:
        jobs.start_file(pool, source)
    assert error.value.errno == errno.ENOSPC
    (record,) = jobs.pending(pool)
    assert record.done == 2 * BLOCK
    other = source.parent / "other"
    other.mkdir()
    host = Host(other, "127.0.0.1", loopback=True).start()
    try:
        peer = PoolPeer.connect(host.invite, loopback=True)
        pool.add_wireless(peer, 17 + OVERHEAD)
        item = jobs.resume(pool, record.id, source)
        assert item.drives == 2
        assert [d.used for d in pool.drives()] == [2 * CAP, 17 + OVERHEAD]
        assert pool.read(item, 0, item.size) == source.read_bytes()
        assert jobs.pending(pool) == []
    finally:
        pool.close()
        host.close()


def test_pending_wireless_storage_cannot_be_reused_or_forgotten(sample):
    pool, source = sample
    shared = source.parent / "shared"
    shared.mkdir()
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        peer = PoolPeer.connect(host.invite, loopback=True)
        remote = pool.add_wireless(peer, CAP)
        pool.set_policy("spare")
        with pytest.raises(Halt):
            jobs.start_file(pool, source, pause)
        (record,) = jobs.pending(pool)
        assert record.locations == (remote.label,)
        assert jobs.affected(pool, remote.id) == 1 and not pool.affected(remote.id)
        pool.disconnect(remote.id)
        with pytest.raises(OSError, match="Reconnect"):
            jobs.resume(pool, record.id, source)
        assert jobs.pending(pool) == [record]
        jobs.discard(pool, record.id)
        assert not jobs.pending(pool) and pool.pending_cleanup() == 1
        with pytest.raises(ValueError, match="Remove all"):
            pool.remove_drive(remote.id)
    finally:
        pool.close()
        host.close()
    host = Host(shared, "127.0.0.1", loopback=True).start()
    try:
        pool.reconnect(remote.id, PoolPeer.connect(host.invite, loopback=True))
        assert pool.cleanup() == 0
        assert not list(shared.rglob("*.bsw"))
        pool.remove_drive(remote.id)
        with pool._db() as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 3
    finally:
        pool.close()
        host.close()


def test_paused_blocks_charge_quota_and_are_excluded_from_backups(sample):
    from borrowspace.pool.recovery import _snapshot

    pool, source = sample
    disk = pool.drives()[0].id
    pool.set_limit(disk, 2 * CAP)
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    assert jobs.affected(pool, disk) == 1
    other = source.with_name("other.dat")
    other.write_bytes(b"v" * (BLOCK + 1))
    with pytest.raises(OSError) as err:
        pool.store(other)
    assert err.value.errno == errno.ENOSPC
    other.write_bytes(b"visible")
    item = pool.store(other)
    with pytest.raises(FileExistsError):
        pool.rename(item, source.name)
    assert pool.drives()[0].used == CAP + len(b"visible") + OVERHEAD
    destination = source.with_suffix(".bspool")
    password = "check completed files only"
    pool.backup(destination, password)
    _, files, parts, *_ = _snapshot(destination, password)
    assert [row[1] for row in files] == [other.name]
    assert [row[0] for row in parts] == [item.id]
    assert not pool.needs_backup()
    pool.set_limit(disk, 4 * CAP)
    (record,) = jobs.pending(pool)
    jobs.resume(pool, record.id, source)
    assert pool.needs_backup()


def test_initial_pause_prevents_recovery_over_job_even_without_a_drive(sample):
    pool, source = sample

    def immediate(*args):
        raise Halt

    with pytest.raises(Halt):
        jobs.start_file(pool, source, immediate)
    (record,) = jobs.pending(pool)
    assert record.reserved == 0 and record.locations == ()
    pool.remove_drive(pool.drives()[0].id)
    with pytest.raises(ValueError, match="empty library"):
        pool.recover(source.with_name("unused.bspool"), "example password")
    assert jobs.pending(pool) == [record]
    jobs.discard(pool, record.id)
    assert not jobs.pending(pool)


@pytest.mark.parametrize("stored", [True, False])
def test_crash_reconcile_unknown_result(sample, stored):
    pool, source = sample
    program = """
import os,sys
from pathlib import Path
from borrowspace.pool import jobs
from borrowspace.pool.store import Pool
real_write = jobs.write_block
def interrupt(*args):
    if sys.argv[3] == 'True':
        real_write(*args)
    os._exit(73)
jobs.write_block = interrupt
jobs.start_file(Pool(sys.argv[1]), Path(sys.argv[2]))
"""
    result = subprocess.run(
        [sys.executable, "-c", program, str(pool.path), str(source), str(stored)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        timeout=40,
    )
    assert result.returncode == 73
    (record,) = jobs.pending(pool)
    assert record.done == 0 and record.reserved == CAP
    assert not pool.items() and not pool.pending_cleanup()
    initial = list(pool.drives()[0].root.glob("*.bsc"))
    assert bool(initial) == stored
    item = jobs.resume(pool, record.id, source)
    assert pool.read(item, 0, item.size) == source.read_bytes()
    assert not jobs.pending(pool) and not pool.pending_cleanup()
    final = list(pool.drives()[0].root.glob("*.bsc"))
    assert len(final) == item.parts and set(initial) <= set(final)


def test_initial_checkpoint_failure_does_not_upgrade_legacy_catalog(sample):
    pool, source = sample
    with pool._db() as db, db:
        before = db.execute("PRAGMA user_version").fetchone()[0]
        db.execute("""CREATE TRIGGER deny BEFORE INSERT ON transfer_jobs
                    BEGIN SELECT RAISE(ABORT,'checkpoint failed'); END;""")
    with pytest.raises(sqlite3.IntegrityError, match="checkpoint failed"):
        jobs.start_file(pool, source)
    assert not jobs.pending(pool) and not pool.items()
    with pool._db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == before


def test_publication_rolls_back_checkpoint_and_name_together(sample):
    pool, source = sample
    with pool._db() as db, db:
        db.execute("""CREATE TRIGGER stop BEFORE INSERT ON parts
                    BEGIN SELECT RAISE(ABORT,'publication failed'); END;""")
    with pytest.raises(sqlite3.IntegrityError, match="publication failed"):
        jobs.start_file(pool, source)
    (record,) = jobs.pending(pool)
    assert record.done == record.size and not pool.items()
    with pool._db() as db, db:
        db.execute("DROP TRIGGER stop")
    item = jobs.resume(pool, record.id, source)
    assert pool.read(item, 0, item.size) == source.read_bytes()
    assert not jobs.pending(pool)


def test_corrupt_checkpoint_never_published_or_deleted(sample):
    pool, source = sample
    with pytest.raises(Halt):
        jobs.start_file(pool, source, pause)
    (record,) = jobs.pending(pool)
    (block,) = pool.drives()[0].root.glob("*.bsc")
    block.write_bytes(b"other contents")
    with pytest.raises(OSError, match="damaged"):
        jobs.resume(pool, record.id, source)
    assert not pool.items()
    jobs.discard(pool, record.id)
    assert block.read_bytes() == b"other contents" and pool.pending_cleanup() == 1


def response(data, tag=TAG, *, start=0, end=None, size=None):
    full = size or len(data)
    headers = ["HTTP/1.1 206 Partial Content" if start else "HTTP/1.1 200 OK"]
    headers.append(f"Content-Length: {full - start}")
    if start:
        headers.append(f"Content-Range: bytes {start}-{end or full - 1}/{full}")
    if tag:
        headers.append("ETag: " + tag)
    return ("\r\n".join(headers) + "\r\n\r\n").encode() + data[start:]


@pytest.fixture
def server(monkeypatch):
    replies = []
    requests = []

    def connect(client):
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(replies.pop(0))
        sock.sendall.side_effect = requests.append
        client.sock = sock

    monkeypatch.setattr(download._Connection, "connect", connect)
    monkeypatch.setattr(download, "_tls", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    return replies, requests


def test_https_resume_partial_body_without_replaying_url_or_tag(sample, server):
    pool, source = sample
    data = source.read_bytes()
    replies, requests = server
    replies.append(response(data)[:-18])
    with pytest.raises(OSError, match="entire file"):
        jobs.start_download(pool, LINK, "movie.mp4")
    (saved,) = jobs.pending(pool)
    assert saved.done == BLOCK and saved.web
    for value in (b"secret-link", b"unique-private-tag", b"files.example"):
        assert value not in pool.path.read_bytes()
    replies.extend([response(data), response(data, start=BLOCK)])
    item = jobs.resume(Pool(pool.path), saved.id, LINK)
    assert pool.read(item, 0, item.size) == data
    assert len(requests) == 3
    assert all(b"If-Range:" not in req for req in requests[:2])
    assert f"Range: bytes={BLOCK}-\r\n".encode() in requests[-1]
    assert f"If-Range: {TAG}\r\n".encode() in requests[-1]
    assert not jobs.pending(pool)


@pytest.mark.parametrize("tag", ["", 'W/"id"', "unquoted", '"one"\r\nETag: "two"'])
def test_https_requires_strong_validator_before_reserving(sample, server, tag):
    pool, _ = sample
    server[0].append(response(b"data", tag))
    with pytest.raises(ValueError, match="strong version tag"):
        jobs.start_download(pool, LINK, "movie.mp4")
    assert not jobs.pending(pool) and not pool.items()


@pytest.mark.parametrize(
    "changed", ["url", "tag", "reply", "end", "offset", "total", "ignored", "redirect"]
)
def test_https_refuse_splice_or_redirect_with_validator(sample, server, changed):
    pool, source = sample
    data = source.read_bytes()
    replies, requests = server
    replies.append(response(data))
    with pytest.raises(Halt):
        jobs.start_download(pool, LINK, "movie.mp4", pause)
    (record,) = jobs.pending(pool)
    replies.append(response(data, '"new"' if changed == "tag" else TAG))
    if changed == "ignored":
        replies.append(response(data))
    elif changed == "redirect":
        replies.append(b"HTTP/1.1 302 Found\r\nLocation: https://other.example/file\r\n\r\n")
    else:
        replies.append(
            response(
                data,
                tag='"new"' if changed == "reply" else TAG,
                start=BLOCK + int(changed == "offset"),
                size=len(data) + int(changed == "total"),
                end=len(data) - 1 - int(changed == "end"),
            )
        )
    with pytest.raises(ValueError) as caught:
        jobs.resume(pool, record.id, LINK + "x" if changed == "url" else LINK)
    assert not any(x in str(caught.value) for x in ("secret-link", "unique-private-tag"))
    assert len(requests) == (2 if changed in ("url", "tag") else 3)
    assert not pool.items() and jobs.pending(pool) == [record]
