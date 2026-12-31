<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="WIRELESS.md">Wireless</a> &nbsp; · &nbsp; <a href="PRIVACY.md#virtual-drive">Privacy</a>
</p>

# Split one file across two computers

[Set up both computers](#set-up-both-computers) · [Open a file](#open-a-file) · [Reconnect](#reconnect-a-computer) · [Recover a library](#recover-a-library) · [Developer checks](#developer-checks)

You can store about **5 GB on your laptop** and **15 GB on a second
computer** and open one 20 GB video on the laptop. The player can jump
to a scene without copying the whole video back. Both computers must stay
awake and connected while you watch.

> [!NOTE]
> **0.4.0 preview** · Use the [same development build](BUILD.md#run-from-source)
> on both computers. The [0.3.0 release](INSTALL.md) supports local virtual
> drives and a separate [Wireless library for whole files](WIRELESS.md).
> Adding a computer to a virtual drive requires the newer version.

## Set up both computers

Use your own computers on the same trusted private Wi-Fi or Ethernet
network. Start with a replaceable file and **keep an independent backup**.
Each part has one storage location. Losing either disk can make the whole
file unreadable.

For this example, start with two empty storage locations. Leave more
than 5 GB free on the laptop and more than 16 GB free on the other
computer. Use private local folders outside cloud sync.

| Step | Computer | What to do |
| --- | --- | --- |
| 1 | Laptop | Open **Virtual drive → Storage**. Set **Limit** to **5 GB**, choose **Add folder** and select an existing laptop folder. Check that it shows **Online**. |
| 2 | Other computer | Open **Wireless → This computer has space**. Select the **Local network adapter** for your private network and set **Storage limit** to **16 GB**. |
| 3 | Other computer | Choose **Share space** and select a folder such as `D:\Spare`. Keep this window open. Send the single-use invitation privately to your laptop within 10 minutes. |
| 4 | Laptop | Stay in **Virtual drive → Storage**. Set **Limit** to **16 GB** and choose **Add computer**. Paste the complete `BS1` invitation and choose **Connect**. |
| 5 | Both | Check that the computer shows **Connected**. Select its row on the laptop and compare the **Storage ID** with the one on the sharing computer. |

The laptop's **Wireless → Connect** opens the separate whole-file library.
If you used it by mistake, disconnect, start sharing again from the same
folder and use the fresh invitation in **Virtual drive → Storage**.

### Why allow 16 GB for a 15 GB share?

Borrow Space alternates parts of up to 1 MiB between available locations.
When the laptop reaches its limit, the remaining parts go to the other
computer. The split is approximate. **20 GB is an example**, and a small
file may fit on just one computer.

| Setting | What it controls |
| --- | --- |
| Laptop **Limit** | The maximum stored in that location by this library. **0** uses available space. **Change limit** affects future writes and leaves existing parts in place. |
| Host **Storage limit** | The maximum for the shared folder, including any files already stored there. The lower remaining allowance applies. |
| **Available** | Estimated room after limits and a 64 MiB disk reserve. Encryption adds 28 bytes per part. The filesystem, local catalog and edits need room too. |

Caps of exactly 5 GB and 15 GB leave no room for encryption on a
20,000,000,000-byte file. Check **Available** before starting. A file listed
as 20 GiB is about 21.47 GB and needs higher limits.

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

Direct downloads require a server that provides the file size. A sign-in
page, streaming page or link requiring browser cookies will not work.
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

1. On the host, choose **Stop sharing** if needed. Open **Wireless → Share
   space** again with the original limit and **the same parent folder**.
   If the displayed path was `D:\Spare\BorrowSpace Wireless`, choose
   `D:\Spare` again. Check the **Storage ID**.
2. On the laptop, open **Virtual drive → Storage**. Select the existing
   offline computer and choose **Reconnect**. Match the ID, paste the
   fresh invitation and choose **Connect**.
3. Choose **Refresh**, then **Files → Verify** for any interrupted file.
   Reopen the player or mount the drive again.

A brief network interruption during a read can recover automatically.
The host waits up to 30 seconds for the same session and the reader
retries once. **Stop sharing** ends that opportunity. Files whose parts
are all on connected drives remain available.

## Back up the library

Keep both the actual files and a recovery kit on separate storage.
Choose **Virtual drive → Recovery → Back up library**, save a new
`.bspool` file and enter a password of at least 12 characters twice.
Store the password separately. Repeat after adding, editing, renaming or
deleting files, or changing storage.

| Preserve | Why it matters |
| --- | --- |
| The laptop's [app data](INSTALL.md#where-recovery-data-lives) | `pool.sqlite` contains file names, the part map and decryption keys. Protect this account and disk. |
| Each local storage folder | Keep the `BorrowSpace-pool-…` directory with its `member.id` and `.bsc` parts on the original drive. |
| Each host's storage folder | Keep the entire `BorrowSpace Wireless` directory, including `vault-id` and the encrypted `.bsw` objects. |
| The current `.bspool` and password | The encrypted snapshot holds the catalog and keys. The separate Wireless library's `.bskeys` file cannot restore this drive. |

## Recover a library

Use this procedure if the laptop's catalog was lost. For an **Offline**
file in an existing library, [reconnect the computer](#reconnect-a-computer)
instead. Never erase a working library to make the recovery button available.

1. Preserve every remaining copy. Reattach **all original local drives**
   at their original paths and drive letters. Prepare each original host
   to share its original folder.
2. In an **empty** virtual drive with no registered locations, open
   **Recovery → Recover library**. Select the latest trusted `.bspool`
   and enter its password. Leave **Storage** empty during this step.
3. For **each Storage ID** shown, start sharing the matching folder on
   that host. Paste its new invitation on the laptop and choose **Continue**.
   Keep every host available. Pairing starts after the last invitation.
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
| **Add computer** is missing or pairing fails | Check both app versions and the host's private IPv4 adapter. Guest networks may isolate devices. Keep the firewall enabled and use a fresh invitation. |
| **Wrong shared folder** | Match the original **Storage ID**. A newly created folder with the same name has a different identity. |
| Video pauses or seeking fails | Check that the host is awake. Try Ethernet or a stronger Wi-Fi signal. Reconnect and verify the file. For offline playback, save a copy first. |
| A write or download stopped | Preserve the original. Reconnect and verify completed files. Restart a failed direct download from the beginning. A browser writing to the mount can leave an incomplete file. |
| Obsolete parts appear in **Storage** | Reconnect the original locations and choose **Retry cleanup**. Leave the encrypted folders intact. |
| You want to stop using the host | Save and check independent copies of every affected file first. **Delete** permanently removes the virtual file across all locations. After cleanup, select the unused location and choose **Remove empty drive**. |

## Developer checks

[Pairing](../src/borrowspace/wireless/peer.py) uses TLS 1.3 and a pinned
certificate. The host sees encrypted object sizes, counts and activity.
The borrower retains the keys. A reconnect credential rotates in memory.
The client retries an interrupted read once and never automatically
replays a write or deletion.

The [mount worker](../src/borrowspace/pool/mount.py) uses an
[anonymous pipe relay](../src/borrowspace/pool/relay.py) for encrypted
blocks. The desktop process owns the paired network connections. The
worker opens no extra network listener. Libraries containing wireless
locations use catalog and [backup](../src/borrowspace/pool/recovery.py)
format 2, which 0.3.0 cannot open.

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
