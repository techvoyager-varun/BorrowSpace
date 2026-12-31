<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Choose where your files live

**0.5.0 development build** · [Run from source](BUILD.md#run-from-source) · [Published 0.4.0 guide](VIRTUAL-DRIVE.md)

Open **Virtual drive → Tools** on the computer that owns the library.
Start with a small file you can replace. Use **Storage** to connect the
drives and computers you plan to use.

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
> independent backup of your actual files before upgrading. A resumable
> transfer or a secondary block copy upgrades the library catalog to
> format 3. Version 0.4.0 cannot open it, even after you remove the copies.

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
3. Use **Prepare offline** to review a plan for that file. If every part is
   already present, choose **Test offline**. This reads and checks the file
   using only the selected drives. Wait for the test to finish.

| What the app shows | What that means |
| --- | --- |
| **All parts present** | The map accounts for each part on the selected devices. Test the file before relying on it. |
| **Two or more copies** | Every part has at least two distinct locations in the selection. Two shares on the same computer may still fail together. |
| **Offline tested** or **Protection tested** | The indicated test passed on this revision. The selected file shows when the test ran. A later disk error can still make a part unreadable. |
| **Test again** | A previous test stopped or the file or its extra copies changed. Reconnect the intended locations and repeat the test. |
| **Set disconnected** | The file is available, but a device from a previous test is missing. Check the current combination. |

**Example** · Your laptop holds 5 GB of a 20 GB video. The other 15 GB
are on a desktop. With 4 GB available on the laptop and 12 GB on a USB
drive, you can prepare only the missing parts across the two portable
locations. Keep the laptop and USB drive selected, review the actual
allocation, then test near the end of the video with the desktop disconnected.
The app accounts for encrypted block sizes, drive limits and free-space reserves.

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

1. Connect the original locations. Choose **Take files offline**.
2. Select your files and the local devices you will carry. For travel with
   just the laptop, select only its internal drive.
3. Choose **Review**. Check the extra space needed on each device. If a
   file needs more space, add storage you can carry or select fewer files.
4. Choose **Prepare and test** to copy missing blocks or **Test now** to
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

Choose **Protect files**, select files and allow destinations on separate
physical devices. Review the extra storage and run the test. Each block
needs a verified copy in a second location. Two shares on the same computer
can fail together. Keep a separate backup even when verification succeeds.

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
3. Enter an amount in GB or choose **All eligible space** for the entire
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

Choose **Swap files**, then select two nonempty files and each file's final
destination. Both files must use only the selected pair of locations.
A swap still needs working room for at least one movable block.
Review the plan before confirming.

The app verifies each batch before retiring the old blocks. If you stop,
completed batches stay in their new locations. Reconnect both devices,
repeat the same file and destination choices and review the remaining work.
Verify both files and update your kit when the swap finishes.

## Recover intact files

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

The results show counts for **Verified**, **Needs storage** and
**Unreadable**. Select a row to see the missing locations or a read error.
When the panel lists alternatives, one working copy of each missing part
is enough. Reconnect what you can and run Rescue again. Search by file
name or storage location. **Export selected** exports only checked,
verified files currently visible under the filter.
