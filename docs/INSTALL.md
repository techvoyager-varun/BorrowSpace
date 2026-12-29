<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="RECOVERY.md">Recovery</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Install Borrow Space 0.2.0

[Windows](#windows) · [Windows portable](#windows-portable) · [macOS](#macos) · [Ubuntu](#ubuntu) · [Upgrade](#upgrade) · [Uninstall](#remove-borrow-space)

**Start here if you want to make room for an update.** Download one file
for your computer. You can install, check your download and try the app
without a terminal, Python or a Borrow Space account.

| Computer | Download | How it opens |
| :--- | :--- | :--- |
| **Windows x64** | [Setup EXE ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64-setup.exe) | Adds Borrow Space to Start for your account |
| Windows x64 · portable | [Portable ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64.zip) | Run from an extracted folder |
| **macOS** · Apple silicon or Intel | [Universal ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-macos-universal2.zip) | Drag the app into Applications |
| **Ubuntu 24.04 x64** | [Linux TAR.GZ ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-linux-x64.tar.gz) | Extract the folder in Home |

Download from the [project website](https://techvoyager-varun.github.io/BorrowSpace/#downloads) or the
[GitHub release](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.2.0). GitHub’s **Source code**
links are for developers. If you already have files on a spare drive,
read [Upgrade](#upgrade) before opening the new version.

## Two computers on Wi-Fi

Install the current version on both computers and select **Wireless**.
[Follow the connection guide](WIRELESS.md) to share space and read files
on demand. The optional [read-only folder](WIRELESS.md#open-as-folder)
uses additional software. The built-in reader works out of the box.

## Open the app

**Which name should I look for?** [Current builds](BUILD.md#app-names-in-current-builds) use **Borrow Space**.
The published 0.2.0 packages use the original spelling `BorrowSpace`
in menus, folder names and filenames. Keep the names your download uses.

**Publisher status.** Windows and Linux downloads are unsigned.
The Mac app has an ad hoc signature without Apple notarization.
If Windows, [Gatekeeper](https://support.apple.com/en-us/102445) or another
system protection blocks the app, stop and leave the protection on.
[Check the download](#verify-the-download) before opening it.

### Windows

1. Save [BorrowSpace-0.2.0-windows-x64-setup.exe](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64-setup.exe)
   in **Downloads**. Windows 10 or 11 on an Intel or AMD x64 PC is required.
2. In **File Explorer → Downloads**, double-click the setup file. Choose
   **Install**. Setup installs for your account without administrator rights.
3. Leave the option to open the app selected and click **Finish**.
   Next time, search **Start** for **Borrow Space** (`BorrowSpace` in 0.2.0).
4. Select **[Try a sample](#try-the-sample)**. No spare drive is needed yet.

Setup puts the program in `%LOCALAPPDATA%\Programs\BorrowSpace`.
Your session records live in a [separate folder](#upgrade).

### Windows portable

1. Save the [portable ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64.zip).
   Right-click it in File Explorer and choose **Extract All → Extract**.
2. Open the extracted **Borrow Space** folder and double-click `Borrow Space.exe`.
   The published 0.2.0 ZIP contains `BorrowSpace\BorrowSpace.exe`.
   If Windows hides extensions, look for the file with type **Application**.
3. Keep `_internal` next to the app. For a Start shortcut in current builds,
   right-click `Borrow Space.exe` and choose **Pin to Start**. Leave the
   extracted folder in place so the shortcut keeps working.
4. Choose **[Try a sample](#try-the-sample)**.

Portable describes the program folder. Recovery data still lives on the
original computer under your Windows account.

### macOS

1. Save the [Mac Universal ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-macos-universal2.zip).
   The same download contains code for Apple silicon and Intel.
2. In **Finder → Downloads**, double-click the ZIP if your browser hasn’t
   already extracted it. Drag `Borrow Space.app` (`BorrowSpace.app` in the
   published 0.2.0 ZIP) into **Applications**.
3. Open the app from **Applications** and select **[Try a sample](#try-the-sample)**.

The 0.2.0 release was run on Intel and checked for both architectures.
The [current build checks](BUILD.md#inside-the-universal-mac-archive)
also run new archives on Apple silicon. Use separate APFS storage for real transfers.

### Ubuntu

1. Save the [Linux archive](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-linux-x64.tar.gz).
   Use a desktop session with X11 or XWayland.
2. In **Files → Downloads**, right-click the archive and choose **Extract** or
   **Extract Here**. Move the extracted folder to a location in **Home**
   where you want to keep it.
3. Open the **Borrow Space** folder containing `_internal`. Double-click **Borrow Space**
   and choose **[Try a sample](#try-the-sample)**. The published 0.2.0
   archive uses `BorrowSpace/BorrowSpace`.

**Optional Applications shortcut in current Ubuntu packages.** Choose
**Guide → Add to Applications** to add **Borrow Space** to your account’s
Applications menu. The published 0.2.0 archive opens directly from Files
and predates this option.

The shortcut points to the extracted folder. Keep it in place. Before moving
the folder or uninstalling, choose **Guide → Remove from Applications**.
After moving the folder, launch the app from its new location to add it
again. Extracting the archive installs nothing automatically.

Keep the folder on a local Linux filesystem. If the app reports missing
Qt libraries, see [Ubuntu dependencies](BUILD.md#ubuntu-dependencies).
Other Linux distributions can have different library versions.

## Verify the download

1. Keep the original download, including its exact filename. For a ZIP or
   TAR.GZ, check the archive before extracting it.
2. Open [Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify) in a current browser.
   Click **Check my download** and choose your Borrow Space download.
3. Look for **Checksum matches** and the correct filename. If you see
   **Checksum mismatch**, do not open the file. Download it again from
   the official release and repeat the check.

The browser computes SHA-256 locally. No file is uploaded. A match confirms
that the contents agree with the release. It cannot verify who published it.
The check is available for the version currently on the website. For
independent checks or older versions, use the checksum file from that
version’s release.

[SHA256SUMS.txt for 0.2.0](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/SHA256SUMS.txt) · [Manual checks](BUILD.md#check-a-download-manually)

## Choose compatible drives

Use separate, writable local volumes with independent free space. Keep a
backup elsewhere. Borrow Space leaves a 64 MiB reserve on each spare drive.

| Platform | Source and spare drives |
| --- | --- |
| Windows | Use local drives with drive letters. Each file must fit the destination's filesystem limits. FAT32 cannot hold a file of 4 GiB or more. |
| Ubuntu | Use ext4, XFS or Btrfs. Subvolumes of one Btrfs filesystem share its capacity. |
| macOS | Use APFS only. Choose a separate disk or container because [APFS volumes in one container share free space](https://support.apple.com/guide/disk-utility/add-delete-or-erase-apfs-volumes-dskua9e6a110/mac). |

Avoid network drives and synced folders. Files with extra metadata, such
as macOS resource forks or Windows alternate data streams, may be skipped.

## Try the sample

Choose **Try a sample**, inspect the six proposed moves, then select
**Simulate move**. Select a row to see both locations. Choose
**Simulate restore** to bring the example files back. This uses no real
files and requires no spare drive.

[![Sample plan with six files split between drives A and B](images/sample-move.png)](https://techvoyager-varun.github.io/BorrowSpace/#demo)

[Watch the 24-second walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#demo) ·
[Try the interactive website](https://techvoyager-varun.github.io/BorrowSpace/)

## Make room for an update

> [!IMPORTANT]
> Start with replaceable files that you have backed up elsewhere.
> Close editors, games and sync tools using the folder. Use private drives.
> The spare holds readable copies and Borrow Space removes verified originals.

![Make space screen with a source folder, a 24 GB target and two spare drives](images/make-space.png)

| Step | In Borrow Space |
| --- | --- |
| 1. Choose files | In **Make space**, drop a local folder onto **Source folder**. Choose a folder inside a drive, such as a folder of exported videos. |
| 2. Set the goal | Enter the **additional** space needed. If an update needs 30 GB free and you have 6 GB, enter 24 GB. One GB is 1,000 MB. |
| 3. Pick spare drives | Select one or more other local volumes. **Refresh** checks newly connected drives. **Use a folder on another drive** selects a particular destination. |
| 4. Review | Choose **Preview moves**. Check the files, sizes and destinations. **Exclude selected** recalculates the plan. Clear any filter and review the full list before confirming. |
| 5. Move | Confirm your backup and choose **Move … files**. Keep all drives connected until **Files on spare drives** appears. Check the original drive's free space before starting the update. |
| 6. Bring files back | When you have enough room on the original drive, open **Restore → Restore files**. Wait for **Files back in place**, then open a few returned files and check them against your backup. |

**Need one file now?** Open **Restore**, select one row and choose **Save a copy**.
[Open a working copy](USING-FILES.md) in your usual app while the rest of the
session stays on the spare drives.

An update can permanently use some of the free space. If the files no longer
fit, free more room on the original drive before restoring. Leave the spare
folders and the journal intact. See [recovery after a pause](RECOVERY.md).

## Upgrade

Choose **Pause** if a move or restore is running and wait for it to stop.
If you added an Ubuntu shortcut, choose **Guide → Remove from Applications**.
Close Borrow Space and keep all spare folders and the journal in place.

| Your current copy | How to update |
| :--- | :--- |
| Windows Setup | Run the new [Setup EXE](#windows) from the same account. Open it from Start. |
| Windows portable, including 0.1.0 and 0.1.1 | Run [Setup](#windows) or extract the new [portable ZIP](#windows-portable) into a fresh folder. You can switch to Setup without moving the journal. |
| macOS | Quit the old app, drag the new one into **Applications** and open it from Finder. If both names appear, verify that **Borrow Space.app** opens your sessions, then move only the old **BorrowSpace.app** to the Trash. Keep your data folder. |
| Ubuntu | Extract into a fresh folder and launch the new executable there. To add a shortcut for the new location, use **Guide → Add to Applications** where available. |

Open **Restore** on the original computer under the same account and check
that the active session appears before resuming. Sessions from the 0.1 series keep their maps. The first upgrade from 0.1.0 converts completed
records into summaries. Use the newer version afterward.

### Where recovery data lives

Borrow Space keeps its journal in the current account's
[local app data folder](https://doc.qt.io/qt-6/qstandardpaths.html).
The data folder keeps the name `BorrowSpace` across upgrades. Leave it
in place. On Linux, a custom `XDG_DATA_HOME` replaces `~/.local/share`.

| Platform | Journal |
| --- | --- |
| Windows | `%LOCALAPPDATA%\BorrowSpace\sessions.sqlite` |
| Ubuntu | `~/.local/share/BorrowSpace/sessions.sqlite` |
| macOS | `~/Library/Application Support/BorrowSpace/sessions.sqlite` |

**Wireless** stores `wireless.sqlite` next to the journal. Keep it private.
It contains decryption keys. [Back up the keys](WIRELESS.md#store-files-and-free-space)
before replacing a computer or removing any app data.

## Remove Borrow Space

For wireless files, choose **Bring back** for each file you still need and
check the local copies. [Reconnect the original host](WIRELESS.md#reconnect-or-change-computers)
if necessary. Removing the app leaves the encrypted storage folder intact.

Restore or undo any active session first. Check that your files are back.
To remove completed summaries too, select **History → Clear history**.
If you added the Ubuntu shortcut, choose **Guide → Remove from Applications**.
Then close the app before removing it.

| Package | How to remove it |
| :--- | :--- |
| Windows Setup | **Settings → Apps → Installed apps** (Windows 10 **Apps & features**). Find **Borrow Space** and choose **Uninstall**. |
| Windows portable | Remove the extracted app folder and any shortcuts you created. |
| macOS | Move **Borrow Space** from Applications to the Trash. |
| Ubuntu | Remove the extracted program folder. |

Removing the app leaves your [local journal](#where-recovery-data-lives),
spare folders and separately saved working copies in place. Uninstalling
does not restore files. If a transfer is incomplete, keep those folders
and follow the [recovery guide](RECOVERY.md).

[Installation problems](../SUPPORT.md) · [Local records and privacy](PRIVACY.md)
