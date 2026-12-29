<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/"><img src="docs/images/header.png" alt="BorrowSpace — Make room for an update. Get your files back." width="100%"></a>
</p>

<p align="center">
  <a href="https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-windows-x64.zip"><strong>Download for Windows x64 ↓</strong></a> &nbsp; · &nbsp;
  <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp;
  <a href="https://techvoyager-varun.github.io/BorrowSpace/">Try it in 3D</a> &nbsp; · &nbsp;
  <a href="docs/RECOVERY.md">Recover files</a> &nbsp; · &nbsp;
  <a href="CONTRIBUTING.md">Contribute</a>
</p>
<p align="center">
  <a href="https://github.com/techvoyager-varun/BorrowSpace/actions/workflows/ci.yml"><img src="https://github.com/techvoyager-varun/BorrowSpace/actions/workflows/ci.yml/badge.svg?branch=main" alt="Desktop test and packaging status"></a>
  &nbsp; <a href="https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.1.2">v0.1.2</a> &nbsp; · &nbsp; Portable ZIP &nbsp; · &nbsp; <a href="LICENSE">MIT license</a>
</p>

**BorrowSpace temporarily moves files to spare drives and puts them back in their original folders.**
Choose how much room you need, review every proposed move and restore the files
when the update is finished. The desktop app works offline, with no account,
uploads or telemetry.

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#demo"><img src="docs/images/walkthrough.gif" width="760" alt="BorrowSpace sample showing a plan for six files, a simulated move to two drives and a restore"></a>
  <br>
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#demo"><strong>Watch with playback controls</strong></a> &nbsp; · &nbsp; 14 seconds &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/demo.mp4">MP4</a>
</p>

## An update needs 30 GB. You have 6 GB free.

Enter **24 GB** in BorrowSpace. Two spare drives with 12 GB of usable space
each can hold the six files in the sample. Each file stays in one piece.

| Drive | Files in one possible plan | Space |
| :--- | :--- | ---: |
| Spare A | City walk (7 GB), Exhibition (3 GB), Take 01 (2 GB) | 12 GB |
| Spare B | Interview (6 GB), Field notes (4 GB), Take 02 (2 GB) | 12 GB |
| **Main drive** | **6 GB already free + 24 GB moved** | **30 GB free** |

Try it without connecting a drive. Open **Try a sample → Simulate move → Simulate restore**.
The sample uses invented files. [See the sample plan](docs/images/sample-move.png).

## Start on Windows

1. **[Download the ZIP](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.1.2/BorrowSpace-0.1.2-windows-x64.zip)** and [verify its checksum](docs/INSTALL.md#verify-the-download).
   Extract the entire folder and open `BorrowSpace.exe`. The Windows x64 build is unsigned.
2. **Preview moves.** Choose a local folder, enter the additional space you
   need and select trusted spare drives. Exclude anything you want to keep in place.
3. **Move and restore.** Approve the plan. After the update, make sure the
   original drive has room again. Open **Restore → Restore files**.

> [!IMPORTANT]
> **Keep a separate backup.** BorrowSpace removes each source file after
> verifying its copy. The spare drive may then hold your only working copy.
> Files and recovery maps are readable by anyone with access to that drive.

If a transfer stops, **keep every copy and reconnect the original drives**.
Follow the [recovery guide](docs/RECOVERY.md) before renaming or deleting anything.

## What happens to your files?

- **Before the move** you see the proposed files and destinations. The planner
  leaves 64 MiB free per spare. A file must fit on one drive.
- **During the move** the app flushes each copy, saves its SHA-256 checksum in
  a local journal and reads the destination back before removing the source.
  Up to eight small files can move together. [See the benchmarks](docs/PERFORMANCE.md).
- **After restore** the app removes completed file records. History keeps at
  most 20 summaries, which you can clear. [See what stays on disk](docs/PRIVACY.md).

Use ordinary, backed-up files such as exported videos. Avoid synced folders,
installed programs, databases and anything other apps are changing. Permissions
and other metadata can change. See [safety and limits](SECURITY.md).

## Guides and support

| I want to… | Start here |
| :--- | :--- |
| Install or update the desktop app | [Windows guide](docs/INSTALL.md) · [Release notes](CHANGELOG.md) |
| Resume, undo or recover without the app | [Recovery guide](docs/RECOVERY.md) · [Common problems](SUPPORT.md) |
| Understand the transfer process | [How it works](docs/HOW-IT-WORKS.md) · [Privacy](docs/PRIVACY.md) |
| Ask a question or report a problem | [Discussions](https://github.com/techvoyager-varun/BorrowSpace/discussions) · [Issues](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose) · [Private reporting](SECURITY.md) |

## Run from source

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). Linux and macOS are
experimental source builds. The downloadable app targets Windows x64.

```sh
git clone https://github.com/techvoyager-varun/BorrowSpace.git
cd BorrowSpace
uv sync --frozen --python 3.12
uv run --frozen python -m borrowspace
```

[Build the Windows package](docs/BUILD.md) · [Run tests and contribute](CONTRIBUTING.md) · [Website source](site)

BorrowSpace is [MIT licensed](LICENSE). The Windows package includes
[third-party licenses and notices](packaging/THIRD-PARTY-NOTICES.txt).
