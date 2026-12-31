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
| All original devices are available | Follow [full library recovery](VIRTUAL-DRIVE.md#recover-the-library) with the latest kit. |
| A device or extra copy is missing | Choose **Rescue files**, unlock a trusted kit and connect available devices. Skip unavailable hosts. Select verified files, choose **Export selected** and pick an empty private folder. |

Versioned kits stay enabled until you stop them or close **Virtual drive**.
Older kits remain on disk and can refer to blocks that have since moved.
Protect the password separately and check free space regularly. Kits
contain the map and keys. They do not contain file data or paused jobs.

Rescue leaves the active library unchanged. It can export a file only if
every block is available and passes verification. Exported files are
readable outside Borrow Space. Use [Folders](FOLDERS.md) to extract a
rescued folder snapshot. Preserve all remaining devices and kits if
anything is still missing.
