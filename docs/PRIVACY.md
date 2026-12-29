<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="../SECURITY.md">Safety</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Privacy in BorrowSpace

**The desktop app works offline.** Version 0.1.2 scans, plans, moves and
verifies files on your computer. It has no sign-in, file uploads, analytics
or automatic crash reporting.

**Choose private local drives.** BorrowSpace adds no encryption. Anyone with
read access to a spare folder can read its files, names and recovery map.

## What stays on disk

| Location | Contents | How long it stays |
| --- | --- | --- |
| Local journal | Full paths, volume IDs, file metadata, SHA-256 checksums, progress and errors | While a session is active, including while paused or parked |
| Each spare drive | Readable files and a `RESTORE.json` map with a session ID, file sizes and paths | Until restore and cleanup succeed |
| **History** | Session start time, total bytes and number of files moved | Up to 20 completed sessions, or until you clear history |
| **Save a copy** folder | An independent working copy with the same filename | Until you remove it yourself, even after restoring the session |

Find `sessions.sqlite` in your [platform’s local data folder](INSTALL.md#upgrade).
Keep it intact until recovery finishes. The app needs the full paths to
restore your files automatically.

### What someone can see on a spare drive

- **Sessions started in 0.1.1 or 0.1.2** use map version 2. It omits the
  source drive ID and top-level folder path. File names and subfolder names
  remain visible. A map may list planned files that have yet to arrive.
- **Sessions started in 0.1.0** keep version 1 maps after an upgrade. These
  contain full original paths and the source volume ID.
- **Interrupted transfers** can leave several copies, partial files or maps.
  Follow the [recovery guide](RECOVERY.md) before removing anything.

### After a restore or undo

BorrowSpace removes the session's file records and keeps totals only.
Files marked **Never moved** are excluded. An undo with no moved files
leaves no summary. Opening an older journal converts completed 0.1.0 records
to summaries while preserving active recovery data.

Choose **History → Clear history** to remove those summaries. Active sessions
and files on your drives stay in place. The app uses
[SQLite secure deletion](https://www.sqlite.org/pragma.html#pragma_secure_delete)
to reduce remnants in the database. It cannot guarantee erasure from an SSD,
snapshots, backups or previous copies of the journal.

## Other apps and devices

Keep selected folders outside shared or synced locations. BorrowSpace skips
many known cloud folders and offline placeholders. Custom sync locations can
still appear. Operating systems, file pickers, indexing, antivirus and backup software
may maintain their own records or contact their own services.

**Save a copy** uses a folder you choose. The app does not add its location
to session history. The file manager and apps you use to open it may keep
recent-file lists. If you transfer a working copy over Wi-Fi, your chosen
sharing software handles that transfer. BorrowSpace provides no network service.

## Website and downloads

The [website demo](https://techvoyager-varun.github.io/BorrowSpace/) uses
fixed examples. It never opens your files. Reloading resets the simulation.
Opening **Watch demo** or following a direct video link loads a silent MP4
from the same site. The homepage does not preload the recording.
The site serves its own assets and uses no analytics, tracking pixels or app
cookies. Its production policy blocks script connections with `connect-src 'none'`.

**[Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)**
is optional. Select a BorrowSpace download to compare its contents with
the published SHA-256. Your browser reads the selected package locally.
The page sends no file contents, filenames or hashes to a server. The
[checker](../site/src/verify.js) clears the selection and stores no result.

[GitHub Pages logs visitor IP addresses](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection).
Downloads, issues and discussions are covered by
[GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
You can install and use the app directly from GitHub without visiting the site.

## How we check this

[Desktop tests](../tests/test_privacy.py) check imports, remote file drops
and Python socket events during startup and a generated file transfer.
[Browser tests](../site/tests/landing.mjs) inspect requests and browser
storage. [Journal tests](../tests/test_journal.py) cover migration, record
deletion and interrupted transactions. These checks cover specific behaviors
and cannot guarantee how every system is configured.

[Report sensitive issues privately](../SECURITY.md). Share invented examples
and leave out personal paths, real files, journals and recovery maps.
