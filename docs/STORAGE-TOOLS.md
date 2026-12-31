<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Choose where your files live

[Install 0.6.0](INSTALL.md) · [Set up a virtual drive](VIRTUAL-DRIVE.md#set-up-the-drive) · [Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) · [Download MP4](https://techvoyager-varun.github.io/BorrowSpace/offline.mp4)

**Which files will open when you leave home?** On the computer that owns
the library, open **Virtual drive → Storage** and connect your drives and
computers. Start with a small file you can replace. Preview access in
**Files** and manage extra copies in **Tools**.

| What you need | Where to start |
| --- | --- |
| Know what will still open after unplugging a drive | [Check access](#check-which-files-will-open) |
| Keep new files on your laptop when there is room | [New file placement](#choose-a-destination-for-new-files) |
| Take a video on a trip without the home computer | [Take files offline](#prepare-for-a-trip) |
| Keep two verified copies of important data | [Protect files](#keep-an-extra-copy) |
| Continue a large download or bring a whole project | [Transfers](TRANSFERS.md) · [Folders](FOLDERS.md) |
| Free space on someone else's computer | [Give space back](#return-space) · [Trusted computers](TRUSTED.md) |
| Exchange files when both drives are nearly full | [Swap files](#swap-two-files) |
| Save the library map or recover what is still readable | [Versioned kits and Rescue files](#recover-intact-files) |
| Plan a system update and restore particular files first | [Make space and Restore](UPDATES.md) |

> [!IMPORTANT]
> Save a [recovery kit](VIRTUAL-DRIVE.md#recover-the-library) and an
> independent backup of your actual files before upgrading. Starting a
> resumable transfer, importing a folder or storing extra block copies
> upgrades the catalog to format 3. **Version 0.4.0 cannot reopen that
> catalog**, even after you finish a job or remove the copies.

## Check which files will open

Open **Virtual drive → Files → Check access** before leaving your home
network or removing a drive. You can try different combinations without
disconnecting anything or writing data.

1. Select **Local only** to exclude computers on Wi-Fi. Uncheck the USB
   drives you plan to leave behind. **Connected** selects all available
   locations again.
2. Review the number of complete files. Choose **Missing parts only**
   to focus on files that depend on other devices. Select a file for its
   exact missing byte count and the locations that could supply those parts.
3. For a travel check, select only local drives. If parts are missing,
   keep the sources connected and choose **Prepare offline** to
   [review the plan](#prepare-for-a-trip). If every part is already
   present, choose **Test offline** to read and verify the file using
   only those drives. Wait for the test to finish.

| What the app shows | What that means |
| --- | --- |
| **All parts present** | The map accounts for each part on the selected devices. Test the file before relying on it. |
| **Two or more copies** | Every part has at least two distinct locations in the selection. Two shares on the same computer may still fail together. |
| **Available** | You can try opening the file. Run a test before disconnecting anything. |
| **Offline tested**, **Protection tested** or **Both tested** | The indicated tests passed for the stored bytes on the selected locations. Check the time on the selected file. A later disk error can still make a part unreadable. |
| **Test again** | A previous test failed or stopped, or file contents or storage locations changed. Reconnect the intended locations and repeat the test. |
| **Set disconnected** | The file is available, but a device from a previous test is missing. Check the current combination. |

**On 0.6.0**, repeat the offline test after a rename, move or timestamp
change, especially before using [storage balancing](BALANCE.md). The
unreleased maintenance build preserves current test results and their
original timestamps when only this metadata changes.

### A 20 GB video on a laptop and desktop

You have 4 GB available on the laptop and 12 GB on a USB drive. Neither
can fit the complete movie alone. Here is one possible plan, rounded to GB.

| Location | Before | After preparation | Take it with you? |
| --- | ---: | ---: | --- |
| Laptop | 5 GB | 8.5 GB | Yes |
| USB drive | 0 GB | 11.5 GB | Yes |
| Desktop | 15 GB | 15 GB | No |

Only the missing 15 GB needs copying. The desktop keeps its original
parts. Review the actual amounts and leave room for encryption, filesystem
overhead and drive reserves. The [59-second demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo)
uses a small sample file, simulated drives and a local connection.

## Choose a destination for new files

Select **New file placement**. Existing files stay where they are.

| Setting | How new blocks are placed |
| --- | --- |
| **Spread across locations** | Alternate between available locations up to their limits. A file may depend on several devices. |
| **Local drives first** | Use local folders in order, including attached USB drives, before using wireless storage. |
| **Use first location last** | Use the other available locations first. Check the name shown under the selector. |

For example, to save most of a video on an external SSD, add your laptop
first and the SSD second. Choose **Use first location last**. Set limits
in **Storage** and leave a little room for encrypted block overhead and
the operating system. A storage limit sets a ceiling. Actual use depends
on available space and the size of each block.

## Prepare for a trip

1. Connect the original locations. Open **Virtual drive → Tools → Take
   files offline** or use **Prepare offline** in **Check access**.
2. Select your files and the local devices you will carry. For travel with
   just the laptop, select only its internal drive.
3. Choose **Review**. Check the extra space needed on each device. If a
   file needs more space, add storage you can carry or select fewer files.
4. Choose **Prepare and test** to copy missing blocks or **Test offline** to
   verify that the chosen locations already contain everything you need.
5. Close any open links or mounts. Disconnect the home computer and
   safely eject drives you will leave behind. Choose **Refresh** and open
   a file. For a video, jump near the end before you leave.

If preparation stops, reconnect the original devices, select the same
files and destinations and run **Review** again. The planner counts
completed batches toward the next attempt. Wait for a successful test
before relying on the offline copies.

Carry the original laptop with its library and every device in the tested
set. An encrypted storage folder on a USB drive needs the library keys.
For an ordinary standalone file to open on a different computer, use
**Files → Save a copy**.

## Keep an extra copy

Choose **Tools → Protect files**, select files and allow destinations on
separate physical devices. Select **Review → Prepare and test** to add
missing copies, or **Test copies** to check existing ones. Keep the
originals connected. The test reads each original block and a second
copy at another location. Two shares on the same computer can fail
together. Keep a separate backup even when verification succeeds.

Files with extra copies are read-only for content changes. To edit a file
or reclaim the additional space, reconnect the original devices. Select
the files in **Take files offline** or **Protect files**, select a connected
destination, then choose **Review → Release copies**. This releases **all**
offline and protection copies of the selected files after checking their
originals. Recheck access before disconnecting anything.

## Return space

1. Select the lending drive or computer in **Storage**. Choose **Refresh**
   to see any [host request](TRUSTED.md#request-space-back).
2. Open **Tools → Give space back**. Choose the source under **Return space on**
   and select the new destinations.
3. Enter an amount in GB or set **0** (**All eligible space**) for the entire
   movable portion. Paused transfers and files with extra copies require
   separate attention. Complete or discard a transfer only if you still have
   its source. See [Release copies](#keep-an-extra-copy) for protected files.
4. Review the byte count, affected files and new destinations. Confirm only
   when you can keep those locations available. The app moves whole blocks,
   so the amount can exceed the request slightly.
5. Verify the files, save a fresh kit and check the actual free space. If
   cleanup is pending, reconnect the original devices and use **Storage →
   Retry cleanup**. Remove a storage location only when it is empty.

## Swap two files

Choose **Tools → Swap files**, then select two nonempty virtual files and
each file’s final destination. Both files must use only the selected pair
of locations. [Release extra copies](#keep-an-extra-copy) first. Leave
working room for at least one movable block, check that each completed
file will fit and review the plan before confirming.

The app verifies each batch before retiring the old blocks. If you stop,
completed batches stay in their new locations. Reconnect both devices,
repeat the same file and destination choices and review the remaining work.
Verify both files and update your kit when the swap finishes.

## Recover intact files

Start in **Virtual drive → Recovery**. You can also open **Versioned kits**
and **Rescue files** under **Tools**.

| Situation | Action |
| --- | --- |
| You want a fresh kit after library changes | Choose **Versioned kits**, select a separate private folder and set a password of at least 12 characters. Keep the destination connected. |
| You edited a mounted drive | Unmount it through Borrow Space. Check for a backup warning and confirm a fresh kit exists before closing the app. |
| A backup failed | Reconnect the backup location, check free space and save a new kit through **Recovery**. Keep your last working kit. |
| A swap, return or release stopped while saving a kit | Reopen the original library and keep all devices connected. If the app asks for a new kit, save one in **Recovery** before changing files or retrying cleanup. |
| All original devices are available | Follow [full library recovery](VIRTUAL-DRIVE.md#recover-the-library) with the latest kit. |
| A device or extra copy is missing | Choose **Rescue files**, unlock a trusted kit and connect available devices. Skip unavailable hosts. Select verified files, choose **Export selected** and pick an empty private folder. |

Versioned kits stay enabled until you stop them or close **Virtual drive**.
Older kits remain on disk and can refer to blocks that have since moved.
Protect the password separately and check free space regularly. Kits
contain the map and keys. They do not contain file data or paused jobs.

During a storage move with versioned kits enabled, a file ending in
`.bspool.pending` is an unfinished encrypted snapshot. Leave it in place
and use only a completed `.bspool` kit for recovery. Borrow Space publishes
the new kit after saving the updated storage map. If the app stops between
those steps, it keeps the old parts and pauses changes until a fresh kit is saved.

Rescue leaves the active library unchanged. It can export a file only if
every block is available and passes verification. Exported files are
readable outside Borrow Space. Use [Folders](FOLDERS.md) to extract a
rescued folder snapshot. Preserve all remaining devices and kits if
anything is still missing.

**Unfinished browser downloads.** A file left on a writable mount with a
`.part`, `.partial`, `.crdownload` or `.download` suffix may contain only part
of the original download. In 0.6.0, use the original browser to resume
it first. In the maintenance build, **Save a copy** and **Rescue files** verify the
bytes already stored and export them as, for example,
`Movie.mp4.part.incomplete`. For long names, the app shortens the prefix
and adds a 12-character identifier. The original stays in place. If a
copy already exists, pick a different folder.

The results show counts for **Verified**, **Needs storage** and
**Unreadable**. Select a row to see the missing locations or a read error.
When the panel lists alternatives, one working copy of each missing part
is enough. Reconnect what you can and run Rescue again. Search by file
name or storage location. **Export selected** exports only checked,
verified files currently visible under the filter.
