<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="USING-FILES.md">Use a file</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# One file across several drives

[Download Borrow Space 0.8.0](INSTALL.md) · [Storage tools](STORAGE-TOOLS.md) · [How the blocks work](HOW-IT-WORKS.md#virtual-drive) · [Recovery](#recover-the-library)

**Watch** · [Local drives](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo) · [Wireless storage](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Prepare for offline use](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo)

Say you have 12 GB free on a laptop and 12 GB on a USB drive. A 20 GB
video fits across them. Open **Virtual drive**, add both locations and
download the video there. A player can read it as one file and jump to
the middle while both drives stay connected.

Start with a small, replaceable file. By default each part has just one
location. **Losing a drive can make a whole file unreadable.** You can
[protect selected files](STORAGE-TOOLS.md#keep-an-extra-copy) with a second
copy of each block. Keep a separate backup of the actual data.

![Virtual drive showing an example trail log stored in three parts across two drives](images/virtual-drive.png)

## Choose the right mode

| Goal | Open | What happens |
| --- | --- | --- |
| Split a file across local drives | **Virtual drive → Storage → Add folder** | The default placement alternates encrypted parts across the drives you add. |
| Split a file between your laptop and another computer | **[Virtual drive → Storage → Add computer](WIRELESS-DRIVE.md)** | The host holds encrypted parts. Keep it connected while you need those parts. |
| Leave the desktop at home | **[Files → Check access](STORAGE-TOOLS.md#check-which-files-will-open)** | See exactly what would be missing, then prepare and test a local set. |
| Free room before an update | **[Make space → Update calculator](UPDATES.md)** | Estimate how much to move to spares and how many whole files can return. |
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
   - **Second computer** — [Install 0.8.0 on both computers](INSTALL.md#upgrade).
     On the host, open **Wireless → Share space**. On the laptop, set a
     second limit and choose **Add computer**. Enter the invitation and
     choose **Connect**. [Check the Storage ID](WIRELESS-DRIVE.md#set-up-both-computers).
3. Choose **Refresh**. A local folder shows **Online** and a paired computer
   shows **Connected**. **Change limit** adjusts future writes. A limit of
   **0** uses the available space after the reserve and any host limit.
4. Open **Files**. Use one of the methods below. Select the new file and
   choose **Verify**. Make a [library backup](#recover-the-library).

**More than two computers?** Keep the first host connected and repeat
**Add computer** for each new host with a separate invitation and limit.
The laptop keeps the catalog and opens the file. [See a three-computer
example](WIRELESS-DRIVE.md#use-more-than-one-host).

> [!IMPORTANT]
> **Upgrading?** Save a library backup and separate copies of your files
> first. Adding a computer requires at least format 2. Starting a resumable
> job, importing a folder or storing extra copies switches the catalog to
> format 3. **0.4.0 cannot open format 3.** [Check upgrade details](INSTALL.md#what-changes-for-an-existing-library).

### Choose a limit for each drive

The default is **10 GB per drive**. There is no 20 GB file-size limit.
The default **Spread across locations** setting alternates blocks of up
to 1 MiB on available drives. [Choose a different placement rule](STORAGE-TOOLS.md#choose-a-destination-for-new-files)
in **Tools** to prefer local drives or use the first location last.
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

[Choose a download method](TRANSFERS.md#before-downloading-a-file) · [Already downloading in a browser?](TRANSFERS.md#already-downloading-in-another-app)

| How to add a file | Steps | What stays on the laptop |
| --- | --- | --- |
| [Resumable import or download](TRANSFERS.md) | Choose **Files → Transfers → Import files** or **Download**. Resume later with the same source. | The catalog keeps progress. Original local files stay in place. HTTPS resume requires a strong version tag and byte ranges. |
| [Folder snapshot](FOLDERS.md) | Choose **Tools → Folders → Import folder**. Browse the finished snapshot or export selected paths. | The original folder stays in place. Later edits stay separate. |
| Direct download | Choose **Download**, paste a direct HTTPS file link, enter a filename with its extension and confirm. | The catalog and any parts assigned to the laptop. Borrow Space streams the response without staging the complete file. |
| Existing file | Choose **Add files** and select ordinary, closed files. | The original stays exactly where it was. Importing creates an additional copy in the virtual drive. |
| Browser or another app | Choose **Mount drive**. If the app asks where to save, select the mounted folder. | Other apps can create their own caches and temporary files. |

**Add files** and **Download** outside **Transfers** are one-time actions.
Direct downloads need a public HTTPS address and a server that supplies
a complete file with a known length. Sign-in pages, streaming sites,
private network URLs and downloads that require browser cookies are
unsupported. Choose a filename unique within the library. Check the
source and the contents before opening anything.
A correct transfer cannot tell you whether a download is safe.

## Open a file

Select an online file in **Files**, or right-click its row in **Overview**.
The same choices in **Open with…** work for a file on one USB drive or
one split across local and wireless storage. Keep Borrow Space open while
reading. Close the viewer, then choose **Close link** for a stream or
**Unmount** for a file path.

| Action | Best for | What you need |
| --- | --- | --- |
| [Open with…](USING-FILES.md#open-with) | Choose an installed app for one file | Select a browser or player marked **Direct stream**, or choose an app that needs a [read-only path](USING-FILES.md#desktop-app-requirements). Windows Cloud Files can provide that path without a separate driver. |
| [Open with… → Save and open…](USING-FILES.md#save-and-open) | Use an app that needs a writable folder | A private destination for a complete, verified copy. The copy remains after use. |
| **Open in browser** | Play supported media or view an image, PDF or plain text file | Your browser and its supported codecs. Keep this window open, then choose **Close link**. |
| **Open as folder** | See one read-only file in your file manager | [Check platform support](USING-FILES.md#desktop-app-requirements). Close the file before choosing **Unmount**. |
| **Mount drive** | Read and write files directly in the library | [Check mount requirements](#writable-mounts). Any app with access can change or delete files. |
| **Save a copy** | Edit a document normally or keep it available offline | A private folder with room for the whole file and no file of that name. The virtual copy remains in place. |
| **[Check access → Local only](STORAGE-TOOLS.md#prepare-for-a-trip)** | Take a file across several local drives | Select the devices you will carry. Prepare any missing parts, test the set and keep the laptop and those drives together. |

**One readable copy of each part is enough to open a file.** If a computer
goes offline, check **Files → Check access**. You can reopen a PDF or video
from the remaining drives if they cover every part. If a part is missing,
[reconnect the original folder](WIRELESS-DRIVE.md#reconnect-a-computer)
or attach a drive holding another copy.

For a [folder snapshot](FOLDERS.md#browse-and-save), choose **Open with…**
on the `.bsfolder` and select one file inside it.

Playback speed depends on the player, connection and drives. Windows
and the viewer can cache the entire file. Close the player and end
access before ejecting a drive or stopping sharing.

### Writable mounts

Choose **Mount drive** to open the experimental writable drive in your
file manager. Create nested folders, copy files, seek within them or move
them to an unused path. Keep Borrow Space open while using the drive.

Choose **Tools → Mount settings** to [keep the same folder path or mount
at app launch](MOUNT.md). Automatic mounting waits for all storage.
You still unlock trusted computers yourself.

> [!IMPORTANT]
> Creating the first folder upgrades the library to format 4. Versions
> before 0.6.0 cannot reopen it. Save a recovery kit and an independent
> backup before creating folders. Save a fresh kit after unmounting.

**On supported desktops, Borrow Space is the only download.** If a
compatible filesystem driver is already installed, Borrow Space prefers it.
Otherwise, these system components provide the mount.

| Operating system | How **Mount drive** works |
| --- | --- |
| Windows x64 | The WebClient service connects a local WebDAV drive. The [fixed location](MOUNT.md#choose-how-to-connect) uses `Z:`. If the service is disabled, mounting may be unavailable. |
| macOS | The built-in WebDAV client opens a folder in Finder. |
| Ubuntu Desktop | System FUSE 3 requires `fusermount3` and access to `/dev/fuse`. Minimal or restricted systems may lack these. |

The [Windows WebDAV file size limit](https://learn.microsoft.com/en-us/iis/publish/using-webdav/using-the-webdav-redirector)
is often **50,000,000 bytes**. For larger files, import or download with
[Transfers](TRANSFERS.md), view using **Open with… → Direct stream** or
choose **Open as folder** when [Cloud Files](USING-FILES.md#desktop-app-requirements)
is available.

Use WebDAV on a trusted computer. The local address can be visible to
other users on that computer, and the system may cache whole readable files.
The mount does not share the drive on your LAN. See [Local mounts](PRIVACY.md#local-mounts).

- Files with extra copies are read-only for content changes.
  [Release copies](STORAGE-TOOLS.md#keep-an-extra-copy) only after
  reconnecting the originals and checking your independent backup.
- Names that differ only in case conflict within the same folder.
  Temporary download suffixes such as `.part` are supported.
- Links, executables and replacing an existing file by rename
  are unsupported. Installed games and applications need their normal
  storage. An editor that saves via a replacement file may fail. Use
  **Save a copy** for that workflow.
- Finish downloads, close files and choose **Unmount**. If the drive is
  busy, close preview panes and retry. Back up the updated library.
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

If a location is unavailable, [Rescue files](STORAGE-TOOLS.md#recover-intact-files)
can export intact files from a kit without replacing the active catalog.
Choose **Recovery → Versioned kits** to keep successive snapshots during
this session. Check for a fresh kit before closing **Virtual drive**.
Keep the original catalog for [paused transfers](TRANSFERS.md#what-stays-on-disk).

The encrypted backup can contain up to 64 MiB of catalog data including
the encryption overhead. If the library outgrows this limit, preserve
`pool.sqlite`, keep every storage folder intact and export verified file
copies to separate storage. A failed backup does not update an earlier one.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| A file shows **Offline** | Reattach the original local drives or choose **Storage → Reconnect** for a computer. Choose **Refresh**, then **Verify**. A replacement disk at the same letter will not work. |
| A download stops | Check [Files → Transfers](TRANSFERS.md#resume-after-a-restart) first. Resume a listed job with its original source. A one-time download must start again. |
| **Storage** shows obsolete parts | Reconnect the drives and choose **Retry cleanup**. Changed parts stay in place. Avoid deleting files inside a storage folder by hand. |
| Verification fails | Stop editing. Preserve every drive, catalog and backup. Recover missing bytes from an independent copy. |
| A drive needs to be removed | Use [Give space back](STORAGE-TOOLS.md#return-space) to move eligible parts, then verify files and save a new kit. Choose **Remove empty drive** after cleanup. Deleting a virtual file removes it across all locations. |
| Two drives are nearly full | [Swap files](STORAGE-TOOLS.md#swap-two-files) exchanges two eligible virtual files in batches. Keep working room for at least one block. |

[View the storage tests](../tests/test_pool_store.py) · [Recovery tests](../tests/test_pool_recovery.py) · [Mount tests](../tests/test_pool_mount.py) · [Get help](../SUPPORT.md)
