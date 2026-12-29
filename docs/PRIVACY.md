# BorrowSpace privacy guide

**Desktop 0.1.1 works offline.** BorrowSpace has no file server, account
system, analytics service, remote model or automatic crash uploader. Scanning,
planning, copying, verification and restoration run on your computer.

## What gets stored

| Location | Contents | Retention |
| --- | --- | --- |
| Local app data | Source and destination paths, volume IDs, file metadata, SHA-256 checksums, progress and error details | While a session is active, including while paused |
| Selected spare drives | Ordinary readable files and a `RESTORE.json` map for each drive | Until restored and cleaned up, subject to the exceptions below |
| History on the computer | Start time, byte total and file count | Up to 20 completed sessions, or until **Clear history** |
| Website | A simulation using fixed example numbers | No files selected or uploaded. Reloading resets the simulation |

### Active sessions

On Windows the journal is in `%LOCALAPPDATA%\BorrowSpace\sessions.sqlite`.
Keep it intact until you have restored your files. **Clear history** leaves
active records alone. Each spare drive contains an ordinary folder named
`BorrowSpace-<session ID>` with numbered subfolders.

- New maps use paths relative to the selected folder. Names and subfolder
  structure remain visible to anyone who can read that drive.
- A session started in 0.1.0 keeps its original map format, including absolute
  paths and the source volume ID. Finish it with the same Windows account.
- A crash or disconnected drive can leave copies, maps or `.partial` files.
  Follow the [recovery steps](RECOVERY.md) before removing anything.

### After restoration

Version 0.1.1 removes file records when the transfer is complete. Opening
0.1.1 also converts completed 0.1.0 records to totals. Only the latest 20
summaries remain. **History → Clear history** removes those summaries.

The journal uses [SQLite secure deletion](https://www.sqlite.org/pragma.html#pragma_secure_delete).
This reduces remnants in the database. It cannot guarantee erasure from an SSD,
a filesystem snapshot, a system backup or a previously copied journal.

## Where you still have control

1. Choose private local volumes. Use drive encryption if someone else could
   get physical access. BorrowSpace does not add file encryption.
2. Avoid shared and synced folders. BorrowSpace skips many common cloud locations
   and offline placeholders. It cannot detect every third-party sync configuration.
3. Keep a separate backup. The operation removes each verified source copy to
   make room. A failing spare drive can still lose the file.
4. Share only invented examples when reporting a problem. Never attach your
   journal, maps, private filenames or screenshots showing personal paths.
   [Report sensitive issues privately](../SECURITY.md).

Windows, the file picker, indexing, antivirus and backup software can maintain
their own records or connect to services independently of BorrowSpace.

## Website and downloads

The public demo is a static site. It loads its own fonts, scripts and images.
It has no upload form, tracking pixel, third-party analytics or app cookies.
The production page uses a [content security policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src)
that disallows script connections. Clicking a GitHub link or downloading a
release contacts GitHub.

[GitHub Pages documents IP logging](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection)
for visits to hosted pages. GitHub also handles downloads, issues and discussions
under its [privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
You can use the extracted desktop app without opening the website.

## Verify the behavior

- [Desktop tests](../tests/test_privacy.py) check the desktop imports, reject remote
  file drops and observe Python socket events during startup, the sample and a
  generated file round trip.
- [Browser tests](../site/tests/landing.mjs) check requests and browser storage
  during the hosted-style simulation, including with reduced motion.
- [Journal tests](../tests/test_journal.py) verify migration, deletion and recovery
  when a transaction is interrupted.

These checks cover specific behaviors. They are not an independent security
audit, an operating-system sandbox or a guarantee about every device.
