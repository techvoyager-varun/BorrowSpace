# Recover your files

**Keep every copy until you know which one is complete.** If a transfer is still
running, choose **Pause** and wait for it to stop. Leave the drives connected.
After an unexpected shutdown, reconnect the same drives and reopen BorrowSpace
on the same computer under the same Windows account.

## Choose the next step

Open **Restore**. Select a row to see its original path, temporary path and any
error. A move can finish for some files while another file needs attention.

| What you see | What to do |
| --- | --- |
| **Move paused** | Choose **Resume move** to finish moving files, or **Undo moves** to bring back files already moved. Unstarted files stay in place. |
| **Files on spare drives** | Check that the original drive has room again, then choose **Restore files**. |
| **Restore paused** | Resolve the issue and choose **Resume restore**. Once you start restoring, finish that restore before planning another move. |
| **Needs attention** | Select the file, read the message below the table and use the checks below. |
| **Nothing to restore** when files are still parked | Check the Windows account and local journal. If the journal is unavailable, use [manual recovery](#manual-recovery). |

Only one session can be active at a time. Wait for **Files back in place** or
**Move undone** and check the restored files before reusing a spare drive.
Files marked **Never moved** stayed outside the transfer. Check their original
locations yourself if you renamed or edited them after making the plan.

## Resolve a conflict

- **Drive missing or changed.** Reconnect the original volume. Windows may give
  it a different drive letter. BorrowSpace checks its volume ID and can find it
  at another letter when there is a unique match. The table shows the paths
  recorded when you made the plan.
- **A new file occupies the original location.** Keep
  both versions. If you recognize the new file, back it up and give it a
  separate name before retrying. Leave the parked file in its numbered folder.
- **Folder missing or drive full.** Recreate the original parent folder on the
  correct drive if needed. Free enough space for each returning file. An update
  may have used some of the space you made.
- **File busy or access denied.** Close other apps using the file. Check that
  the destination folder is writable under your usual account, then retry.
- **Different contents, missing files or a changed recovery map.** Stop and
  preserve both locations. Compare them with an independent backup. Do not
  edit the recovery map or journal to force a match.
- **Another window or transfer is open.** Return to that window. If the app
  crashed, wait for its process to exit and try again. Check that the local
  data folder is writable. Leave `app.lock` and `sessions.run.lock` alone.
  Windows releases the transfer lock when BorrowSpace exits, even if
  `sessions.run.lock` remains on disk.

## After a hard interruption

BorrowSpace moves one whole file at a time. It writes a temporary copy, flushes
it and records a SHA-256 digest in the local journal. It then gives the copy
its final name without replacing an existing file, reads the copy back and
checks its digest. It rechecks the files and drives before removing the source.
That removal can leave the spare drive holding your only working copy.

An interruption can leave two complete copies or a single copy with an
outdated status. On retry, BorrowSpace uses the recorded digest to check
the surviving copy or compare both copies. Keep both until the app finishes.

Files named `.bs-<id>.partial` can remain in either location after a crash.
They may contain only part of a file or recovery map. BorrowSpace starts a
fresh copy when needed. Leave partial files alone while recovering, especially
if the expected final file is missing.

## Manual recovery

The Windows app normally stores its journal in
`%LOCALAPPDATA%\BorrowSpace\sessions.sqlite`. Keep the folder intact. If the
app or journal is unavailable, the files on each spare drive are ordinary
files you can copy with File Explorer.

1. Find `BorrowSpace-<session ID>` in the drive or folder you selected. Repeat
   this on **every** spare drive. Each `RESTORE.json` covers only that drive.
2. Open the map in a text editor. For each entry under `files`, read `stored`
   relative to the map's folder. For example, `00000/Trip.mp4` means the
   file `Trip.mp4` inside folder `00000`. The `original` field gives its
   previous path. Check that the drive letter still means the same drive.
3. **Copy** each available file into a new recovery folder. Keep the numbered
   folders separate to avoid collisions. Leave existing originals untouched.
4. Compare the recovered files with your backup before returning them to their
   original locations. The map records planned moves and byte counts. An entry
   can exist before its file arrives, and matching sizes alone cannot prove a
   copy is intact.

Version 0.1.0 has no map import. If a map is missing, preserve the numbered
folders and use your backups to identify the files. Keep private paths and
journals out of [public reports](../SECURITY.md).
