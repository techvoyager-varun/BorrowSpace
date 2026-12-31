<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/"><img src="docs/images/header.png" width="100%" alt="Borrow Space — Make room for an update. Get your files back."></a>
</p>

<p align="center">
  <strong>Split one file across your laptop, USB drives and computers on Wi-Fi.</strong><br>
  Free and open source for Windows, macOS and Linux. Local moves work offline. No account required.
</p>

<p align="center">
  <a href="#downloads"><strong>Download</strong></a> &nbsp; / &nbsp;
  <a href="#open-with">Open with</a> &nbsp; / &nbsp;
  <a href="#where-should-i-download-a-file">Save a download</a> &nbsp; / &nbsp;
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#open-with-demo">Watch the demo</a> &nbsp; / &nbsp;
  <a href="docs/INSTALL.md">Install</a> &nbsp; / &nbsp;
  <a href="docs/WIRELESS-DRIVE.md">Split a file</a> &nbsp; / &nbsp;
  <a href="docs/VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; / &nbsp;
  <a href="docs/USING-FILES.md">Use a file</a> &nbsp; / &nbsp;
  <a href="docs/RECOVERY.md">Recover files</a>
</p>

**New in 0.8.0** · On supported desktops, **Borrow Space is the only
download** you need to [mount a drive](docs/MOUNT.md) or
[open one file as a folder](docs/WIRELESS.md#open-as-folder).
Work with your whole library in Explorer, Finder or Files, or give a
viewer read-only access to just the file you select.

## Downloads

Choose the package for your computer. On Windows, open **Setup EXE**
and select **Install → Finish**. Select **Try a sample → Simulate move →
Simulate restore** to explore the app before connecting a drive.

| Platform | Processor | Download | First launch |
| :--- | :--- | :--- | :--- |
| **Windows** | Intel / AMD 64-bit | [Setup EXE ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64-setup.exe) | [Install for your account](docs/INSTALL.md#windows) |
| Windows portable | Intel / AMD 64-bit | [Portable ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-windows-x64.zip) | [Extract and open](docs/INSTALL.md#windows-portable) |
| **macOS** | Apple silicon / Intel | [Universal ZIP ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-macos-universal2.zip) | [Move to Applications](docs/INSTALL.md#macos) |
| **Ubuntu 24.04 / Linux** | Intel / AMD 64-bit | [Download TAR.GZ ↓](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/BorrowSpace-0.8.0-linux-x64.tar.gz) | [Extract in Files](docs/INSTALL.md#ubuntu) |

[Release 0.8.0](https://github.com/techvoyager-varun/BorrowSpace/releases/tag/v0.8.0) &nbsp; · &nbsp; [SHA-256 checksums](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/SHA256SUMS.txt) &nbsp; · &nbsp; [Supported drives](docs/INSTALL.md#choose-compatible-drives) &nbsp; · &nbsp; [Upgrade](docs/INSTALL.md#upgrade)

[Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify) · [Find Borrow Space on my computer](docs/INSTALL.md#open-the-app) · [Signed updates](docs/APP-UPDATES.md)

Windows and Linux packages have no operating-system publisher signature.
The Mac build is ad hoc signed without Apple notarization. The app's
update check verifies a separately signed list of package checksums.

> [!IMPORTANT]
> **On 0.6.2 or later?** Choose **Update now** in the [startup notice](docs/APP-UPDATES.md#update-from-the-notice).
> From **0.6.0** onward, you can use **Guide → App updates → Check now**.
> Update each computer separately. To stay portable on Windows, use the ZIP.
>
> **On 0.5.0 or earlier?** [Install 0.8.0 manually](docs/INSTALL.md#upgrade)
> on each computer. Back up your files and save a separate
> [recovery kit](docs/VIRTUAL-DRIVE.md#recover-the-library). Creating the first
> folder through a writable mount upgrades the library to format 4.
> Versions 0.5.0 and earlier cannot reopen it, even if you later remove that folder.

## Where should I download a file?

[Add storage](docs/VIRTUAL-DRIVE.md#set-up-the-drive) before you start.
Borrow Space leaves your usual Downloads folder on the same disk.

| Where you are | What to do |
| :--- | :--- |
| I have a direct public HTTPS link | Open **Virtual drive → Files → Transfers → Download**. Paste the link and enter the filename with its extension. [Check which links can resume](docs/TRANSFERS.md#which-links-work). |
| I want to use my browser | Choose [**Mount drive**](docs/MOUNT.md) first. In the browser’s **Save as** window, choose the mounted folder. Keep it mounted until the download finishes. |
| My browser is already downloading | Keep the partial file in place. Borrow Space can’t take over that download. If space is low, pause it and [free room using other closed files](docs/TRANSFERS.md#already-downloading-in-another-app). |
| I already have the complete file | Close it, choose **Files → Add files**, then **Verify**. The import leaves the original in place. |

**Before mounting** · Windows uses WebClient for the drive and can use
Cloud Files for a single file. macOS has built-in WebDAV. Ubuntu Desktop
uses system FUSE 3. Check the [platform requirements](docs/VIRTUAL-DRIVE.md#writable-mounts)
if a service is disabled or you use a minimal system.

Windows WebDAV often limits files to 50,000,000 bytes. For larger files,
use [Transfers](docs/TRANSFERS.md), **Open with… → Direct stream** or
**Open as folder** with Cloud Files. Mount only on a trusted computer.
WebDAV can cache entire readable files and expose the temporary local
address to [other users on the computer](docs/PRIVACY.md#local-mounts).

## Open with

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#open-with-demo"><img src="site/public/open-with.webp" width="840" alt="Watch how to choose an app and end read-only access in Borrow Space."></a>
</p>

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#open-with-demo"><strong>Watch Open with</strong></a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/open-with.mp4">Download the MP4</a>
</p>

1. In **Virtual drive → Files**, select a file stored on local drives, USB
   drives or computers on Wi-Fi. For a whole file stored on another computer,
   select it in **Wireless** on the borrowing computer.
2. Choose **Open with…**, pick an installed app and click **Open**.
   You can remember a viewer for that file type in Borrow Space without
   changing your system defaults.
3. Leave Borrow Space open and keep the storage connected. Close the file
   in the viewer, then choose **Close link** or **Unmount** in Virtual drive,
   or **Close file** in Wireless.

| What you’re opening | What to choose |
| :--- | :--- |
| A movie, PDF, photo or text file | Look for **Direct stream** next to a compatible browser or media player such as VLC or mpv. The app gets a temporary link on this computer. |
| A document, ZIP or another file type | Choose an installed app that reads that format. It gets a [read-only path](docs/USING-FILES.md#desktop-app-requirements) to one file. Extract archive entries to a separate folder. |
| A file inside a [folder snapshot](docs/FOLDERS.md#browse-and-save) | Choose **Open with…** on the `.bsfolder`, expand the tree, select the file and choose **Open with…** again. |

**Short on disk space?** Choose **Direct stream** when available. For apps
that need a file path, Windows and macOS may cache the entire file.
Viewers can also keep their own copies.

**Need to edit the file?** Choose [Save and open…](docs/USING-FILES.md#save-and-open).
The verified, unencrypted copy stays in the private folder you choose.

[Choosing and remembering apps](docs/USING-FILES.md#open-with) · [Privacy](docs/PRIVACY.md#open-with) · [Troubleshooting](SUPPORT.md#open-with)

## Explore your library

Which files depend on the desktop upstairs? Open **Virtual drive → Overview**
and select that computer. Search the filtered list for a project or a video.
Select **Check access** to see whether you can still open it when the desktop
is off. A file can appear under several locations and still open from just
one if you've made an extra copy there.

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#overview-demo"><img src="site/public/overview.webp" width="900" alt="Watch the Borrow Space 0.6.0 walkthrough of storage locations and the files they hold."></a>
</p>

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#overview-demo"><strong>Watch the 0.6.0 walkthrough</strong></a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/overview.mp4">Open MP4</a> &nbsp; · &nbsp; <a href="CHANGELOG.md">Release notes</a>
</p>

### Virtual drive features

| What you want to do | Where to start |
| :--- | :--- |
| Find files across several drives and computers | **Virtual drive → Overview** shows free space, connected locations and files that are offline. Select a row to manage it. |
| Connect a nearby computer | [Make visible and Find nearby](docs/SHARING.md#connect-nearby) work on a private network. Compare the full code on both screens. |
| Close the host window while the laptop is using it | [Keep sharing](docs/SHARING.md#keep-sharing) leaves a tray icon or a small status window. Keep the computer awake. |
| Keep a familiar path for a project | [Mount settings](docs/MOUNT.md) can reuse the same mount location. Create and rename nested folders through the writable mount. |
| Watch a video or skip to a scene | [Open in browser](docs/WIRELESS-DRIVE.md#open-a-file) reads ahead during playback and changes course when you seek. Speed still depends on the network and storage. |
| Keep room on your laptop | [Balance storage](docs/BALANCE.md) moves eligible parts to destinations you select. Run it once or enable a rule for this session. |
| Retire a drive or switch to another computer | [Replace device](docs/BALANCE.md#replace-a-device) verifies the new parts before switching. A missing device needs a surviving copy of every part. |
| Get the next version | Borrow Space [checks GitHub at startup](docs/APP-UPDATES.md#update-from-the-notice) by default. Review the version and size, then choose **Update now**. Automatic downloads are optional. |

### Choose the right workflow

| If you need to… | Start with | What to expect |
| :--- | :--- | :--- |
| Fit one file across several locations | [Virtual drive](#one-file-across-computers) | The app stores encrypted parts. Connect the devices that hold the required parts when you open the file. |
| Store a complete file on a second computer | [Wireless](#borrow-space-from-another-computer) | Read the remote copy on demand. Freeing the local copy is a separate step. |
| Temporarily move existing files before an update | [Make space](#make-room-for-an-update) | Each file fits on one spare drive. The drive holds readable files until you restore them. |

## Take files with you

A video is split between your laptop and a desktop at home. You want to
watch it on the train. **Check access** shows exactly which parts you’ll
lose when you leave. Borrow Space can put just those parts on a USB drive
and verify the file before you go.

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#offline-demo"><img src="site/public/offline.webp" width="900" alt="Watch the offline demo. The laptop supplies 3.83 MB and the USB drive supplies 4.19 MB while the home computer is offline."></a>
</p>

<p align="center">
  <a href="https://techvoyager-varun.github.io/BorrowSpace/#offline-demo"><strong>Watch the 59-second walkthrough</strong></a> &nbsp; · &nbsp; <a href="https://techvoyager-varun.github.io/BorrowSpace/offline.mp4">Open MP4</a> &nbsp; · &nbsp; <a href="docs/STORAGE-TOOLS.md#prepare-for-a-trip">Follow the steps</a>
</p>

The video uses the desktop app, simulated drives and a local test connection.
It shows an 8 MB file. For a **20 GB file**, one possible plan looks like this.

| Location | Before the trip | After preparation | Bring along? |
| :--- | ---: | ---: | :--- |
| Laptop | 5 GB | 8.5 GB | Yes |
| USB drive | 0 GB | 11.5 GB | Yes |
| Desktop | 15 GB | 15 GB | No |

The original parts stay on the desktop. These are rounded examples. Allow
extra space for encryption and the filesystem. Your plan depends on your drives.

1. **Check** — Open **Virtual drive → Files → Check access**. Choose **Local only** and select the drives you’ll carry.
2. **Prepare** — If parts are missing, keep the desktop connected. Choose **Prepare offline**, review the destinations and select **Prepare and test**.
3. **Verify** — Run **Test offline** with the travel drives selected. After it passes, disconnect the desktop and open the file. Keep the USB drive connected.

[What the status labels mean](docs/STORAGE-TOOLS.md#check-which-files-will-open) · [Release the extra copies after your trip](docs/STORAGE-TOOLS.md#keep-an-extra-copy)

### What if Wi-Fi drops while a PDF is open?

Borrow Space reads a verified local copy of a part first when one is
available. If the only copy is on a computer that goes offline, the
viewer may stop loading. Close the PDF, choose **Unmount** or **Close link**,
[reconnect the computer](docs/WIRELESS-DRIVE.md#reconnect-a-computer)
and reopen the PDF. For travel, use **Take files offline** and **Test
offline** before you disconnect.

### More storage tools

| Task | How it works |
| :--- | :--- |
| Keep new files local when there’s room | [New file placement](docs/STORAGE-TOOLS.md#choose-a-destination-for-new-files) lets you choose where new parts go. |
| Continue after a restart or a full drive | Start with [Transfers](docs/TRANSFERS.md). Resume individual imports or supported HTTPS downloads on additional storage. |
| Give a friend 20 GB back | [Request space back](docs/TRUSTED.md#request-space-back), then [review where the parts will move](docs/STORAGE-TOOLS.md#return-space). |
| Recover files when one drive is missing | [Rescue files](docs/STORAGE-TOOLS.md#recover-intact-files) checks your kit and exports selected complete files. |
| Keep a photo collection together | [Folders](docs/FOLDERS.md) saves a read-only snapshot. Restore one photo, a subfolder or the whole tree. |
| Check whether everything will fit after an update | Use the [update calculator](docs/UPDATES.md) and [restore priority files](docs/UPDATES.md#restore-priority-files). |
| Exchange two files on nearly full drives | [Swap files](docs/STORAGE-TOOLS.md#swap-two-files) moves virtual drive files in verified batches. Leave room for a working block. |
| Keep a second copy on another device | [Protect files](docs/STORAGE-TOOLS.md#keep-an-extra-copy) checks each part in two locations. Keep an independent backup, too. |
| Reconnect a computer I own | [Trusted computers](docs/TRUSTED.md) lets you pair once and opt into reconnecting after a local unlock. |

## One file across computers

[Set up both computers](docs/WIRELESS-DRIVE.md) · [Reconnect](docs/WIRELESS-DRIVE.md#reconnect-a-computer) · [Recover your library](docs/WIRELESS-DRIVE.md#recover-a-library)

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

Install **0.8.0 on both computers** and use a trusted private network.
Keep both computers awake. Start with a small, backed-up file.

| Step | Where | What to do |
| :--- | :--- | :--- |
| 1 | Desktop | Open **Wireless**. Choose the network adapter, set a **16 GB** limit and select **Share space**. Pick a private folder. |
| 2 | Laptop | Open **Virtual drive → Storage**. Set **5 GB**, choose **Add folder** and select a local folder. |
| 3 | Laptop | Set **16 GB** and choose **Add computer**. Enter the desktop’s single-use invitation privately or [connect nearby](docs/SHARING.md#connect-nearby). Compare the **Storage ID** on both screens. |
| 4 | Laptop | Open **Files → Transfers**. Choose **Import files** or **Download** for a [supported HTTPS link](docs/TRANSFERS.md#which-links-work). |
| 5 | Laptop | Select the completed file, choose **Verify**, then [Open with…](#open-with) for a desktop app or **Open in browser** for a supported video or PDF. |

**Why 16 GB?** A 20 GB file uses about 5 GB locally and 15 GB remotely.
The extra allowance covers encryption and block rounding. Limits are
ceilings. A small file may use only one location. You can add other
computers or USB drives, too.

**Keep the devices connected.** By default, losing one location can make a
split file unreadable. Check access before you leave. **Recovery → Back up
library** saves the map and keys. Update it after changes and keep separate
copies of your files.

### Use more than two computers

**One laptop can use several lending computers and external drives at the
same time.** A [20 GB video](docs/WIRELESS-DRIVE.md#use-more-than-one-host)
could use about 5 GB on the laptop and 7.5 GB on each of two desktops.
Leave room for encryption and filesystem overhead. USB drives can supply
more space.

1. On **each lender**, open **Wireless → Share space**. Choose a separate private folder and set that computer’s limit.
2. On the **laptop that owns the library**, repeat **Virtual drive → Storage → Add computer** for each invitation. Compare the storage ID with the matching lender. Use **Add folder** for a local drive.
3. Choose [how to place new files](docs/STORAGE-TOOLS.md#choose-a-destination-for-new-files). In **Files → Check access**, uncheck any computer to see what would still open without it.

The laptop manages the files, map and keys. Each lender supplies encrypted
storage for one borrower per share. This setup doesn’t let several people
edit one shared library. Keep the devices holding required parts connected
or [prepare offline copies](#take-files-with-you) first.

[Pair a computer for future sessions](docs/TRUSTED.md#pair-once) · [Return space to one lender](docs/STORAGE-TOOLS.md#return-space)

### Choose how to use your space

| I want to… | Open |
| :--- | :--- |
| Download a single file across computers or drives | [Virtual drive](docs/WIRELESS-DRIVE.md#add-or-download-a-file) |
| Read a file in a desktop app | [Open with…](#open-with) for read-only access |
| Save directly from a compatible app | [Mount drive](docs/VIRTUAL-DRIVE.md#writable-mounts) on a supported desktop, currently experimental |
| Carry one file across smaller drives | [Take files offline](#take-files-with-you) with the original laptop and its library |
| Store whole files on a second computer and free laptop space | [Wireless](#borrow-space-from-another-computer) |
| Make space for an update and restore the original paths later | [Make space](#make-room-for-an-update) |

During sequential playback, Borrow Space can read up to six verified blocks ahead in memory. Seeking cancels queued reads from the previous position. Your viewer may keep its own cache. Close the temporary link or unmount when you finish.
[See what each device stores](docs/PRIVACY.md#wireless-locations).

## One file on two drives

Use **Virtual drive → Storage → Add folder** for each local volume.
For a laptop and a USB drive, set separate limits and start the download
inside Borrow Space. Keep both drives connected while the file is open.
For automatic checkpoints, start with **Files → Transfers**. The quick
**Add files** and **Download** buttons are one-time operations.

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
| **3 · Try a file** | Leave the window open or choose [Keep sharing](docs/SHARING.md#keep-sharing). Keep the storage connected. | Choose **Store files**. Select a stored file and click **Read** to open it on demand. |

<details>
<summary><strong>See the wireless connection screen</strong></summary>

![Share space from one computer and connect from another](docs/images/wireless.png)

</details>

**Freeing space is a separate step.** Keep a backup of your files, choose
**Back up keys** and keep the password safe. Select **Free space** to check
each remote copy against its original before removing that original.

The host stores encrypted data under random names. The borrowing computer
holds the keys. Read text and bytes in the app, select [Open with…](#open-with)
for a desktop viewer or open supported media in a browser.
Other apps can cache or download the entire file.

## Make room for an update

[Estimate the space needed](docs/UPDATES.md) · [Restore only what fits](docs/UPDATES.md#restore-priority-files)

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

| Stage | What Borrow Space does |
| :--- | :--- |
| Before a move | Shows the proposed destinations. You can exclude files from the plan. |
| Before removing an original | Flushes the copy, reads it back and compares its SHA-256 checksum. |
| If a drive disconnects | Keeps progress in a local journal. Each spare has a readable recovery map. [Reconnect and resume](docs/RECOVERY.md#resume-or-undo-a-transfer). |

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
