# Changelog

## 0.1.1 · 2026-12-29

### Privacy

- Retain only the start time, total bytes and file count of the last 20 completed sessions.
- Convert old completed history on first open. Preserve each active session and its map format.
- Write new recovery maps with relative paths. Keep the original folder and volume ID off the map.
- Reject nonlocal drag-and-drop URLs before probing the filesystem.

### Performance and reliability

- Reuse a journal connection within a transfer and retain a durable commit per checkpoint.
- Reduce repeated drive queries and avoid reading every entry just to update the navigation.
- Add a [two-volume benchmark](docs/PERFORMANCE.md) with results for small and large files.
- Replace the build-only icon conversion dependency with Qt.
- Reduce the website's initial download and skip 3D work when motion is reduced or data saving is active.

**Upgrade** by closing BorrowSpace and extracting the new release into a fresh
folder. Use the same Windows account and leave the local journal in place.
After migration, use 0.1.1 or later with that journal.

## 0.1.0 · 2026-12-29

This first release is an unsigned, portable Windows x64 build.

- Distribute whole files across multiple local volumes to make room for an update.
- Preview each destination, exclude files and calculate the plan again.
- Verify each copy before releasing the original. Pause, resume or undo a move.
- Reopen the last active session and restore files to their original locations.
- Recover manually using the readable map stored on each spare drive.
- Explore a simulated 24 GB move in the app or in the Three.js website.

Use ordinary files backed up elsewhere. Read the [recovery guide](docs/RECOVERY.md)
before experimenting. Network transfers, automated map import and encryption are
outside this release.
