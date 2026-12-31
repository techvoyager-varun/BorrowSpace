<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="../SUPPORT.md">Get help</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Recover your files

> [!WARNING]
> **Keep every copy until you know which one is complete.** Leave the
> local databases, numbered folders, maps, temporary files, wireless
> storage and key backups in place. Avoid formatting or resetting a drive.

| Where the file was stored | Start here |
| --- | --- |
| **Virtual drive** on local disks | [Reconnect the original drives](#recover-a-virtual-file) and preserve `pool.sqlite`. Use a current `.bspool` backup if you lost the catalog. |
| **Virtual drive** with computers | [Reconnect the original computer](WIRELESS-DRIVE.md#reconnect-a-computer) if the library opens. If the catalog is lost, [recover the library](WIRELESS-DRIVE.md#recover-a-library) with a current `.bspool` backup and one fresh invitation per shared folder. |
| **Virtual drive** with an inaccessible device | [Rescue complete files](#rescue-complete-files) from a recovery kit using the remaining locations. |
| An unfinished virtual file or folder | Check [Files → Transfers](TRANSFERS.md#resume-after-a-restart). Keep your original source, storage and catalog. |
| Local drive, same computer and account | [Resume or undo](#resume-or-undo-a-transfer) · [Resolve a conflict](#resolve-a-conflict) |
| Local drive, original computer or journal unavailable | [Manual recovery from the maps](#manual-recovery) |
| Another computer through **Wireless** | [Reconnect or recover keys](#recover-wireless-files) · [Check interrupted operations](#after-a-wireless-interruption) |

## Recover a virtual file

Close any mounted files or viewers, then choose **Unmount** or **Close link**.
Reconnect local drives at their original paths or drive letters. Preserve
each `BorrowSpace-pool-…` folder and the [local catalog](INSTALL.md#where-recovery-data-lives).
For wireless locations, keep each host’s entire `BorrowSpace Wireless`
folder, including `vault-id` and the encrypted `.bsw` objects.

| Situation | Next step |
| --- | --- |
| A file shows **Offline** | Choose **Refresh**, then **Files → Check access**. Reattach a drive with the missing parts or [reconnect the original host folder](WIRELESS-DRIVE.md#reconnect-a-computer). Choose **Refresh** again, then **Verify**. |
| A wireless write stopped | Reconnect and verify the file before retrying. Borrow Space never replays uncertain writes or deletions automatically. Check for obsolete parts in **Storage**. |
| A download, file batch or folder import stopped | Check **Files → Transfers**. [Resume listed items](TRANSFERS.md#resume-after-a-restart) with the original source. One-time **Add files** or **Download** operations outside the queue require a restart for unfinished files. |
| Offline preparation stopped | Reconnect your sources. Review the same files and devices in [Take files offline](STORAGE-TOOLS.md#prepare-for-a-trip). Completed batches count toward the new plan. Test again. |
| A swap or return stopped | Preserve every drive and kit. If prompted, save a fresh kit first. Review the [remaining swap](STORAGE-TOOLS.md#swap-two-files) or [return amount](STORAGE-TOOLS.md#return-space) before repeating it. |
| An app was writing through a mount | Check the file and any partial download in the application that created it. An interrupted save can leave earlier writes intact. A successful verification alone cannot establish that a download finished. |
| **Storage** lists obsolete parts | Choose **Retry cleanup** after reconnecting. A changed part can remain in place. Preserve unexpected files while you investigate. |
| The catalog is missing | Use [Recover library](VIRTUAL-DRIVE.md#recover-the-library) in an empty library with a current `.bspool` backup, its password and all original drives. |
| A part is missing or damaged | Stop editing. If the file is available, choose **Verify** and **Save a copy** on separate storage. Otherwise try [Rescue files](#rescue-complete-files) with a current kit. Restore any missing files from an independent backup. |

**What does Verify check?** It reads one valid copy of every part. A file
can pass even when a second copy is damaged or offline. To check specific
drives, use **Files → Check access → Local only → Test offline**. To check
each original part and a second copy, use **Tools → Protect files**, select
the destinations and choose **Review → Test copies**.

### Older XFS drives on Linux

Some Linux systems without device UUID links recorded a number such as
`xfs:2048` for a drive. Linux can reuse that number for another disk.
After upgrading from 0.6.1, reconnect the original disk at its original
folder. Keep `member.id` intact. The virtual drive checks this marker before
saving the filesystem UUID on the next write. Save a fresh recovery kit.

If an older **Make space** session cannot identify the drive, keep the
journal and use [manual recovery](#manual-recovery). If a queued import
cannot match its source, check the original file before restarting it.
Never rename a replacement disk or copy a marker to force a match.

### Rescue complete files

Use **Rescue files** when some devices are unavailable or you only need
certain files. This exports readable copies and leaves the active library
unchanged. **Recover library** requires an empty catalog, every location
listed in the kit and all recorded parts, including extra copies.

1. Open **Virtual drive → Recovery → Rescue files**. Select a trusted
   `.bspool` kit and supply its password. A `.bspool.pending` file is
   unfinished. Leave it in place and use a completed kit.
2. Connect available local drives. Supply invitations for reachable
   wireless locations if prompted. Skip hosts you cannot reach.
3. Review the results. **Needs storage** lists missing locations or
   alternatives. **Unreadable** indicates a read or verification failure.
   Reconnect available devices and rerun the check as needed.
4. Filter by name, location or **Verified**. Check the visible files
   you want. Confirm the count on **Export selected** and choose an empty
   private folder with enough space. [Open rescued folder snapshots](FOLDERS.md#open-an-exported-snapshot)
   separately.

Each file needs a verified copy of every part. A kit contains keys and
the storage map, without the actual file data or unfinished jobs.
Keep backups of your files and preserve the original `pool.sqlite`.

### If a device failed

If the catalog still opens, check **Virtual drive → Overview**. Select the
unavailable location and use **Replace device** to preview what can be
rebuilt. Read the [replacement guide](BALANCE.md#replace-a-missing-device)
before retiring anything. A kit cannot recreate missing file bytes.

### If the library includes computers

1. Use [0.7.0](INSTALL.md#upgrade) on each computer. Wireless locations
   require at least format 2. Resumable jobs, folder imports and extra
   copies require format 3, which 0.4.0 cannot open. Mounted folders require format 4. Keep working catalogs intact.
2. If your file list still appears, select the original computer in
   **Storage → Reconnect**. Match its **Storage ID** on the host, paste
   a fresh invitation and choose **Connect**. Repeat for other offline
   computers. A new folder with the same name has a different ID.
3. If the catalog is gone, leave **Storage** empty and follow
   [Recover library](WIRELESS-DRIVE.md#recover-a-library). The app needs
   the current `.bspool` file, password and every original location.
   It reads and verifies every referenced part before saving the catalog.

The `.bskeys` backup belongs to whole-file **Wireless**. The numbered
folders and `RESTORE.json` instructions below apply to **Make space**.
Neither can restore a virtual drive.

## Resume or undo a transfer

These steps cover **Make space** sessions. For a virtual drive, use
[Transfers](TRANSFERS.md) instead.

1. If the transfer is still running, choose **Pause** and wait for it to stop.
   Keep the drives connected.
2. After a shutdown, reconnect the original drives. Reopen Borrow Space on the
   same computer under the same user account.
3. Open **Restore**. Select a row marked **Needs attention** to see the
   original path, temporary path and error.

| Screen | Next action |
| --- | --- |
| **Move paused** | Choose **Resume move** to continue or **Undo moves** to return files already moved. |
| **Files on spare drives** | Check free space. Use **Restore files** for all files or [What fits? → Select files](UPDATES.md#restore-priority-files) and **Restore selected** for a smaller group. |
| **Restore paused** | After a partial restore, choose another group or **Resume restore** when the rest fits. If a file needs attention, [resolve the conflict](#resolve-a-conflict) first. |
| **Resume to verify** in a file row | The saved status may be behind the file operation. Reconnect the drives and resume to let Borrow Space check both locations. |
| **Nothing to restore** while files remain parked | Check your computer and account. If the journal is unavailable, use [manual recovery](#manual-recovery). |

Wait for **Files back in place** or **Move undone**. Check your files before
reusing any spare drive. Borrow Space leaves entries marked **Never moved**
untouched, so check their original locations yourself.

## Resolve a conflict

| Problem | What to check |
| --- | --- |
| Missing drive or different letter | Reconnect the same volume. Borrow Space can match its ID at a new letter. The table shows the letters recorded during planning. |
| New file at the original path | Keep both versions. If you recognize the new file, back it up and give it another name before retrying. |
| Missing folder or low space | Recreate the original parent folder on the correct drive. Allow room for the returning files. |
| File busy or access denied | Close apps using the file. Check that your account can write to the destination. |
| Different contents, missing file or changed map | Preserve both locations and compare with your backup. Never edit the map or journal to force a match. |

If another window or transfer is open, return to it. After a crash, wait for
the process to exit and check that the local data folder is writable. Leave
`app.lock` and `sessions.run.lock` alone. The operating system releases the transfer lock
when the process exits.

## After a crash or power loss

| What stopped | How to resume safely |
| --- | --- |
| A cable came loose or an external disk lost power | Stop any app writing to the drive. Reconnect the original disk. A different disk at the same path or drive letter cannot replace it. If the operating system asks to format it, cancel. |
| A Wi-Fi computer disappeared while reading a file | Close the viewer and choose **Close link** or **Unmount**. [Reconnect the same shared folder](WIRELESS-DRIVE.md#reconnect-a-computer), verify the file and reopen it. A part with no available copy cannot be read until its storage returns. |
| A mounted folder stopped responding | Close apps using the folder. Choose **Unmount** or **Close file**. Wait for the folder to close before reconnecting. Check the saved content in the original app after verifying the file. |
| A recovery kit could not be saved | Keep the last completed kit and all storage locations. Reconnect the recovery destination or choose another private folder. Save a new kit before retrying cleanup. |

Keep an independent backup. A checksum can detect a damaged copy, but it
cannot reconstruct missing bytes or a save that an editor never finished.

**Make space** can transfer eight small files together, or two large files
using different spare drives. Several files can have two copies, a stale
status or a `.bs-<id>.partial` file at once.
A partial file may contain incomplete data or part of a recovery map.

On retry, Borrow Space uses saved checksums to compare copies or verify a
surviving file. It starts a fresh copy when needed. Keep partial files until
you have verified the restored files against your backup.

## Manual recovery

Find the active journal in your [platform’s local data folder](INSTALL.md#where-recovery-data-lives).
Keep that folder intact. If you cannot use the journal or app, open each
trusted spare drive in File Explorer, Finder or your Linux file manager.

1. Find `BorrowSpace-<session ID>` in the drive or folder you selected. Open
   `RESTORE.json` in a text editor. Each map covers only that drive.
2. Under `files`, use `stored` to locate each copy. For example,
   `00000/Trip.mp4` means `Trip.mp4` inside the numbered folder `00000`.
3. **Copy** each available file into a new recovery folder. Use the map's
   `version` to recreate the folder structure. Leave existing files untouched.
4. Repeat for every spare drive and compare with your backup. The map lists
   planned moves, so a file may still be at its original location. A matching
   byte count alone cannot establish that a copy is intact.

| Map version | How to read the path |
| --- | --- |
| `2` · Sessions started in 0.1.1 or later | `relative` starts inside your chosen folder. For `Summer/Trip.mp4`, create `Summer` inside your recovery folder. The map omits the original root and volume ID. |
| `1` · Sessions started in 0.1.0 | `original` contains the full former path. Check which drive each letter now represents. The map also includes the original volume ID. |

Upgrading preserves the map format of an active session. Borrow Space cannot
import a map or reconstruct paths from **History**. If a map is missing, keep
the numbered folders and use your backup to identify the files.

## Recover wireless files

Wireless storage uses a separate library. **Restore**, **History** and
`RESTORE.json` cover local moves only. For the full setup, see
[Wireless](WIRELESS.md).

1. **On the host**, find the original `BorrowSpace Wireless` folder.
   Keep its `vault-id` and encrypted `.bsw` files together. Open **Wireless**
   and choose **Share space** with the same **parent folder**. For example,
   if the files live in `D:\Spare\BorrowSpace Wireless`, choose `D:\Spare`.
2. **On the borrower**, use the same account and computer if possible.
   Keep `wireless.sqlite` in the [local data folder](INSTALL.md#where-recovery-data-lives).
   Enter a fresh invitation and choose **Connect**. The list comes from
   this computer’s library for the connected host folder.
3. **On a new computer or with missing records**, choose **Import keys**.
   Open a trusted `.bskeys` backup for that host folder and enter its
   password. Imported files have **No link**. They cannot authorize
   removal of a local original or recreate its original folder path.
4. **Recover one file at a time.** Choose **Save a copy** and a private
   folder with no file of the same name. Check the verified copy against
   your backup. This leaves the host copy in place. [Review the options](USING-FILES.md#read-a-wireless-file)
   before returning host space.

An old key backup may list files already returned and omit newer ones.
If the library still works but you lost your password, use **Back up keys**
again with a new filename and password. Recovery requires the encrypted
host files **and** a way to unlock them, either the library or a usable
key backup. If either part is missing, use your originals or file backup.

## After a wireless interruption

Choose **Stop** if an operation is running and wait for the current step.
Reconnect both computers and check each file before retrying. Whole-file
**Wireless** operations do not resume automatically. A transfer may have
finished before the file list had time to update. If the file was split
across drives, follow the [virtual drive steps](#if-the-library-includes-computers).

| Last action | What to check |
| --- | --- |
| **Store files** | Originals stay local. Check which entries appeared. Retry only missing files and make a fresh key backup. A host file without a matching library entry may remain after an interruption. |
| **Free space** | Some originals may already be gone. Check the original folder for each file. Recover missing ones with **Save a copy** before trying further removals. |
| **Read** or [Open with…](USING-FILES.md#open-with) | Close the viewer and choose **Close file** if available. Reconnect and reopen the file. A successful preview verifies only the blocks read. |
| **Save a copy** or **Bring back** | Look for a completed file in the chosen folder. Keep any partials. If uncertain, retry **Save a copy** in a fresh folder. |
| **Return space** | Keep the matching local file. The host may already have removed its copy even if the library still lists it. |
| A check fails or a record looks wrong | Keep both folders and the library intact. Compare against your separate backup. Never rename encrypted objects or edit the databases to force a match. |

[Privacy guide](PRIVACY.md) · [Report possible data loss privately](../SECURITY.md)
