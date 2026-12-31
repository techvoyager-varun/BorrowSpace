<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/"><img src="docs/images/header.png" width="100%" alt="Borrow Space — Make room for an update. Get your files back."></a>
</p>

<p align="center">
  <strong>Store one file across your laptop, USB drives and computers on your Wi-Fi.</strong><br>
  Free and open source for Windows, macOS and Linux. Local moves work offline. No account required.
</p>

<p align="center">
  <a href="#downloads"><strong>Download</strong></a> &nbsp; / &nbsp;
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo">Watch the wireless demo</a> &nbsp; / &nbsp;
  <a href="docs/INSTALL.md">Install</a> &nbsp; / &nbsp;
  <a href="docs/WIRELESS-DRIVE.md">Split a file</a> &nbsp; / &nbsp;
  <a href="docs/VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; / &nbsp;
  <a href="docs/USING-FILES.md">Use a file</a> &nbsp; / &nbsp;
  <a href="docs/RECOVERY.md">Recover files</a>
</p>

## Downloads

**[Download Windows Setup ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/BorrowSpace-0.4.0-windows-x64-setup.exe)** &nbsp; · &nbsp; [Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)

Open the EXE, click **Install**, then **Finish** to launch **Borrow Space**.
Choose **Try a sample → Simulate move → Simulate restore** to see how it works
without touching your files. No commands or spare drives needed for the sample.

