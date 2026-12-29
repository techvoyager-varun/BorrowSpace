<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="RECOVERY.md">Recovery</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Install BorrowSpace on Windows

**Windows x64 · Portable ZIP · Version 0.1.2**

[Download the Windows ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-windows-x64.zip) &nbsp; · &nbsp;
[Download SHA256SUMS.txt](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/SHA256SUMS.txt) &nbsp; · &nbsp;
[See the release](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.2)

The ZIP includes the app, Python and Qt. You can run it from a folder you
own as a standard user. No account or setup wizard is required.
If you already use BorrowSpace, read [Upgrade](#upgrade) first.

## Verify the download

1. Save the ZIP and `SHA256SUMS.txt` from the **same release** in one folder.
   Leave the ZIP compressed for this check.
2. Open that folder in File Explorer. Type `powershell` in the address bar,
   press Enter and run the following commands.

```powershell
$zip = "BorrowSpace-0.1.2-windows-x64.zip"
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
$entry = (Get-Content -LiteralPath ".\SHA256SUMS.txt" -Raw -ErrorAction Stop).Trim()
if ($entry -ne "$hash  $zip") { throw "Checksum mismatch. Do not open the ZIP." }
"Verified $zip"
```

3. Look for **Verified** and the ZIP name. You can also compare `$hash`
   with the value printed on the release page. If they differ, stop and
   download both files again from the official release.

> [!NOTE]
> The ZIP is **unsigned**. A matching checksum tells you that the ZIP
> matches the published bytes. It does not identify the publisher.
> If Windows or your organization blocks the app, leave its protections
> enabled. You can [review and build the source](BUILD.md).

## Open the app

Right-click the ZIP and choose **Extract All**. Pick a new local folder
outside the folder you plan to move. Open the extracted **BorrowSpace**
folder and double-click **BorrowSpace.exe**.

```text
BorrowSpace/
├── BorrowSpace.exe
├── _internal/
├── LICENSE.txt
├── THIRD-PARTY-NOTICES.txt
└── licenses/
```

Keep `_internal` beside the executable. To make a desktop shortcut, create
one pointing to the executable and leave the folder intact.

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
| 5. Move | Confirm your backup and choose **Move … files**. Keep all drives connected until **Files on spare drives** appears. Check free space in File Explorer before starting the update. |
| 6. Bring files back | When you have enough room on the original drive, open **Restore → Restore files**. Wait for **Files back in place**, then open a few returned files and check them against your backup. |

An update can permanently use some of the free space. If the files no longer
fit, free more room on the original drive before restoring. Leave the spare
folders and the journal intact. See [recovery after a pause](RECOVERY.md).

## Upgrade

1. If a transfer is running, choose **Pause** and wait for it to stop. Close
   the old app. Keep the drives, spare folders and
   `%LOCALAPPDATA%\BorrowSpace\sessions.sqlite` intact.
2. Verify the new ZIP and extract it into a **new folder**. Open the new
   executable on the same computer under the same Windows account.
3. Open **Restore** to check the active session. Sessions from 0.1.0 and
   0.1.1 keep their original maps. The first upgrade from 0.1.0 converts
   completed records to summaries. Continue using the newer app afterward.

## Remove BorrowSpace

Finish restoring or undoing the active session and verify your files.
If you also want to remove completed summaries, choose **History → Clear history**.
Close BorrowSpace, then remove the extracted program folder and its shortcuts.
Local app data lives separately. Keep it whenever you are unsure whether a
session is complete.

[Installation problems](../SUPPORT.md) · [Local records and privacy](PRIVACY.md)
