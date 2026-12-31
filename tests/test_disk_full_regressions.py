"""A failed local block write must not permanently pin the member drive."""

import errno
import os

import pytest

from borrowspace import transfer
from borrowspace.pool import jobs
from borrowspace.pool.store import Pool


@pytest.mark.parametrize("length", [0, 513])
@pytest.mark.parametrize("resume", [True, False], ids=["resume", "discard"])
def test_disk_full_during_block_write_releases_only_our_incomplete_bytes(
    tmp_path, monkeypatch, length, resume
):
    root = tmp_path.resolve()
    source = root / "holiday.dat"
    contents = os.urandom(16384)
    source.write_bytes(contents)
    pool = Pool(root / "catalog.db")
    drive = pool.add_drive(root)

    def no_space(stream):
        stream.flush()
        stream.truncate(length)
        raise OSError(errno.ENOSPC, "Disk full")

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "sync_file", no_space)
        with pytest.raises(OSError) as error:
            jobs.start_file(pool, source)
        assert error.value.errno == errno.ENOSPC
    pool.close()
    pool = Pool(root / "catalog.db")
    (job,) = jobs.pending(pool)
    assert not pool.items() and job.done == 0
    if resume:
        item = jobs.resume(pool, job.id, source)
        assert pool.read(item, 0, len(contents)) == contents
        pool.delete(item)
    else:
        jobs.discard(pool, job.id)
    assert source.read_bytes() == contents
    assert pool.pending_cleanup() == 0
    pool.remove_drive(drive.id)
    assert not drive.root.exists()
    pool.close()


def test_failed_write_never_removes_unrecognized_bytes(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    source = root / "record.dat"
    source.write_bytes(b"unchanged source")
    pool = Pool(root / "catalog.db")
    drive = pool.add_drive(root)

    def changed(stream):
        stream.seek(0)
        stream.write(b"unrelated")
        stream.truncate()
        raise OSError(errno.EIO, "Device error")

    with monkeypatch.context() as patch:
        patch.setattr(transfer, "sync_file", changed)
        with pytest.raises(OSError) as error:
            jobs.start_file(pool, source)
        assert error.value.errno == errno.EIO
    (job,) = jobs.pending(pool)
    jobs.discard(pool, job.id)
    assert source.read_bytes() == b"unchanged source"
    assert pool.pending_cleanup() == 1
    assert any(p.read_bytes() == b"unrelated" for p in drive.root.iterdir())
    pool.close()
