<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="../SECURITY.md">Safety</a> &nbsp; · &nbsp; <a href="PERFORMANCE.md">Benchmarks</a>
</p>

# How Borrow Space moves a file

| Storage | How it works | Where to look |
| :--- | :--- | :--- |
| **Make space** | Whole files, a local session journal and a map on each spare | [Follow a local move](#1-find-a-fit) |
| **Virtual drive** | Encrypted parts and a catalog that maps each file across local drives and computers | [Follow a virtual file](#virtual-drive) |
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

For an installer, the [Update calculator](UPDATES.md) estimates how much
to move from the peak free-space requirement. A permanent increase can
still prevent a full restore. Enter it separately to estimate how many
files will fit after installation.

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

[What fits?](UPDATES.md#restore-priority-files) proposes the smallest
eligible files first, using current free space and your chosen margin.
**Restore selected** returns only the chosen files. The session stays open
until the rest return or their status is resolved.

When the session finishes, the app tries to remove matching recovery maps
and empty numbered folders. It leaves unrelated files in place. The journal
keeps a limited summary and removes completed file records.

## Virtual drive

The [virtual drive](VIRTUAL-DRIVE.md) has its own catalog and never removes
the source of an import. It can store one logical file in multiple locations.

| Operation | How Virtual drive handles it |
| --- | --- |
| Place | By default, alternate blocks of up to 1 MiB across available locations. [Placement rules](STORAGE-TOOLS.md#choose-a-destination-for-new-files) can prefer local drives or leave the first location until last. Each block must fit within the remaining limit and free space after the reserve. |
| Protect | Encrypt with a per-file AES-256-GCM key and a fresh nonce per block. Authenticate the file ID, position, storage ID, block ID and length. Each block adds 28 bytes before filesystem overhead. |
| Stage | Record cleanup entries before writing. Flush each new block and read it back to check its SHA-256 digest. At most four block writes run together. |
| Publish | Commit the new block map and revision together in SQLite. Until then the old revision remains readable. Clean up previous blocks only after commit. |
| Read | Locate the blocks covering the requested byte range. Check their identity, length, digest and authentication tags before returning plaintext. |
| Edit | Write replacement blocks for the affected range. Extra offline or protection copies prevent content edits. An application saving in multiple calls can still leave a partially edited file if it stops. |
| Recover | An interrupted operation can leave unreferenced blocks. Cleanup requires the original volume, marker and known digest. Altered files remain untouched. |

### The Overview dashboard

The dashboard reads the active catalog. It groups primary parts and extra
copies by storage location so the same file can appear under multiple
devices. **Show all** clears both the device filter and filename search.
The capacity bar counts online locations. A location's limit and reserve
constrain its contribution. Use **Refresh** to update remote capacity.

[Balancing](BALANCE.md) moves eligible parts only to the destinations you
select. Replacement can use a surviving verified copy when a location
is missing. Both actions stage new parts before switching the catalog.
A separate backup is still essential.

### Placement across computers

A [wireless virtual drive](WIRELESS-DRIVE.md) can use local folders and
multiple [paired computers](WIRELESS-DRIVE.md#use-more-than-one-host)
together. For each location, the planner applies the
disk reserve, remaining library limit and, for a computer, the host’s
remaining allowance. It counts how many full encrypted blocks fit and
adds the largest usable remainder for the final block. Two half-block
gaps cannot hold one full block.

For example, a 20 GB file needs 19,074 blocks and 534,072 bytes of
encryption overhead. [Limits of 5 GB and 16 GB](WIRELESS-DRIVE.md#why-allow-16-gb-for-a-15-gb-share)
allow an uneven split with room for overhead. The total available space
and the maximum size of a single file can differ.

| Event | How the paired computers respond |
| --- | --- |
| Pairing | After checking the pinned TLS certificate, the borrower exchanges a single-use invitation for an in-memory reconnect credential. The catalog keeps the storage folder ID. |
| Read | The reader can retain eight verified blocks in memory. During sequential wireless reads it adapts from one to six blocks ahead. A seek invalidates the old read-ahead plan. |
| Interrupted read or explicit **Refresh** | The host allows up to 30 seconds after detecting a dropped connection. One retry must reach the same pinned host and storage folder. **Stop sharing** revokes access. |
| Upload | The host writes and verifies the encrypted bytes before acknowledging the block. A lost confirmation leaves the previous file map in place. |
| Cleanup | After reconnection, cleanup checks the staged object against its recorded digest. A missing object counts as already removed only after checking the original storage folder. Changed objects stay in place. |

The invitation retry window applies to one-time connections. A host that
starts [trusted sharing](TRUSTED.md) can accept its approved borrower
again until sharing stops. Automatic reconnect requires a local unlock
each time the borrower opens the virtual drive.

### Offline access and protection

With one copy of each part, all locations holding those parts are needed.
[Check access](STORAGE-TOOLS.md#check-which-files-will-open) groups blocks
by their possible locations. It counts a block as missing only when none
of its locations are selected. A preview reads the map. **Test offline**
reads and checks every part using the selected local devices.

| Action | What changes |
| --- | --- |
| [Take files offline](STORAGE-TOOLS.md#prepare-for-a-trip) | Copy only missing blocks to selected local drives and test the resulting set. Original parts stay in place. |
| [Protect files](STORAGE-TOOLS.md#keep-an-extra-copy) | Check each original and a second copy on another location. Independent physical devices are essential. |
| [Give space back](STORAGE-TOOLS.md#return-space) | Relocate eligible blocks, verify the new storage and retire old parts. A host request sets a ceiling for the session. The borrower reviews the move. |
| [Swap files](STORAGE-TOOLS.md#swap-two-files) | Exchange two eligible files in batches using limited working space. After interruption the committed batches remain in their new locations. |

### Interrupted work and recovery kits

[Transfers](TRANSFERS.md) saves unfinished jobs in the catalog. Resume
checks the source and saved blocks before writing more. A [folder snapshot](FOLDERS.md)
groups many paths in a single virtual item, so smaller files share blocks.
The recovery kit excludes unfinished jobs.

Adding a wireless location requires at least catalog format 2. Resumable
jobs, including folder imports, and extra block copies require
[format 3](INSTALL.md#what-changes-for-an-existing-library). Recovery kits
use format 3 for extra copies in a library without directories. Creating a
[mounted folder](MOUNT.md) upgrades the catalog to format 4. Kits containing
directories also use format 4. Each encrypted kit has
a 64 MiB limit and contains a map and keys. Back up actual files separately.

During a relocation with [versioned kits](STORAGE-TOOLS.md#recover-intact-files)
enabled, the app writes a pending kit, commits the new map, publishes the
kit and only then permits cleanup of old blocks. Full recovery verifies
all referenced blocks. [Rescue files](RECOVERY.md#rescue-complete-files)
can export intact files when only some locations are available.

[Catalog](../src/borrowspace/pool/store.py) · [Block format](../src/borrowspace/pool/blocks.py) · [Recovery](../src/borrowspace/pool/recovery.py)

## Wireless transfers

[Whole-file Wireless](WIRELESS.md) keeps a complete encrypted copy on
one host. The borrowing computer uses a separate library and key backup.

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
   tags. [Browser access](../src/borrowspace/wireless/access.py) uses a
   temporary link on the borrower’s loopback address. **Open as folder**
   uses the same read-only path as [Open with…](#opening-one-file-in-a-desktop-app).
4. **Free space** requires a key backup. It reads and verifies the entire
   encrypted copy and compares it against the local file before removal.
   [Bring back or recover a file](WIRELESS.md#reconnect-or-change-computers)
   while connected to the original storage folder.

## Opening one file in a desktop app

[Open with…](USING-FILES.md#open-with) uses the selected library’s reader.
The reader verifies blocks as the app requests them. For a [folder
snapshot](FOLDERS.md#browse-and-save), the browser checks the index again
and limits reads and read-ahead to the selected file. The viewer receives
the filename alone. Sibling files and the folder hierarchy stay private.

| Viewer | What Borrow Space provides |
| --- | --- |
| Browser or player marked **Direct stream** | A [temporary local link](../src/borrowspace/wireless/access.py) that accepts HTTP byte ranges for one file. |
| Windows app using a temporary file | A [worker](../src/borrowspace/windows_worker.py) registers a [Windows Cloud Files placeholder](../src/borrowspace/windows_file.py) on a fixed local NTFS drive. Windows requests ranges as needed and may cache the full contents on disk. There is no cloud upload. |
| App using a filesystem driver | A [read-only mount](../src/borrowspace/file_mount.py) with one file. The worker requests ranges over a pipe. Borrow Space prefers this route when it detects a compatible driver. |
| App using built-in WebDAV | The [system client](../src/borrowspace/native_mount.py) connects to a [loopback service](../src/borrowspace/wireless/dav.py) for one read-only file on macOS or on Windows when Cloud Files is unavailable. |
| App opened with **Save and open…** | A complete, verified, unencrypted working copy in the chosen folder. It remains there when the app closes. |

For **Mount drive**, the same [local service](../src/borrowspace/native_access.py)
can use the [writable library adapter](../src/borrowspace/pool/dav_store.py).
Keep the [mount URL private](PRIVACY.md#local-mounts). The system can
cache complete readable files.

The [chooser](../src/borrowspace/open_with.py) lists local apps.
[Saved choices](../src/borrowspace/viewers.py) are keyed by extension in
the local journal and apply to both libraries. Closing access ends further
reads through Borrow Space. Any [viewer caches or extracted files](PRIVACY.md#open-with)
can remain on disk.

## What the recovery tests check

These tests use generated files in temporary folders and simulate drive
identities. They check the bytes on disk as well as the session status.

| Interruption or conflict | Expected result |
| --- | --- |
| [A swap stops around a map commit](../tests/test_swap_crash.py) | A pending kit stays unpublished until the new map commits. If publication fails, the old blocks remain until a fresh kit is saved. |
| [A transfer stops and resumes](../tests/test_pool_jobs.py) | Saved progress is checked against the source before remaining blocks are written. |
| [A file loses access to a device](../tests/test_pool_availability.py) | The preview counts bytes missing from the chosen set and recognizes alternate copies. |
| [A wireless virtual drive loses a connection mid-read](../tests/test_pool_peer.py) | The reader discards the partial response and can retry the original range once. An uncertain write or deletion is never replayed automatically. |
| [A shared storage folder is missing during library recovery](../tests/test_pool_wireless.py) | Recovery leaves the destination catalog empty. Reconnect all original locations and retry with fresh invitations. |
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
