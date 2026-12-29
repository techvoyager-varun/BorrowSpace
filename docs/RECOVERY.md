# Recover your files

**Keep every copy until you know which one is complete.** The spare drive
may hold your only working copy. Leave its files and recovery map in place.

## Resume or undo a transfer

1. If a transfer is running, choose **Pause** and wait for it to stop. Keep
   the drives connected.
2. After an unexpected shutdown, reconnect the original drives. Open BorrowSpace
   on the same computer under the same Windows account.
3. Open **Restore**. Select any row marked **Needs attention** to see both
   paths and the error. Some files may have finished while others were waiting.

| What you see | What to do |
| --- | --- |
| **Move paused** | Choose **Resume move** to continue or **Undo moves** to bring back files already moved. |
| **Files on spare drives** | Check that the original drive has enough room, then choose **Restore files**. |
| **Restore paused** | Resolve the issue, then choose **Resume restore**. Finish this restore before starting another move. |
| **Nothing to restore** while files remain parked | Check the Windows account and local journal. If the journal is unavailable, use [manual recovery](#manual-recovery). |

Wait for **Files back in place** or **Move undone**. Check the restored files
before reusing a drive. BorrowSpace leaves files marked **Never moved** alone.
Check their original locations yourself.

## Resolve a conflict

| Problem | Next step |
| --- | --- |
| Drive missing or changed | Reconnect the same volume. BorrowSpace checks its ID and can recognize a new drive letter when the match is unique. The table shows the original letters. |
| A new file occupies the original path | Preserve both versions. If you recognize the new file, back it up and give it another name before retrying. |
| Folder missing or drive full | Recreate the original parent folder on the correct drive. Free space for the returning files. |
| File busy or access denied | Close other apps using the file. Check that your account can write to the destination folder. |
| Contents differ, files are missing or the map changed | Stop and preserve both locations. Compare them with your backup. Never edit the map or journal to force a match. |
| Another window or transfer is open | Return to that window. After a crash, wait for the process to exit and check that the local data folder is writable. Leave `app.lock` and `sessions.run.lock` alone. Windows releases the transfer lock when the process exits. |

## After a hard interruption

BorrowSpace writes a temporary file and records a SHA-256 checksum in its
journal. It gives the copy its final name without replacing an existing file,
reads it back and compares checksums before removing the source.

An interruption can leave two complete copies or one copy with an outdated
status. On retry, BorrowSpace uses the recorded checksum to check the surviving
copy or compare both. A `.bs-<id>.partial` file can contain incomplete data
or part of a recovery map. Preserve it while investigating. BorrowSpace starts
a fresh copy when needed.

## Manual recovery

The active journal normally lives at `%LOCALAPPDATA%\BorrowSpace\sessions.sqlite`.
Keep that folder intact. If the journal or app is unavailable, use File Explorer
to copy the readable files from each trusted spare drive.

1. Find `BorrowSpace-<session ID>` in the drive or folder you selected. Open
   `RESTORE.json` in a text editor. Each map lists only that drive's planned files.
2. For each entry under `files`, find `stored` relative to the map's folder.
   For example, `00000/Trip.mp4` means `Trip.mp4` inside folder `00000`.
3. **Copy** each available file to a new recovery folder. Use the map version
   below to recreate the folder structure. Keep existing originals untouched.
4. Repeat for every spare drive. Compare recovered files with your backup.
   A map entry can exist before its file arrives. Matching byte counts alone
   cannot establish that a file is intact.

| Map version | How to interpret the destination |
| --- | --- |
| `2` · Session started in 0.1.1 | `relative` starts inside the selected source folder. For `Summer/Trip.mp4`, create `Summer` inside your recovery folder. The map omits the original source root and volume ID. |
| `1` · Session started in 0.1.0 | `original` gives the full former path. Check which drive each letter now represents. The map also contains the original volume ID. |

Version 0.1.1 keeps active 0.1.0 sessions on their original map format.
On reopening the journal, it replaces old completed records with summaries.
**History** cannot reconstruct file locations. The app has no map import.
If a map is missing, preserve the numbered folders and use your backup to
identify the files.

Read the [privacy guide](PRIVACY.md) before sharing details. Use
[private reporting](../SECURITY.md) for possible data loss.
