<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="RECOVERY.md">Recovery</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

<a id="install-borrow-space-030"></a>
<a id="install-borrow-space-040"></a>
<a id="install-borrow-space-050"></a>
<a id="install-borrow-space-060"></a>
<a id="install-borrow-space-061"></a>
<a id="install-borrow-space-062"></a>

<a id="install-borrow-space-070"></a>

# Install Borrow Space 0.8.0

[Windows](#windows) · [Windows portable](#windows-portable) · [macOS](#macos) · [Ubuntu](#ubuntu) · [Verify](#verify-the-download) · [Upgrade](#upgrade) · [Uninstall](#remove-borrow-space)

Choose one package below. You can check the download, open the app and
try the sample without a terminal, Python or a Borrow Space account.

| Computer | Download | How it opens |
| :--- | :--- | :--- |
| **Windows x64** | [Setup EXE ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64-setup.exe) | Adds Borrow Space to Start for your account |
| Windows x64 · portable | [Portable ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64.zip) | Run from an extracted folder |
| **macOS** · Apple silicon or Intel | [Universal ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-macos-universal2.zip) | Drag the app into Applications |
| **Ubuntu 24.04 x64** | [Linux TAR.GZ ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-linux-x64.tar.gz) | Extract the folder in Home |

Download from the [project website](https://techvoyager-varun.github.io/BorrowSpace/#downloads) or the
[GitHub release](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.8.0). GitHub’s **Source code**
links are for developers. [Check the download](#verify-the-download)
before opening or extracting it.

> [!IMPORTANT]
> **Using 0.6.2 or later?** Choose **Update now** in the [startup notice](APP-UPDATES.md#update-from-the-notice).
> From **0.6.0** onward, you can open **Guide → App updates → Check now**.
>
> **On 0.5.0 or earlier?** [Upgrade manually](#upgrade) on each computer.
> Save a current recovery kit and a separate copy of the files first.
> Installing 0.8.0 keeps the existing library format. Creating your first
> folder through a writable mount upgrades the library to format 4.
> **Versions before 0.6.0 cannot open that library.**

## Choose what to try first

| I want to… | Start here |
| --- | --- |
| Save a download across several drives | [Choose a download method](TRANSFERS.md#before-downloading-a-file) or [finish a download already in progress](TRANSFERS.md#already-downloading-in-another-app). |
| Open a stored file in an installed app | In **Virtual drive → Files** or **Wireless**, select one file and choose [Open with…](USING-FILES.md#open-with). |
| See which files need a particular drive | Choose **[Virtual drive → Overview](../README.md#explore-your-library)** and select a location. [Watch the demo](https://techvoyager-varun.github.io/BorrowSpace/#overview-demo) · [Open MP4](https://techvoyager-varun.github.io/BorrowSpace/overview.mp4). |
| Explore without connecting a drive | **[Try a sample](#try-the-sample)** shows a move and restore with six fictional files. |
| Keep free space available on my laptop | [Balance storage](BALANCE.md#balance-once) moves eligible parts once or follows an [automatic rule](BALANCE.md#automatic-balance) during this session. |
| Retire a drive or computer | [Replace device](BALANCE.md#replace-a-device) copies and verifies parts before switching the map. |
| Open a project at a familiar folder path | [Mount settings](MOUNT.md) lets you reuse a mount location and create nested folders. Check [platform support](VIRTUAL-DRIVE.md#writable-mounts). |
| Leave a computer at home | **[Files → Check access](STORAGE-TOOLS.md#check-which-files-will-open)** in Virtual drive shows which parts you still need. [Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo). |
| Pause a large transfer and continue later | Start in **[Virtual drive → Files → Transfers](TRANSFERS.md)** for files or supported HTTPS downloads. Use **[Tools → Folders](FOLDERS.md)** for a folder snapshot. |
| Save a single file across my laptop and an external drive | **[Virtual drive](VIRTUAL-DRIVE.md#set-up-the-drive)** stores encrypted parts on several drives. [Watch the 21-second example](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo). |
| Split one file between two computers | **[Virtual drive → Storage → Add computer](WIRELESS-DRIVE.md#set-up-both-computers)** stores parts on your other computer. [Watch the walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo). |
| Make room for an update | **[Update calculator](UPDATES.md)** estimates how much to [move](#make-room-for-an-update) and whether the files will fit afterward. |
| Keep whole files on a second computer | **[Wireless](WIRELESS.md)** stores each complete encrypted file on the host. |

**Borrow Space is the only download needed for mounting on supported
desktops.** Choose [Mount drive](MOUNT.md) for a writable library, or
[Open as folder](WIRELESS.md#open-as-folder) for one read-only file.
Borrow Space prefers a compatible filesystem driver if one is already installed.

| Desktop | Built-in support |
| --- | --- |
| Windows 10 and 11 | The WebClient service maps the drive. Cloud Files can open one file using a temporary folder on a fixed local NTFS drive outside synced folders. |
| macOS | The built-in WebDAV client handles both options. |
| Ubuntu Desktop | System FUSE 3 needs `fusermount3` and access to `/dev/fuse`. Minimal installations may lack these. |

A disabled service or restricted computer can prevent mounting. Windows
WebDAV often limits files to 50,000,000 bytes. For larger files, use
[Transfers](TRANSFERS.md), [Open with…](USING-FILES.md#open-with) with
**Direct stream**, or **Open as folder** with Cloud Files.

Use a trusted computer. WebDAV can expose the local address to other
users on the computer. WebDAV and Cloud Files may cache complete readable
files. [Review local mount privacy](PRIVACY.md#local-mounts) first.

The [storage tools guide](STORAGE-TOOLS.md) covers extra copies, returning
space, swapping files and recovery.

## Two computers on Wi-Fi

Install **0.8.0 on each computer**. Keep them awake on the same trusted
private Wi-Fi or Ethernet network. On the computer with spare space,
open **Wireless → Share space**. Choose a private local folder and a limit.

| Connection method | On the host | On the computer that needs space |
| --- | --- | --- |
| [Connect nearby](SHARING.md#connect-nearby) | Choose **Make visible** for up to two minutes. | Choose **Find nearby**, select the matching number and request access. Compare all eight code groups on both screens. Approve on both computers within a minute, before visibility expires. |
| Private invitation | Send the single-use invitation privately. | Use it within ten minutes in the appropriate mode below. |
| [Existing trusted pairing](TRUSTED.md) | Choose **Share again** and unlock the pairing. | In **Virtual drive**, unlock the matching saved pairing to reconnect. |

### Where to connect

| Goal | Where to start |
| --- | --- |
| [Split a file between the two computers](WIRELESS-DRIVE.md) | Add a local folder in **Virtual drive → Storage**, then choose **Add computer**. For a 20 GB file, try a 5 GB local limit and 16 GB on the other computer to leave room for overhead. |
| [Keep a whole file on the host](WIRELESS.md#connect-the-computers) | Open **Wireless → This computer needs space** and choose **Connect**. |
| [Reconnect with a new invitation](WIRELESS-DRIVE.md#reconnect-a-computer) | In **Virtual drive → Storage**, select the existing computer and choose **Reconnect**. Match the **Storage ID** on both screens. |

To use [several computers](WIRELESS-DRIVE.md#use-more-than-one-host),
repeat **Add computer** for each host. Whole-file **Wireless** uses a
separate connection. On a connected host, choose
[Keep sharing](SHARING.md#keep-sharing) if you need to close the main window.
The host must stay awake. **Stop sharing** ends access.

To see one file in your file manager, select **Read → [Open as folder](WIRELESS.md#open-as-folder)**
on the borrowing computer. Close the viewer and choose **Close file** when done.

## Open the app

Search for **Borrow Space** in your desktop menu after installation or
use the extracted app directly for portable downloads.
Download filenames and the [data folder](#where-recovery-data-lives) keep
the spelling `BorrowSpace` so existing sessions and keys stay in place.

**Publisher status.** Windows and Linux downloads are unsigned.
The Mac app has an ad hoc signature without Apple notarization.
If Windows, [Gatekeeper](https://support.apple.com/en-us/102445) or another
system protection blocks the app, stop and leave the protection on.
[Check the download](#verify-the-download) before opening it.

### Windows

1. Save [BorrowSpace-0.8.0-windows-x64-setup.exe](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64-setup.exe)
   in **Downloads**. Windows 10 or 11 on an Intel or AMD x64 PC is required.
2. In **File Explorer → Downloads**, double-click the setup file. Choose
   **Install**. Setup installs for your account without administrator rights.
3. Leave the option to open the app selected and click **Finish**.
   Next time, search **Start** for **Borrow Space**.
4. Select **[Try a sample](#try-the-sample)**. No spare drive is needed yet.

Setup puts the program in `%LOCALAPPDATA%\Programs\BorrowSpace`.
Your session records live in a [separate folder](#where-recovery-data-lives).

### Windows portable

1. Save the [portable ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64.zip).
   Right-click it in File Explorer and choose **Extract All → Extract**.
2. Open the extracted **Borrow Space** folder and double-click `Borrow Space.exe`.
   If Windows hides extensions, look for the file with type **Application**.
3. Keep `_internal` next to the app. For a Start shortcut,
   right-click `Borrow Space.exe` and choose **Pin to Start**. Leave the
   extracted folder in place so the shortcut keeps working.
4. Choose **[Try a sample](#try-the-sample)**.

Portable describes the program folder. Recovery data still lives on the
original computer under your Windows account.

### macOS

1. Save the [Mac Universal ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-macos-universal2.zip).
   The same download contains code for Apple silicon and Intel.
2. In **Finder → Downloads**, double-click the ZIP if your browser hasn’t
   already extracted it. Drag `Borrow Space.app` into **Applications**.
3. Open the app from **Applications** and select **[Try a sample](#try-the-sample)**.

The [Mac build checks](BUILD.md#inside-the-universal-mac-archive) run the
same archive on Intel and Apple silicon. Choose local APFS storage for transfers.

### Ubuntu

1. Save the [Linux archive](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-linux-x64.tar.gz).
   Use a desktop session with X11 or XWayland.
2. In **Files → Downloads**, right-click the archive and choose **Extract** or
   **Extract Here**. Move the extracted folder to a location in **Home**
   where you want to keep it.
3. Open the **Borrow Space** folder containing `_internal`. Double-click **Borrow Space**
   and choose **[Try a sample](#try-the-sample)**.
4. For a shortcut, choose **Guide → Add to Applications**. Search for
   **Borrow Space** in your account’s Applications menu.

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

| Release file | Purpose |
| --- | --- |
| [SHA256SUMS.txt](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/SHA256SUMS.txt) | Lists the SHA-256 value for each of the four 0.8.0 packages. [Check a download manually](BUILD.md#check-a-download-manually). |
| [SHA256SUMS.txt.sig](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/SHA256SUMS.txt.sig) | Detached Ed25519 signature of that exact checksum file. [App updates](APP-UPDATES.md) verifies the signed list and checks the chosen package against it. |

The app's release signature is separate from publisher signing on Windows
and notarization on macOS. Keep your operating system's protections on.

## Choose compatible drives

Use separate, writable local volumes with independent free space. Keep a
backup elsewhere. Borrow Space leaves a 64 MiB reserve on each spare drive.

| Platform | Source and spare drives |
| --- | --- |
| Windows | Use local drives with drive letters. FAT32 cannot hold a whole file of 4 GiB or more. **Virtual drive** stores files in smaller parts. |
| Ubuntu | Use ext4, XFS or Btrfs. Subvolumes of one Btrfs filesystem share its capacity. |
| macOS | Use APFS only. Choose a separate disk or container because [APFS volumes in one container share free space](https://support.apple.com/guide/disk-utility/add-delete-or-erase-apfs-volumes-dskua9e6a110/mac). |

Avoid network drives and synced folders. Files with extra metadata, such
as macOS resource forks or Windows alternate data streams, may be skipped.

### Which devices can I use?

The operating system must expose a writable local volume in a supported
format. The connector alone cannot tell you whether a device will work.

| Device | How to use it |
| --- | --- |
| USB stick, external SSD, hard disk or SD card | Connect it, wait for it to appear as a local drive, then choose a private folder. The same checks apply through USB-A, USB-C, Thunderbolt or a dock. Use a stable cable and adequate power. |
| Disk attached to another computer | On that computer, choose a folder on the disk in **Share space**. [Connect over Wi-Fi](WIRELESS-DRIVE.md). Keep the host awake and the disk attached. |
| Phone or camera in file transfer mode | A portable-device listing such as Android MTP or a photo library cannot serve as a drive. Borrow Space has no mobile host. A removable card in a reader can work if it mounts as a supported local volume. |

**Before unplugging**, finish or pause transfers, close viewers, unmount
the virtual drive and stop sharing. Eject the physical disk through the
operating system. If it disconnects unexpectedly, follow the
[recovery steps](RECOVERY.md#after-a-crash-or-power-loss).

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
| 2. Set the goal | Enter the **additional** space needed. If an update needs 30 GB free and you have 6 GB, enter 24 GB. Alternatively, open **[Update calculator](UPDATES.md)** and enter the **total** 30 GB requirement there. |
| 3. Pick spare drives | Select one or more other local volumes. **Refresh** checks newly connected drives. **Use a folder on another drive** selects a particular destination. |
| 4. Review | Choose **Preview moves**. Check the files, sizes and destinations. **Exclude selected** recalculates the plan. Clear any filter and review the full list before confirming. |
| 5. Move | Confirm your backup and choose **Move … files**. Keep all drives connected until **Files on spare drives** appears. Check the original drive's free space before starting the update. |
| 6. Bring files back | When you have enough room on the original drive, open **Restore → Restore files**. Wait for **Files back in place**, then open a few returned files and check them against your backup. |

**Need one file now?** Before starting a restore, select one row in
**Restore** and choose **Save a copy**.
[Open a working copy](USING-FILES.md) in your usual app while the rest of the
session stays on the spare drives.

If the update used more space than expected, choose **Restore → What fits?**
to [bring back a selection first](UPDATES.md#restore-priority-files).
Leave the spare folders and journal intact until every file is home.
See [recovery after a pause](RECOVERY.md).

## Upgrade

**Already on 0.6.0 or later?** Use [Guide → App updates](#get-future-updates-from-the-app).
Finish active transfers and back up your data first. Installing 0.8.0 keeps
the same library format. If a prior download is missing or cannot be verified,
restart Borrow Space and choose **Check now** to get a fresh download.

**Coming from 0.5.0 or earlier?** Download the new package at the
[top of this page](#install-borrow-space-080) and follow the manual steps
below. In-app updates start with 0.6.0.

1. **Finish active work.** Wait for downloads and writes to finish. For a
   move or restore, choose **Pause** and wait for it to stop. Close viewers
   and mounted files, then choose **Close link**, **Unmount** or **Close file**.
2. **Preserve your recovery data.** Keep independent copies of your files.
   Save a current [virtual drive backup](VIRTUAL-DRIVE.md#recover-the-library)
   and [whole-file Wireless key backup](WIRELESS.md#store-files-and-free-space)
   for the features you use. Keep each password separately.
3. **Quit on all computers.** Disconnect on the borrower, then choose
   **Stop sharing** on each host. Check the tray if sharing continues in
   the background. Remove any Ubuntu shortcut via **Guide →
   Remove from Applications**. Keep the journal, catalogs and every storage
   folder in place. Install the new version using the same account.

| Your current copy | How to update |
| :--- | :--- |
| Windows Setup | Run the new [Setup EXE](#windows) from the same account. Open it from Start. |
| Windows portable | Run [Setup](#windows) or extract the new [portable ZIP](#windows-portable) into a fresh folder. You can switch to Setup without moving the journal. |
| macOS | Quit the old app, drag the new one into **Applications** and open it from Finder. If both names appear, verify that **Borrow Space.app** opens your sessions, then move only the old **BorrowSpace.app** to the Trash. Keep your data folder. |
| Ubuntu | Extract into a fresh folder and launch the new executable there. To add a shortcut for the new location, use **Guide → Add to Applications** where available. |

### Get future updates from the app

**Using 0.6.0 or 0.6.1?** Open **Guide → App updates**
on each computer. Choose **Check now**, then **Download update** if a
newer release is available. After verification, finish transfers, unmount
and stop sharing. Choose **Install update** and confirm. Automatic checks
and downloads are optional in these versions.

**Starting with 0.6.2**, the app checks GitHub at startup and daily while
running unless you turned off automatic checks. When the notice shows a
newer version, choose **Update now** to download, verify and start
installation. Reopen the app to use the new version. Change check and
download preferences separately in [Guide → App updates](APP-UPDATES.md#automatic-downloads).

- **Windows Setup** shows a progress window for installed copies.
- **Windows portable** offers **Open Setup** for a separate installation.
  To stay portable, [download the new ZIP](#windows-portable) manually.
- **macOS and Ubuntu** keep the previous app in a folder beside its
  replacement.

If installation cannot complete, keep the data folder in place and follow
the manual steps above. [How app updates work](APP-UPDATES.md)

### What changes for an existing library

Open the existing library on the original computer. Check one familiar file
with **Files → Verify** before making changes. Simply installing the app
leaves the library format unchanged.

| What you use | What to expect after installing 0.8.0 |
| --- | --- |
| [Open with…](USING-FILES.md#open-with) | Remembered viewers stay in this account’s local journal. The operating system’s default apps stay the same. |
| Existing local or wireless **Virtual drive** | The app reads catalog formats 1 through 4. Adding a computer to a format 1 library switches it to format 2, which requires 0.4.0 or later. Reconnect the original storage folders. |
| **[Transfers](TRANSFERS.md)** and **[Folders](FOLDERS.md)** | Saving a resumable job or folder checkpoint upgrades the catalog to format 3. Finishing or discarding the job leaves the catalog in format 3. |
| **[Take files offline](STORAGE-TOOLS.md#prepare-for-a-trip)** and **[Protect files](STORAGE-TOOLS.md#keep-an-extra-copy)** | Storing extra blocks also upgrades the catalog to format 3. Releasing copies later does not reverse the upgrade. |
| [Automatic mounting](MOUNT.md#choose-how-to-connect) | When switching from a driver to WebDAV, review the notice and opt in again in **Mount settings**. The built-in Windows mount uses `Z:` for its fixed location. |
| **[Writable folders](MOUNT.md)** | Creating the first directory through a mount upgrades the catalog to format 4. Removing the directory keeps format 4. A read-only folder snapshot is a different feature. |
| **[Recovery](STORAGE-TOOLS.md#recover-intact-files)** | Save a fresh `.bspool` kit after each change. It holds the map and keys. A kit for a library with nested folders also records empty directories. Keep the actual files, the original catalog and unfinished transfer sources separately. |
| Whole-file **Wireless** | Share the same parent folder and use a new invitation in **Wireless → Connect**. Your local `wireless.sqlite` and `.bskeys` backups belong to this mode only. |
| **Make space** | Open **Restore** on the original computer. Check that the active session appears before resuming. Sessions from 0.1 keep their maps. The first upgrade from 0.1.0 converts completed records to summaries. |

**Format 3 requires 0.5.0 or later. Format 4 requires 0.6.0 or later.**
If an older version refuses to open your library, check the shortcut and
launch 0.8.0 from the same account.
Leave the storage folders and current catalog intact. Older kits can point
to blocks that have since moved. Never replace a current library with an
older snapshot to downgrade.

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

Two other databases can sit beside the journal. Keep the whole folder
private. The databases contain decryption keys.

| Mode | Database | Separate backup |
| --- | --- | --- |
| **Virtual drive** | `pool.sqlite` | [Back up library](VIRTUAL-DRIVE.md#recover-the-library) creates a password-protected `.bspool` file. Keep every local folder and [each computer’s storage folder](WIRELESS-DRIVE.md#back-up-the-library) intact. |
| **Wireless** | `wireless.sqlite` | [Back up keys](WIRELESS.md#store-files-and-free-space) creates a password-protected `.bskeys` file. Keep the encrypted files on the host. |

Both backups contain information needed to find and decrypt your files.
Keep independent copies of the file contents too. Saved [trusted computer
pairings](TRUSTED.md) live separately in the `trusted` folder. After
recovery on a new computer, connect with a fresh invitation and pair again.

## Remove Borrow Space

Stop any [background sharing](SHARING.md#keep-sharing) and close mounted
files. Choose **Unmount** before quitting. If you use an automatic mount,
turn it off in **Virtual drive → Tools → Mount settings**.

Check **Virtual drive → Files → Transfers** and **Tools → Folders** for
unfinished jobs. Keep the originals and finish any work you need. To
end trusted access, [revoke the pairing on the host](TRUSTED.md#stop-or-revoke-access).

For virtual files, choose **Save a copy** for each file you need outside
the app. For folder snapshots, [export the contents](FOLDERS.md#browse-and-save).
Open the saved copies, back them up and close any open links
or mounts. Preserve the [library and storage folders](VIRTUAL-DRIVE.md#recover-the-library).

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
