<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS.md">Wireless</a> &nbsp; · &nbsp; <a href="PRIVACY.md#virtual-drive">Privacy</a>
</p>

# Split one file across two computers

[Install 0.4.0](INSTALL.md) · [Watch the 37-second simulation](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Open the video (MP4)](https://techvoyager-varun.github.io/BorrowSpace/wireless-drive.mp4)

[Set up both computers](#set-up-both-computers) · [Open a file](#open-a-file) · [Reconnect](#reconnect-a-computer) · [Recover a library](#recover-a-library) · [Developer checks](#developer-checks)

**Development build** · [Remember a computer](TRUSTED.md#pair-once) · [Give space back](TRUSTED.md#request-space-back).
The published 0.4.0 downloads use single-use invitations.

You can store about **5 GB on your laptop** and **15 GB on a second
computer** and open one 20 GB video on the laptop. The player can jump
to a scene without copying the whole video back. Both computers must stay
awake and connected while you watch.

[![Simulated walkthrough of sharing 16 GB, adding a computer and opening a 20 GB video from the virtual drive](images/wireless-drive.gif)](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo)

The walkthrough uses sample files and speeds up the transfer. Actual
download and playback speeds depend on both computers and the network.

> [!IMPORTANT]
> **Upgrading from 0.3.0?** [Install 0.4.0 on both computers](INSTALL.md#upgrade)
> and save a library backup before you start. Adding the first computer
> switches the catalog and future `.bspool` backups to format 2. Version
> 0.3.0 cannot open them. Save another backup after changing storage.

## Set up both computers

Use your own computers on the same trusted private Wi-Fi or Ethernet
network. Start with a replaceable file and **keep an independent backup**.
Each part has one storage location. Losing either disk can make the whole
file unreadable.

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

**[Wireless → Connect](WIRELESS.md)** on the laptop opens the separate whole-file library.
If you used it by mistake, disconnect, start sharing again from the same
folder and use the fresh invitation in **Virtual drive → Storage**.

### Why allow 16 GB for a 15 GB share?

Borrow Space alternates parts of up to 1 MiB between available locations.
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

## Add or download a file

1. **Try a small file first.** On the laptop, open **Files → Add files**.
   Choose a closed, replaceable file of a few megabytes. The original stays
   in place. With both locations available, check that **Drives** shows
   **2** and **Status** shows **Ready**.
2. **Check the result.** Select the file and choose **Verify**. Wait for
   **Verified all parts**. Check **Storage → Used** on both rows.
3. **Download directly.** For a larger file, use **Files → Download**.
   Paste a public HTTPS link to the file, enter a unique name including
   its extension under **Save as**, then choose **Download**. Verify the
   completed file and [back up the library](#back-up-the-library).

Direct downloads require a public HTTPS file response with a known size.
A sign-in page, streaming page or link requiring browser cookies will not work.
The laptop receives the download and sends encrypted parts to the host as
it goes. Choosing the normal **Downloads** folder in a browser still uses
the laptop's own space.

## Open a file

| Goal | On the laptop | When finished |
| --- | --- | --- |
| Play supported media or view a PDF | Select the file in **Files** and choose **Open in browser**. Try seeking near the end. | Close the tab and choose **Close link**. |
| Read one file in a desktop app | Choose **Open as folder** and open the read-only file. This requires [rclone and a driver](WIRELESS.md#open-as-folder). | Close the file and choose **Unmount**. |
| Save directly from another app | Choose **Mount drive** and save in the displayed folder. Review the [driver requirements and limits](VIRTUAL-DRIVE.md#writable-mounts) first. | Finish downloads, close all files, choose **Unmount** and update the library backup. |
| Edit a document or take it offline | Choose **Save a copy** and select a private folder with room for the whole file. | Open the verified copy. Changes to that copy stay separate. |

**Playback depends on your network, disks and player.** A browser may
cache a file, download it or lack the codec. Keep temporary links private.
Anyone on the laptop with a working link can read the file until you close
the link.

The experimental writable mount gives apps permission to change or delete
library files. It supports individual files at the top level. Installed
games, subfolders and editors that replace files by renaming over them
need a different location.

## Reconnect a computer

To finish a session, close any player, choose **Close link** or **Unmount**,
then select the computer under **Storage → Disconnect**. The confirmation
shows how many files will need this computer. Closing **Virtual drive**
also ends the session. Stored parts stay on the host.

If both computers use the development build, you can opt into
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
| A paired host shows **Waiting** in the development build | [Connect again](TRUSTED.md#connect-again) on the borrower. While the host continues trusted sharing, it can accept the paired computer again without another invitation. |
| The computer shows **Connected** but seems unreachable | Choose **Refresh** to check its current capacity. A busy connection may need another check after the transfer finishes. |
| Writing, deleting or downloading | The app does not replay writes or deletions automatically. Preserve any original, reconnect, inspect the file list and verify completed files. Restart any unfinished direct download. |
| The host stopped sharing or the window expired | Follow the reconnection steps above with a new invitation. **Stop sharing** ends the old session immediately. |

Close file access and unmount before reconnecting. Files whose parts are
all on available storage stay accessible while another computer is offline.

### Return part of the borrowed space

**Development build** · With a virtual drive connected, the owner can
choose **Request space back**. On the borrower, choose **Refresh** to see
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

Even with a saved pairing, full library recovery requires fresh invitations.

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
| **Add computer** is missing or pairing fails | Check for [0.4.0](INSTALL.md) on both computers and select the host’s private IPv4 adapter. Guest networks may isolate devices. Keep the firewall enabled and use a fresh invitation. |
| **Wrong shared folder** | Match the original **Storage ID**. A newly created folder with the same name has a different identity. |
| Video pauses or seeking fails | Check that the host is awake. Try Ethernet or a stronger Wi-Fi signal. Reconnect and verify the file. For offline playback, save a copy first. |
| A write or download stopped | Preserve the original. Reconnect and verify completed files. Restart an interrupted one-time download. For jobs started in the development build’s [Tools → Transfers](TRANSFERS.md), check the queue before restarting. |
| Obsolete parts appear in **Storage** | Reconnect the original locations and choose **Retry cleanup**. Leave the encrypted folders intact. |
| You want to stop using the host | Save and check independent copies of every affected file first. **Delete** permanently removes the virtual file across all locations. After cleanup, select the unused location and choose **Remove empty drive**. |

## Developer checks

[Pairing](../src/borrowspace/wireless/peer.py) uses TLS 1.3 and a pinned
certificate. The host sees encrypted object sizes, counts and activity.
The borrower retains the keys. A reconnect credential rotates in memory.
The client can retry an interrupted read or capacity check once.
A user-requested **Refresh** allows up to eight seconds per connected
computer, including waiting for an active request. Writes and deletions
are never automatically replayed.

The [mount worker](../src/borrowspace/pool/mount.py) uses an
[anonymous pipe relay](../src/borrowspace/pool/relay.py) for encrypted
blocks. The desktop process owns the paired network connections. The
worker opens no extra network listener. Libraries containing wireless
locations use catalog and [backup](../src/borrowspace/pool/recovery.py)
format 2 in 0.4.0, which 0.3.0 cannot open. Disconnecting preserves that
format. In 0.4.0, removing the last empty wireless location returns the
catalog and future backups to format 1. Existing snapshots keep their
original format. Newer development features can upgrade the catalog to
format 3. Keep backups made before and after enabling them.

The development build negotiates storage requests and optional pairing
over the newer virtual drive protocol. [Trusted sessions](TRUSTED.md)
use separate mutual TLS credentials for exactly one borrower and storage ID.
Older invitations still work without these options.

From the [source checkout](BUILD.md#run-from-source), run the focused tests.

```sh
uv run --frozen pytest -q tests/test_pool_peer.py tests/test_pool_wireless.py tests/test_pool_dialog.py tests/test_pool_relay.py tests/test_pool_mount.py
```

The suite uses temporary files and loopback TLS. Enable the
[native mount tests](BUILD.md#test-the-virtual-drive) to exercise a real
filesystem driver. For a physical network check, repeat the small-file
exercise on two computers, seek across the file, disconnect and reconnect,
then compare a saved copy with the original byte for byte.

[Storage tests](../tests/test_pool_wireless.py) · [Connection tests](../tests/test_pool_peer.py) · [Get help](../SUPPORT.md)
