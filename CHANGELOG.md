<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="https://github.com/techvoyager-varun/BorrowSpace/releases">Releases</a>
</p>

# Changelog

[Get the latest release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest) · [Upgrade on Windows](docs/INSTALL.md#upgrade) · [Benchmarks](docs/PERFORMANCE.md)

## [0.1.2](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.2) · 29 December 2026

**Faster transfers for folders full of small files.** Moving and restoring
2,048 files took 70.4 seconds in a paired Windows test, down from 250.8 seconds
in 0.1.1. [See the measurements and limitations](docs/PERFORMANCE.md).

### Changed

- Move up to eight small files together and share durable journal writes.
  Each copy is still flushed and verified before the source is removed.
- Reduce repeated path processing while keeping drive and file checks current.
- Keep the desktop progress display responsive and reduce work when sorting,
  filtering or selecting large lists.

### Fixed

- Find valid plans that could be missed when many files have the same size.
- Skip empty files during a scan. They cannot free any file contents.
- Preserve saved checksums when a pause coincides with a journal update.
- Show **Resume to verify** when a saved status cannot confirm a file's
  location. Keep progress from moving backward after a late file error.

### Added

- A [14-second walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#demo), a
  [Windows install guide](docs/INSTALL.md) and [help for common problems](SUPPORT.md).
- A configurable benchmark that reopens the journal and independently checks
  paths, sizes and SHA-256 hashes on the spare and after restore.

**Upgrading** keeps active sessions and their original recovery maps.
Close the old app, extract the new ZIP to a fresh folder and use the same
Windows account. Keep the journal and spare drives intact.

[Compare 0.1.1 → 0.1.2](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.1.1...v0.1.2)

---

## [0.1.1](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.1) · 29 December 2026

**Less personal information in completed history and new recovery maps.**

- Retain the start time, total bytes and file count of up to 20 completed
  sessions. Convert older completed records to summaries on first launch.
- Write relative paths to new recovery maps. Keep the source folder and
  volume ID on the original computer.
- Reject remote drag-and-drop URLs before checking local files.
- Reuse a journal connection during transfers and reduce repeated drive queries.
- Add a two-volume benchmark, build the app icon with Qt and reduce the
  website's initial download. Respect reduced motion and data saving.

After history migration, use 0.1.1 or later with that journal.

[Compare 0.1.0 → 0.1.1](https://github.com/techvoyager-varun/BorrowSpace/compare/v0.1.0...v0.1.1)

---

## [0.1.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.0) · 29 December 2026

**First portable Windows x64 release.**

- Preview a plan across multiple local volumes, exclude files and recalculate.
- Verify each copy before removing the original. Pause, resume or undo a move.
- Reopen the active session and restore files to their original locations.
- Recover files manually with the map on each spare drive.
- Try a simulated 24 GB move in the desktop app or on the website.
