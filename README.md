<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/"><img src="docs/images/header.png" width="100%" alt="Borrow Space — Make room for an update. Get your files back."></a>
</p>

<p align="center">
  <strong>Borrow space from a spare drive or a second computer on your Wi-Fi.</strong><br>
  Free and open source for Windows, macOS and Linux. Local moves work offline. No account required.
</p>

<p align="center">
  <a href="#downloads"><strong>Download</strong></a> &nbsp; / &nbsp;
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#demo">Watch the 24-second demo</a> &nbsp; / &nbsp;
  <a href="docs/INSTALL.md">Install</a> &nbsp; / &nbsp;
  <a href="docs/WIRELESS.md">Wireless</a> &nbsp; / &nbsp;
  <a href="docs/VIRTUAL-DRIVE.md">Virtual drive preview</a> &nbsp; / &nbsp;
  <a href="docs/USING-FILES.md">Use a file</a> &nbsp; / &nbsp;
  <a href="docs/RECOVERY.md">Recover files</a>
</p>

## Downloads

**[Download Windows Setup ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64-setup.exe)** &nbsp; · &nbsp; [Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)

Open the EXE, click **Install**, then **Finish** to launch **Borrow Space**.
Choose **Try a sample → Simulate move → Simulate restore** to see how it works
without touching your files. No commands or spare drives needed for the sample.

