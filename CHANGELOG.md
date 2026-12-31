<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="https://github.com/techvoyager-varun/BorrowSpace/releases">Releases</a>
</p>

# Changelog

[Get the latest release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest) · [Upgrade](docs/INSTALL.md#upgrade) · [Benchmarks](docs/PERFORMANCE.md)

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

**Mount fixes** · On Linux, unmounting gives the driver time to finish
closing the last file. **Open as folder** also works with rclone builds
that lack the newer memory-limit flag. On WSL, use a
[current rclone release](docs/WIRELESS.md#open-as-folder).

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

**Fixes** · Windows now waits for WinFsp to release closed handles before
unmounting. Exports show the verification step and accept cancellation
before publishing the saved copy. Resumed transfers count previously
completed files in the progress bar.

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
