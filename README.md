<p align="center">
  <img src="src/borrowspace/assets/icon.png" alt="" width="88">
</p>
<h1 align="center">BorrowSpace</h1>
<p align="center"><strong>Make room for an update. Bring your files back when you're done.</strong></p>
<p align="center">
  <a href="https://github.com/techvoyager-varun/BorrowSpace/releases/latest/download/BorrowSpace-0.1.0-windows-x64.zip"><strong>Download for Windows x64</strong></a> ·
  <a href="https://techvoyager-varun.github.io/BorrowSpace/">Try the 3D demo</a> ·
  <a href="https://github.com/techvoyager-varun/BorrowSpace/releases/latest">Release notes</a> ·
  <a href="docs/RECOVERY.md">Recovery guide</a> ·
  <a href="docs/BUILD.md">Build from source</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

Your laptop has **6 GB free**. An update needs **30 GB**. You have two spare
drives with 12 GB of usable space each. BorrowSpace can plan which files fit
where, move the ones you approve, and remember where they belong.

![The Windows app planning a 24 GB move across two example drives](docs/images/make-space.png)

## Try it without moving a file

Open BorrowSpace and choose **Try a sample**. The six example files are
simulated. Filter the list, choose **Simulate move**, then **Simulate restore**.
You can try this without connecting another drive.

<details>
<summary>See the sample plan</summary>

![Six example files distributed across two spare drives](docs/images/sample-move.png)

</details>

## Make space on Windows

**Use replaceable files that you have backed up separately.** BorrowSpace
removes the original after verifying its copy. If the spare drive fails, your
separate backup may be the only way to recover the file.

1. Extract the entire [Windows x64 ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.0/BorrowSpace-0.1.0-windows-x64.zip) and open `BorrowSpace.exe`. Keep the
   `_internal` folder beside it. The first build is unsigned, so Windows may
   show a warning. The [build guide](docs/BUILD.md) includes checksum instructions.
2. Drop a local folder into **Make space**. Enter the **additional** GB you
   need. Close any programs using those files.
3. Choose one or more trusted spare volumes. **Preview moves** shows every
   proposed file and destination. Exclude rows to recalculate the plan.
4. Approve the list to start. Leave your drives connected while the app
   copies and verifies each file. **Pause** lets you stop and resume.
5. Once the original drive has enough room again, open **Restore** and choose
   **Restore files**. Check the returned files before reusing the spare drives.

If a transfer stops or a different file occupies an original path, keep both
locations intact and follow the [recovery guide](docs/RECOVERY.md).

## What stays on your drives

- **Whole files.** Each file has to fit on one drive. The planner reserves
  64 MiB per spare volume. It can overshoot the goal or miss a possible fit
  on a complex set of files. Actual free space can vary.
- **Verified copies.** BorrowSpace writes a temporary file, flushes it, and
  reads the destination back to compare SHA-256 digests before releasing the
  source. It checks for changed volumes and refuses to overwrite a different file.
- **A local record.** SQLite tracks one active session under
  `%LOCALAPPDATA%\BorrowSpace`. Each spare drive holds ordinary files and a
  readable `RESTORE.json` map of planned paths. Keep the drives private.
  There are no accounts, cloud uploads or telemetry.

### Limits in 0.1

The portable build targets Windows x64. Use ordinary local personal files on
trusted drives. Leave synced folders, installed programs, system folders and
live databases alone. The scanner skips many special files, including links
and files with alternate data streams. It cannot identify every sync provider.
Permissions and other metadata can change. The app does not encrypt the moved
files. Linux and macOS are experimental source builds.

## Development

Use Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/techvoyager-varun/BorrowSpace.git
cd BorrowSpace
uv sync --frozen
uv run --frozen python -m borrowspace
uv run --frozen pytest -q
```

The [planner](src/borrowspace/planner.py) works with byte counts.
The [engine](src/borrowspace/engine.py) coordinates the
[journal](src/borrowspace/journal.py) and [file transfers](src/borrowspace/transfer.py).
The [desktop UI](src/borrowspace/window.py) uses Qt for Python.
For the Three.js demo, run `npm ci` and `npm run dev` in [site](site).

See [CONTRIBUTING.md](CONTRIBUTING.md) for the test workflow and
[SECURITY.md](SECURITY.md) for private bug reports. BorrowSpace is
[MIT licensed](LICENSE). The desktop package includes
[third-party notices](packaging/THIRD-PARTY-NOTICES.txt).
