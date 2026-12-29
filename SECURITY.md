# Safety and security

**Use only trusted local drives you control.** BorrowSpace moves ordinary,
readable files. It adds no encryption to files, recovery maps or its local
journal. A spare drive can hold your only working copy after verification.

## Report a problem privately

For unintended file removal, private information exposure or a suspected
security flaw, use [Report a vulnerability](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new).
If a transfer is affected, choose **Pause** and follow the
[recovery guide](docs/RECOVERY.md).

Include the app version, operating system, filesystem types and last action.
Use generated files for any reproduction. Omit real files, paths, journals,
recovery maps, screenshots with personal details and drive identifiers.

## Before moving files

1. Select **Try a sample** first. Version 0.1.1 targets Windows x64. Treat
   macOS and Linux source builds as experimental.
2. Choose replaceable personal files with a separate backup. Close apps that
   edit or sync them. Keep all drives connected during the transfer.
3. Review every proposed move. **Exclude selected** rebuilds the plan. Clear
   the filter to review the full list before approving it.

| Limit | Why it matters |
| --- | --- |
| Capacity | Each file must fit on one volume. The planner reserves 64 MiB per spare drive and limits FAT32 files to under 4 GiB. Allow room to restore after your update. |
| Scanning | The scanner skips links, known system and sync folders, and many special files. Other sync folders and application data can still appear. Narrow the search if it reaches 50,000 eligible files or 200,000 entries. |
| Verification | BorrowSpace checks file contents and copies modification times where supported. Permissions, ownership and other metadata can change. Keep a separate backup in case a drive fails. |

## What remains on disk

| Location | Information retained |
| --- | --- |
| Spare drive | Readable files and a `RESTORE.json` map with a session ID, file names, sizes and relative paths. Names can reveal personal details. |
| Active local journal | Full paths, volume IDs, file metadata, digests, status and errors needed to resume or restore. Keep this journal private and intact. |
| Completed history | Up to 20 summaries with only the session timestamp, bytes and file count. Files marked **Never moved** are excluded. |

On completion, 0.1.1 removes file details from the journal. It also replaces
older completed records with summaries when it opens an existing journal.
Active 0.1.0 sessions retain their original maps with full paths and the
original volume ID. Check spare drives for leftover maps and partial files
after verifying the restore.

**Clear history** removes summaries only. It leaves active sessions and
files intact. Clearing records does not guarantee secure erasure. See the
[privacy guide](docs/PRIVACY.md) for details.
