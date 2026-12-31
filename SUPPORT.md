<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="docs/RECOVERY.md">Recovery</a>
</p>

# Get help with Borrow Space

> [!WARNING]
> **A transfer stopped or a file appears missing?** Choose **Pause** or
> **Stop** if available. Keep the drives, folders, maps, databases and key
> backups intact. Follow the [recovery guide](docs/RECOVERY.md) for the
> storage mode you used.

[Installation](#installation) · [Open with](#open-with) · [Make space](#local-drives) · [Virtual drive](#virtual-drive) · [Offline access and transfers](#offline-access-and-transfers) · [Wireless](#wireless) · [Contact](#contact-the-project)

## Common problems

### Installation

| What you see | What to do |
| --- | --- |
| I downloaded source code or cannot find the EXE | Download [Windows Setup](docs/INSTALL.md#windows). After installation, search Start for **Borrow Space**. |
| Windows portable is missing from Start | [Extract the entire ZIP](docs/INSTALL.md#windows-portable). Right-click the app and choose **Pin to Start**. Leave its folder in place. |
| Ubuntu has no Applications shortcut | [Launch the extracted app](docs/INSTALL.md#ubuntu). Choose **Guide → Add to Applications**. Keep the extracted folder in place. |
| Windows cannot start the app | [Check the download](docs/INSTALL.md#verify-the-download). If Windows blocks it, leave protections enabled. For the [portable ZIP](docs/INSTALL.md#windows-portable), extract the whole folder and keep `_internal` beside the executable. |
| The Mac download will not open | The same ZIP contains code for both processors. The app is not notarized. Leave Gatekeeper on. See [Mac setup](docs/INSTALL.md#macos). |
| A previous version cannot open my library | Launch [0.8.0](docs/INSTALL.md#upgrade) under the original account. [Mounted folders require format 4](docs/INSTALL.md#what-changes-for-an-existing-library). Transfers and extra copies require at least format 3. Keep the current catalog and all storage folders intact. |
| **Checksum mismatch** | Do not open the file. Download the same version again from the [official release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest). If a fresh copy still fails, report the version and package name privately. |
| Linux reports a missing Qt platform plugin | Check [Ubuntu dependencies](docs/BUILD.md#ubuntu-dependencies). Extract the entire TAR.GZ on a local filesystem with permissions and links intact. |

### Open with

| What you see | What to do |
| --- | --- |
| **Open with…** is missing or unavailable | [Upgrade to 0.8.0](docs/INSTALL.md#upgrade). Select one online file in **Virtual drive → Files** or one stored file in **Wireless** on the borrower. For **Make space**, use **Restore → Save a copy**. |
| My viewer is missing | Select **Choose another app…** and locate the [installed program](docs/USING-FILES.md#desktop-app-requirements). Look for **Direct stream** beside browsers for supported PDFs, text, images and media, or VLC and mpv for media. |
| A folder opens in Borrow Space | Expand the [snapshot](docs/FOLDERS.md#browse-and-save), select a file and choose **Open with…**. Folders can be expanded or saved. Only individual files can open in a viewer. |
| Windows cannot provide a temporary file | Check that your temporary folder is on a local, fixed NTFS drive with enough free space, outside synced folders. If Windows Cloud Files is unavailable, try **Direct stream** or [Save and open…](docs/USING-FILES.md#save-and-open). |
| The system drive is filling up | Windows Cloud Files and [WebDAV](docs/PRIVACY.md#local-mounts) can cache entire readable files. Close the viewer, then choose **Close file** or **Unmount**. A crash or a busy file can [leave cached bytes behind](docs/PRIVACY.md#open-with). A saved working copy stays where you put it. |
| I see **Save and open…** instead of **Open** | This option makes a full, readable copy in a folder you choose. Clear **Save a full copy in a folder I choose** if available, or try **Direct stream**. Check [read-only path requirements](docs/USING-FILES.md#desktop-app-requirements). |
| Double-click keeps asking | [Remember the app](docs/USING-FILES.md#remember-or-change-a-viewer) for that extension to allow automatic browser links or temporary Windows files. **Suggest this app** still requires confirmation. |
| The viewer cannot read or save the file | Some apps need a writable folder or cannot reach temporary files. Close the viewer, end access in Borrow Space and choose **Save a copy** or [Save and open…](docs/USING-FILES.md#save-and-open). |
| A drive or computer disconnected | Close the viewer and choose **Unmount**, **Close link** or **Close file**. [Reconnect missing storage](docs/USING-FILES.md#what-the-viewer-can-read) before reopening. |
| Wireless shows **Retry unmount** | Close any viewer or file manager using the mounted folder, then choose **Retry unmount** before opening another file. |

<a id="new-in-060"></a>

### Overview, sharing and storage tools

| What you see | What to do |
| --- | --- |
| A file disappears from Overview | Clear the search and choose **Show all**. An offline location can still have a stored copy. Use **Check access** to identify missing parts. |
| A nearby computer is missing | Start [two-minute visibility](docs/SHARING.md) again on the host. Try the original invitation method if the network blocks multicast. |
| Closing the window leaves sharing active | Use the tray icon or small sharing window to **Stop sharing**. Background sharing is optional. |
| A mount did not reopen | Reconnect all required locations. Check [mount settings](docs/MOUNT.md#choose-how-to-connect). If switching to WebDAV, review the notice and enable automatic mounting again. Leave an occupied `Z:` alone and turn off the fixed location to use a free letter. |
| Balance moved fewer bytes than expected | Check [eligible parts and reserves](docs/BALANCE.md). Offline sets, protection copies and unfinished jobs can limit the move. |
| A replacement cannot recover all parts | Reconnect the original device or a complete set of copies. Keep every storage folder intact. |
| The app reports an update problem | Follow [update troubleshooting](docs/APP-UPDATES.md#if-an-update-stops). Never disable system protections. |

### Local drives

| What you see | What to do |
| --- | --- |
| You need one parked file on another computer | [Find it on the right drive](docs/USING-FILES.md), copy it to a working folder and leave the parked version in place. |
| A drive is missing | Reconnect it, open it in File Explorer and choose **Refresh**. A spare must be on a different local volume from the source. Two folders on C: share the same free space. |
| **Preview moves** is disabled | Choose a source folder. Check the additional GB you entered against usable space on the selected drives. Each spare reserves 64 MiB. |
| A folder has fewer eligible files than expected | Empty files, hidden items, links and many system or cloud files are skipped. Select a smaller folder if the scan limit was reached. [See limits](SECURITY.md#before-your-first-move). |
| Files will not fit despite enough total space | **Make space** moves whole files. Each one must fit on a single spare. To store one file across several drives, choose [Virtual drive](docs/VIRTUAL-DRIVE.md). Imports keep the original. |
| Small files take longer than a video | Each file needs a flush and a full read-back. Compare the [two-volume measurements](docs/PERFORMANCE.md). |
| **Resume to verify** or **Needs attention** | Reconnect the same drives and select the row for details. [Resolve the conflict](docs/RECOVERY.md#resolve-a-conflict) before resuming. |
| **Nothing to restore** but files are still on a spare | Check that you are using the same computer and account. Follow [manual recovery](docs/RECOVERY.md#manual-recovery) if the original journal is unavailable. |
| After an update, only some files fit | Choose **Restore → What fits?**. Review the proposed files and use **Restore selected** to bring back priorities. [Check the expected shortfall](docs/UPDATES.md). |

### Virtual drive

[Watch the wireless setup](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Watch the local drive example](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo) · [Recover a virtual file](docs/RECOVERY.md#recover-a-virtual-file)

| What you see | What to do |
| --- | --- |
| **Virtual drive** or **Add computer** is missing | [Install 0.8.0](docs/INSTALL.md) on both computers. Check that the shortcut points to the updated app. |
| A download runs out of space | Check **Storage → Available**. Raise the limit if there is room. For a paused job, [add storage and choose a resume destination](docs/TRANSFERS.md#finish-on-another-drive). Leave room for overhead. |
| The link fails | Choose a direct public HTTPS file link with a known size. Pages requiring sign-in or browser cookies are unsupported. Avoid sharing the URL in reports. |
| A file shows **Offline** | Use **Files → Check access** to identify missing parts. Reconnect the required locations, choose **Refresh**, then **Verify**. |
| **Mount drive** fails | Borrow Space is the only download on [supported desktops](docs/VIRTUAL-DRIVE.md#writable-mounts). Windows may have WebClient disabled. macOS uses built-in WebDAV. Ubuntu Desktop needs system FUSE 3, `fusermount3` and access to `/dev/fuse`. On restricted systems use **Open in browser** or **Save a copy**. |
| A large file fails on the mounted Windows drive | WebDAV often limits file access to 50,000,000 bytes. Use [Transfers](docs/TRANSFERS.md) for downloads, **Open with… → Direct stream** for viewing, or **Open as folder** with Windows Cloud Files. |
| An app cannot save an edit | Some editors require hidden lock files or replacement saves. Use **Save a copy** to edit locally. See [mount troubleshooting](docs/MOUNT.md#when-something-gets-in-the-way). |
| You want to split one file across two computers | Use **Wireless → Share space** on the host and **Virtual drive → Storage → Add computer** on the borrower. [Follow the setup guide](docs/WIRELESS-DRIVE.md). |
| A shared computer went to sleep | Wake it and choose **Refresh**. If needed, share the original folder again and [reconnect the existing location](docs/WIRELESS-DRIVE.md#reconnect-a-computer). |
| Exactly 5 GB plus 15 GB will not fit a 20 GB download | Encryption and block rounding use space too. Allow 16 GB on the second computer and leave extra free space on both drives. Hover over the available space for the maximum new file size. |
| You have a backup but cannot find the virtual library | Use **Recovery → Recover library** with a current `.bspool` file, the original drives and a new invitation from each wireless location. [Recovery steps](docs/WIRELESS-DRIVE.md#recover-a-library). |

### Offline access and transfers

[Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) · [Storage tools](docs/STORAGE-TOOLS.md) · [Interrupted transfers](docs/TRANSFERS.md#if-a-transfer-stops)

| What you see | What to do |
| --- | --- |
| A file needs a computer you will leave at home | In **Files → Check access**, choose **Local only** and select the drives you will carry. [Prepare and test the file](docs/STORAGE-TOOLS.md#prepare-for-a-trip) while the host is still online. |
| **Test again** or **Set disconnected** | Reconnect the devices you plan to use and choose **Test offline** again. Keep the originals until verification succeeds. |
| No **Resume** action after a download | Check **Files → Transfers**. The regular **Files → Download** is a one-time operation. For future downloads, start from **Transfers** and use a [supported link](docs/TRANSFERS.md#which-links-work). |
| A folder import is missing from **Files** | Check **Tools → Folders → Paused**. [Resume from the original folder](docs/FOLDERS.md#resume-an-import) with its contents unchanged. |
| A protected file is read-only | Use **Save a copy** to edit a separate copy. [Releasing extra copies](docs/STORAGE-TOOLS.md#keep-an-extra-copy) also removes offline copies. |
| A swap or return stopped and the app requests a fresh kit | Keep all devices and pending files intact. Reopen the library, save a new kit through **Recovery** and [review the remaining work](docs/STORAGE-TOOLS.md#recover-intact-files). |
| A drive is lost and full recovery fails | Keep every remaining copy. In **Recovery → Rescue files**, unlock the kit and [export verified files](docs/STORAGE-TOOLS.md#recover-intact-files) to an empty private folder. |

**Trouble with a shared virtual drive?** Start **Wireless → Trusted sharing
→ Share again** on the host. On the borrower, [unlock the saved pairing](docs/TRUSTED.md#connect-again).
If the owner has requested space back, use **Storage → Refresh** and
review the [return plan](docs/TRUSTED.md#request-space-back). The request
alone moves no files.

### Wireless

Use the [whole-file wireless guide](docs/WIRELESS.md) to connect two
trusted computers on the same private network. Keep both apps open while
connected. This mode uses a fresh invitation for each session.

| What you see | What to do |
| --- | --- |
| **No private IPv4 adapter** | Check the Wi-Fi or Ethernet connection and choose **Refresh**. Guest networks may prevent computers from reaching each other. |
| Invitation expired or connection ended | Check the selected adapter. Share the same parent folder again and enter the new code privately within 10 minutes. Each code works once. |
| Connected but no files appear | Check the account and host folder. New computers need the matching key backup and password. [Recover your library](docs/RECOVERY.md#recover-wireless-files). |
| The host refuses an upload | Existing encrypted files count toward **Storage limit**. Allow room for the encrypted file and the host drive’s 64 MiB reserve. |
| **Free space** is disabled | Check every selected row. Each needs a linked original and a completed **Back up keys** step. A local drive session must also be finished first. |
| **No link** next to a file | The library has no linked local path. This is normal for imported records. Check the original folder before assuming a file is missing. |
| **Open in browser** is unavailable or playback stalls | Select one file and choose **Read**. Only selected formats support browser viewing. Try [a desktop viewer or verified copy](docs/USING-FILES.md#read-a-wireless-file). |
| **Open as folder** fails | Check [the borrowing computer](docs/WIRELESS.md#open-as-folder). Windows Cloud Files needs a fixed local NTFS temporary folder outside synced folders and enough free space. Try **Read** or **Save a copy** if the system cannot mount a folder. |
| A connection dropped during a transfer | [Check each completed step](docs/RECOVERY.md#after-a-wireless-interruption) before retrying. Wireless operations do not automatically resume. |

## Contact the project

| For | Use |
| --- | --- |
| Possible data loss, exposed personal data or a security issue | [Private report](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new) |
| Questions about choosing drives or using the app | [Discussions](https://github.com/techvoyager-varun/BorrowSpace/discussions) |
| A reproducible bug or a feature request | [Issue templates](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose) |
| Tests, documentation or a fix | [Contribution guide](CONTRIBUTING.md) |

Share the app version, operating systems, drive types and last action.
For Wireless, say which computer was sharing and which was borrowing.
Use invented names and paths. Leave out real files, databases, maps,
identifiers, invitations, pairing records or codes, viewer links, WebDAV
addresses, download URLs, recovery kits, key backups and passwords.
