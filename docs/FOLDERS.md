<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS-DRIVE.md">Across computers</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Store and restore a folder

[Install 0.7.0](INSTALL.md) · [Import](#import-a-folder) · [Resume](#resume-an-import) · [Browse and save](#browse-and-save) · [Open an exported snapshot](#open-an-exported-snapshot) · [Limits](#limits)

Open **Virtual drive → Tools → Folders** to keep a read-only snapshot of
a photo album or a finished project. Borrow Space keeps the original folder
in place. Open one file in a viewer, or save a single file, a subfolder
or the complete tree.

Suppose both days of a trip have a photo named `001.jpg`. Each photo
keeps its own path, and the empty folder stays in the snapshot.

```text
Trip/
├── Day 1/
│   └── 001.jpg
├── Day 2/
│   └── 001.jpg
└── Prints/
```

## Import a folder

> [!IMPORTANT]
> **[Back up your library](VIRTUAL-DRIVE.md#recover-the-library) first.**
> Creating a transfer checkpoint upgrades the catalog to format 3.
> Borrow Space 0.4.0 cannot reopen the upgraded library.

1. Save your work and close any apps using the folder. Start with a small
   backed-up folder outside system and cloud-sync locations.
2. Open **Virtual drive → Storage** and [add storage](VIRTUAL-DRIVE.md).
   You can also [connect a computer](WIRELESS-DRIVE.md). Keep every
   location involved in the transfer awake and available.
3. Open **Tools → Folders → Import folder**. Choose the folder and
   enter a unique snapshot name. The app adds `.bsfolder` automatically.
4. Wait for the tree to open. Check a few paths, then use **Save selected**
   to test a copy. After closing the browser, choose **Recovery → Back up library**
   and keep an independent copy of your files.

Importing `Trip` creates one encrypted virtual item, for example
`Trip.bsfolder`. It groups small files into the same storage blocks and
streams large files without building a complete temporary archive. The
index and contents travel with the item. The library also keeps its
display name locally. Later edits to the original folder stay separate.
Import again under a new name to capture them.

## Resume an import

Choose **Pause** during import. A paused folder stays out of **Files**
until the whole snapshot passes its final check. The **Paused** list
shows bytes checked and total snapshot size, including the index and
checksums. Pausing during the first scan can stop before any checkpoint
exists. In that case choose **Import folder** again.

1. Keep the original folder unchanged. After an interruption or restart,
   reconnect the locations that hold the saved blocks. If space ran out,
   use **Storage** to add capacity.
2. Open **Tools → Folders**, choose the paused snapshot, click **Resume**
   and select the original folder. **Tools → Transfers** can resume it too.
3. Wait while Borrow Space compares the folder with its recorded identity,
   rereads saved blocks and compares them with the original bytes. It writes
   only the remaining blocks and checks the folder again before publishing.

| What happened | Next step |
| --- | --- |
| All bytes are checked but the folder is still paused | Resume to finish the last checks. The original folder is still required. |
| Files were added, renamed, removed or edited | Keep the original files. If the folder changed, import the current version under a new name. |
| You no longer need the unfinished import | Open **Tools → Transfers**, select it and choose **Discard**. Reconnect unavailable storage to finish cleanup. The source stays in place. |

Paused blocks use space. The library keeps the snapshot label, a source
fingerprint, encryption key and block records locally. The checkpoint
does not store the original absolute folder path or a separate list of
filenames. Recovery kits omit unfinished imports. Back up the updated
library after an import finishes.

## Browse and save

Taking a folder on a trip? In **Files → Check access**, select its
`.bsfolder` item. [Prepare and test the snapshot](STORAGE-TOOLS.md#prepare-for-a-trip)
on the devices you will carry before disconnecting the other locations.

Choose a snapshot in **Tools → Folders**, or select the `.bsfolder` in
**Virtual drive → Files** and choose **Open with…**. The browser reads
the index first. Expand the arrows in the tree to see individual files.

**To read one file**, select it and choose [Open with…](USING-FILES.md#open-with).
For example, choose `Day 2/001.jpg` and your photo viewer. Borrow Space
checks the photo against its stored SHA-256 checksum before opening it.
This reads the entire selected file in small blocks and can take time on
Wi-Fi. It leaves the rest of the folder in place. The folder browser closes
when you open the file. Keep Virtual drive open, then close the viewer
and choose **Close link** or **Unmount**. Windows and viewers can cache
the whole photo. To reopen the tree, select the snapshot again.

**To keep a copy**, use the actions below. Borrow Space checks each
file’s contents during export.

| What you need | Action | Example result in the chosen destination |
| --- | --- | --- |
| One photo | Select `Day 2/001.jpg`, then **Save selected** | `001.jpg` |
| One day | Select `Day 1`, then **Save selected** | `Day 1/001.jpg` |
| The entire album | Choose **Save all** | `Trip/` with both days and the empty folder |

Choose a private destination with ample room on one drive. Leave
at least 64 MiB extra plus filesystem overhead. Existing names are
never replaced. Use another destination if a file or folder already exists.

**Save all** uses the original folder name. If you imported `Trip` under
the label `Summer.bsfolder`, the exported folder is still `Trip/`.

The app checks the stored data, writes and rereads each exported file,
then publishes the completed folder. A stopped or failed export can
leave a folder whose name begins with **Incomplete folder**. Preserve
the snapshot. After correcting the problem, retry in a new destination.

## Open an exported snapshot

Use **Virtual drive → Files → Save a copy** on the `.bsfolder` item if
you want a single portable snapshot. In Borrow Space 0.7.0,
choose **Virtual drive → Tools → Folders → Open local copy**. Select the
trusted `.bsfolder`, then select a file and choose **Open with…**.
Use **Save selected** or **Save all** to export verified copies. This
works without the original library or its storage devices.

> [!IMPORTANT]
> **Files outside the virtual drive are readable.** An exported
> `.bsfolder` contains the paths and contents in plain form. Its checksums
> detect accidental damage but cannot establish who created it. Keep
> exported copies private and open only snapshots you trust.

## Limits

| Situation | How to proceed |
| --- | --- |
| An unsupported entry appears | Use a separate folder of ordinary user files. The import stops on hidden files, links, executable or temporary files, nested drives and other unsupported entries. |
| Two names conflict | Change names that differ only by letter case or equivalent Unicode spelling. Matching filenames in different folders are fine. |
| A snapshot is too large | Split it into smaller source folders. Each snapshot supports up to 50,000 entries including the root, 64 levels, a 16 MiB path index and 4,096 UTF-8 bytes per relative path. The OS may impose shorter limits. |
| Storage disconnects during import | Preserve your originals, reconnect the same locations and [resume the import](#resume-an-import). |
| You want to copy a `.bsfolder` onto a writable mount | Use **Tools → Folders** to create a snapshot or **Files → Add files** to import an existing one. The mount refuses direct copies to this reserved extension to prevent truncated, read-only files. |
| You want to edit the project | Export the tree first, edit normally and import a new snapshot. Opening a writable mount exposes the snapshot as a single file. Avoid modifying its raw bytes. |

To browse or export a snapshot in the virtual drive, keep at least one
copy of **every part** available. Copies prepared for offline use or
created with protection count too. If a computer disconnects, you can
still use the snapshot when the remaining locations cover every part.

The snapshot stores file bytes, names and folder hierarchy. Permissions,
timestamps, ownership and application metadata can change.

[Storage implementation](../src/borrowspace/pool/folders.py) · [File access tests](../tests/test_folder_open.py) · [Round-trip and interruption tests](../tests/test_pool_folders.py) · [Privacy](PRIVACY.md)
