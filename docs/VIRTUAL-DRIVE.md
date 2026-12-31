<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="USING-FILES.md">Use a file</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# One file across several drives

[Download Borrow Space 0.4.0](INSTALL.md) · [Watch the local drive walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo) · [Watch the wireless walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [How the blocks work](HOW-IT-WORKS.md#virtual-drive) · [Recovery](#recover-the-library)

Say you have 12 GB free on a laptop and 12 GB on a USB drive. A 20 GB
video fits across them. Open **Virtual drive**, add both locations and
download the video there. A player can read it as one file and jump to
the middle while both drives stay connected.

Start with a small, replaceable file. A virtual drive combines space
without duplicating each part. **Losing a drive can make a whole file
unreadable.** Keep a separate backup of the actual data.

![Virtual drive showing an example trail log stored in three parts across two drives](images/virtual-drive.png)

## Choose the right mode

Trying the **0.5.0 development build**? See [Storage tools](STORAGE-TOOLS.md)
for offline copies, file placement and recovery when a device is missing.

| Goal | Open | What happens |
| --- | --- | --- |
| Download a large file across local drives | **Virtual drive → Storage → Add folder** | Borrow Space alternates encrypted parts across the drives you add. |
| Split a file between your laptop and another computer | **[Virtual drive → Storage → Add computer](WIRELESS-DRIVE.md)** | The second computer holds encrypted parts. Both computers stay connected while you open the file. |
| Free room on a laptop before an update | **[Make space](../README.md#make-room-for-an-update)** | Each selected file moves intact to a spare. Restore returns it to its original path. |
| Keep a complete file on another computer | **[Wireless → Connect](WIRELESS.md)** | The host stores the whole encrypted file. You can read it on demand. |

Use private local folders on each computer. Network mounts and synced
folders are unsupported. Adding storage changes the virtual drive only.
The laptop’s normal Downloads folder still uses the laptop’s own disk.

## Set up the drive

1. Open **Borrow Space → Virtual drive → Storage** on the laptop.
   Set **Limit** and choose **Add folder**. Select a private local folder,
   such as `My files`. Check that its status is **Online**.
2. Choose where the other parts should go.
   - **External drive** — Connect the drive, set its limit and choose
     **Add folder** again. Select a folder on that drive.
   - **Second computer** — [Install 0.4.0 on both computers](INSTALL.md#upgrade).
     On the host, open **Wireless → Share space**. On the laptop, set a
     second limit and choose **Add computer**. Enter the invitation and
     choose **Connect**. [Check the Storage ID](WIRELESS-DRIVE.md#set-up-both-computers).
3. Choose **Refresh**. A local folder shows **Online** and a paired computer
   shows **Connected**. **Change limit** adjusts future writes. A limit of
   **0** uses the available space after the reserve and any host limit.
4. Open **Files**. Use one of the methods below. Select the new file and
   choose **Verify**. Make a [library backup](#recover-the-library).

**Upgrading from 0.3.0?** Back up the current library before adding a
computer. That step switches the catalog and future backups to format 2,
which requires 0.4.0. [Check upgrade details](INSTALL.md#what-changes-for-an-existing-library).

### Choose a limit for each drive

The default is **10 GB per drive**. There is no 20 GB file-size limit.
Borrow Space places alternating blocks of up to 1 MiB on available drives.
When one reaches its limit, the remaining blocks go to the others. A
small file can fit entirely on one drive.

| Example file | Laptop limit | Second location limit | Approximate distribution |
| --- | ---: | ---: | --- |
| 20 GB video | 11 GB | 11 GB | 10 GB per drive |
| 20 GB video | 5 GB | 16 GB | 5 GB on the laptop and 15 GB on an external drive or second computer |
| 50 GB archive | 30 GB | 30 GB | 25 GB per drive |

Each limit caps usage without reserving space. The app leaves **64 MiB**
free per volume and adds **28 bytes per part** for encryption. This makes
5 GB plus 15 GB too small for a 20 GB file. With a second computer, set
both its **Storage limit** and the laptop’s **Limit** for that row to
16 GB. [See the capacity calculation](WIRELESS-DRIVE.md#why-allow-16-gb-for-a-15-gb-share).

Choose **Refresh** and check **Available**. Hover over the total to see
the estimated maximum for one new file after block overhead. Allow extra
space for the filesystem, catalog and replacement blocks during edits.
Two folders on the same local volume cannot both be added.

### Add or download a file

| How to add a file | Steps | What stays on the laptop |
| --- | --- | --- |
| Direct download | Choose **Download**, paste a direct HTTPS file link, enter a filename with its extension and confirm. | The catalog and any parts assigned to the laptop. Borrow Space streams the response without staging the complete file. |
| Existing file | Choose **Add files** and select ordinary, closed files. | The original stays exactly where it was. Importing creates an additional copy in the virtual drive. |
| Browser or another app | Choose **Mount drive**. If the app asks where to save, select the mounted folder. | Other apps can create their own caches and temporary files. |

Direct downloads need a public HTTPS address and a server that supplies
a complete file with a known length. Sign-in pages, streaming sites,
private network URLs and downloads that require browser cookies are
unsupported. Choose a filename unique within the library. Check the
source and the contents before opening anything.
A correct transfer cannot tell you whether a download is safe.

## Open a file

| Action | Best for | What you need |
| --- | --- | --- |
| **Open in browser** | Play supported media or view an image, PDF or plain text file | Your browser and its supported codecs. Keep this window open, then choose **Close link**. |
| **Open as folder** | Open one file read-only in a desktop application | [rclone and a mount driver](WIRELESS.md#open-as-folder). Close the file before choosing **Unmount**. |
| **Mount drive** | Read and write files directly in the library | A [filesystem driver](#writable-mounts). Any app with access can change or delete files. |
| **Save a copy** | Edit a document normally or keep it available offline | A private folder with room for the whole file and no file of that name. The virtual copy remains in place. |

Playback speed depends on the player, connection and slower drive. A viewer
can read ahead or cache the entire file. Close the player and end access
before ejecting a drive or stopping sharing. If a computer is offline,
[reconnect the original folder](WIRELESS-DRIVE.md#reconnect-a-computer)
before reopening the file.

### Writable mounts

The mounted folder is experimental. It supports regular files at the top
level, random reads and writes, truncation, and renaming to an unused name.
Choose **Mount drive** to open the folder in your file manager. Keep Borrow
Space open while using it.

| Operating system | Separate driver for **Mount drive** |
| --- | --- |
| Windows x64 | [WinFsp 2.2 or later](https://github.com/winfsp/winfsp/releases/tag/v2.2) |
| macOS | [macFUSE](https://macfuse.github.io/) |
| Ubuntu / Linux | [FUSE 3](https://github.com/libfuse/libfuse) with `fusermount3` and access to `/dev/fuse` |

- The library has a single namespace. Names that differ only in case can
  conflict. Temporary download suffixes such as `.part` are supported.
- Subfolders, links, executables and replacing an existing file by rename
  are unsupported. Installed games and applications need their normal
  storage. An editor that saves via a replacement file may fail. Use
  **Save a copy** for that workflow.
- Closing a writable mount waits for open handles. Close all files and
  downloads, then choose **Unmount**. Back up the updated library.
- Direct HTTPS imports appear only after the whole transfer completes.
  A browser writing to the mount can leave a partial file on interruption.

## Recover the library

> [!IMPORTANT]
> **Keep two kinds of backup.** Store independent copies of the actual
> files and a current library backup. The library backup contains the
> names, locations, block map and keys. It cannot recreate missing data.

1. In **Recovery**, select **Back up library**. Save a new `.bspool` file
   on separate storage. Choose a password of at least 12 characters and
   keep it separately. Borrow Space cannot reset it.
2. Make a fresh backup after imports, edits, renames, deletions or changes
   to storage. Old maps can reference blocks that no longer exist.
3. If the catalog is lost, reconnect **all original drives** at their
   original paths and drive letters. Keep the `BorrowSpace-pool-…` folders,
   `member.id` files and encrypted `.bsc` parts intact. For a library with
   computers, [recover with a fresh invitation from each original host
   folder](WIRELESS-DRIVE.md#recover-a-library). Keep each host’s
   `BorrowSpace Wireless` folder and its `vault-id` intact.
4. In an **empty** library with no registered drives, choose **Recovery →
   Recover library**. Select your trusted backup and enter the password.
   Recovery verifies each part before saving the catalog. Use only one
   active catalog for the same drives.

The encrypted backup can contain up to 64 MiB of catalog data including
the encryption overhead. If the library outgrows this limit, preserve
`pool.sqlite`, keep every storage folder intact and export verified file
copies to separate storage. A failed backup does not update an earlier one.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| A file shows **Offline** | Reattach the original local drives or choose **Storage → Reconnect** for a computer. Choose **Refresh**, then **Verify**. A replacement disk at the same letter will not work. |
| A direct download stops | Keep all drives connected and retry the link. An interrupted direct import starts again from the beginning. |
| **Storage** shows obsolete parts | Reconnect the drives and choose **Retry cleanup**. Changed parts stay in place. Avoid deleting files inside a storage folder by hand. |
| Verification fails | Stop editing. Preserve every drive, catalog and backup. Recover missing bytes from an independent copy. |
| A drive needs to be removed | Export and check the files first. Deleting a virtual file removes its parts from every drive. **Remove empty drive** is available only after the drive is empty and cleanup is complete. |

[View the storage tests](../tests/test_pool_store.py) · [Recovery tests](../tests/test_pool_recovery.py) · [Mount tests](../tests/test_pool_mount.py) · [Get help](../SUPPORT.md)
