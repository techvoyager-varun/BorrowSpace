<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="SUPPORT.md">Get help</a> &nbsp; · &nbsp; <a href="SECURITY.md">Safety</a> &nbsp; · &nbsp; <a href="CODE_OF_CONDUCT.md">Code of conduct</a>
</p>

# Contributing to Borrow Space

A clearer restore message, a test on a different drive or a reproducible bug
report can help someone get their files back. Start with the task closest to
what you noticed.

[Report a problem](#report-a-problem-or-suggest-a-feature) ·
[Run the app](#start-the-desktop-app) ·
[Find the code](#find-the-relevant-code) ·
[Test transfers](#test-file-transfers) ·
[Virtual drive](#test-the-virtual-drive) ·
[Wireless sharing](#test-wireless-sharing) ·
[Packaging](#check-packaging-changes) ·
[Website](#work-on-the-website) ·
[Pull requests](#send-a-pull-request)

> [!IMPORTANT]
> **If a file is missing or private information was exposed**, keep both
> locations and the recovery records intact. Follow the
> [recovery guide](docs/RECOVERY.md) and [report privately on GitHub](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new).
> Use generated files for tests. Keep your own files and active sessions
> separate from development work.

## Report a problem or suggest a feature

| You want to… | Where to start | What helps |
| :--- | :--- | :--- |
| Get help with a move | [Common problems](SUPPORT.md) or [Discussions](https://github.com/techvoyager-varun/BorrowSpace/discussions) | The screen title, the last action and what you can still see on each drive. |
| Report a reproducible bug | [Search issues](https://github.com/techvoyager-varun/BorrowSpace/issues), then choose [Bug report](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose) | App version, package, OS, filesystems, steps, expected result and what happened. |
| Suggest a feature | Choose [Feature request](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose) | The task, where it gets difficult and what a successful result looks like. |
| Improve a guide | [Installation](docs/INSTALL.md), [virtual drive](docs/VIRTUAL-DRIVE.md), [working copies](docs/USING-FILES.md) or [wireless sharing](docs/WIRELESS.md) | The step you followed, the exact button label and a clearer instruction. |
| Fix a specific problem | [Find the code and tests](#find-the-relevant-code) | A small example that reproduces the problem and passes after the fix. |

**Example report using invented details**

> On Windows 11 with the portable ZIP, I used two generated videos named
> `clip.mp4` in different folders. I moved both to an NTFS spare. In
> **Restore**, I sorted by name, selected the second video and chose
> **Save a copy**. I expected the 8 MB video and received the 3 MB one.
> Both parked files were still present.

For an interruption, say whether the operation was moving, restoring or
saving a separate copy. Share only what you already know. You can leave
out any step that would put the remaining copies at risk.

## Start the desktop app

Use Git, CPython 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
For Ubuntu, check the [Qt libraries](docs/BUILD.md#ubuntu-dependencies).
The commands below also work in PowerShell.

```sh
git clone https://github.com/techvoyager-varun/BorrowSpace.git
cd BorrowSpace
uv sync --frozen --python 3.12
uv run --frozen python -m borrowspace --smoke-test
```

The smoke test runs offscreen with its own temporary journal. It renders
the sample and moves a generated file out and back in one temporary folder.
A successful run exits with status zero.

For the interactive app, run `uv run --frozen python -m borrowspace`.
A normal launch uses the current account's [local journal](docs/INSTALL.md#where-recovery-data-lives).
Use the isolated smoke test or automated tests if the account has an
active session. For interactive development, use a separate account and
disposable data. Starting a resumable transfer, importing a folder or
creating an extra copy can upgrade a
real library to [format 3](docs/INSTALL.md#what-changes-for-an-existing-library),
which 0.4.0 cannot reopen.

**First walkthrough** · Choose **Try a sample**, inspect the six files,
then choose **Simulate move** and **Simulate restore**. The sample needs
no spare drive.

## Find the relevant code

| Task | Start here | Useful tests |
| :--- | :--- | :--- |
| Explain a skipped file or missing drive | [Volume discovery and scanning](src/borrowspace/storage.py) | [File selection](tests/test_storage.py) · [Unix volumes](tests/test_unix_storage.py) |
| Improve how whole files fit across drives | [Planner](src/borrowspace/planner.py) | [Exact fits, limits and repeated sizes](tests/test_planner.py) |
| Change move order, pause or restore | [Engine](src/borrowspace/engine.py) · [File operations](src/borrowspace/transfer.py) | [Groups](tests/test_groups.py) · [Parallel drives](tests/test_parallel_drives.py) · [Recovery](tests/test_recovery.py) |
| Change virtual drive storage | [Catalog](src/borrowspace/pool/store.py) · [Blocks](src/borrowspace/pool/blocks.py) · [Recovery](src/borrowspace/pool/recovery.py) | [Writes and integrity](tests/test_pool_store.py) · [Catalog recovery](tests/test_pool_recovery.py) |
| Check offline access or add a protected copy | [Device availability](src/borrowspace/pool/availability.py) · [Copies](src/borrowspace/pool/mobility.py) · [Rescue](src/borrowspace/pool/rescue.py) | [Access results](tests/test_pool_availability.py) · [Offline reads and rescue](tests/test_mobility.py) |
| Resume an import or download | [Transfer queue](src/borrowspace/pool/jobs.py) · [Folders](src/borrowspace/pool/folders.py) | [Resume](tests/test_pool_jobs.py) · [Folder snapshots](tests/test_pool_folders.py) |
| Return borrowed space or swap files | [Relocation](src/borrowspace/pool/relocate.py) · [Recovery kits](src/borrowspace/pool/checkpoints.py) | [Moves](tests/test_relocate.py) · [Process exits](tests/test_swap_crash.py) |
| Estimate an update or restore part of a session | [Space estimates](src/borrowspace/updates.py) · [Window](src/borrowspace/window.py) | [Update calculator and restore](tests/test_updates.py) |
| Change downloads or mounted access | [HTTPS importer](src/borrowspace/pool/download.py) · [Mount worker](src/borrowspace/pool/mount.py) · [UI](src/borrowspace/pool/dialog.py) | [HTTPS](tests/test_pool_download.py) · [Mounts](tests/test_pool_mount.py) · [UI](tests/test_pool_dialog.py) |
| Built-in Windows and macOS mounts | [System client](src/borrowspace/native_mount.py) · [Mount lifetime](src/borrowspace/native_access.py) · [Local WebDAV](src/borrowspace/wireless/dav.py) · [Library adapter](src/borrowspace/pool/dav_store.py) | [Client](tests/test_native_mount.py) · [Live access](tests/test_native_access.py) · [Server](tests/test_local_dav.py) · [Library](tests/test_dav_store.py) |
| Change saved progress or history | [SQLite journal](src/borrowspace/journal.py) | [Migration and retention](tests/test_journal.py) · [Restart](tests/test_process_recovery.py) |
| Fix a sorted selection or progress display | [Window](src/borrowspace/window.py) · [Tables](src/borrowspace/views.py) · [Widgets](src/borrowspace/widgets.py) | [Working copies](tests/test_access.py) · [Large lists](tests/test_large_ui.py) |
| Test a wireless connection or a media seek | [Peer connection](src/borrowspace/wireless/peer.py) · [On-demand access](src/borrowspace/wireless/access.py) | [Pairing and storage](tests/test_wireless_peer.py) · [Reading ranges](tests/test_wireless_access.py) |
| Open one file in a desktop app | [Chooser and copy](src/borrowspace/open_with.py) · [Viewers](src/borrowspace/viewers.py) · [Read-only mount](src/borrowspace/file_mount.py) · [Windows temporary file](src/borrowspace/windows_file.py) | [Qt actions](tests/test_open_with.py) · [File access](tests/test_file_mount.py) · [Snapshots](tests/test_folder_open.py) · [Windows](tests/test_windows_file.py) · [Browser selection](tests/test_browser_viewers.py) |
| Dashboard and storage rules | [Overview](src/borrowspace/pool/overview.py) · [Balance](src/borrowspace/pool/balance.py) · [Replacement](src/borrowspace/pool/replacement.py) | [Dashboard](tests/test_pool_dialog.py) · [Data safety](tests/test_balance.py) · [Controls](tests/test_balance_ui.py) |
| Nested mounted folders | [Directory operations](src/borrowspace/pool/tree.py) · [Startup](src/borrowspace/pool/mount_preferences.py) | [Trees and recovery](tests/test_pool_tree.py) · [Driver](tests/test_pool_mount.py) |
| Discovery and background sharing | [Discovery](src/borrowspace/wireless/nearby.py) · [Tray](src/borrowspace/wireless/background.py) | [Handoff](tests/test_nearby.py) · [Shutdown](tests/test_sharing_ui.py) |
| Check or install app updates | [Verifier](src/borrowspace/release_check.py) · [Installer](src/borrowspace/update_install.py) · [Controls](src/borrowspace/app_updates.py) | [Signed test fixtures and native swap](tests/test_app_updates.py) |
| Change pairing or automatic reconnect | [Pairing](src/borrowspace/wireless/trust.py) · [Reconnect](src/borrowspace/wireless/reconnect.py) | [Trusted hosts](tests/test_trusted_hosts.py) · [Unlock and retry](tests/test_reconnect.py) |
| Check a guide or a release link | [README](README.md) · [Installation](docs/INSTALL.md) · [Build](docs/BUILD.md) | [Document links and filenames](tests/test_documentation.py) |

For the example report above, start with the existing sorted-selection test.
It runs the Qt window with generated files and simulates the destination
picker. It checks both saving and cancelling.

```sh
uv run --frozen pytest -q tests/test_access.py::test_save_from_sorted_table
```

## Test file transfers

Use temporary folders and a separate journal. The
[session tests](tests/test_sessions.py) show how to give real files simulated
volume identities. This lets most tests run on a single drive.

### Check the interruption points

Read [how a file moves](docs/HOW-IT-WORKS.md) before changing the transfer
order. The destination must be flushed, published and verified before the
original can be removed. The journal records the staged checksums before
publication.

| Situation | What to check |
| :--- | :--- |
| One file fails while others finish | A complete copy of every file remains. The journal reflects each outcome. |
| The process exits before the status update | A fresh process can finish the move or restore using saved checksums. Unrelated files survive. |
| A new file occupies the original path | Restore leaves both versions intact and identifies the conflict. |
| Someone edits a working copy | The parked bytes and recovery map stay unchanged. Restore returns the original contents. |

```sh
uv run --frozen pytest -q tests/test_groups.py tests/test_recovery.py tests/test_process_recovery.py
```

The process tests stop only their own child interpreter. They exercise
recovery with the drives still powered. They cannot reproduce hardware
failure or a power cut.

### Test the virtual drive

Use a disposable catalog and generated files. The [virtual drive
guide](docs/VIRTUAL-DRIVE.md) explains the storage limits and ways to
add files. The [design notes](docs/HOW-IT-WORKS.md#virtual-drive)
describe when each revision becomes visible.

```sh
uv run --frozen pytest -q -rs -k "pool or mobility or relocate or swap_crash"
```

| If you change… | Check |
| --- | --- |
| Placement or file reads | Use unequal limits. Read across a 1 MiB boundary and check that disconnecting a drive stops access to affected files. |
| Publishing and cleanup | Interrupt an edit before and after the catalog commit. Reopen the app and check that the previous or new revision is intact. |
| Direct downloads | Use the local HTTPS fixtures. Check that a truncated body or cancellation leaves no published file. Keep private URLs and query strings out of logs. |
| [Resumable jobs](docs/TRANSFERS.md) | Pause partway through a batch. Reopen the catalog, add a destination and resume one selection. Check that changed sources are rejected and unrelated jobs stay queued. |
| [Offline access](docs/STORAGE-TOOLS.md#check-which-files-will-open) | Choose a device subset, prepare missing parts and verify without the host. Confirm a failed retest invalidates prior success. |
| [Folder snapshots](docs/FOLDERS.md) | Include empty folders and duplicate basenames in different subfolders. Compare paths and bytes after a resumed import and selective export. |
| [Swap or return](docs/STORAGE-TOOLS.md#return-space) | Verify both files across a restart. Test a failed kit save and ensure cleanup keeps the prior blocks until the new kit is available. |
| Catalog backups | Recover into a fresh empty library. Test a wrong password, missing drive and changed block. Verify that failed recovery leaves the library empty. |
| A writable mount | Check the [native mount test](docs/BUILD.md#test-the-virtual-drive). Close active files before unmounting. Report the platform and mount method. Keep the local WebDAV address private. |

### Test Open with

```sh
uv run --frozen pytest -q -rs tests/test_open_with.py tests/test_file_mount.py tests/test_windows_file.py tests/test_folder_open.py tests/test_browser_viewers.py tests/test_viewers_windows.py tests/test_viewers_unix.py
```

Check [platform setup and native test coverage](docs/BUILD.md#test-the-virtual-drive)
when a test skips. Use disposable files in **Virtual drive** and **Wireless**.
Report the platform, viewer, access method and any skipped live tests.
Borrow Space prefers an existing compatible driver. On a supported
desktop the app is the only download needed for normal use.

- Try a browser and a player marked **Direct stream**. Check that a default
  browser alone cannot silently receive a link. Save a viewer for a file
  type, restart and try double-clicking. Cancel a choice and check the selection.
- Open a ZIP using a read-only path. On Windows, test the built-in Cloud
  Files path on a local NTFS drive. Check cache growth while reading.
  Keep the file busy, close the viewer and retry cleanup. Confirm that
  ending access stops new reads.
- Compare **Open as folder** with **Open with…** using the same file.
  Confirm that the file is read-only. With Windows WebClient or macOS
  WebDAV, check [cache and privacy warnings](docs/PRIVACY.md#local-mounts).
  Keep mount addresses out of logs. On Ubuntu, check `fusermount3` and
  access to `/dev/fuse`.
- In a folder snapshot, open one of two files with the same name under
  different folders. Check the first and last bytes and the filename
  received by the viewer. Leave the other file untouched.
- For [Save and open…](docs/USING-FILES.md#save-and-open), cancel the folder
  picker and check that no copy appears. Save to an empty private folder,
  compare the bytes and verify that editing the copy leaves the source intact.

### Test wireless sharing

**Split files.** Use [Virtual drive on the borrower](docs/WIRELESS-DRIVE.md)
and **Wireless → Share space** on the host. Add both a local folder and
the paired computer. Set an unequal limit on each side. Try a seek across
the split, stop sharing and check an unrelated local file. Reconnect with
a fresh invitation from the same folder and verify the exported bytes.

```sh
uv run --frozen pytest -q tests/test_pool_peer.py tests/test_pool_wireless.py tests/test_pool_dialog.py tests/test_pool_relay.py tests/test_pool_mount.py
```

For [trusted computers](docs/TRUSTED.md), exercise approval, unlock after
restart, cancellation and host-side revocation. Verify that a request for
space changes the limit and leaves all files in place until the borrower
accepts a move.

```sh
uv run --frozen pytest -q tests/test_trusted_hosts.py tests/test_trusted_dialog.py tests/test_reconnect.py
```

Capture the access method, file size and how much storage each location
used. Label loopback, virtual adapters and physical networks separately.
The [offline and wireless measurements](docs/PERFORMANCE.md#offline-access-and-resume-in-050)
give an example of reporting a test without sharing device details.

**Whole files.** Use the separate **Wireless** library on both computers.

[Wireless sharing](docs/WIRELESS.md) is optional. Local moves and restores
work offline by default. For sharing changes, use generated files and
devices you control on a trusted local network.

1. Start with sharing off. Check that the sample and a local round trip
   still work without a network connection.
2. Open **Wireless** on both computers. Use **Share space** on the host,
   connect the borrower and store one generated file. Keep the local copy.
   Use **Read** to check on-demand access over TLS.
3. Stop sharing during a read. Check what both computers report, try a
   new read and compare the original bytes afterward.

```sh
uv run --frozen pytest -q tests/test_wireless_peer.py tests/test_wireless_access.py
```

The [desktop privacy tests](tests/test_privacy.py) cover the default local
workflow. When reporting a manual check, say which devices you used and
whether you tested on one computer or across a real LAN. Omit addresses,
invitations, keys, backup files and private links.

### Try separate volumes

The optional [three-volume test](tests/test_sessions.py) creates disposable
subfolders in three existing, writable locations. Set `BORROWSPACE_TEST_VOLUMES`
to the three paths separated by `;` on Windows or `:` on macOS and Linux.
Leave it unset for normal runs.

```sh
uv run --frozen pytest -q tests/test_sessions.py::test_temporary_volumes tests/test_pool_store.py::test_real_multi_volume_pool
```

Use [compatible volumes](docs/INSTALL.md#choose-compatible-drives) with
independent free space. For speed comparisons, use the
[two-volume benchmark](docs/PERFORMANCE.md#reproduce-the-test) and keep
the workload, drives and filesystem the same. Report the file count, byte
total and before-and-after times. Mention any difference in the setup.

## Check packaging changes

The [desktop workflow](.github/workflows/ci.yml) builds four downloads.
It extracts the three archives and starts each app with offscreen and
native Qt. The [build guide](docs/BUILD.md) covers local builds.

| Download | What CI checks |
| :--- | :--- |
| Windows x64 Setup | Installs and reinstalls for the runner account, checks the Start shortcut and version, launches the app, then checks uninstall and retention of a test file in app data. |
| Windows x64 portable ZIP | Compares each extracted file with its installed counterpart by SHA-256. See [live mount checks](docs/BUILD.md#test-the-virtual-drive) for separate coverage. |
| macOS universal ZIP | Runs the same archive on Intel and Apple silicon. Checks both architectures, the signature, Cocoa and wireless transfers. Both runners also test 1,024 files on APFS. |
| Ubuntu 24.04 x64 TAR.GZ | Uses Xvfb for X11, tests a writable FUSE 3 mount and moves 1,024 files out and back on a temporary ext4 volume. |

The [installer test](packaging/test_setup.ps1) runs only on disposable
GitHub-hosted Windows runners. The [Windows build](packaging/build.py)
accepts `--windows-setup` to produce Setup alongside the ZIP. For changes to
filenames or release checks, see the [assembler](packaging/assemble.py)
and its [tests](tests/test_assemble.py).

Reports from physical USB drives and two computers on home Wi-Fi help
cover gaps in CI. Include the package and filesystem you tried and any
launch restriction you saw. Keep system protections enabled.

## Work on the website

Use Node 24 and Chrome. From the repository root, start the preview with
the following commands.

```sh
cd site
npm ci
npm run dev
```

Stop the preview and run `npm run build` followed by `npm test` in `site/`.

- [Browser tests](site/tests/landing.mjs) cover the demo, reduced motion,
  fallback view, walkthroughs and four download links. They also check that
  **Check my download** makes no network request after the page loads.
- [Release tests](site/tests/verify-release.mjs) use generated files. They
  check that missing packages, changed bytes or malformed checksums leave
  the built page untouched.

Before deployment, the [website workflow](.github/workflows/pages.yml)
downloads the four packages and `SHA256SUMS.txt` for the site version. The
[verification script](site/scripts/verify-release.mjs) compares the manifest
with the package hashes. Only a match adds those hashes to the built page
for [local verification](site/src/verify.js). A checksum alone cannot
establish who published a file.

## Send a pull request

1. Create a branch for one change. Link a related issue if there is one.
   For a larger proposal, describing the user task and recovery behavior
   in an issue can help others review the approach early.
2. Follow the existing style. Python uses [Ruff](pyproject.toml). In guides,
   use the exact interface labels and invented examples. The
   [walkthrough guide](docs/BUILD.md#recreate-the-walkthrough) uses the sample
   to record the desktop without personal files.
3. Include a regression test for a fix. For changes to move order, journal
   records or recovery, explain what survives a stop and update the
   [recovery guide](docs/RECOVERY.md).
4. Use a short Conventional Commit message such as
   `fix(restore): keep both files when the original name is taken`. Open the
   pull request against `main` and fill in the [template](.github/pull_request_template.md).
   Mention checks you skipped and any platforms you could not try.

<details>
<summary><strong>Desktop checks from the repository root</strong></summary>

```sh
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q -rs
uv run --frozen python -m borrowspace --smoke-test
```

For a documentation change, `uv run --frozen pytest -q tests/test_documentation.py`
checks Markdown links, headings and release filenames.

</details>

[MIT license](LICENSE) · [Code of conduct](CODE_OF_CONDUCT.md) ·
[Private reports](SECURITY.md) · [Back to the top](#contributing-to-borrow-space)
