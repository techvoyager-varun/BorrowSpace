<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="../SECURITY.md">Safety</a> &nbsp; · &nbsp; <a href="PERFORMANCE.md">Benchmarks</a>
</p>

# How Borrow Space moves a file

| Storage | How it works | Where to look |
| :--- | :--- | :--- |
| **Make space** | Whole files, a local session journal and a map on each spare | [Follow a local move](#1-find-a-fit) |
| **Virtual drive** | Encrypted parts and a catalog that maps each file across local drives | [Follow a virtual file](#virtual-drive) |
| **Wireless** | Encrypted files on another computer and a private key library on the borrower | [Wireless transfers](#wireless-transfers) |

Follow a single file, `Summer/Trip.mp4`, from the selected folder to a
spare drive and back. The app can track one active session at a time.

## 1. Find a fit

The [scanner](../src/borrowspace/storage.py) looks for ordinary local files.
It skips empty files, links and many special folders. The preview checks
file identity, size and volume again before asking the
[planner](../src/borrowspace/planner.py) to assign whole files to drives.

The planner works with byte counts. It subtracts 64 MiB from each spare's
available space and respects the filesystem's per-file limit. It favors
less excess space, then fewer files. For many files of the same size, it
counts how many fit on each drive. More complex searches have a work limit,
so the preview may overshoot or miss a possible fit.

**A preview does not move data.** Change the goal or exclude any files
you want to keep. Recheck the entire plan before approving.

## 2. Record the plan

When you confirm, the [journal](../src/borrowspace/journal.py) records original
and temporary paths, file identities, drive IDs and sizes in a local SQLite
database. Before using a spare, the app writes and checks its recovery map.

```text
Selected folder                     Spare drive
└── Summer/                         └── BorrowSpace-<session ID>/
    └── Trip.mp4                        ├── RESTORE.json
                                        └── 00000/
                                            └── Trip.mp4
```

Numbered folders keep files with identical names separate. In this example,
the version 2 map contains this entry under `files`.

```json
{
  "relative": "Summer/Trip.mp4",
  "stored": "00000/Trip.mp4",
  "bytes": 24000000
}
```

The map describes **planned** locations. A file listed there may still be
at home. The local journal tracks progress and checksums.

## 3. Copy, verify and release

The [transfer engine](../src/borrowspace/engine.py) handles up to eight files
of 1 MiB or less together. It can also process two consecutive
larger files together when they use different spare drives. Each
[file operation](../src/borrowspace/transfer.py) follows the same order.

| Step | What happens to `Trip.mp4` | If work stops here |
| --- | --- | --- |
| Stage | Read the source, hash the bytes and flush a new temporary copy. | The original remains. A partial copy may exist. |
| Save | Commit the staged SHA-256 checksums in one durable journal transaction. | The original remains. The journal can hold a checksum even before publication. |
| Publish | Give the staged file its final name without replacing an existing file. | Both copies may exist. |
| Verify | Reopen the destination and compare its size and SHA-256. Check both file identities and volumes again. | A mismatch stops removal of that source. |
| Release | Remove that source and record the outcome of the group. | The verified copy can be on the spare before the status changes. |

A group shares journal writes. Each file has its own checksum and outcome.
One file can need attention while others finish. On Windows the app removes
the source through the open file handle.

## 4. Use a file before restoring

**Save a copy** works after the session reaches **Files on spare drives**.
The app checks the source against its saved SHA-256 and reads the staged bytes
back before giving the copy its final name. It verifies the published file
again. It leaves the parked file, map and restore plan in place.

If the final check fails, set the unverified copy aside. Retry in a new
folder. [Opening a verified copy](USING-FILES.md) creates no link between
your edits and the parked file.

## 5. Restore or undo

**Restore files** copies from the spare back to the original folder. The
checks run in the same order as on the way out. **Undo moves** returns
files already moved and leaves untouched originals alone. On retry, the app
uses saved checksums to reconcile duplicate or surviving copies. A different
file at an original location requires your attention.

When the session finishes, the app tries to remove matching recovery maps
and empty numbered folders. It leaves unrelated files in place. The journal
keeps a limited summary and removes completed file records.

## Virtual drive

The [virtual drive](VIRTUAL-DRIVE.md) has its own catalog and never removes
the source of an import. It can store one logical file in multiple locations.

| Operation | How Virtual drive handles it |
| --- | --- |
| Place | Alternate 1 MiB blocks across available locations. Skip a location when the next block exceeds its limit or free space after the reserve. |
| Protect | Encrypt with a per-file AES-256-GCM key and a fresh nonce per block. Authenticate the file ID, position, storage ID, block ID and length. Each block adds 28 bytes before filesystem overhead. |
| Stage | Record cleanup entries before writing. Flush each new block and read it back to check its SHA-256 digest. At most four block writes run together. |
| Publish | Commit the new block map and revision together in SQLite. Until then the old revision remains readable. Clean up previous blocks only after commit. |
| Read | Locate the blocks covering the requested byte range. Check their identity, length, digest and authentication tags before returning plaintext. |
| Edit | Write replacement blocks for the affected range. One write commits at a time. An application saving in multiple calls can still leave a partially edited file if it stops. |
| Recover | An interrupted operation can leave unreferenced blocks. Cleanup requires the original volume, marker and known digest. Altered files remain untouched. |

The [0.4.0 preview](WIRELESS-DRIVE.md) supports a mix of local and
wireless locations. The planner counts complete encrypted blocks and the
largest usable remainder. Two half-block gaps cannot hold one full block.
The host verifies uploaded ciphertext before confirming a write.
An interrupted read can retry once. If an upload loses its confirmation,
the previous file map stays in place and cleanup checks the staged object
against its recorded digest after reconnection.

This is capacity pooling without redundancy. The catalog and every drive
holding a part of the file must survive. A library backup is a snapshot.
Recovery verifies every referenced block before committing the replacement
catalog. The encrypted snapshot size limit is 64 MiB.

[Catalog](../src/borrowspace/pool/store.py) · [Block format](../src/borrowspace/pool/blocks.py) · [Recovery](../src/borrowspace/pool/recovery.py)

## Wireless transfers

1. The [host](../src/borrowspace/wireless/peer.py) listens on the private
   adapter you select. The invitation carries the address, a SHA-256
   certificate fingerprint and a random single-use secret. The borrower
   checks the fingerprint before sending the secret over TLS 1.3.
2. The [library](../src/borrowspace/wireless/library.py) assigns a fresh
   AES-256-GCM key to each object. Each 256 KiB block uses its index as a
   12-byte nonce. The object ID and original length are authenticated.
   The host checks the encrypted bytes after publishing to disk. The
   borrower keeps the original after upload.
3. **Read** requests only the blocks needed and verifies their authentication
   tags. [Browser access](../src/borrowspace/wireless/access.py) and the
   [optional folder](../src/borrowspace/wireless/mount.py) use a temporary
   single-file link bound to the borrower’s loopback address.
4. **Free space** requires a key backup. It reads and verifies the entire
   encrypted copy and compares it against the local file before removal.
   [Bring back or recover a file](WIRELESS.md#reconnect-or-change-computers)
   while connected to the original storage folder.

## What the recovery tests check

These tests use generated files in temporary folders and simulate drive
identities. They check the bytes on disk as well as the session status.

| Interruption or conflict | Expected result |
| --- | --- |
| [The group cannot save its checksums](../tests/test_groups.py) | The original files remain in place. The group can be retried. |
| [The process exits after removing the sources](../tests/test_process_recovery.py) | A new process reads the saved checksums and finishes the move or restore. The original bytes return and unrelated files remain. |
| [A different drive takes the old drive letter](../tests/test_recovery.py) | Restore pauses. Reconnecting the original drive under a new letter lets it continue. |
| [A working copy changes during verification](../tests/test_access.py) | **Save a copy** reports a failure. The parked file, map and session remain unchanged. |
| [Saving the history summary fails](../tests/test_journal.py) | The journal keeps the active session and its recovery details. |

> [!CAUTION]
> A process interruption leaves the drives powered. These tests cannot
> predict what a device will retain after power loss or hardware failure.
> A checksum can detect changed bytes. Keep a separate backup.

[Resume or undo a transfer](RECOVERY.md#resume-or-undo-a-transfer) ·
[Manual recovery](RECOVERY.md#manual-recovery) ·
[Storage and privacy](PRIVACY.md)