| Platform | Processor | Download | First launch |
| :--- | :--- | :--- | :--- |
| **Windows** | Intel / AMD 64-bit | [Setup EXE ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/BorrowSpace-0.4.0-windows-x64-setup.exe) | [Install for your account](docs/INSTALL.md#windows) |
| Windows portable | Intel / AMD 64-bit | [Portable ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/BorrowSpace-0.4.0-windows-x64.zip) | [Extract and open](docs/INSTALL.md#windows-portable) |
| **macOS** | Apple silicon / Intel | [Universal ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/BorrowSpace-0.4.0-macos-universal2.zip) | [Move to Applications](docs/INSTALL.md#macos) |
| **Ubuntu 24.04 / Linux** | Intel / AMD 64-bit | [Download TAR.GZ ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/BorrowSpace-0.4.0-linux-x64.tar.gz) | [Extract in Files](docs/INSTALL.md#ubuntu) |

[Release 0.4.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.4.0) &nbsp; · &nbsp; [SHA-256 checksums](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.4.0/SHA256SUMS.txt) &nbsp; · &nbsp; [Supported drives](docs/INSTALL.md#choose-compatible-drives) &nbsp; · &nbsp; [Upgrade](docs/INSTALL.md#upgrade)

Search for **Borrow Space** after installation.
[Find the app on your computer](docs/INSTALL.md#open-the-app).
Windows and Linux builds are unsigned. The Mac build is ad hoc signed and has no Apple notarization.

## One file across computers

**New in 0.4.0** · [Set up both computers](docs/WIRELESS-DRIVE.md) · [Reconnect](docs/WIRELESS-DRIVE.md#reconnect-a-computer) · [Recover your library](docs/WIRELESS-DRIVE.md#recover-a-library)

You want to download a 20 GB video. Your laptop can spare 5 GB and a
desktop on your Wi-Fi has the rest. **Virtual drive** stores encrypted
parts on both computers. You open one file on the laptop and can jump
to a scene without copying the whole video back.

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo"><img src="docs/images/wireless-drive.gif" width="840" alt="Two computers share a 20 GB video. The laptop adds the second computer, downloads the file and opens it in a browser."></a>
</p>

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo"><strong>Watch the 37-second simulated walkthrough</strong></a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/wireless-drive.mp4">Open MP4</a> &nbsp; · &nbsp; <a href="docs/images/wireless-drive.png">View Storage</a>
</p>

### Try it over Wi-Fi

Install **0.4.0 on both computers** and use a trusted private network.
Keep both computers awake. Start with a small, backed-up file.

| Step | Where | What to do |
| :--- | :--- | :--- |
| 1 | Desktop | Open **Wireless**. Choose the network adapter, set a **16 GB** limit and select **Share space**. Pick a private folder. |
| 2 | Laptop | Open **Virtual drive → Storage**. Set **5 GB**, choose **Add folder** and select a local folder. |
| 3 | Laptop | Change the limit to **16 GB**, choose **Add computer** and enter the desktop’s single-use invitation privately. Compare the **Storage ID** on both screens. |
| 4 | Laptop | In **Files**, choose **Add files** for an existing file or **Download** for a direct public HTTPS file link. |
| 5 | Laptop | Select the completed file, choose **Verify**, then **Open in browser** for a supported video or PDF. |

**Why 16 GB?** A 20 GB file uses about 5 GB locally and 15 GB remotely.
The extra allowance covers encryption and block rounding. Limits are
ceilings. A small file may use only one location. You can add other
computers or USB drives, too.

> [!IMPORTANT]
> **Keep a separate copy of the files.** Each part lives in one location.
> A lost drive can make the entire file unreadable. **Recovery → Back up
> library** saves the map and keys. Update this backup after changes.
> Libraries with wireless locations require 0.4.0 or later.

### Choose how to use your space

| I want to… | Open |
| :--- | :--- |
| Download a single file across computers or drives | [Virtual drive](docs/WIRELESS-DRIVE.md#add-or-download-a-file) |
| Read a file in a desktop app | [Open as folder](docs/WIRELESS-DRIVE.md#open-a-file) for read-only access |
| Save directly from a compatible app | [Mount drive](docs/VIRTUAL-DRIVE.md#writable-mounts) with an optional driver, currently experimental |
| Travel with a complete file | **Save a copy** to a drive with enough room for the whole file |
| Store whole files on a second computer and free laptop space | [Wireless](#borrow-space-from-another-computer) |
| Make space for an update and restore the original paths later | [Make space](#make-room-for-an-update) |

Playback depends on your network, drives and player. A viewer can cache
what it reads. Close the temporary link or unmount when you finish.
[See what each device stores](docs/PRIVACY.md#wireless-locations).

## One file on two drives

Use **Virtual drive → Storage → Add folder** for each local volume.
For a laptop and a USB drive, set separate limits and start the download
inside Borrow Space. Keep both drives connected while the file is open.

[Watch the 21-second USB example](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo) · [Open MP4](https://techvoyager-varun.github.io/BorrowSpace/virtual-drive.mp4) · [Local drive setup](docs/VIRTUAL-DRIVE.md#set-up-the-drive)

<details>
<summary><strong>See the local drive walkthrough</strong></summary>

![Simulated local download across two drives, browser playback and recovery](docs/images/virtual-drive.gif)

</details>

## Watch Borrow Space in action

<details>
<summary><strong>Move, restore and open a whole file over Wi-Fi</strong></summary>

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

</details>

## Borrow space from another computer

[Two-computer guide](docs/WIRELESS.md) · [Read a file directly](docs/WIRELESS.md#read-without-restoring) · [Reconnect](docs/WIRELESS.md#reconnect-or-change-computers)

To store **whole files** on the desktop, use the separate **Wireless**
library on both computers. To spread one file across several locations,
choose [Virtual drive](#one-file-across-computers) on the laptop.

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

**Next version · 0.5.0 in development**

**Which files will still open if I unplug this drive?**
Use [Check access](docs/STORAGE-TOOLS.md#check-which-files-will-open) to
try different combinations without disconnecting anything. Prepare only
the parts you need and test them on the devices you’ll carry.

The [storage tools guide](docs/STORAGE-TOOLS.md) covers extra copies,
returning space and recovery. You can also try
[resumable transfers](docs/TRANSFERS.md), [folders](docs/FOLDERS.md),
[trusted computers](docs/TRUSTED.md) and [update estimates](docs/UPDATES.md).
The downloads above are 0.4.0. Back up your files and library before
trying the new catalog format.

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
