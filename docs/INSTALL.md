<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="RECOVERY.md">Recovery</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Install BorrowSpace 0.1.2

Download **one archive** for your computer and the
[SHA256SUMS.txt](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/SHA256SUMS.txt)
file from the [same release](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.2).
Save both in the same folder. The archive includes Python and Qt. If you
already use BorrowSpace, read [Upgrade](#upgrade) first.

| Computer | Download |
| --- | --- |
| Windows x64 | [BorrowSpace-0.1.2-windows-x64.zip](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-windows-x64.zip) |
| Ubuntu 24.04 x64 | [BorrowSpace-0.1.2-linux-x64.tar.gz](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-linux-x64.tar.gz) |
| macOS, Apple silicon and Intel | [BorrowSpace-0.1.2-macos-universal2.zip](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-macos-universal2.zip) |

**Mac users** can use the same ZIP on both types of Mac. The automated
[build checks](BUILD.md#package-and-test-the-archive) verify that both
versions are included and run the app on an Intel Mac.

## Verify the download

Leave the archive compressed. The release checksum file has three entries.
Each command below checks just the file you chose. Continue only if you see
**Verified** or **OK** beside its name. On any error, stop and download both
files again from the release.

> [!IMPORTANT]
> A matching checksum confirms that the file matches the published bytes.
> It cannot verify the publisher. Windows and Linux packages are unsigned.
> The Mac app has a local ad hoc signature only, with no Developer ID
> signature or Apple notarization. [Gatekeeper](https://support.apple.com/en-us/102445)
> may block it. If your computer blocks the app, stop. Leave its protections
> enabled and follow your organization's software policy.

### Windows

Open the folder in File Explorer, type `powershell` in the address bar and
press Enter. Run the following in PowerShell.

```powershell
& {
    $zip = "BorrowSpace-0.1.2-windows-x64.zip"
    $lines = @(Get-Content -LiteralPath ".\SHA256SUMS.txt" -ErrorAction Stop |
        Where-Object { $_.EndsWith("  $zip", [StringComparison]::Ordinal) })
    if ($lines.Count -ne 1) { throw "Expected exactly one checksum for $zip." }
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($lines[0] -ne "$hash  $zip") { throw "Checksum mismatch. Do not open the ZIP." }
    "Verified $zip"
}
```

### Ubuntu

Open a terminal in the folder containing both files.

```sh
archive=BorrowSpace-0.1.2-linux-x64.tar.gz
awk -v name="$archive" 'NF == 2 && $2 == name { line = $0; n++ }
    END { if (n == 1) print line }' SHA256SUMS.txt | sha256sum -c -
```

### macOS

Open Terminal in the folder containing both files. If you saved them to
Downloads, run `cd ~/Downloads` first.

```sh
archive=BorrowSpace-0.1.2-macos-universal2.zip
awk -v name="$archive" 'NF == 2 && $2 == name { line = $0; n++ }
    END { if (n == 1) print line }' SHA256SUMS.txt | shasum -a 256 -c -
```

## Open the app

Use your regular account. Extract into a fresh local folder outside the
files you plan to move. Keep the app and all its supporting files together.

**Windows** — Right-click the ZIP and choose **Extract All**. Open the
extracted **BorrowSpace** folder and double-click **BorrowSpace.exe**.
Keep `_internal` beside the executable. You can create a shortcut to it.

**Ubuntu 24.04** — Use a desktop session with X11 or XWayland. Run these
commands from the download folder. The first line creates a fresh directory.
If it already exists, choose a different name before continuing.

```sh
mkdir "$HOME/BorrowSpace-0.1.2" &&
  tar -xzf BorrowSpace-0.1.2-linux-x64.tar.gz -C "$HOME/BorrowSpace-0.1.2" &&
  QT_QPA_PLATFORM=xcb "$HOME/BorrowSpace-0.1.2/BorrowSpace/BorrowSpace"
```

For later launches, run just the last line. Keep `_internal` and its
symbolic links intact. If Qt reports missing XCB libraries, see the
[Ubuntu dependencies](BUILD.md#ubuntu-dependencies).

**macOS** — Double-click the verified ZIP in Finder. Keep the extracted
`BorrowSpace.app` bundle intact and open it normally. If macOS refuses to
open it, leave Gatekeeper enabled. Never bypass a security warning.

### Choose compatible drives

Use separate, writable local volumes with independent free space. Keep a
backup elsewhere. BorrowSpace leaves a 64 MiB reserve on each spare drive.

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

[Watch the 14-second walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#demo) ·
[Try the interactive website](https://techvoyager-varun.github.io/BorrowSpace/)

## Make room for an update

> [!IMPORTANT]
> Start with replaceable files that you have backed up elsewhere.
> Close editors, games and sync tools using the folder. Use private drives.
> The spare holds readable copies and BorrowSpace removes verified originals.

![Make space screen with a source folder, a 24 GB target and two spare drives](images/make-space.png)

| Step | In BorrowSpace |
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

1. If a transfer is running, choose **Pause** and wait for it to stop. Close
   the old app. Keep the drives, spare folders and local journal intact.
2. Verify the new archive and extract it into a **new folder**. Open the new
   app on the same computer under the same user account.
3. Open **Restore** to check the active session. Sessions from 0.1.0 and
   0.1.1 keep their original maps. The first upgrade from 0.1.0 converts
   completed records to summaries. Continue using the newer app afterward.

BorrowSpace keeps its journal in the current account's
[local app data folder](https://doc.qt.io/qt-6/qstandardpaths.html).
The default locations are listed below. On Linux, a custom `XDG_DATA_HOME`
replaces `~/.local/share`.

| Platform | Journal |
| --- | --- |
| Windows | `%LOCALAPPDATA%\BorrowSpace\sessions.sqlite` |
| Ubuntu | `~/.local/share/BorrowSpace/sessions.sqlite` |
| macOS | `~/Library/Application Support/BorrowSpace/sessions.sqlite` |

## Remove BorrowSpace

Finish restoring or undoing the active session and verify your files.
If you also want to remove completed summaries, choose **History → Clear history**.
Close BorrowSpace, then remove the extracted program folder and its shortcuts.
Local app data lives separately. Keep it whenever you are unsure whether a
session is complete.

[Installation problems](../SUPPORT.md) · [Local records and privacy](PRIVACY.md)
