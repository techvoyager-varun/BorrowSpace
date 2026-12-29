# Safety and security

## Report a problem privately

Use [Report a vulnerability](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new)
for suspected security flaws, unintended file removal or exposure of private
information. If a transfer is affected, pause it and follow the
[recovery guide](docs/RECOVERY.md) before investigating.

Include the BorrowSpace version, operating system, filesystem types, what
happened and the last action you took. Describe a reproduction with generated
files if you already have one. **Never reproduce a failure on your real data.**
Omit private files, journals, recovery maps, personal paths and drive IDs.

## Before using version 0.1.0

The first portable build targets Windows x64. Treat macOS and Linux source
builds as experimental. Use **Try a sample** first.
For real moves, use replaceable personal files you have backed up separately.
After verification, BorrowSpace removes the original. A lost or damaged spare
drive can take the working copy with it.

- Choose trusted local volumes that only you control. Keep them connected
  during transfers. Close apps that might edit or sync the selected folders.
- Review the entire plan before approving it. Filtering the table changes
  what you see. **Exclude selected** changes the plan.
- Each file must fit on a single spare drive. The planner sets aside 64 MiB
  on each destination and limits FAT32 files to under 4 GiB. Free space can
  change between preview and transfer. Leave room to restore after an update.
- The scanner skips links, known sync and system folders, and several special
  file types. On Windows these include files with alternate data streams,
  encrypted, compressed and sparse files. Custom sync folders and application
  data may still appear. Avoid shared folders and live application data.
- Scans stop at 50,000 eligible files or 200,000 entries. If you see
  **Scan limit reached**, choose a smaller source folder to narrow the search.
- Verification checks file contents. The app also copies modification times
  where supported. Permissions, ownership and other metadata can change.
  Verification cannot prevent hardware failure or guarantee future integrity.

## What stays on disk

BorrowSpace runs locally. It adds no encryption to parked files, the recovery
maps or its journal. Anyone with read access to the selected spare folder can
read the files and its `RESTORE.json`, including original paths, file sizes
and the original volume ID. Paths can reveal your account and project names.

The local `sessions.sqlite` journal records paths, volume IDs, file details,
transfer status, verification digests and errors. **History** shows the last
20 completed sessions. **Clear history** removes completed records, including
older ones, and leaves active transfers and files in place. It does not
securely erase storage or remove leftover files on another drive.
