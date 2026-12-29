<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="docs/PRIVACY.md">Privacy</a> &nbsp; · &nbsp; <a href="docs/RECOVERY.md">Recovery</a>
</p>

# Safety and security

> [!IMPORTANT]
> **Use private local drives and keep a separate backup.** After verification,
> the spare drive may hold your only working copy. Anyone with read access can
> see the files and recovery map. BorrowSpace adds no encryption.

## Report a problem privately

If a file disappears unexpectedly, personal information is exposed or you
suspect a security flaw, [send a private report on GitHub](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new).
For a running transfer, choose **Pause** and follow the
[recovery guide](docs/RECOVERY.md).

Include the app version, operating system, filesystem types and the last action
you took. Use generated files to reproduce the problem. Leave out real files,
personal paths, screenshots with private details, journals, maps and drive IDs.

## Before your first move

1. [Install BorrowSpace](docs/INSTALL.md) for your platform. Check the
   filesystem requirements and choose **Try a sample**.
2. Choose replaceable files. Close any apps that edit or sync them. Keep the
   drives connected and allow space on the original drive for the return trip.
3. Review the plan. **Exclude selected** recalculates the list. Clear the
   filter to check every proposed move before approving it.

| Limit | What to expect |
| --- | --- |
| Space | Each file must fit entirely on one drive. The planner leaves 64 MiB free per spare. FAT32 files must be smaller than 4 GiB. |
| Scanning | BorrowSpace skips links, many special files and known system and sync folders. Check for custom sync folders and app data. Choose a smaller folder if the scan reaches 50,000 eligible files or 200,000 entries. |
| Metadata | BorrowSpace preserves modification times where supported. Permissions, ownership and other metadata can change. |
| Linux and macOS | Choose local ext4, XFS or Btrfs on Linux, or APFS on macOS. The scanner excludes files with extended attributes and files that are executable, read-only or owned by another account. |

Use the app in folders that only you control. Programs with write access can
change a folder while a transfer runs. On Linux and macOS, closing other
apps is especially important because open files can still be changed.
Automatic restore requires the original journal. See [using a file on
another computer](docs/USING-FILES.md) for how to copy and edit it safely.

## How BorrowSpace checks each copy

Version 0.1.2 handles up to eight files of 1 MiB or less together. Larger
files move individually. For each new copy, BorrowSpace performs these steps.

1. Write a temporary file, calculate its SHA-256 checksum and flush it to disk.
2. Save all staged checksums for the group in one durable journal transaction
   before giving any of the new copies their final names.
3. Rename each copy without replacing an existing file. Read it back and
   compare its size and checksum.
4. Recheck both drives and file identities before removing the corresponding
   source file.

Each file finishes independently. An interruption can leave several copies
or partial files. Keep the local journal and every copy until you verify
the restore. See [recovery](docs/RECOVERY.md), [privacy](docs/PRIVACY.md)
and [performance](docs/PERFORMANCE.md) for details.
