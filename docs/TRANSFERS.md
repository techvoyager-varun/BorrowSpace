<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS-DRIVE.md">Use another computer</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Pause and resume a transfer

[Install 0.8.0](INSTALL.md) · [Storage tools](STORAGE-TOOLS.md) · [Check offline access](STORAGE-TOOLS.md#check-which-files-will-open)

Open **Virtual drive → Files → Transfers** or **Tools → Transfers**.
The number beside **Transfers** counts unfinished jobs across sessions.
The queue keeps unfinished imports and supported HTTPS downloads across
restarts. Each completed file appears in **Files**. Originals stay in place.

[Before downloading](#before-downloading-a-file) · [Already downloading](#already-downloading-in-another-app) · [Start](#start-a-transfer) · [File batches](#resume-part-of-a-batch) · [Restart](#resume-after-a-restart) · [Add storage](#finish-on-another-drive) · [Troubleshoot](#if-a-transfer-stops) · [Privacy](#what-stays-on-disk)

> [!IMPORTANT]
> Starting a resumable transfer upgrades the library catalog to format 3.
> Version 0.4.0 cannot open the upgraded catalog. Update your devices and
> [back up your library](VIRTUAL-DRIVE.md#recover-the-library) first.
> Finishing or discarding the job leaves the catalog at format 3.
> A recovery kit uses format 3 only when it includes extra block copies.
> Keep independent copies of your files.

## Before downloading a file

For a new movie, PDF, ZIP or other file, decide which app will manage the download.
[Set up storage](VIRTUAL-DRIVE.md#set-up-the-drive) on the laptop first.
Add a folder on a USB drive or pair a computer on Wi-Fi. Leave space
for the encrypted parts, filesystem overhead and the drive reserve.

| Where the download starts | Where to save | Who can resume it? |
| --- | --- | --- |
| **Files → Transfers → Download** | Enter the [direct public HTTPS link](#which-links-work) and a name such as `Trip.mp4`. | Borrow Space, if the server supports resume. |
| **Files → Download** | Use a direct public HTTPS link with a known file size. | This is a one-time transfer. Start again if it stops. |
| Browser or another downloader | Choose [**Mount drive**](MOUNT.md) first. Have the app ask where to save, then choose the mounted folder. | The downloading app, if it supports resuming to that path. |

For large downloads prefer **Transfers**. The first two routes work
without a mount, avoiding [WebDAV caching](PRIVACY.md#local-mounts)
and the Windows WebDAV file access limit, often 50,000,000 bytes.

Use the browser for a
site that requires sign-in. A page address or a streaming player link
may not point to a downloadable file. Keep Borrow Space running and
all necessary locations connected. A browser may still need local
cache space. After a browser download finishes, close the file and
choose **Unmount** before returning to **Files**.

## Already downloading in another app?

A browser download already saving to your laptop stays on that disk.
Borrow Space cannot adopt a partial file or redirect the remaining bytes.

1. **If the file fits**, let the download finish. Close the file. Choose
   **Virtual drive → Files → Add files**, then **Verify**. Importing
   keeps the original, so allow room for any new parts on that disk.
2. **If the disk is filling up**, pause in the browser if possible. Use
   [Make space](INSTALL.md#make-room-for-an-update) on a different folder
   of closed, backed-up files on that disk. Leave the download folder and
   all temporary files alone. Resume in the original app.
3. **If you need the download itself split across drives**, start a new
   download with one of the methods above. It starts from the beginning.
   Keep the previous partial download until you know the new route works.

For example, if a browser has saved 2 GB of a 10 GB file to a normal
Downloads folder, adding a USB drive cannot move the last 8 GB there.
If you started that same job in **Transfers**, you can instead
[finish on another drive](#finish-on-another-drive).

Once the completed file is in **Files**, choose **Verify** and then
[Open with…](USING-FILES.md#open-with). Keep the devices holding its
parts connected. Back up the library and the data independently.

## Start a transfer

1. Open **Virtual drive → Storage** and [add a folder or computer](WIRELESS-DRIVE.md#set-up-both-computers).
   Confirm that the locations you plan to use are online.
2. Choose the starting point for your source below.
3. Select **Pause** to stop after the current batch. Wait until the
   transfer appears in the table before closing Borrow Space or
   disconnecting storage.

| Source | Choose | Keep available |
| --- | --- | --- |
| One or more local files | **Tools → Transfers → Import files**, then select closed files | The original files on the same volume |
| A [folder snapshot](FOLDERS.md) | **Tools → Folders** | The original folder with its contents unchanged |
| A public HTTPS file | **Tools → Transfers → Download**, paste the direct link and enter a unique filename with its extension | The same working link to the same version |

The regular **Files → Add files** and **Files → Download** actions remain
one-time operations. Choose **Transfers** before starting if you need to
resume later. Downloads made by another application through a mounted
drive use that application's own resume support.

### Resume part of a batch

Suppose you select 100 photos and run out of space while saving the 28th.

| Which photos | Where to find them | What you can do |
| --- | --- | --- |
| 1–27 | **Files** | Open or verify each finished photo. |
| 28 | **Transfers** | Check the saved and remaining amounts. Add storage and resume the file. |
| 29–100 | **Transfers**, with no blocks saved | Start any of these files first, or select several and resume them together. |

You can resume several local files together. Resume folders and HTTPS
downloads one at a time. Select one row, or use **Shift** for a range and **Ctrl** on Windows
or Linux or **Command** on macOS for individual rows. Choose **Resume**,
then select the matching original files in the picker. Their order
doesn't matter. If a file has changed, completed files stay available.
Select the remaining unchanged files to continue.

Borrow Space checks the whole selection and reserves the names before
copying. If you stop during this initial check or a name conflicts, select
the files again. Once the rows are saved, a pause or restart preserves
each unfinished item separately. Use a [folder snapshot](FOLDERS.md) to
keep subfolders or handle duplicate names in different folders.

### Which links work?

The server must send a positive file size and a strong version tag
(`ETag`). Continuing a partially received download also requires byte
ranges. Links that require browser sign-in, cookies or an expired
download ticket cannot be resumed. A link that redirects to a different
final address on every request may also fail.

If the server cannot provide a strong version tag, use **Files → Download**
for a one-time request to a compatible direct link. A changed file or
an unsupported range response leaves the original transfer paused.

## Resume after a restart

1. Reconnect any drives that hold previous blocks. For remote storage,
   follow [Reconnect a computer](WIRELESS-DRIVE.md#reconnect-a-computer).
2. Open **Virtual drive → Tools → Transfers**. Select the paused row.
   The lower panel shows the space reserved and the storage locations.
   Hover over shortened locations to read the full list.
3. Choose **Resume**. Select the same file, folder or direct link.
   Borrow Space checks the source and reads the saved blocks before
   continuing. Large transfers may spend some time checking.
4. Wait for the transfer to appear in **Files**. Choose **Verify**,
   then update your library backup in **Recovery**.

**Checked** shows confirmed file bytes, excluding encryption overhead.
**Remaining** shows the bytes still to confirm. **Reserved** includes
encryption overhead and any saved blocks awaiting verification.
After a sudden shutdown, storage may include a batch awaiting verification.
Resume checks those blocks and reuses the valid prefix. A failed final
save can leave a fully transferred file in the queue until it is published.

**Why is Borrow Space still checking at 100%?** The counter
tracks bytes stored. Before publishing a file, the app asks the host
whether each remote block is present and reaches its expected end.
This adds one network request per block without downloading the file.
You can still choose **Pause**. If a check fails, keep the original,
reconnect the host and resume. Use **Verify** to check the contents.

## Finish on another drive

Suppose a 50 GB download has 47 GB saved and a drive fills up.

| Step | Action |
| --- | --- |
| 1 | Keep the locations holding the first 47 GB connected. |
| 2 | Choose **Manage storage**. Use **Add folder** for a drive, **Add computer** for a wireless location, or **Change limit** on existing storage. |
| 3 | Allow more than 3 GB for the remaining data, encryption, filesystem overhead and drive reserve. |
| 4 | Return to **Tools → Transfers** and select the unfinished file. Under **Resume destination**, pick the new location or leave **Automatic** selected. |
| 5 | Choose **Resume** and supply the original source. Verify the finished file in **Files**. |

**Automatic** follows your [placement rule](STORAGE-TOOLS.md#choose-a-destination-for-new-files). Choosing
one location sends only the remaining parts there. If that location
fills up, select another and resume again. The choice resets when you
close **Transfers**. Existing parts stay where they are.

Additional storage cannot replace missing parts on a disconnected
drive. If you need to remove a drive
holding unfinished data, finish the transfer or discard its progress first.

## If a transfer stops

| What happened | What to do |
| --- | --- |
| The computer went to sleep or lost Wi-Fi | Reconnect the original locations, then resume. |
| The source changed or the download link expired | Keep the original source if available. To start with a different version, discard the paused transfer and start a new one. |
| The filename is already in use | Check **Files** and **Transfers**. A paused transfer reserves its filename even before the first block is saved. |
| A saved block fails verification | Preserve the source and all storage locations. If you have the complete original, discard the unfinished transfer and start again. |
| You no longer need one or more transfers | Select the rows, choose **Discard** and confirm. This removes only the selected unfinished progress. The originals stay in place. |
| Storage is still occupied after discarding | Reconnect the missing locations, then use **Storage → Retry cleanup**. Changed blocks are left in place. |

## What stays on disk

The local library stores the destination filename, size, source type,
source fingerprint, encryption key and block map. The transfer record
omits the original path, raw URL and raw version tag. The download
server receives the HTTPS requests. Your operating system may remember
recently opened files or clipboard contents.

Unfinished encrypted blocks count toward each storage limit. Recovery
kits omit unfinished transfers. Keep the original library catalog until
you finish or discard them. If the catalog is lost, keep your source
and every storage location intact. [Recover the library](VIRTUAL-DRIVE.md#recover-the-library)
for completed files. Unfinished transfers must start again.

[Transfer tests](../tests/test_pool_jobs.py) · [Desktop controls](../tests/test_pool_jobs_dialog.py) · [HTTPS handling](../src/borrowspace/pool/download.py)
