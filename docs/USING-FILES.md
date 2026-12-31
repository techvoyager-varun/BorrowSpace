<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recover files</a>
</p>

# Use a file while it’s stored elsewhere

| Where is your file? | Quickest route |
| --- | --- |
| Virtual drive on local disks | [Virtual drive → Files](VIRTUAL-DRIVE.md#open-a-file) opens one file, even when several drives hold its parts. |
| Virtual drive with a wireless computer | If every part is available, [open or export the file](WIRELESS-DRIVE.md#open-a-file). [Reconnect the computer](WIRELESS-DRIVE.md#reconnect-a-computer) if it holds a missing part. |
| Virtual drive before leaving home | [Check access](STORAGE-TOOLS.md#check-which-files-will-open) with only the drives you will carry selected. |
| Folder stored as a snapshot | [Tools → Folders](FOLDERS.md#browse-and-save) can open an individual file or export one path or the complete tree. |
| A spare drive used with Make space | [Restore → Save a copy](#find-the-file-in-restore) makes one verified working copy. |
| Another computer paired through Wireless | [Open with…](#open-with) launches a desktop viewer. [Wireless → Read](#read-a-wireless-file) shows text or bytes in Borrow Space. |
| A drive used with Make space, without the app | [Read the map](#read-the-map-on-each-drive) to find and copy the file manually. |

## Use a virtual file

Open **Virtual drive → Files** and find the file by name. **Drives** counts
the original locations. **Check access** also includes extra copies. If your
laptop and USB drive hold every part of a PDF or video, you can open it
with the desktop switched off.

If the file shows **Offline**, use **Check access** to identify the missing
parts. Reattach a drive that holds them at its original path or choose
**Storage → Reconnect** for the computer with the matching **Storage ID**.
Choose **Refresh**, then **Files → Verify**. Leave encrypted `.bsc` and
`.bsw` parts in their storage folders.

| Task | What to do |
| --- | --- |
| Watch a video or view a PDF | Choose **Open in browser**. After viewing, close the browser tab and choose **Close link**. |
| Read in a desktop app | Choose [Open with…](#open-with) and select an installed viewer. |
| Browse a temporary folder in your file manager | Choose **Open as folder** to expose a single read-only file. See [platform support](#desktop-app-requirements). |
| Use a large file offline across smaller drives | Choose **Check access → Local only**, select your devices and [prepare and test the file](STORAGE-TOOLS.md#prepare-for-a-trip). Carry your laptop and the selected drives. |
| Keep an ordinary copy or edit a document | Choose **Save a copy** in a folder with room for the whole file. Changes to the saved copy stay separate. |
| Save directly from a compatible app | Choose **Mount drive**. Check [writable mount requirements](VIRTUAL-DRIVE.md#writable-mounts) first. Close all files and choose **Unmount** when finished. |

[Watch the local drive walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo) · [Watch the wireless walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Back up the library](VIRTUAL-DRIVE.md#recover-the-library)

## Open with

[Watch the Open with walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#open-with-demo) · [Download the MP4](https://techvoyager-varun.github.io/BorrowSpace/open-with.mp4) · [Still downloading?](TRANSFERS.md#already-downloading-in-another-app)

Use an installed app to read one stored file. On supported desktops,
Borrow Space is the only download. Check [temporary disk use](#desktop-app-requirements)
before opening large files. For files moved with **Make space**, use
[Restore → Save a copy](#find-the-file-in-restore).

1. **Choose a file.** In **Virtual drive → Files**, select an online file.
   It can span internal disks, USB drives and computers on Wi-Fi. For a
   whole file stored through **Wireless**, select one row on the borrower.
   For a [folder snapshot](FOLDERS.md#browse-and-save), choose **Open with…**
   on the `.bsfolder` in Virtual drive, expand the tree and select one file.
2. **Choose a viewer.** Click **Open with…**, select an app you trust and
   click **Open**. You can also right-click a file in either list or in
   **Virtual drive → Overview** and choose **Open with…**. In Wireless, it’s also
   available on the **Read** screen.
3. **Keep the storage connected.** Leave Borrow Space open and the required
   computers awake. Close the file in the viewer first. In Virtual drive
   choose **Close link** for a stream or **Unmount** for a file path.
   In Wireless choose **Close file**.

| What you want to do | Which app to choose | What to expect |
| --- | --- | --- |
| Watch a video or play music | VLC or mpv marked **Direct stream** | Seek through a temporary local link without a filesystem driver. Examples include MP4, MKV, WebM, MP3 and FLAC. Playback depends on the player and codecs. |
| Browse a ZIP and extract a single file | 7-Zip File Manager or another archive browser | Open the archive, select an entry and extract to a separate folder. Some utilities automatically expand entire archives. |
| View a PDF, photo, text file or supported media | An installed browser marked **Direct stream** | The browser gets a temporary local link. Depending on its settings and format support, it can display or download the file. |
| Inspect a document or another file type | A compatible viewer or trusted editor | The app sees one read-only file. Choose [Save and open…](#save-and-open) if the app needs a writable folder. |

### Remember or change a viewer

Double-click a file or right-click and choose **Open** to use a saved
viewer or a compatible system default for common documents, images and
media. If the chooser appears, review the access method before opening.

- Select **Always use this app** before opening to remember that extension
  in Borrow Space on this computer. For archives such as ZIP, double-click
  only skips the chooser after you save a viewer.
- To send a temporary link to a browser automatically, save that browser
  for the file type in Borrow Space. A system default alone does not
  authorize a browser link.
- **Suggest this app** still asks you to confirm each time. This applies
  to scripts, JAR, ISO and unfamiliar extensions. Files without an
  extension have no saved preference.
- To switch once, use **Open with…** and leave the new app unchecked. To
  clear a preference, select the **Saved** app, clear its checkbox and
  open it once. Your system defaults stay the same.
- For a temporary Windows file, Borrow Space asks you to choose a viewer
  unless you saved one for that extension. **Save and open…** keeps existing
  preferences and always asks for a destination.

### Desktop app requirements

If a viewer is missing, select **Choose another app…** and locate the
installed program. **Direct stream** works without a filesystem driver.
For apps that need a read-only file path, check the computer opening the
file. A host only needs to keep sharing.

| Platform | What to select manually | What provides a read-only path |
| --- | --- | --- |
| Windows x64 | The viewer’s `.exe`, such as `7zFM.exe` | Built-in Windows Cloud Files support. The temporary folder must be on a fixed local NTFS drive outside synced folders. |
| macOS | The `.app` bundle in Applications | Built-in WebDAV |
| Ubuntu | The executable, often in `/usr/bin` | System FUSE 3 with `fusermount3` and access to `/dev/fuse` |

**Windows temporary files.** Windows requests data as the viewer reads
the file. No cloud account or upload is involved. Allow room for **the
entire file** in your temporary folder because Windows may cache it there
in readable form. Close the viewer and end access to remove the temporary
file. A crash or a busy file can [leave cached data behind](PRIVACY.md#open-with).

[Open as folder](WIRELESS.md#open-as-folder) uses the same read-only
path as **Open with…**. Borrow Space prefers a compatible filesystem
driver if installed. On Windows, if Cloud Files is unavailable, the app
can use WebDAV through the WebClient service. A disabled service or a
minimal Ubuntu installation can prevent mounting.

**WebDAV privacy and limits.** Use a trusted computer. Windows and macOS
can cache entire readable files and other local users may see the
[temporary mount address](PRIVACY.md#local-mounts). Windows WebDAV often
limits file access to 50,000,000 bytes. For larger files, use **Direct
stream**, **Open as folder** with Cloud Files, or [Transfers](TRANSFERS.md)
for imports and downloads. Viewers can keep their own copies.

### Save and open

If an app needs write access or cannot read a temporary path, use these
steps on any platform without installing a filesystem driver.

1. In **Open with…**, select a compatible app without the **Direct stream**
   label. Check **Save a full copy in a folder I choose**. The box is
   already checked if a temporary path is unavailable.
2. Choose **Save and open…**. Pick a private folder where the name is
   available. Allow space for the whole file plus 64 MiB.
3. Borrow Space saves and verifies a **complete, unencrypted copy** before
   opening it. The copy stays there after the viewer closes, even if the
   app fails to launch. Edits stay separate from the stored file. Remove
   the copy yourself when finished.

### What the viewer can read

Borrow Space verifies blocks on demand. For a file inside a folder snapshot,
it also reads that entire entry to check its checksum before launching the
viewer. You can stop the check. Only the selected file is available
through the temporary link or path. For external subtitles, linked images or other
companion files, save those separately. A viewer can read and cache the
whole file, keep recent items or write extracted files. Other local programs
may see a temporary link. [Keep it private](PRIVACY.md#open-with).

If reading stops, close the viewer and end access in Borrow Space.
For a virtual file, [reconnect missing storage](#use-a-virtual-file),
refresh and verify before reopening. For a whole wireless file,
[reconnect to the original host folder](WIRELESS.md#reconnect-or-change-computers).

## Read a wireless file

[Connect to the same host folder](WIRELESS.md). Select one file in **Wireless**
on the borrowing computer and choose **Read** to inspect its contents. Keep
both computers awake and both apps open.

| To… | Choose |
| --- | --- |
| Inspect text or bytes | **Show text** or **Show bytes**. Use **Previous** and **Next** for 4 KiB pages, or enter a decimal byte offset and choose **Go**. |
| Choose an installed app | [Open with…](#open-with) gives the selected viewer read-only access. You can also choose it directly from the wireless file list. |
| View a PDF, image or compatible video | **Open in browser**. Accept the temporary link on this computer. Examples include PDF, JPEG, PNG, MP4 and WebM. Playback depends on the browser. |
| Browse in your file manager | [Open as folder](WIRELESS.md#open-as-folder) displays a single read-only file. Check [desktop support](#desktop-app-requirements). |

Borrow Space fetches and verifies blocks as needed. A viewer may still request
or cache the entire file. Keep the local link private. Close the viewer or
browser tab first, then choose **Close file** to return to your library.

### Keep a copy or return host space

Select one row in the wireless library. For a download, choose a private local
folder where the original name is available. Allow room for the file plus
64 MiB. Edits to a working copy remain separate.

| Action | On this computer | On the host |
| --- | --- | --- |
| **Save a copy** | Saves a verified file you can edit or use offline | Keeps the encrypted file |
| **Bring back** | Downloads and verifies a file in your chosen folder | Removes the encrypted file after verification |
| **Return space** | Checks an existing local file you select. An edited copy will fail if the bytes differ. | Removes the encrypted file only after a match |

**Free space** works in the other direction. It removes eligible, verified
local originals. Review [wireless backup and recovery](RECOVERY.md#recover-wireless-files)
before using it.

## Use a file on a local spare drive

For example, you moved a folder of school documents, photos and videos
across two spare drives. Your laptop still needs the space for an update,
but you need `School/Poster.pdf` on a second computer. Each file stays
whole, so you can take just the PDF and leave the rest in place.

> [!IMPORTANT]
> **Work on a separate copy.** Leave the parked file, its numbered folder
> and `RESTORE.json` unchanged. Editing or renaming them can stop automatic
> restore. Wait until the move finishes before disconnecting a drive.

| Your situation | Where to start |
| --- | --- |
| You have the original computer | [Save a verified copy](#find-the-file-in-restore) |
| You want to read a document, edit a photo or open a project | [Open the working copy](#open-the-working-copy) |
| You have the spare drives but no app | [Read the map on each drive](#read-the-map-on-each-drive) |
| You want to send a working copy by USB or Wi-Fi | [Copy it to another computer](#copy-it-to-another-computer) |
| You want to play a video | [Watch a movie](#watch-a-movie) |
| You want to use a game or save file | [Games and saved progress](#games-and-saved-progress) |
| One archive was already split into parts | [Collect all the parts](#collect-all-the-parts) |
| Different files already live on different computers | [Keep the sessions separate](#keep-the-sessions-separate) |
| A drive is missing, a transfer stopped or you lost the original computer | [Recover your files](RECOVERY.md) |

## Find the file in Restore

![Restore shows School/Poster.pdf selected, its two locations and Save a copy](images/working-copy.png)

1. Open Borrow Space on the **computer and user account that started the move**.
2. Select **Restore**. Wait for **Files on spare drives**. If it says
   **Move paused** or **Restore paused**, follow the [recovery guide](RECOVERY.md).
3. Select **one row** for `School/Poster.pdf`. Under the list, **Original**
   shows the original location. **Spare** shows the drive and numbered
   folder. Connect the matching drive. Drive letters and mount points can
   change.
4. Choose **Save a copy**. Pick an existing, private local folder outside
   the Borrow Space session folders. You can create a folder such as
   `Working copies/School` in your file manager first.
5. Wait for **Verified copy saved** and check the path in the message.
   In this example, it ends in `Working copies/School/Poster.pdf`. The
   parked file stays in place.

**Save a copy** keeps the original filename. If the destination already
contains `Poster.pdf` or would occupy any original path reserved for
restore, pick a different folder. The [local drive](INSTALL.md#choose-compatible-drives)
needs room for the file plus a 64 MiB reserve. A copy on your main drive
uses some of the space you freed.

### When the original drive is still short of space

| Action | What happens to the parked file |
| --- | --- |
| **Save a copy** | The original stays on the spare. Available before you start restoring. |
| **What fits? → Select files** | Suggests a selection based on current free space. Review the highlighted rows before continuing. |
| **Restore selected** | Returns the selected originals to their original paths. Other files remain on their spares. |
| **Restore files** or **Resume restore** | Returns **all remaining files**, even if you highlighted one row. Wait until everything fits. |

Keep the journal and all spare drives until the session finishes.
[Plan a partial restore](UPDATES.md#restore-priority-files).

## Open the working copy

Open **File Explorer** on Windows, **Finder** on macOS or **Files** on
Ubuntu. Go to the folder you chose and double-click the copy. To pick a
different app, right-click the file and choose **Open With**, or open the
app and select **File → Open**.

| File | What to do with the copy |
| --- | --- |
| PDF, document, spreadsheet or presentation | Use a compatible reader or office app. Choose **Save As** for a revision such as `Poster-revised.pdf`. |
| Photo, illustration or audio recording | Use a viewer, editor or player. Copy any separate edit instructions or linked media the app needs. |
| Design or video project | Recreate the original subfolders for linked files. If the project needs many assets, restoring the full session may be simpler. |
| ZIP or other complete archive | Use an archive tool to extract the working copy into a fresh folder. Allow room for the extracted files. |

Borrow Space handles ordinary eligible files by copying their bytes.
It does not convert formats or provide the apps, fonts or permissions
needed to open them. The preview can skip executables, links, files with
extra metadata and files in system or synced folders.

## Read the map on each drive

Each spare has its own map inside the destination you chose. An example
session might look like this.

| Drive | Name in the original folder | Stored inside the session folder |
| --- | --- | --- |
| Portable SSD | `Summer/Trip.mp4` | `00000/Trip.mp4` |
| Second drive | `School/Poster.pdf` | `00001/Poster.pdf` |
| Portable SSD | `Events/Poster.pdf` | `00002/Poster.pdf` |
| Second drive | `Photos/Beach.jpg` | `00003/Beach.jpg` |

Two PDFs have the same filename. The **relative path** tells you which
one belongs to the school folder.

1. Open the selected destination folder on the first drive. Find the
   `BorrowSpace-<session ID>` folder. Open `RESTORE.json` in a text editor.
2. Search for `Poster.pdf` with Ctrl+F or Command+F. If you find
   `Events/Poster.pdf`, check the second drive’s map for the school copy.
   Here is the matching entry in the version 2 map.

   ```json
   {
     "relative": "School/Poster.pdf",
     "stored": "00001/Poster.pdf",
     "bytes": 2400000
   }
   ```

3. In the file manager, open `00001` beside the matching map. Select
   `Poster.pdf`, choose **Copy**, then **Paste** in a fresh local folder.
   Avoid cutting or dragging the parked file, which could move it.
4. Check the copy against your backup before relying on it. A manual copy
   skips Borrow Space’s verification. The map lists planned moves and byte
   counts. If a listed file is missing, check the original location and
   follow the [recovery guide](RECOVERY.md).

For older version 1 maps, use the `original` field to tell the files apart.
[See both formats](RECOVERY.md#manual-recovery).

## Copy it to another computer

### With a USB drive

1. Copy `Poster.pdf` from your working folder onto a USB drive both
   computers can read. Using a separate USB drive lets you take just that
   file and keep the rest of the session private.
2. Wait for copying to finish, close any apps using the drive and choose
   **Eject** before unplugging it.
3. Connect it to the second computer. **Cancel any request to format or
   initialize the drive.** If the computer cannot read it, use another
   compatible drive or an existing private share.
4. Copy and paste the file into a new folder on that computer. Wait for
   the copy to finish, eject the USB drive and open the local copy.

If you only have the spare itself, wait for the entire move to finish,
close Borrow Space and safely eject the spare. Connect it only to a trusted
computer. [Use its map](#read-the-map-on-each-drive) to copy the file
locally. Anyone with access to the drive can read the other parked files.

### Over Wi-Fi

If the computers already share a private folder through their operating
systems, place **only the working copy** in that share. On the receiving
computer, open the shared folder in your file manager. Copy the file to
a local folder, wait for the transfer to finish and open it there.

Keep numbered folders, maps, journals and key backups out of the share.
A local move stays separate from [Wireless](WIRELESS.md). To store a working
copy on your other computer through Borrow Space, pair the computers and
choose **Store files** on the computer holding that copy. The borrower
opens the file with the matching keys. The host sees an encrypted file.

## Watch a movie

**Travelling without the desktop?** Before you leave, open **Virtual drive
→ Files → Check access**. Choose **Local only**, uncheck any drives you
will leave behind, then select the movie. Choose **Prepare offline** to
copy only missing parts. If everything is present, choose **Test offline**.
After a successful test, disconnect the desktop and try seeking near the
end. Keep external subtitles and other companion files with you too.

[Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) · [Open MP4](https://techvoyager-varun.github.io/BorrowSpace/offline.mp4) · [See the 20 GB example](STORAGE-TOOLS.md#a-20-gb-video-on-a-laptop-and-desktop)

**Split across drives or computers?** Open **Virtual drive → Files** on
the computer that created the library. Select the movie and choose
[Open with…](#open-with) for VLC or mpv marked **Direct stream**, or
**Open in browser**. The player sees one file, even if [about 5 GB is on the
laptop and 15 GB on another computer](WIRELESS-DRIVE.md). Borrow Space
fetches and decrypts parts as needed. Keep every required drive connected
and each computer awake. Close the player, then choose **Close link**.

**Stored as a whole file in Wireless?** Select it on the borrower and
choose **Open with…** or **Read → Open in browser**. A compatible player
can request parts of the video as you seek. For offline playback, choose
**Close file → Save a copy** while connected. If the connection dropped,
reconnect to the original host folder before saving.

**Moved with Make space?** Follow these steps.

1. Find the video in **Restore** or the drive’s map. In the example above,
   `Summer/Trip.mp4` is in `00000/Trip.mp4` on the portable SSD.
2. Use **Save a copy** or copy and paste the file from the numbered folder.
   For a second computer, follow the [USB or Wi-Fi steps](#copy-it-to-another-computer).
   Copy any separate subtitles into the same working folder.
3. Wait for the whole video to arrive on the playback computer. Double-click
   the local copy or use **Open With** to select a compatible media player.

Local playback avoids Wi-Fi dropouts and lets you disconnect the transfer
drive. Playback can still pause or stutter depending on the file format,
player, storage speed and device. Borrow Space cannot guarantee uninterrupted
playback.

## Games and saved progress

A virtual drive can hold individual exports such as a replay or a screenshot.
The [writable mount](MOUNT.md) lets you organize them in folders. Games
that need executables, live saves or a launcher require their normal storage.

- **Installed game** — Use the launcher’s supported move, install or restore
  feature. Copying selected files can break an installation. Borrow Space
  skips common executable types and folders such as `steamapps`.
- **Live saves and cloud saves** — Leave them in place. Use the game’s own
  export or backup feature before moving anything. Keep another backup
  before importing a save that could replace your current progress.
- **Screenshots, replays and exported saves** — A regular, backed-up file
  can be copied if it appears in the preview. Open a screenshot in a viewer.
  Use the game’s supported import or replay feature for other formats.
  Compatibility can depend on the game version, account and platform.

## Collect all the parts

**Make space** keeps each file intact. If an archive was already split into
`Project.7z.001`, `Project.7z.002` and more parts, each part is a separate
file and may be on a different drive. Find every part using **Restore** or
the maps, then copy them into the same working folder with their original
names. Use the archive tool that supports that format to open the first part.
If a part is missing, find it or restore it from your backup before continuing.
Borrow Space cannot join or reconstruct missing parts.

## Keep the sessions separate

For local moves, start an independent session on each machine.
Use separate trusted drives or clearly named destination folders
such as `Desktop spare` and `Laptop spare`. Keep a separate backup of both
sources. Avoid switching the same drive between machines while work is running.

Return each spare drive to the computer that started its session. Keep each local
journal in place. Borrow Space cannot merge sessions or import a map on a
different computer. If one computer is unavailable, use the
[manual recovery steps](RECOVERY.md#manual-recovery) to copy its files into
a fresh folder on another machine.

## Restore the originals and keep your changes

Save edits under a new name and back them up separately. For local moves,
reconnect the original drives and sign in to the same account on the first computer.
When there is room again, choose **Restore → Restore files**. Check the
restored originals before bringing your revisions back. Borrow Space
does not sync edits or merge versions.

[See the website example](https://techvoyager-varun.github.io/BorrowSpace/#files) · [What the spare drive reveals](PRIVACY.md#what-someone-can-see-on-a-spare-drive)
