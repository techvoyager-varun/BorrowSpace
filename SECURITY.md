<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="docs/PRIVACY.md">Privacy</a> &nbsp; · &nbsp; <a href="docs/RECOVERY.md">Recovery</a>
</p>

# Safety and security

> [!IMPORTANT]
> **Keep a separate backup of the actual files.** After a local move or
> wireless **Free space**, a different device may hold your only working
> copy. A recovery map or key backup alone cannot replace a lost file.

[Report privately](#report-a-problem-privately) · [Make space](#before-your-first-move) · [Virtual drive](#virtual-drive) · [Wireless storage](#wireless-storage) · [Recovery](docs/RECOVERY.md)

## Report a problem privately

If a file disappears unexpectedly, personal information is exposed or you
suspect a security flaw, [send a private report on GitHub](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new).
Choose **Pause** in Make space or **Stop** in Virtual drive or Wireless
when available. Close any open files before unmounting.
Preserve both ends and follow the [recovery guide](docs/RECOVERY.md).

Include the app version, operating system, filesystem types and the last action
you took. Use generated files to reproduce the problem. Leave out real files,
personal paths, screenshots with private details, databases, maps and drive
IDs. Never send an invitation, viewer link, private download URL, library
backup, pairing record, comparison code, key backup or password.

## Before your first move

**Make space** works offline and keeps files readable on the spare
drives. Anyone with read access can see the files and maps. See
[Virtual drive](#virtual-drive) for encrypted local storage.

1. [Install Borrow Space](docs/INSTALL.md) for your platform. Check the
   filesystem requirements and choose **Try a sample**.
2. Choose replaceable files. Close any apps that edit or sync them. Keep the
   drives connected and allow space on the original drive for the return trip.
3. Review the plan. **Exclude selected** recalculates the list. Clear the
   filter to check every proposed move before approving it.

| Limit | What to expect |
| --- | --- |
| Space | Each file must fit entirely on one drive. The planner leaves 64 MiB free per spare. FAT32 files must be smaller than 4 GiB. |
| Scanning | Borrow Space skips links, many special files and known system and sync folders. Check for custom sync folders and app data. Choose a smaller folder if the scan reaches 50,000 eligible files or 200,000 entries. |
| Metadata | Borrow Space preserves modification times where supported. Permissions, ownership and other metadata can change. |
| Linux and macOS | Choose local ext4, XFS or Btrfs on Linux, or APFS on macOS. The scanner excludes files with extended attributes and files that are executable, read-only or owned by another account. |

Use the app in folders that only you control. Programs with write access can
change a folder while a transfer runs. On Linux and macOS, closing other
apps is especially important because open files can still be changed.
Automatic restore requires the original journal. See [using a file on
another computer](docs/USING-FILES.md) for how to copy and edit it safely.

## How Borrow Space checks each copy

**Make space** handles up to eight files of 1 MiB or less together.
It can also transfer two larger files together when they use different
spare drives. Each copy goes through these steps.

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

## Virtual drive

For [virtual files across computers](docs/WIRELESS-DRIVE.md), use trusted
computers and private storage. Compare the storage ID on both computers.
Anyone holding the original invitation could try to connect before you.
Stop sharing and create a new invitation if you suspect it was exposed.
See [what each computer can see](docs/PRIVACY.md#wireless-locations).

- Each file can depend on several drives and computers. Keep separate backups of
  both the data and the [library](docs/VIRTUAL-DRIVE.md#recover-the-library).
- Protect the [local catalog](docs/PRIVACY.md#virtual-drive). It
  holds the keys. Encryption on a spare drive cannot protect a file from
  someone who controls the computer running Borrow Space.
- Direct HTTPS downloads can contain unsafe content. Use trusted sources.
  Verification checks stored bytes and cannot certify the contents.
- Prefer a read-only link or folder for viewing. A writable mount lets
  other apps change and delete files. Close them before unmounting.
- Use [built-in WebDAV mounts](docs/PRIVACY.md#local-mounts) only on a
  trusted computer. The address works locally and can be visible to other
  users or apps. Keep it out of bug reports and screenshots. The operating
  system may retain readable copies of entire files after unmounting.

### Before changing where data lives

Back up the files and save a current kit before using [storage tools](docs/STORAGE-TOOLS.md).
Starting a resumable transfer, importing a folder or storing an extra block copy upgrades the catalog to
[format 3](docs/INSTALL.md#what-changes-for-an-existing-library). Version
0.4.0 cannot open it. Creating a directory in the [writable mount](docs/MOUNT.md)
upgrades the catalog to format 4. Borrow Space 0.5.0 and earlier cannot
open it, even after the last directory is removed.

| Operation | What to protect |
| --- | --- |
| [Transfers](docs/TRANSFERS.md) and [Folders](docs/FOLDERS.md) | Keep the original sources and all locations holding unfinished parts. Recovery kits exclude paused jobs. Treat an exported folder or snapshot as readable data. |
| **Take files offline** and **Protect files** | Test the exact set of devices you will carry. Use physically separate devices for redundancy. Two folders on a single disk can fail together. |
| **Swap files** and **Give space back** | Keep all locations connected. If the app asks for a new kit, save it before retrying cleanup. Leave any `.bspool.pending` file intact. |
| [Balance storage or replace a device](docs/BALANCE.md) | Review which devices will hold your data. Check the updated recovery kit before retiring an old drive. Automatic balancing requires versioned kits and applies to one open session. |
| [Rescue files](docs/STORAGE-TOOLS.md#recover-intact-files) | Unlock only a trusted kit. Export verified files to a private folder. The exported contents are readable outside the app. |

### Remembering a computer

[Trusted computers](docs/TRUSTED.md) works with **Virtual drive**. Use a
private host folder for each borrower. Compare the pairing codes in
person or through a trusted channel and protect each local pairing with
its own password. Declining a pairing request leaves the current invited
session active. **Stop sharing** ends that session.

The host starts sharing each time. [Automatic reconnect](docs/TRUSTED.md#automatic-reconnect)
needs the borrower to unlock the pairing after reopening the virtual drive.
If a borrowing computer is lost, [revoke its pairing on the host](docs/TRUSTED.md#stop-or-revoke-access).
Protect the local data folder and its backups. The [pairing files](docs/PRIVACY.md#trusted-computers)
are separate from file keys and recovery kits.

### What happens if Wi-Fi drops?

The borrower can retry a read or an explicit refresh once using the same
pinned host and shared folder. A short-lived session credential stays in
memory. Closing the session or choosing **Stop sharing** ends access.
The app does not automatically replay an uncertain upload or delete request.
Use a fresh invitation from the original folder to [reconnect](docs/WIRELESS-DRIVE.md#reconnect-a-computer)
or unlock an approved pairing. Check the affected files before [resuming a
queued transfer](docs/TRANSFERS.md#resume-after-a-restart).

| Library | What to protect on the borrower | What to back up |
| --- | --- | --- |
| **Virtual drive** with local or wireless storage | `pool.sqlite` holds file keys and the map of 1 MiB blocks. | A current `.bspool` recovery kit and independent copies of the files |
| **Wireless** whole files | `wireless.sqlite` holds file keys and records for the separate library. | A current `.bskeys` key backup and independent copies of the files |

## Updates

Use the [official downloads](docs/INSTALL.md) or **Guide** in Borrow Space.
The in-app updater checks an Ed25519 signature on the release manifest
against the public key shipped with the app, then checks the package's
SHA-256 digest. Stop if either check fails. [Update instructions](docs/APP-UPDATES.md)
cover the separate steps for each platform.

## Wireless storage

[Wireless](docs/WIRELESS.md) is optional. Use two trusted computers
on the same private network. Both machines must be available to read stored
files. The host can stop sharing, lose the drive or remove stored data.

| Before you… | Check this |
| --- | --- |
| **Share space** | Choose the intended private IPv4 adapter, storage limit and a private local folder. Existing encrypted files count toward the limit. Keep firewall protections enabled. |
| **Make visible** | [Nearby discovery](docs/SHARING.md) reveals your network address and a temporary label to others nearby. Approve only a request you expect after comparing all eight groups on both screens. |
| **Keep sharing** | The current host stays accessible after the main window closes. Use the tray or small sharing window to stop it. Return to **Wireless** to revoke a saved pairing. |
| **Connect** | Exchange the single-use invitation privately. Anyone with the code and network access could connect first. If the code reached the wrong person, choose **Stop sharing** and start again. |
| **Free space** | Keep a separate file backup. Use **Back up keys** after adding files. Save the `.bskeys` file on a separate private drive. Choose a unique password of at least 12 characters and keep it elsewhere. |
| [Open a file in another app](docs/PRIVACY.md#open-with) | Choose a trusted viewer. Programs with access to the temporary link or path can keep a copy. Windows may cache the whole file in readable form. Close the viewer, then choose **Close link**, **Unmount** or **Close file**. **Save and open…** leaves an unencrypted copy in the folder you choose. |

### What the checks cover

These checks describe the whole-file **Wireless** library. A
[virtual drive](#virtual-drive) uses a different block layout and catalog.

- **Pairing.** The borrower checks the host’s TLS 1.3 certificate against
  the fingerprint in the invitation before sending its secret. The code
  expires after 10 minutes or one successful connection. The app relies
  on you to get the invitation from the intended computer.
- **Storage.** The borrower encrypts each file with a fresh AES-256-GCM
  key in 256 KiB blocks. The host verifies the encrypted copy on disk.
  The borrower keeps the keys in its local, unencrypted `wireless.sqlite`.
  The host can still see sizes and activity.
- **Removing a local original.** **Free space** reads the full wireless
  file, verifies it and compares each byte with the unchanged local file.
  Files finish individually. Stopping midway does not undo earlier removals.
- **Returning host space.** **Bring back** creates and verifies a local copy.
  **Return space** takes a local file you already have. Both require matching
  size and SHA-256 before requesting removal of the encrypted host copy.

Read [what each device retains](docs/PRIVACY.md#wireless-storage) and
[how to reconnect or recover keys](docs/RECOVERY.md#recover-wireless-files)
before relying on another computer.
