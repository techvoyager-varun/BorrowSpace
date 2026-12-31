<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS.md">Wireless</a> &nbsp; · &nbsp; <a href="PRIVACY.md#virtual-drive">Privacy</a>
</p>

# Split one file across two computers

[Install 0.8.0](INSTALL.md) · [Watch the overview](https://techvoyager-varun.github.io/BorrowSpace/#overview-demo) · [Watch the earlier Wi-Fi simulation](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Open the simulation (MP4)](https://techvoyager-varun.github.io/BorrowSpace/wireless-drive.mp4)

[Set up both computers](#set-up-both-computers) · [Use multiple hosts](#use-more-than-one-host) · [Open a file](#open-a-file) · [Reconnect](#reconnect-a-computer) · [Recover a library](#recover-a-library) · [Developer checks](#developer-checks)

You can store about **5 GB on your laptop** and **15 GB on a second
computer** and open one 20 GB video on the laptop. The player can jump
to a scene without copying the whole video back. Keep both computers
awake and connected while the video needs parts from the host.

| Next step | Use |
| --- | --- |
| Watch without the second computer | [Prepare and test the file on your laptop and USB drive](STORAGE-TOOLS.md#prepare-for-a-trip) · [Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) |
| Reconnect without sending another invitation | [Remember a computer](TRUSTED.md#pair-once) |
| Return some or all borrowed space | [Request space back](TRUSTED.md#request-space-back) |

[![Simulated walkthrough of sharing 16 GB, adding a computer and opening a 20 GB video from the virtual drive](images/wireless-drive.gif)](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo)

The walkthrough uses sample files and speeds up the transfer. Actual
download and playback speeds depend on both computers and the network.

> [!IMPORTANT]
> **Before upgrading**, back up your library and the original files.
> [Install 0.8.0 on both computers](INSTALL.md#upgrade). A wireless
> location needs at least catalog format 2. Resumable jobs, folder imports
> and extra block copies require format 3, which 0.4.0 cannot open.
> Creating a folder in the [mounted drive](MOUNT.md) requires format 4.
> Borrow Space 0.5.0 and earlier cannot reopen that library. Save a
> fresh kit after changing storage.

## Set up both computers

Use your own computers on the same trusted private Wi-Fi or Ethernet
network. Start with a replaceable file and **keep an independent backup**.
Each part has one location by default. Losing either disk can make the
whole file unreadable. [Protect files](STORAGE-TOOLS.md#keep-an-extra-copy)
can add a second copy of each part on another device.

For this example, start with two empty storage locations. Use private
local folders outside cloud sync. To allow the full 5 GB and 16 GB
limits below, each disk needs its limit **plus at least 64 MiB** of
free space. Leave extra room for the filesystem, catalog and other apps.

| Step | Computer | What to do |
| --- | --- | --- |
| 1 | Laptop | Open **Virtual drive → Storage**. Set **Limit** to **5 GB**, choose **Add folder** and select an existing laptop folder. Check that it shows **Online**. |
| 2 | Other computer | Open **Wireless → This computer has space**. Select the **Local network adapter** for your private network and set **Storage limit** to **16 GB**. |
| 3 | Other computer | Choose **Share space** and select a folder such as `D:\Spare`. Keep this window open. Send the single-use invitation privately to your laptop. It expires after 10 minutes. |
| 4 | Laptop | Stay in **Virtual drive → Storage**. Set **Limit** to **16 GB** and choose **Add computer**. Paste the complete `BS1` invitation and choose **Connect**. |
| 5 | Both | Check that the computer shows **Connected**. Select its row on the laptop and compare the **Storage ID** with the one on the sharing computer. |

To skip copying the code in steps 3 and 4, choose **Make visible** on the
other computer, then [Add computer → Find nearby](SHARING.md#connect-nearby)
on the laptop. Check the full comparison code on both screens. Once
connected, the other computer can [keep sharing in the background](SHARING.md#keep-sharing).

**[Wireless → Connect](WIRELESS.md)** on the laptop opens the separate whole-file library.
If you used it by mistake, disconnect, start sharing again from the same
folder and use the fresh invitation in **Virtual drive → Storage**.

### Why allow 16 GB for a 15 GB share?

Under **Tools → New file placement**, choose **Spread across locations**
for this example. Borrow Space alternates parts of up to 1 MiB between
available locations.
When the laptop reaches its limit, the remaining parts go to the other
computer. The split is approximate. **20 GB is an example**, and a small
file may fit on just one computer.

| Setting | What it controls |
| --- | --- |
| **Limit** on the laptop | Set separately for each row. **0** means **All available**. **Change limit** affects future writes. It cannot go below existing usage or redistribute parts. |
| **Storage limit** on the host | Caps all encrypted objects in the shared folder, including ones already there. The lower remaining allowance between the two computers applies. |
| **Available** | Estimated bytes remaining after the limits and disk reserve. Choose **Refresh** to check the host. Hover over the total available space to see the maximum size of one new file. |

A 20 GB file is 20,000,000,000 bytes. It takes 19,074 parts. Each part adds
28 bytes, so encryption alone adds **534,072 bytes**. A full part must
fit at one location. Two small gaps cannot combine to hold it.

That is why **5 GB + 15 GB is too tight**. Setting **5 GB + 16 GB** gives
the second computer room for the remaining data and overhead. A file
listed as **20 GiB** is about **21.47 GB** and needs higher limits. An
existing library or a busy disk can reduce what fits. Changing the limits
does not increase the free space in the laptop’s normal Downloads folder.

## Use more than one host

One borrowing computer owns the library, file names and keys. It can
combine its own drive, external drives and multiple lending computers.
Each host shares a private folder with one borrower at a time. Only the
borrower opens the combined file. The hosts store encrypted parts.

For example, here is how a **20 GB file** could fit across three computers
with **Spread across locations** and enough physical space on each disk.

| Computer | Limit | Approximate file data |
| --- | ---: | ---: |
| Laptop with the library | 5 GB | 5 GB |
| Desktop A | 8 GB | 7.5 GB |
| Desktop B | 8 GB | 7.5 GB |

1. On the laptop, add its local folder with a 5 GB limit. On desktop A,
   choose **Wireless → Share space** with an 8 GB limit. On the laptop,
   set **Limit** to **8 GB** and use **Storage → Add computer** with A’s
   invitation. Compare the **Storage ID**.
2. Leave A connected. Repeat with desktop B’s own folder, invitation and
   **Storage ID**. Choose **Refresh**. Confirm both computers show
   **Connected** before starting [the transfer](#add-or-download-a-file).
3. After **Verify**, save a fresh [library kit](#back-up-the-library).
   Use **Files → Check access** and uncheck one host at a time to see
   which files would still work if it went offline.

The limits are ceilings. Actual placement depends on free space, block
rounding and encryption. Keep all required hosts awake. More hosts do
not guarantee higher speed or protection. [Prepare offline copies](STORAGE-TOOLS.md#prepare-for-a-trip)
before leaving the network. For a known host, use **Reconnect** with
the same folder or [remember its pairing](TRUSTED.md#pair-once) separately.

## Add or download a file

1. **Try a small file first.** On the laptop, open **Files → Add files**.
   Choose a closed, replaceable file of a few megabytes. The original stays
   in place. With both locations available and the spread setting, check
   that **Drives** shows **2** for the two-computer example and **Status**
   shows **Available**. With more locations, try a file of at least
   1 MiB per location.
2. **Check the result.** Select the file and choose **Verify**. Wait for
   **Verified all parts**. Check **Storage → Used** on both rows.
3. **Download with resume.** For a larger file, use **Files → Transfers → Download**.
   Paste a public HTTPS link to the file, enter a unique name including
   its extension under **Save as**, then choose **Download**. Verify the
   completed file and [back up the library](#back-up-the-library).

Resuming requires a strong version tag and [support for byte ranges](TRANSFERS.md#which-links-work).
For a one-time transfer, choose **Files → Download** directly. Both paths
require a public HTTPS file response with a known size.
A sign-in page, streaming page or link requiring browser cookies will not work.
The laptop receives the download and sends encrypted parts to the host as
it goes. Choosing the normal **Downloads** folder in a browser still uses
the laptop's own space.

## Open a file

| Goal | On the laptop | When finished |
| --- | --- | --- |
| Choose an installed viewer | In **Files**, select [Open with…](USING-FILES.md#open-with). Try a browser or media player marked **Direct stream**. Other viewers can use a [read-only path](USING-FILES.md#desktop-app-requirements). | Close the viewer. Choose **Close link** for a stream or **Unmount** for a read-only path. |
| Play supported media or view a PDF | Select the file in **Files** and choose **Open in browser**. Try seeking near the end. | Close the tab and choose **Close link**. |
| Browse a temporary folder | Choose **Open as folder** and open the read-only file. Check [desktop requirements](USING-FILES.md#desktop-app-requirements). | Close the file and choose **Unmount**. |
| Save directly from another app | Choose **Mount drive** and save in the displayed folder. Review the [platform requirements and limits](VIRTUAL-DRIVE.md#writable-mounts) first. | Finish downloads, close all files, choose **Unmount** and update the library backup. |
| Edit a document or take it offline | Choose **Save a copy** and select a private folder with room for the whole file. | Open the verified copy. Changes to that copy stay separate. |
| Leave the host behind | Choose **Files → Check access → Local only** and select the drives you will carry. | [Prepare and test](STORAGE-TOOLS.md#prepare-for-a-trip) the file before disconnecting. |

**Check free space on the laptop.** When Windows Cloud Files supplies a
temporary path, Windows can cache the entire file on the laptop’s NTFS
drive, including parts stored on the other computer.

**Which copy opens?** When a part is on both a local drive and a sharing
computer, Borrow Space tries the local copy first. If it cannot read or
verify that copy, it tries another available location. A PDF or video
still needs one readable copy of every part.

**Playback depends on your network, disks and player.** As you read a
virtual file in sequence, Borrow Space can fetch up to six more blocks
in advance. Jumping to a different part of the file resets that work.
Slow Wi-Fi or a sleeping computer can still interrupt playback. A browser may
cache a file, download it or lack the codec. Keep temporary links private.
Anyone on the laptop with a working link can read the file until you close
the link.

The experimental writable mount gives apps permission to change or delete
library files. Use [nested folders and a saved path](MOUNT.md) for
ordinary files. Keep installed games and editors that require replacement
saves on their usual storage.

## Reconnect a computer

To finish a session, close any player, choose **Close link** or **Unmount**,
then select the computer under **Storage → Disconnect**. The confirmation
shows how many files will need this computer. Closing **Virtual drive**
also ends the session. Stored parts stay on the host.

You can opt into
[trusted sharing](TRUSTED.md#connect-again) before disconnecting. Once
both computers save the pairing, start **Wireless → Trusted sharing →
Share again** on the host and **Virtual drive → Tools → Trusted computers
→ Connect** on the borrower. For an invitation session, follow these steps.

1. On the host, choose **Stop sharing** if needed. Open **Wireless → Share
   space** again with the original limit and **the same parent folder**.
   If the displayed path was `D:\Spare\BorrowSpace Wireless`, choose
   `D:\Spare` again. Check the **Storage ID**.
2. On the laptop, open **Virtual drive → Storage**. Select the existing
   offline computer and choose **Reconnect**. Match the ID, paste the
   fresh invitation and choose **Connect**.
3. Choose **Refresh**, then **Files → Verify** for any interrupted file.
   Reopen the player or mount the drive again.

### If the connection drops

| What was happening | What to do |
| --- | --- |
| Reading a file or checking **Refresh** | The app can retry the interrupted request once. A host using a one-time invitation waits up to **30 seconds after detecting the loss** for that session. Playback may pause or require reopening. |
| A paired host shows **Waiting** | [Connect again](TRUSTED.md#connect-again) or unlock [automatic reconnect](TRUSTED.md#automatic-reconnect) on the borrower. The host must continue trusted sharing. |
| The computer shows **Connected** but seems unreachable | Choose **Refresh** to check its current capacity. A busy connection may need another check after the transfer finishes. |
| Writing, deleting or downloading | The app does not replay writes or deletions automatically. Preserve the original, reconnect and verify completed files. [Resume a queued transfer](TRANSFERS.md#resume-after-a-restart) or restart a one-time download. |
| The host stopped sharing or the window expired | **Stop sharing** ends the session immediately. If you still need that computer, restart trusted sharing or use a new invitation from the original folder. |

Close the viewer and choose **Close link** or **Unmount** before reconnecting.
If you prepared the file for travel, try **Files → Check access → Local only**
and **Test offline**. After a successful test, reopen it without the host.

### Return part of the borrowed space

With a virtual drive connected, the owner can choose **Request space back**
and enter an amount or choose **Request all**. On the borrower, choose **Refresh** to see
the amount. Open **Tools → Give space back** and review where the data
will go. The owner can request a smaller allocation without seeing file
names. Returning space requires enough room on the selected destinations.
Keep a separate backup and update the library kit after relocating data.
[Review the return steps and limits](TRUSTED.md#request-space-back).

## Back up the library

Keep both the actual files and a recovery kit on separate storage.
Choose **Virtual drive → Recovery → Back up library**, save a new
`.bspool` file and enter a password of at least 12 characters twice.
Store the password separately. Repeat after adding, editing, renaming or
deleting files, or changing storage. The encrypted snapshot has a **64 MiB**
size limit. If it no longer fits, preserve the original catalog and folders,
then export verified copies of your files to separate storage.

| Preserve | Why it matters |
| --- | --- |
| The laptop’s [app data](INSTALL.md#where-recovery-data-lives) | `pool.sqlite` contains file names, the part map and decryption keys. Protect this account and disk. |
| Each local storage folder | Keep the `BorrowSpace-pool-…` directory with its `member.id` and `.bsc` parts on the original drive. |
| Each host's storage folder | Keep the entire `BorrowSpace Wireless` directory, including `vault-id` and the encrypted `.bsw` objects. |
| The current `.bspool` and password | The encrypted snapshot holds the catalog and keys. The separate Wireless library's `.bskeys` file cannot restore this drive. |

## Recover a library

Use this procedure if the laptop's catalog was lost. For an **Offline**
file in an existing library, [reconnect the computer](#reconnect-a-computer)
instead. Never erase a working library to make the recovery button available.

If a host is unavailable, try **Recovery → [Rescue files](STORAGE-TOOLS.md#recover-intact-files)**
to export complete files from the kit and remaining devices. Even with a
saved pairing, full library recovery requires fresh invitations.

1. Preserve every remaining copy. Reattach **all original local drives**
   at their original paths and drive letters. Prepare each original host
   to share its original folder.
2. In an **empty** virtual drive with no registered locations, open
   **Recovery → Recover library**. Select the latest trusted `.bspool`
   and enter its password. Leave **Storage** empty during this step.
3. For **each Storage ID** shown, start sharing the matching folder on
   that host. Paste its new invitation on the laptop and choose **Continue**.
   Keep every host available. Pairing starts after the last invitation.
   Enter all codes while the first invitation is still valid.
4. Wait for **Library recovered**. Recovery checks every part of every
   file before saving the catalog. It can take as long as reading the
   entire library. Use only one active catalog for the same storage.

A failed check leaves the destination library empty. Correct the problem
and get fresh invitations before retrying. An outdated snapshot may point
to replaced parts. If a disk, part or key is permanently missing, restore
the file from your independent backup. A library backup contains no file
contents.

## Troubleshooting

| Symptom | Next step |
| --- | --- |
| **Add computer** is missing or pairing fails | Check for [0.8.0](INSTALL.md) on both computers and select the host’s private IPv4 adapter. Guest networks may isolate devices. Keep the firewall enabled and use a fresh invitation. |
| **Wrong shared folder** | Match the original **Storage ID**. A newly created folder with the same name has a different identity. |
| Video pauses or seeking fails | If you need parts from the host, wake it and check the connection. For offline playback, use **Save a copy** or **Check access → Local only** to prepare and test a set of drives. |
| A write or download stopped | Preserve the original. Reconnect and verify completed files. Check [Files → Transfers](TRANSFERS.md) before restarting a one-time download. |
| Obsolete parts appear in **Storage** | Reconnect the original locations and choose **Retry cleanup**. Leave the encrypted folders intact. |
| You want to stop using the host | Back up affected files. [Move eligible parts](STORAGE-TOOLS.md#return-space) to other storage, verify them and save a fresh kit. After cleanup select **Remove empty drive**. **Delete** removes a file across all locations. |

## Developer checks

[Pairing](../src/borrowspace/wireless/peer.py) uses TLS 1.3 and a pinned
certificate. The host sees encrypted object sizes, counts and activity.
The borrower retains the keys. A reconnect credential rotates in memory.
The client can retry an interrupted read or capacity check once. When
reconnecting, it can retry the initial TCP connection within the same
deadline, before sending any credentials. It stops on a failed handshake.
A user-requested **Refresh** allows up to eight seconds per connected
computer, including waiting for an active request. Writes and deletions
are never automatically replayed.

The desktop app owns the paired network connections. When using a
filesystem driver, the [mount worker](../src/borrowspace/pool/mount.py)
uses an [anonymous pipe relay](../src/borrowspace/pool/relay.py) for
encrypted blocks. Windows and macOS can also use a [local WebDAV mount](PRIVACY.md#local-mounts).
The mount address works only on the borrowing computer. Other local
users may see the address and the system can cache whole readable files.

Wireless locations require catalog
format 2 or later. Removing the last empty wireless location can return a
format 2 catalog to format 1. Formats 3 and 4 persist even after cleanup.
Each [recovery kit](../src/borrowspace/pool/recovery.py) uses format 4
if it includes a directory tree. Without directories the kit uses format
3 for extra copies, 2 for wireless storage without extra copies, or 1
for local storage without extra copies.

Version 0.5.0 and later negotiate storage requests and optional pairing
over the virtual drive protocol. [Trusted sessions](TRUSTED.md)
use separate mutual TLS credentials for exactly one borrower and storage ID.
Older invitations still work without these options.

From the [source checkout](BUILD.md#run-from-source), run the focused tests.

```sh
uv run --frozen pytest -q tests/test_pool_peer.py tests/test_pool_wireless.py tests/test_pool_dialog.py tests/test_pool_relay.py tests/test_pool_mount.py
```

The suite uses temporary files and loopback TLS. Enable the
[native mount tests](BUILD.md#test-the-virtual-drive) to exercise a real
system mount. For a physical network check, repeat the small-file
exercise on two computers, seek across the file, disconnect and reconnect,
then compare a saved copy with the original byte for byte.

[Storage tests](../tests/test_pool_wireless.py) · [Connection tests](../tests/test_pool_peer.py) · [Get help](../SUPPORT.md)
