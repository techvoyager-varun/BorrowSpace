<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="https://github.com/techvoyager-varun/BorrowSpace/releases">Releases</a>
</p>

# Changelog

[Get the latest release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest) · [Upgrade](docs/INSTALL.md#upgrade) · [Benchmarks](docs/PERFORMANCE.md)

## [0.8.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.8.0) · 1 January 2027

**Mount a drive or open one file with a single download.** On supported
desktops, install Borrow Space and choose [Mount drive](docs/MOUNT.md)
for a writable library or [Open as folder](docs/WIRELESS.md#open-as-folder)
for one read-only file.

[Download 0.8.0](README.md#downloads) · [Upgrade](docs/INSTALL.md#upgrade) · [Compare changes](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.7.0...v0.8.0)

- **Windows** uses WebClient for a drive and can use Cloud Files for a
  single file. A fixed WebClient mount uses `Z:`.
- **macOS** can mount either option with its built-in WebDAV client.
- **Ubuntu Desktop** uses system FUSE 3. Minimal installations may lack
  `fusermount3` or access to `/dev/fuse`.

Borrow Space prefers an existing compatible driver. Disabled system
services can prevent mounting. If you switch to WebDAV, review
[automatic mounting](docs/MOUNT.md#choose-how-to-connect) before enabling it again.

Windows WebDAV often limits file access to **50,000,000 bytes**. For larger
files use [Transfers](docs/TRANSFERS.md), **Open with… → Direct stream**
or **Open as folder** with Cloud Files.

Use WebDAV on a trusted computer. Other local users may see the mount
address and the system can cache complete readable files. The mount
creates no LAN share. [Review mount privacy](docs/PRIVACY.md#local-mounts).

## [0.7.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.7.0) · 1 January 2027

**Open a file in your preferred app.** Select
one file in **Virtual drive → Files** or **Wireless** and choose
[Open with…](docs/USING-FILES.md#open-with). You can also right-click a
file in **Overview** or choose a viewer from the wireless **Read** screen.

[Download 0.7.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.7.0) · [Upgrade](docs/INSTALL.md#upgrade) · [Compare changes](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.6.2...v0.7.0)

| Feature | How it works |
| --- | --- |
| Direct stream | Choose an installed browser for supported PDFs, images, text or media, or VLC or mpv for audio and video. Apps marked **Direct stream** get a temporary local link. |
| Read-only file | Windows can use its built-in Cloud Files feature to provide a temporary path on a local NTFS drive. Windows may cache the entire file. See the [requirements for each platform](docs/USING-FILES.md#desktop-app-requirements). |
| Folder snapshots | Choose a file inside a [snapshot](docs/FOLDERS.md#browse-and-save) and open it directly without extracting the tree. |
| Save and open… | [Choose a private folder](docs/USING-FILES.md#save-and-open) to keep a complete, verified, unencrypted copy and open it in an installed app. |
| Saved viewers | Double-click common file types to use a saved choice or compatible system default. Borrow Space remembers preferences by extension on this computer. Some types still require confirmation. |

Viewers may cache or extract the whole file. Close the viewer and
[end access](docs/PRIVACY.md#open-with) in Borrow Space before disconnecting.
The library and recovery kit formats are unchanged.

## [0.6.2](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.6.2) · 31 December 2026

**Get an update notice when you open Borrow Space.** Review the new version
and download size, then choose **Update now** when you’re ready. This release
also improves recovery after a drive disconnects or a transfer stops.

[Download 0.6.2](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.6.2) · [Upgrade](docs/INSTALL.md#upgrade) · [Compare changes](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.6.1...v0.6.2)

On 0.6.0 or 0.6.1, choose **Guide → App updates → Check now** to get this
release. On older versions, [install manually](docs/INSTALL.md#upgrade).
Back up your files, finish transfers, unmount and stop sharing first.

| Area | Change |
| --- | --- |
| [Update preferences](docs/APP-UPDATES.md#automatic-downloads) | Check GitHub at startup and daily by default. Automatic downloads are optional. Existing settings carry over. Turn checks off in **Guide → App updates**. |
| [Installation](docs/APP-UPDATES.md#what-installation-changes) | **Update now** downloads, verifies and starts the update. Windows Setup shows progress for an installed copy. Portable users can download the ZIP manually. macOS and Ubuntu keep the previous app beside its replacement. |
| [Move and restore](docs/RECOVERY.md#after-a-crash-or-power-loss) | Check the recovery map again and flush a matching destination before removing the source. On Linux, detect an unplugged disk even when cached files still appear readable. |
| [Attached drives](docs/INSTALL.md) | Recognize Btrfs subvolumes by their shared filesystem UUID. Distinguish XFS drives even if Linux reuses the same device number after a swap. |
| [Virtual drive](docs/VIRTUAL-DRIVE.md#recover-the-library) | Persist catalog commits and block removals across volumes. If a versioned kit fails during a direct edit or deletion, keep the blocks needed by the previous kit. |
| [Wireless access](docs/WIRELESS-DRIVE.md#reconnect-a-computer) | Give a stalled read time to switch to a verified copy, avoid unnecessary reads after short seeks and confirm the host is still available before freeing a local file. |
| [Mounted folders](docs/MOUNT.md#when-something-gets-in-the-way) | Protect open files during renames. On Linux, retry unmounting a failed worker after closing any open files. |

## [0.6.1](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.6.1) · 31 December 2026

**Keep reading when a computer goes offline.** If a local drive has a
usable copy of a part, Borrow Space reads it before contacting a wireless
computer. When the only copy is offline, [reconnect the computer](docs/WIRELESS-DRIVE.md#reconnect-a-computer)
and reopen the file.

[Download 0.6.1](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.6.1) · [Upgrade from 0.6.0](docs/INSTALL.md#upgrade) · [Compare changes](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.6.0...v0.6.1)

The library and recovery kit formats are unchanged.

| Area | What changed |
| --- | --- |
| [Reading and exporting](docs/USING-FILES.md) | Use verified local blocks first. Detect a changed or deleted revision during reads, verification and export. |
| [Make space and Restore](docs/RECOVERY.md) | Retry incomplete writes and directory flushes before removing a source. Recheck the remaining drive after an interruption. History excludes files that never moved. |
| [Paused transfers](docs/TRANSFERS.md) | After a disk-full error, the writer can remove its own verified partial block so it no longer prevents drive removal. Unrecognized data stays in place. |
| [Wireless storage](docs/WIRELESS-DRIVE.md) | Check every staged remote block for missing or short data before publication. A failed check preserves the paused transfer or the previous revision. Pause remains available during this step. |
| [Writable mount](docs/FOLDERS.md#limits) | Prevent direct writes that could leave a truncated folder snapshot. Windows checks for new writes after a flush before allowing deletion. |
| [Device replacement](docs/BALANCE.md) | A failed final kit save keeps the previous recovery path available. The last location cannot be removed while the library still contains empty files or folders. |
| [Moving parts](docs/STORAGE-TOOLS.md) | Storage returns detect edits made after review. Returns and swaps recheck staged data before retiring the previous parts. |
| [Offline access](docs/MOUNT.md) | Renaming files or folders and changing timestamps preserve a current offline test. A failed or outdated test stays invalid. |
| Overview | After an import, the dashboard selects the new file and keeps compatible filters. Overview and Files show the same verification status. |
| Placement | When the first registered location is offline, **Use first location last** keeps the remaining devices in their original order. |
| [Recovery](docs/RECOVERY.md) | Closing a local library ends its versioned backup session. Verified exports of unfinished browser files carry an `.incomplete` suffix. |
| [Wireless sharing](docs/SHARING.md) | Retry a declined connection, refresh after Wi-Fi returns and reconnect a trusted host whose address has changed. |
| Playback | A failed read ahead no longer prevents a valid earlier read. A failed seek keeps the current preview position. If browser launch fails, the app closes the unused link. |
| [Updates](docs/APP-UPDATES.md) | A missing package or failed verification lets you check again without restarting. |

## [0.6.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.6.0) · 31 December 2026

**See which files depend on each device.** On your laptop, open
**Virtual drive → Overview** and select the desktop or a USB drive. You can
check what would still open without it, free space there or move its
allocation to another device.

[Download](README.md#downloads) · [Watch the walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#overview-demo) · [Open MP4](https://techvoyager-varun.github.io/BorrowSpace/overview.mp4) · [Changes since 0.5.0](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.5.0...v0.6.0)

| New in 0.6.0 | What changed |
| --- | --- |
| [Overview](README.md#explore-your-library) | See usable capacity across local drives and computers. Filter files by location and name. Check access, review pending transfers or open Recovery. |
| [Nearby computers](docs/SHARING.md#connect-nearby) | A host can make a share visible for two minutes on a private network. Compare all eight code groups and approve on both devices. Private invitations still work. |
| [Background sharing](docs/SHARING.md#keep-sharing) | A host can keep a share available after closing the main window. Manage it from the tray, menu bar or a small status window. |
| [Mount settings and folders](docs/MOUNT.md) | Reuse a mount location and optionally mount at startup once all storage is online. Create, move and rename nested folders. New recovery kits preserve folder paths and empty directories. |
| [Video streaming](docs/WIRELESS-DRIVE.md#open-a-file) | Sequential playback can fetch up to six blocks ahead within the existing eight-block memory cache. Seeking drops queued reads for the previous position. |
| [Storage balancing](docs/BALANCE.md) | Pick a free-space goal, allowed destinations and a reserve for each. Run once or enable automatic checks with versioned recovery kits for this session. |
| [Device replacement](docs/BALANCE.md#replace-a-device) | Switch primary parts, protection copies and paused transfer data to another device. Rebuild a missing location only if every required part has another readable copy. |
| [Signed app updates](docs/APP-UPDATES.md) | Check GitHub on demand or enable daily checks and temporary downloads. The app verifies the signed checksum list and downloaded package. Installation always asks first. |

### Upgrade and recovery

| Before you… | What to know |
| --- | --- |
| Upgrade from 0.5.0 | [Install 0.6.0 manually](docs/INSTALL.md#upgrade) on every computer. Save independent file backups and a current recovery kit. |
| Create a folder through a writable mount | The first folder upgrades the library to format 4. Versions through 0.5.0 cannot reopen it. Installing alone leaves the existing format intact. |
| Remove an old drive | Wait for cleanup to finish. Verify files, repeat offline tests and save a new kit away from the old device. Keep original transfer sources until jobs finish. |
| Rely on update signatures | The [signed checksum list](docs/INSTALL.md#verify-the-download) is separate from operating-system signing. Windows and Linux packages remain unsigned. The Mac build is ad hoc signed without notarization. |

### Data protection

- Balance and replacement read the destination back before switching the
  storage map. If a versioned kit cannot be published after the switch,
  old parts stay in place until a fresh kit is saved.
- A balance rule skips paused transfers, files with extra copies and
  files with a current offline test. It stops when a required device or
  the active recovery kit becomes unavailable.
- Replacement refuses a target that already holds a duplicate of the same
  part. An offline location with paused transfer data must reconnect first.

## [0.5.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.5.0) · 31 December 2026

**Take files with you.** Check which files will still open when a computer
goes offline. Borrow Space can copy just the missing parts to your laptop
and a USB drive, then read back the entire file using only those devices.

[Downloads](README.md#downloads) · [59-second demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) · [MP4](https://techvoyager-varun.github.io/BorrowSpace/offline.mp4) · [Several computers](README.md#use-more-than-two-computers) · [Changes since 0.4.0](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.4.0...v0.5.0)

> [!IMPORTANT]
> [Back up before upgrading](docs/INSTALL.md#upgrade). Use 0.5.0 on both sides
> of each connection. Resumable transfers, folder imports and extra block
> copies can upgrade the library to format 3. Version 0.4.0 cannot reopen
> that library. Save a separate copy of the actual files and a current
> recovery kit with the map and keys.

| New in this release | What you can do |
| --- | --- |
| [Check access](docs/STORAGE-TOOLS.md#check-which-files-will-open) | Preview any combination of devices, see missing bytes and test offline reads. Choose where new files go. |
| [Transfers](docs/TRANSFERS.md) | Resume individual files or supported HTTPS downloads after a restart. Add another destination for remaining parts. |
| [Give space back](docs/STORAGE-TOOLS.md#return-space) | Request some or all of a share. Review and move eligible blocks to other locations before releasing space. |
| [Rescue files](docs/STORAGE-TOOLS.md#recover-intact-files) | Filter results from a recovery kit and export selected, verified files even when another file is incomplete. |
| [Folders](docs/FOLDERS.md) | Import a read-only folder snapshot, resume it and recover a single path or the entire tree. |
| [Update calculator](docs/UPDATES.md) | Account for permanent growth after an update and choose which files to restore first. |
| [Swap files](docs/STORAGE-TOOLS.md#swap-two-files) | Exchange two virtual drive files in small batches when a full temporary copy won’t fit. |
| [Protect files](docs/STORAGE-TOOLS.md#keep-an-extra-copy) | Put a verified second copy of each part on a different storage location. Choose separate physical devices. |
| [Trusted computers](docs/TRUSTED.md) | Pair once with each computer. Allow reconnection after unlocking, or keep using one-time invitations. |

### Reliability fixes

- A failed offline or protection test takes priority over an earlier successful check. A changed file needs a fresh test.
- A versioned kit becomes available only after the new storage map is saved. If publication stops halfway, the library keeps the old parts until a new kit is saved.
- A resumed transfer checks the source before reusing progress. Folder snapshots preserve relative paths and empty directories.

## [0.4.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.4.0) · 31 December 2026

**One file across computers.** Use spare space on a desktop over private
Wi-Fi alongside the laptop and external drives. Open a supported video on
the laptop and seek through it while both computers are connected.

[Get the desktop app](README.md#downloads) · [Watch the 37-second walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Set up both computers](docs/WIRELESS-DRIVE.md)

| Change | What it means for you |
| --- | --- |
| **Add computer** in Storage | Set a limit on each computer. Extra encrypted blocks go to locations with room. |
| Playback | The viewer can keep up to eight verified blocks in memory and fetch the next block during sequential reads. A dropped read can retry once. |
| Disconnect and reconnect | See how many files depend on the selected computer. Use **Refresh** to check an idle connection. Unrelated local files stay available. |
| Library recovery | A password-protected backup records where the parts live. Recovery checks every block before accepting the catalog. You need the original storage and a fresh invitation per shared folder. |
| Safer writes | The app checks block sizes against the available space before importing and keeps the previous revision if an edit fails before commit. |
| Compatibility | Adding a computer upgrades that library to a format that requires 0.4.0. Keep a current library backup and independent file backups. Local-only libraries keep their original format. |

**Mount fixes** · On Linux, unmounting gave the driver time to finish
closing the last file. **Open as folder** gained support for older
mounting tools. See the [current instructions](docs/WIRELESS.md#open-as-folder)
for built-in folder access.

**Before upgrading** · Install 0.4.0 on each computer using the virtual
drive. Keep independent copies of the files as well as the library backup.
The separate **Wireless** library still supports whole-file storage.

## [0.3.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.3.0) · 31 December 2026

**One file can now span several local drives.** A video larger than either
drive can play as one file while both are connected. [Watch the new walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo)
or [download the desktop app](README.md#downloads).

| Feature | What you can do |
| --- | --- |
| [Virtual drive](docs/VIRTUAL-DRIVE.md) | Download or import one file across several local drives. Play, seek, verify or export it while the drives are connected. |
| [Writable mount](docs/VIRTUAL-DRIVE.md#writable-mounts) | Use compatible desktop apps with a flat library of files through an optional driver. |
| [Library recovery](docs/VIRTUAL-DRIVE.md#recover-the-library) | Back up the map and keys with a password. Keep separate backups of the actual files. |
| [Make space](docs/HOW-IT-WORKS.md#3-copy-verify-and-release) | Move two large files at once when they use different spares. See a reminder when there appears to be enough room to restore. |

- **Borrow Space** now appears as two words in the desktop app, Windows Start
  and macOS Applications. Existing sessions and wireless keys keep their original locations.
- On Ubuntu and other Linux desktops, choose **Guide → Add to Applications** to
  create a shortcut for your account. You can remove it from the same screen.
- The [24-second demo](https://techvoyager-varun.github.io/BorrowSpace/#demo)
  shows both moving files across local drives and reading a file wirelessly.

**Fixes** · On Windows, Borrow Space now waits for the filesystem driver
to release closed file handles before unmounting. Exports show the
verification step and accept cancellation before publishing the saved
copy. Resumed transfers count previously completed files in the progress bar.

**Compatibility** · Wireless remains a separate library in this release.
The experimental writable drive supports individual files at the root.
Keep independent backups of your data and a current library backup.

## [0.2.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.2.0) · 29 December 2026

**Wireless storage** lets a second computer lend disk space over a trusted
private network. [Set up both computers](docs/WIRELESS.md) or
[update an existing installation](docs/INSTALL.md#upgrade).

| Added | What changed |
| :--- | :--- |
| **Share space** | Choose a private adapter, folder and limit. Pair once with a ten-minute invitation. |
| **Store files** | Encrypt each block on the borrowing computer and send it directly over TLS 1.3. The host verifies the stored bytes. |
| **Read** | Jump to a byte offset, open supported media in a browser or use an optional read-only folder. |
| **Back up keys** | Export password-protected keys before using **Free space**. Keep an independent backup of your files. |
| **Bring back** | Verify the local copy before returning space on the host. **Save a copy** keeps both. |

Local drive moves still work offline. Wireless storage has a separate
library and recovery process. Local scans skip wireless folders and key backups.

[Compare 0.1.2 → 0.2.0](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.1.2...v0.2.0)

---

## [0.1.2](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.2) · 29 December 2026

**Faster transfers for folders full of small files.** Moving and restoring
2,048 files took 70.4 seconds in a paired Windows test, down from 250.8 seconds
in 0.1.1. [See the measurements and limitations](docs/PERFORMANCE.md).

### Changed

- Move up to eight small files together and share durable journal writes.
  Each copy is still flushed and verified before the source is removed.
- Reduce repeated path processing while keeping drive and file checks current.
- Keep the desktop progress display responsive and reduce work when sorting,
  filtering or selecting large lists.

### Fixed

- Find valid plans that could be missed when many files have the same size.
- Skip empty files during a scan. They cannot free any file contents.
- Preserve saved checksums when a pause coincides with a journal update.
- Show **Resume to verify** when a saved status cannot confirm a file's
  location. Keep progress from moving backward after a late file error.

### Added

- **Save a copy** lets you use one parked file without restoring the entire
  session. Select one row in **Restore** and choose a private local folder.
- The saved session shows the actual available space on the original drive
  when it can identify that volume. Snapshots and shared blocks can make
  the result differ from the planned total.
- [Windows Setup](docs/INSTALL.md#windows) installs for the current user,
  adds a Start shortcut and supports removal through Settings. The portable
  ZIP remains available. New downloads cover macOS on Apple silicon and
  Intel, and Ubuntu Linux on x64.
- [Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)
  compares the selected package with its published SHA-256 in the browser.
- An [installation guide for all three packages](docs/INSTALL.md), a
  [desktop walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#demo) and
  [examples for using a file on a second computer](docs/USING-FILES.md).
- A configurable benchmark that reopens the journal and independently checks
  paths, sizes and SHA-256 hashes on the spare and after restore.

**Upgrading** keeps active sessions and their original recovery maps.
Close the old app, run Setup or extract the portable ZIP to a fresh folder
and use the same Windows account. Keep the journal and spare drives intact.

[Compare 0.1.1 → 0.1.2](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.1.1...v0.1.2)

---

## [0.1.1](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.1) · 29 December 2026

**Less personal information in completed history and new recovery maps.**

- Retain the start time, total bytes and file count of up to 20 completed
  sessions. Convert older completed records to summaries on first launch.
- Write relative paths to new recovery maps. Keep the source folder and
  volume ID on the original computer.
- Reject remote drag-and-drop URLs before checking local files.
- Reuse a journal connection during transfers and reduce repeated drive queries.
- Add a two-volume benchmark, build the app icon with Qt and reduce the
  website's initial download. Respect reduced motion and data saving.

After history migration, use 0.1.1 or later with that journal.

[Compare 0.1.0 → 0.1.1](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.1.0...v0.1.1)

---

## [0.1.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.0) · 29 December 2026

**First portable Windows x64 release.**

- Preview a plan across multiple local volumes, exclude files and recalculate.
- Verify each copy before removing the original. Pause, resume or undo a move.
- Reopen the active session and restore files to their original locations.
- Recover files manually with the map on each spare drive.
- Try a simulated 24 GB move in the desktop app or on the website.
