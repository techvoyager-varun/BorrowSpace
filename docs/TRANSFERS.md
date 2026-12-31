<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS-DRIVE.md">Use another computer</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Pause and resume a transfer

**Development build** · [Run 0.5.0 from source](BUILD.md#run-from-source) · [Storage tools](STORAGE-TOOLS.md)

**Virtual drive → Tools → Transfers** lets you stop a file import or a
supported HTTPS download and continue after restarting the app. Ready
files appear in **Files**. Unfinished transfers stay in **Transfers**.

[Start](#start-a-transfer) · [Resume](#resume-after-a-restart) · [Add storage](#finish-on-another-drive) · [Troubleshoot](#if-a-transfer-stops) · [Privacy](#what-stays-on-disk)

> [!IMPORTANT]
> Starting a resumable transfer upgrades the library catalog to format 3.
> Version 0.4.0 cannot open the upgraded catalog. Update your devices and
> [back up your library](VIRTUAL-DRIVE.md#recover-the-library) first.
> Finishing or discarding the job leaves the catalog at format 3.
> A recovery kit uses format 3 only when it includes extra block copies.
> Keep independent copies of your files.

## Start a transfer

1. Open **Virtual drive → Storage** and [add a folder or computer](WIRELESS-DRIVE.md#set-up-both-computers).
   Confirm that the locations you plan to use are online.
2. Open **Tools → Transfers** and choose a source from the table below.
3. Select **Pause** to stop after the current batch. Wait until the
   transfer appears in the table before closing Borrow Space or
   disconnecting storage.

| Source | Choose | Keep available |
| --- | --- | --- |
| A file on your computer or a local drive | **Import file**, then select a closed file | The original, unchanged file |
| A public HTTPS file | **Download**, paste the direct link and enter a unique filename with its extension | The same working link to the same version |

The regular **Files → Add files** and **Files → Download** actions remain
one-time operations. Choose **Transfers** before starting if you need to
resume later. Downloads made by another application through a mounted
drive use that application's own resume support.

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
3. Choose **Resume**. Select the same file or paste the same direct link.
   Borrow Space checks the source and reads the saved blocks before
   continuing. Large transfers may spend some time checking.
4. After completion, open **Files**, choose **Verify**, then update your
   library backup in **Recovery**.

**Checked** shows confirmed file bytes, excluding encryption overhead.
After a sudden shutdown, storage may include a batch awaiting verification.
Resume checks those blocks and reuses the valid prefix. A failed final
save can leave a fully transferred file in the queue until it is published.

## Finish on another drive

Suppose a 50 GB download has 47 GB saved and a drive fills up.

| Step | Action |
| --- | --- |
| 1 | Keep the locations holding the first 47 GB connected. |
| 2 | Choose **Manage storage**. Add another drive or computer, or raise the limit on an existing location with free space. |
| 3 | Allow more than 3 GB for the remaining data, encryption, filesystem overhead and drive reserve. |
| 4 | Return to **Tools → Transfers**, select the row and choose **Resume**. |

Additional storage can hold the remaining parts. It cannot replace
missing parts on a disconnected drive. If you need to remove a drive
holding unfinished data, finish the transfer or discard its progress first.

## If a transfer stops

| What happened | What to do |
| --- | --- |
| The computer went to sleep or lost Wi-Fi | Reconnect the original locations, then resume. |
| The source changed or the download link expired | Keep the original source if available. To start with a different version, discard the paused transfer and start a new one. |
| The filename is already in use | Check **Files** and **Transfers**. A paused transfer reserves its filename even before the first block is saved. |
| A saved block fails verification | Preserve the source and all storage locations. If you have the complete original, discard the unfinished transfer and start again. |
| You no longer need the transfer | Select the row, choose **Discard** and confirm. This removes only unfinished progress. The original stays in place. |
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
