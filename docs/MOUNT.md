# Mount a virtual drive

[Set up storage](VIRTUAL-DRIVE.md) · [Platform requirements](VIRTUAL-DRIVE.md#writable-mounts) · [Restore a library](VIRTUAL-DRIVE.md#recover-the-library)

Open **Virtual drive → Mount drive** to work with a library in Explorer,
Finder or a Linux file manager. The mount shows regular files and folders.
Borrow Space reads the required parts from connected drives and computers.
A save can write to several locations according to your placement setting.

> [!IMPORTANT]
> Every app with access to this folder can change or delete your library files.
> Keep an independent backup of your data and a current recovery kit.
> Creating the first folder upgrades the library to format 4. Borrow Space
> 0.5.0 and earlier cannot open that library, even after deleting the folder.

## Before mounting

On supported desktops, Borrow Space is the only download. It prefers a
compatible filesystem driver if installed. Windows can map a drive with
WebClient, macOS uses built-in WebDAV and Ubuntu Desktop uses system
FUSE 3. Check [platform requirements](VIRTUAL-DRIVE.md#writable-mounts)
if WebClient is disabled or a minimal Linux system lacks `fusermount3` or
access to `/dev/fuse`.

Use WebDAV on a trusted machine. Other local users may see the mount URL,
and the system may cache entire readable files. The mount creates no LAN share.
See [Local mounts](PRIVACY.md#local-mounts).

Windows WebDAV often limits files to **50,000,000 bytes**. For larger
files use [Transfers](TRANSFERS.md), [Open with…](USING-FILES.md#open-with)
with **Direct stream** or **Open as folder** with Cloud Files.

## Choose how to connect

| Goal | Setting in **Virtual drive → Tools → Mount settings** | What happens next |
| --- | --- | --- |
| Mount occasionally | Leave both options off | Each mount uses an available drive letter or temporary folder. |
| Reuse a location | Select **Use the same location every time I mount this drive** | The dialog shows the path to bookmark. Use **Mount drive** to connect. |
| Mount at app launch | Select both options | Opening Borrow Space or Virtual drive starts one mount attempt when all storage is online. |

Choose **Save settings**. The change takes effect on the next mount. To stop
automatic mounting, choose **Unmount**, return to **Mount settings**, clear
the second checkbox and save. Unmounting leaves the drive closed until you
choose to mount it again or reopen Virtual drive.

If a previous automatic mount used a driver and the drive now uses
WebDAV, the saved location stays enabled. To resume automatic mounting,
review the WebDAV notice in **Mount settings**, select **Mount when I open
Borrow Space or Virtual drive** and save.

The built-in Windows mount uses `Z:` for a fixed location. If `Z:` is
occupied, leave it in place and clear the fixed location option to use
a free letter.

These preferences apply to this library on this computer and stay out of
recovery kits. Launch Borrow Space after a restart
and keep the app running while using the folder. It does not install a
system service or save a wireless password.

## Try a nested folder

1. Connect the original drives and computers. Save a current recovery kit.
2. Select **Mount drive**. In the folder that opens, create `Trips` and
   then `Trips/Paris`. Copy a spare PDF to `Trips/Paris/Tickets.pdf`.
3. Open the PDF from the mount and check it. Close the viewer. Rename
   `Paris` to `France`. The file now appears at `Trips/France/Tickets.pdf`.
4. Close files and downloads. Choose **Unmount**. In **Files**, search for
   `France` and verify the file. Save a fresh recovery kit.
5. Mount again. Confirm the new path and test the file before relying on it.

| Action | Result |
| --- | --- |
| Rename a folder | The whole tree changes in one catalog transaction. File IDs and encrypted parts stay in place. |
| Save a copy of one file | The selected folder receives `Tickets.pdf`. Existing files stay untouched. |
| Recover a library | A kit saved with folders preserves the tree, including empty folders. Earlier kits for flat libraries remain readable. |
| Rescue files | Intact files keep their relative paths in the export folder. This keeps matching names in different folders distinct. |
| Import an existing folder as a single snapshot | Use [Folder snapshots](FOLDERS.md) for a separate, browsable archive. To work with individual editable files, copy them through the mount. |

## When something gets in the way

| Symptom | What to do |
| --- | --- |
| The saved path is occupied | Leave existing contents in place. Close any other mount. Turn off the fixed location to use a temporary path. |
| The drive waits after launch | Reattach original drives and select **Refresh**. [Reconnect wireless storage](WIRELESS-DRIVE.md#reconnect-a-computer) and unlock trusted computers when prompted. Resolve any recovery warnings. |
| A device disconnected during use | Stop writing. Close open files and unmount. Reconnect, verify affected files, then mount again. |
| A folder cannot move or disappear | Reconnect storage for its files. Pick an unused name outside the folder itself. Only empty folders can be removed with a single directory operation. A file manager may recursively delete contents first. |
| Copy fails on a name | Use ordinary, portable names. Case-only variants conflict in the same folder. Hidden names, reserved device names, links and executable types are unsupported. |
| An editor cannot save | Use **Save a copy** and edit on local storage. Editors that require lock files or rename over an existing file can fail. |
| Unmount reports a busy file | Close downloads, apps and preview panes using the mount. Retry **Unmount** before unplugging anything. |

Each catalog path can contain at most 64 components, 255 UTF-8 bytes per
component and 4,095 bytes in total. Your operating system or application
may impose a shorter limit. The mount uses fixed file and directory
permissions.
It cannot reproduce arbitrary permissions, ownership or extended metadata.

Changes made while mounted can make an older backup obsolete. If you use
[versioned kits](VIRTUAL-DRIVE.md#recover-the-library), check for a new kit
after unmounting. Keep a separate copy of the actual files.
