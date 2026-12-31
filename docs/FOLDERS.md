<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS-DRIVE.md">Across computers</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Store and restore a folder

**Development build** · [Import](#import-a-folder) · [Browse and save](#browse-and-save) · [Open an exported snapshot](#open-an-exported-snapshot) · [Limits](#limits)

Open **Virtual drive → Tools → Folders** to keep a read-only snapshot of
a photo album or a finished project. Borrow Space keeps the original folder
in place. You can retrieve a single file, a subfolder or the complete tree.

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

**Stop** cancels a folder import. Your original files stay in place.
To try again, choose **Import folder** and start from the beginning.
Folder imports cannot resume from a checkpoint.

## Browse and save

Choose a snapshot from the list in **Tools → Folders**. Expand the
arrows in the tree. The browser initially reads the index. Each file’s
contents are checked when you export it.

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
you want a single portable snapshot. In a compatible Borrow Space build,
choose **Virtual drive → Tools → Folders → Open local copy**. Select the
trusted `.bsfolder`, then use **Save selected** or **Save all**. This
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
| The source changes or storage disconnects | Preserve your originals. Close other apps, reconnect the same locations, check the library and retry any incomplete import. |
| You want to edit the project | Export the tree first, edit normally and import a new snapshot. Opening a writable mount exposes the snapshot as a single file. Avoid modifying its raw bytes. |

To browse or export a snapshot in the virtual drive, keep at least one
copy of **every part** available. Copies prepared for offline use or
created with protection count too. If a computer disconnects, you can
still use the snapshot when the remaining locations cover every part.

The snapshot stores file bytes, names and folder hierarchy. Permissions,
timestamps, ownership and application metadata can change.

[Storage implementation](../src/borrowspace/pool/folders.py) · [Round-trip and interruption tests](../tests/test_pool_folders.py) · [Privacy](PRIVACY.md)