| Platform | Processor | Download | First launch |
| :--- | :--- | :--- | :--- |
| **Windows** | Intel / AMD 64-bit | [Setup EXE ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64-setup.exe) | [Install for your account](docs/INSTALL.md#windows) |
| Windows portable | Intel / AMD 64-bit | [Portable ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-windows-x64.zip) | [Extract and open](docs/INSTALL.md#windows-portable) |
| **macOS** | Apple silicon / Intel | [Universal ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-macos-universal2.zip) | [Move to Applications](docs/INSTALL.md#macos) |
| **Ubuntu / Linux** | Intel / AMD 64-bit | [Download TAR.GZ ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/BorrowSpace-0.2.0-linux-x64.tar.gz) | [Extract in Files](docs/INSTALL.md#ubuntu) |

[Release 0.2.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.2.0) &nbsp; · &nbsp; [SHA-256 checksums](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.2.0/SHA256SUMS.txt) &nbsp; · &nbsp; [Supported drives](docs/INSTALL.md#choose-compatible-drives) &nbsp; · &nbsp; [Upgrade](docs/INSTALL.md#upgrade)

The published 0.2.0 downloads still use the one-word name `BorrowSpace`.
[Find the app on your computer](docs/INSTALL.md#open-the-app).
Windows and Linux builds are unsigned. The Mac build is ad hoc signed and has no Apple notarization.

## One file on two drives

**Development preview** · [Setup and recovery](docs/VIRTUAL-DRIVE.md) · [Run from source](docs/BUILD.md#run-from-source)

A 20 GB video can fit across a laptop and an external drive with 12 GB
available on each. Add both in **Virtual drive → Storage**, then choose
**Files → Download**. Keep both connected to play or seek through the
video as one file. The published 0.2.0 downloads predate this feature.

![The Files tab shows an example trail log in three parts on two drives](docs/images/virtual-drive.png)

| What you want to do | Choose |
| --- | --- |
| Download straight to the drives | **Download** with a direct, public HTTPS file link |
| Keep the original and import a copy | **Add files** |
| Watch or read without restoring the entire file | **Open in browser** or **Open as folder** |
| Use a compatible app to read and write | **Mount drive** with an [optional filesystem driver](docs/VIRTUAL-DRIVE.md#writable-mounts) |

Keep independent copies of your files and a current **Recovery → Back up
library** file. Losing one drive can make an entire virtual file unreadable.
Wireless storage remains a separate mode.

## Watch Borrow Space in action

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#demo"><img src="docs/images/walkthrough.gif" width="840" alt="Borrow Space moves six sample files across two drives and restores them. A second example opens Trip notes.txt over a wireless connection."></a>
</p>

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#demo"><strong>▶ Play the 24-second video</strong></a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/demo.mp4">Open MP4</a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/">Try the interactive demo</a>
</p>

| Time | What to watch for |
| :--- | :--- |
| **0:00** | [Local drives](#make-room-for-an-update) · Preview a 24 GB move, see where a file went and restore all six sample files. |
| **0:15** | [Wireless](#borrow-space-from-another-computer) · See the pairing screen, select **Trip notes.txt** and read it without restoring it. |

## Borrow space from another computer

**New in 0.2.0** · [Two-computer guide](docs/WIRELESS.md) · [Read a file directly](docs/WIRELESS.md#read-without-restoring) · [Reconnect](docs/WIRELESS.md#reconnect-or-change-computers)

Your laptop is full, but your desktop has space. Open **Wireless** on both
computers and keep them awake on your trusted private network.

| Step | Computer with space | Computer that needs space |
| :--- | :--- | :--- |
| **1 · Share** | Choose your Wi-Fi adapter and storage limit. Click **Share space** and select a private folder. | Open **Wireless** and find **This computer needs space**. |
| **2 · Connect** | Send the single-use invitation privately. | Paste the invitation and click **Connect** within 10 minutes. |
| **3 · Try a file** | Keep the app open and the folder connected. | Choose **Store files**. Select a stored file and click **Read** to open it on demand. |

<details>
<summary><strong>See the wireless connection screen</strong></summary>

![Share space from one computer and connect from another](docs/images/wireless.png)

</details>

**Freeing space is a separate step.** Keep a backup of your files, choose
**Back up keys** and keep the password safe. Select **Free space** to check
each remote copy against its original before removing that original.

The host stores encrypted data under random names. The borrowing computer
holds the keys. Read text and bytes in the app, open supported media in a
browser or [mount one file read-only](docs/WIRELESS.md#open-as-folder) with
optional software. Other apps can cache or download the entire file.

## Make room for an update

Your laptop has **6 GB free**. An update needs **30 GB**. Enter **24 GB** in
Borrow Space and choose two drives with 12 GB of usable space each.

![Example showing 6 GB free, 12 GB moved to each spare drive and 30 GB free afterward](docs/images/space-plan.svg)

| Step | What you do | What to check |
| :--- | :--- | :--- |
| **Plan** | Choose a folder and select **Preview moves**. | Each file fits on one drive. |
| **Move** | Exclude files you need, then approve the list. | Wait for **Files on spare drives**. |
| **Restore** | Finish the update and select **Restore files**. | Check the files before reusing the drives. |

**Keep a separate backup.** Borrow Space removes each original after verifying
the copy. Anyone who can read the spare drive can read its files.

## Use one file before restoring everything

Choose **Restore → select one file → Save a copy**. Pick a private folder
and open the verified copy in your usual app. Your edits stay separate.

<details>
<summary><strong>See where to find “Save a copy”</strong></summary>

![Select a PDF on a spare drive and save a separate verified copy](docs/images/working-copy.png)

</details>

| If you need to… | Follow this guide |
| :--- | :--- |
| Find a file when your folder spans several drives | [Read the map on each drive](docs/USING-FILES.md#read-the-map-on-each-drive) |
| Use a document, photo or project on another computer | [Copy by USB or Wi-Fi](docs/USING-FILES.md#copy-it-to-another-computer) |
| Watch a video or use a game save | [Movies](docs/USING-FILES.md#watch-a-movie) · [Games and saved progress](docs/USING-FILES.md#games-and-saved-progress) |
| Resume an interrupted transfer | [Resume or undo](docs/RECOVERY.md#resume-or-undo-a-transfer) · [Manual recovery](docs/RECOVERY.md#manual-recovery) |

## How local drive moves are protected

- **Local transfers.** No uploads, accounts or app telemetry. Local spares contain readable files.
- **Verified copies.** Every move includes a flush and a SHA-256 read-back.
- **Recovery.** A local journal tracks progress. Each drive carries its own readable map.

Use trusted, private drives. Keep synced folders, installed games, applications
and live databases out of the move.

[How it works](docs/HOW-IT-WORKS.md) &nbsp; · &nbsp; [Privacy](docs/PRIVACY.md) &nbsp; · &nbsp; [Safety and limits](SECURITY.md) &nbsp; · &nbsp; [2,048-file benchmark](docs/PERFORMANCE.md)

## Build and contribute

<details>
<summary><strong>Run from source with Python 3.12 and uv</strong></summary>

```sh
git clone https://github.com/techvoyager-varun/BorrowSpace.git
cd BorrowSpace
uv sync --frozen --python 3.12
uv run --frozen python -m borrowspace
```

</details>

[Build instructions](docs/BUILD.md) &nbsp; · &nbsp; [Contributing](CONTRIBUTING.md) &nbsp; · &nbsp; [Get help](SUPPORT.md) &nbsp; · &nbsp; [Private reports](SECURITY.md#report-a-problem-privately)

---

<p align="center">
  <a href="https://github.com/techvoyager-varun/BorrowSpace/actions/workflows/ci.yml"><img src="https://github.com/techvoyager-varun/BorrowSpace/actions/workflows/ci.yml/badge.svg?branch=main" alt="Desktop build and test status"></a>
  &nbsp; <a href="LICENSE">MIT license</a> &nbsp; · &nbsp; <a href="packaging/THIRD-PARTY-NOTICES.txt">Third-party notices</a> &nbsp; · &nbsp; <a href="CHANGELOG.md">Changelog</a>
</p>
