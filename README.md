<p align="center">
  <img src="src/borrowspace/assets/icon.png" alt="" width="88">
</p>
<h1 align="center">BorrowSpace</h1>
<p align="center"><strong>Make room for an update. Bring your files back when you're done.</strong></p>
<p align="center">
  <a href="https://github.com/techvoyager-varun/BorrowSpace/releases/latest"><strong>Download for Windows x64</strong></a> ·
  <a href="https://techvoyager-varun.github.io/BorrowSpace/">Try the 3D demo</a> ·
  <a href="docs/PRIVACY.md">Privacy</a> ·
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

1. Extract the entire [Windows x64 ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/latest) and open `BorrowSpace.exe`. Keep the
   `_internal` folder beside it. The portable build is unsigned, so Windows may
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

## How it works

| Step | What BorrowSpace does |
| --- | --- |
| Plan | Places whole files on separate volumes. Reserves 64 MiB per destination. A complex plan can overshoot the goal or miss a possible fit. |
| Verify | Flushes each copy and reads it back to compare SHA-256 digests. Checks drive identity and stops on a conflicting file. |
| Recover | Tracks one active session in `%LOCALAPPDATA%\BorrowSpace`. Each spare drive holds readable files and a `RESTORE.json` map. |
| Finish | Removes completed file records. Keeps at most 20 summaries with a date, byte total and file count. |

**No account, server uploads or app telemetry.** The [privacy guide](docs/PRIVACY.md)
covers local records, old sessions, spare drives and website hosting.

### Before you choose a folder

- Use trusted private drives. Files and recovery maps are unencrypted.
- Leave synced folders, installed programs, system folders and live databases alone.
  The scanner skips many special files, including links and alternate streams,
  but cannot identify every sync provider. Permissions and other metadata can change.
- Prefer a few large files. Each file needs a separate verification and recovery
  record. See the [benchmark results](docs/PERFORMANCE.md).
- The downloadable app targets Windows x64. Linux and macOS are experimental source builds.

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

See [the contribution guide](CONTRIBUTING.md) for tests, [Discussions](https://github.com/techvoyager-varun/BorrowSpace/discussions)
for ideas and [SECURITY.md](SECURITY.md) for private reports. BorrowSpace is
[MIT licensed](LICENSE). The desktop package includes
[third-party notices](packaging/THIRD-PARTY-NOTICES.txt).
