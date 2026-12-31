<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a> &nbsp; · &nbsp; <a href="../SUPPORT.md">Help</a>
</p>

# Borrow space over Wi-Fi

Use a second computer as temporary storage. Keep a video on the desktop
in the next room and read it from your laptop, or open one document from
a large collection. Install [Borrow Space 0.8.0](INSTALL.md) on both
computers and use the same trusted private network. Ethernet works too.

The computer with spare space starts in **Wireless → Share space** for
both workflows. On the laptop, choose the workflow before pasting the
invitation. Each code works once.

| Where the file should live | On the laptop | Backup to keep |
| --- | --- | --- |
| **All on the other computer** | **Wireless → Connect**. Follow this guide to store and read whole files. | `.bskeys` and the original host folder |
| **Parts on several computers** | **[Virtual drive → Storage → Add computer](WIRELESS-DRIVE.md)**. [Add another host](WIRELESS-DRIVE.md#use-more-than-one-host) or [watch the wireless walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo). | `.bspool` and every storage folder |

For an attached USB drive, [add a local folder](VIRTUAL-DRIVE.md#set-up-the-drive).
Each workflow also needs an independent backup of the file contents.

Choose **Virtual drive** if you need [trusted reconnection](TRUSTED.md),
[resumable imports](TRANSFERS.md), [space requests](TRUSTED.md#request-space-back)
or [offline access across several drives](STORAGE-TOOLS.md#prepare-for-a-trip).
The whole-file **Wireless** library described here uses a fresh invitation
for each session and has its own controls for returning space.

[Connect](#connect-the-computers) · [Store files](#store-files-and-free-space) · [Read directly](#read-without-restoring) · [Open as folder](#open-as-folder) · [Reconnect](#reconnect-or-change-computers) · [Recover](#when-something-goes-wrong)

| Computer | What you choose | What stays there |
| :--- | :--- | :--- |
| **Host** · has room | Local adapter, storage limit and folder | Encrypted files with random names and a folder ID |
| **Borrower** · needs room | Which files to store, read or bring back | Local library with file names, original paths while linked, checksums and keys |

> [!IMPORTANT]
> Keep an independent backup of the actual files. Back up the wireless
> keys separately. **The keys cannot replace lost files. The encrypted
> files cannot be recovered without their keys.**

## Connect the computers

Install the app on both computers, keep them awake and open **Wireless**.
This example starts with a desktop that has room and a laptop that needs it.

To skip copying the invitation in steps 3 and 4, choose **Make visible**
on the desktop and [Find nearby](SHARING.md#connect-nearby) on the laptop.
Compare all eight groups on both screens before approving.

![Wireless window with a host adapter, storage limit and private invitation field](images/wireless.png)

| Step | Computer | Action |
| :--- | :--- | :--- |
| **1** | Desktop | Choose your home Wi-Fi or Ethernet adapter. Check its private IPv4 address. |
| **2** | Desktop | Set **Storage limit**. Click **Share space** and choose a private local folder, for example `D:\Spare`. |
| **3** | Desktop | Note the **Storage ID** for this folder and send the single-use invitation privately to your laptop. It expires in 10 minutes. |
| **4** | Laptop | Under **This computer needs space**, paste the complete invitation into **Private invitation** and choose **Connect**. |
| **5** | Both | Check for **Encrypted connection** and the available space on the laptop. The desktop should show **Connected**. |

Use a trusted channel you control to transfer the code. Anyone holding a
live invitation can claim the connection. Keep codes out of screenshots,
issue reports, cloud clipboards and public chats. If an unexpected device
connects, choose **Stop sharing** immediately.

The host creates `BorrowSpace Wireless` **inside** the selected folder.
The borrower cannot browse the rest of the drive. The limit starts at
10 GB, includes existing encrypted files and applies each time you share.
Choose it again when reconnecting. Available space also accounts for the
drive’s free space and a 64 MiB reserve. Choose a limit slightly larger
than the files to allow for encryption tags. Use one host per storage folder.

## Store files and free space

Try this once with two disposable documents. You can read them remotely
before deciding whether to free space.

1. On the laptop choose **Store files**. Select ordinary, closed files.
   Use Ctrl or Command to select several. The app checks each encrypted
   copy on the host. Your originals stay on the laptop.
2. Select a file and choose **Read**. Check that it is the one you expect.
   Choose **Close file** to return to the library.
3. Choose **Back up keys**. Save a new `.bskeys` file on a separate private
   drive. Choose a strong, unique password of at least 12 characters and
   keep it somewhere safe. Repeat this step after storing more files.
4. Confirm you have an independent file backup. Select the originals
   you want to remove and choose **Free space**. Read the confirmation
   and check the number of files.
5. Borrow Space reads each wireless file in full, authenticates it and
   compares every byte with its local original before removing that
   original. A later failure leaves earlier successful removals in effect.

Use a new backup filename each time. Keep your latest backup and password
separate. The app cannot tell if you subsequently lose or delete a backup.
It disables **Free space** during an active local drive session.

## Read without restoring

Select one stored file on the borrowing computer. Choose **Open with…**
for an installed app or **Read** for the built-in reader and more options.
Keep both computers connected. The app fetches authenticated 256 KiB
blocks as needed and keeps up to 8 MiB of recently read data in memory.
See [how much data a seek uses](PERFORMANCE.md#wireless-reads-in-020).

| I want to… | Choose | What to expect |
| :--- | :--- | :--- |
| Inspect any eligible file | **Read** | A 4 KiB page of text or bytes. Enter a byte offset and choose **Go** to jump. |
| Choose an installed viewer | [Open with…](USING-FILES.md#open-with) | A browser or player marked **Direct stream** gets a temporary local link. Other viewers can use a [read-only path](USING-FILES.md#desktop-app-requirements). |
| Check a text file | **Show text** | UTF-8 text. A character split across two pages may display as a replacement character. |
| Play a video or audio file | **Open in browser** | The default browser can seek in supported formats. A player may buffer ahead. |
| View a PDF or image | **Open in browser** | Browser support and preferences determine whether it opens or downloads. |
| Browse in a file manager | **Open as folder** | One read-only file appears in a temporary folder. See [desktop requirements](#open-as-folder). |
| Edit a document | **Save a copy** | A complete, verified local copy for editing. Changes stay separate. |

![Wireless reader showing sample workshop notes](images/wireless-read.png)

**Direct stream** and **Open in browser** use a temporary
link on the borrowing computer. Close the viewer and choose **Close file** when done.
Apps may cache data, read a whole file, keep recent items or record links
in browser history. Never share the link. Wi-Fi quality, the host drive,
the viewer and file format affect playback and seeking.

On Windows, built-in Cloud Files support can provide a read-only path
without a separate driver. Windows may cache the whole file in the
borrowing computer’s [local NTFS temporary folder](PRIVACY.md#open-with).

If a viewer needs a working copy, [Save and open…](USING-FILES.md#save-and-open)
writes a verified, unencrypted file to a private folder you choose. The local
copy stays there and the encrypted file stays on the host.

**Installed games and applications** depend on other files, write access
and their launchers. Use the launcher’s move or reinstall tools. For a
project with linked assets, save the required files locally and preserve
their folder layout. See [games and saved progress](USING-FILES.md#games-and-saved-progress).

## Open as folder

On supported desktops, Borrow Space is the only download. This option
uses the same [read-only path](USING-FILES.md#desktop-app-requirements)
as **Open with…**. It shows a single file in your file manager.

1. Keep the host sharing and both computers awake.
2. On the borrower, select the file and choose **Read → Open as folder**.
   Open the file in your usual app. Use **Save a copy** if you need to edit it.
3. Close the viewer and choose **Close file** in Wireless. In **Virtual
   drive → Files**, use **Unmount** to close a single-file folder.

Borrow Space prefers a compatible filesystem driver if installed. Windows
can use Cloud Files on a fixed local NTFS drive outside synced folders,
or WebDAV through WebClient when Cloud Files is unavailable. macOS has
built-in WebDAV. Ubuntu Desktop uses FUSE 3 with `fusermount3` and access
to `/dev/fuse`. Minimal systems and disabled services may prevent mounting.

Use a trusted computer. Cloud Files and WebDAV can cache a whole readable
file. Other users on the borrower may see a [local WebDAV address](PRIVACY.md#local-mounts).
The folder creates no LAN share. Windows WebDAV often limits file access
to 50,000,000 bytes. For larger files use **Read**, **Open with… → Direct
stream** or a Cloud Files path.

## Reconnect or change computers

**Disconnect** on the borrower or **Stop sharing** on the host ends access.
Closing Wireless ends the connection unless the host chose
[Keep sharing](SHARING.md#keep-sharing). In that case, use the tray
or sharing window to stop the host. Stored files remain on the host.
Sharing does not restart automatically.

- **Same computer** — Share the same parent folder again. If the host
  originally chose `D:\Spare`, select `D:\Spare` again. Check the
  **Storage ID** on the host. Use a fresh invitation and the same borrowing
  account. The local file list returns.
- **Replacement computer** — Connect to the same host folder, choose
  **Import keys** and supply the trusted `.bskeys` file and password.
  Import restores names and keys. It cannot authorize removal of an original
  on the replacement computer. Old backups may list files already returned.
- **Keep a local copy permanently** — Choose **Bring back**, select a folder
  without a file of the same name and confirm. Borrow Space verifies the local
  copy before removing the encrypted host copy. The saved bytes are preserved.
  Original permissions, timestamps and other metadata can differ.
- **You already have an identical local file** — Choose **Return space**,
  select that file and confirm. Borrow Space checks the local checksum before
  requesting removal of the matching encrypted object.

## When something goes wrong

| Symptom | Next step |
| :--- | :--- |
| No private adapter | Connect to a trusted private IPv4 network and choose **Refresh**. Guest Wi-Fi may isolate devices. Avoid public access points and internet port forwarding. |
| Cannot connect | Check both apps, the selected adapter and the invitation. Keep firewall protections enabled. Use a fresh invitation if it expired or was already used. |
| Transfer stopped | Keep the original, host folder and library. Reconnect and inspect completed files. Retry unfinished files individually. An interrupted upload can leave an unlisted encrypted object. |
| File list is empty | Check the host folder, borrowing account and library. Use **Import keys** if needed. Do not rename the host files or `vault-id`. |
| File verification failed | Keep every copy and your keys. Recheck the host disk and independent backup. Never overwrite a conflicting file. |
| Disconnect during return | Check whether a complete local copy exists before retrying. If the host already removed its copy, the library may still list it. Keep the local file. |
| Lost keys or host disk | Recover the missing library, key backup or files from your independent backup. Borrow Space has no central recovery service. |

[Privacy and stored data](PRIVACY.md) · [Test coverage](PERFORMANCE.md) · [Private support](../SECURITY.md#report-a-problem-privately)
