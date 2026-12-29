<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="../SUPPORT.md">Get help</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Recover your files

> [!WARNING]
> **Keep every copy until you know which one is complete.** A spare drive may
> hold your only working copy. Leave the numbered folders, recovery maps and
> temporary files in place.

[Resume or undo](#resume-or-undo-a-transfer) · [Resolve a conflict](#resolve-a-conflict) · [Manual recovery](#manual-recovery)

## Resume or undo a transfer

1. If the transfer is still running, choose **Pause** and wait for it to stop.
   Keep the drives connected.
2. After a shutdown, reconnect the original drives. Reopen BorrowSpace on the
   same computer under the same user account.
3. Open **Restore**. Select a row marked **Needs attention** to see the
   original path, temporary path and error.

| Screen | Next action |
| --- | --- |
| **Move paused** | Choose **Resume move** to continue or **Undo moves** to return files already moved. |
| **Files on spare drives** | Check free space on the original drive, then choose **Restore files**. |
| **Restore paused** | [Resolve the conflict](#resolve-a-conflict) and choose **Resume restore**. |
| **Resume to verify** in a file row | The saved status may be behind the file operation. Reconnect the drives and resume to let BorrowSpace check both locations. |
| **Nothing to restore** while files remain parked | Check your computer and account. If the journal is unavailable, use [manual recovery](#manual-recovery). |

Wait for **Files back in place** or **Move undone**. Check your files before
reusing any spare drive. BorrowSpace leaves entries marked **Never moved**
untouched, so check their original locations yourself.

## Resolve a conflict

| Problem | What to check |
| --- | --- |
| Missing drive or different letter | Reconnect the same volume. BorrowSpace can match its ID at a new letter. The table shows the letters recorded during planning. |
| New file at the original path | Keep both versions. If you recognize the new file, back it up and give it another name before retrying. |
| Missing folder or low space | Recreate the original parent folder on the correct drive. Allow room for the returning files. |
| File busy or access denied | Close apps using the file. Check that your account can write to the destination. |
| Different contents, missing file or changed map | Preserve both locations and compare with your backup. Never edit the map or journal to force a match. |

If another window or transfer is open, return to it. After a crash, wait for
the process to exit and check that the local data folder is writable. Leave
`app.lock` and `sessions.run.lock` alone. The operating system releases the transfer lock
when the process exits.

## After a crash or power loss

Version 0.1.2 processes up to eight small files together. Several files can
have two copies, a stale status or a `.bs-<id>.partial` file at the same time.
A partial file may contain incomplete data or part of a recovery map.

On retry, BorrowSpace uses saved checksums to compare copies or verify a
surviving file. It starts a fresh copy when needed. Keep partial files until
you have verified the restored files against your backup.

## Manual recovery

Find the active journal in your [platform’s local data folder](INSTALL.md#upgrade).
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
| `2` · Sessions started in 0.1.1 or 0.1.2 | `relative` starts inside your chosen folder. For `Summer/Trip.mp4`, create `Summer` inside your recovery folder. The map omits the original root and volume ID. |
| `1` · Sessions started in 0.1.0 | `original` contains the full former path. Check which drive each letter now represents. The map also includes the original volume ID. |

Upgrading preserves the map format of an active session. BorrowSpace cannot
import a map or reconstruct paths from **History**. If a map is missing, keep
the numbered folders and use your backup to identify the files.

[Privacy guide](PRIVACY.md) · [Report possible data loss privately](../SECURITY.md)
