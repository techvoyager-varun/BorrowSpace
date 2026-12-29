<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="docs/RECOVERY.md">Recovery</a>
</p>

# Get help with Borrow Space

> [!WARNING]
> **A transfer stopped or a file appears missing?** Choose **Pause** for
> a local transfer or **Stop** for a wireless operation. Keep both computers,
> folders, maps, databases and key backups intact. Start with
> [local recovery](docs/RECOVERY.md) or [wireless recovery](docs/RECOVERY.md#recover-wireless-files).

[Installation](#installation) · [Local drives](#local-drives) · [Wireless](#wireless) · [Contact](#contact-the-project)

## Common problems

### Installation

| What you see | What to do |
| --- | --- |
| I downloaded source code or cannot find the EXE | Download [Windows Setup](docs/INSTALL.md#windows). After installation, search Start for **Borrow Space**. The published 0.2.0 installer uses `BorrowSpace`. |
| Windows portable is missing from Start | [Extract the entire ZIP](docs/INSTALL.md#windows-portable). Right-click the app and choose **Pin to Start**. Leave its folder in place. |
| Ubuntu has no Applications shortcut | [Launch the extracted app](docs/INSTALL.md#ubuntu). Current packages offer **Guide → Add to Applications**. In the published 0.2.0 archive, launch directly from Files. |
| Windows cannot start the app | [Check the download](docs/INSTALL.md#verify-the-download). If Windows blocks it, leave protections enabled. For the [portable ZIP](docs/INSTALL.md#windows-portable), extract the whole folder and keep `_internal` beside the executable. |
| The Mac download will not open | The same ZIP contains code for both processors. The app is not notarized. Leave Gatekeeper on. See [Mac setup](docs/INSTALL.md#macos). |
| **Checksum mismatch** | Do not open the file. Download the same version again from the [official release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest). If a fresh copy still fails, report the version and package name privately. |
| Linux reports a missing Qt platform plugin | Check [Ubuntu dependencies](docs/BUILD.md#ubuntu-dependencies). Extract the entire TAR.GZ on a local filesystem with permissions and links intact. |

### Local drives

| What you see | What to do |
| --- | --- |
| You need one parked file on another computer | [Find it on the right drive](docs/USING-FILES.md), copy it to a working folder and leave the parked version in place. |
| A drive is missing | Reconnect it, open it in File Explorer and choose **Refresh**. A spare must be on a different local volume from the source. Two folders on C: share the same free space. |
| **Preview moves** is disabled | Choose a source folder. Check the additional GB you entered against usable space on the selected drives. Each spare reserves 64 MiB. |
| A folder has fewer eligible files than expected | Empty files, hidden items, links and many system or cloud files are skipped. Select a smaller folder if the scan limit was reached. [See limits](SECURITY.md#before-your-first-move). |
| Files will not fit despite enough total space | A single file cannot span drives. A 13 GB file cannot fit on two drives with 8 GB free each. FAT32 has a per-file limit below 4 GiB. Try a different selection. |
| Small files take longer than a video | Each file needs a flush and a full read-back. Compare the [two-volume measurements](docs/PERFORMANCE.md). |
| **Resume to verify** or **Needs attention** | Reconnect the same drives and select the row for details. [Resolve the conflict](docs/RECOVERY.md#resolve-a-conflict) before resuming. |
| **Nothing to restore** but files are still on a spare | Check that you are using the same computer and account. Follow [manual recovery](docs/RECOVERY.md#manual-recovery) if the original journal is unavailable. |

### Wireless

Use the [wireless guide](docs/WIRELESS.md) to pair two trusted computers
on the same private network. Keep both apps open while connected.

| What you see | What to do |
| --- | --- |
| **No private IPv4 adapter** | Check the Wi-Fi or Ethernet connection and choose **Refresh**. Guest networks may prevent computers from reaching each other. |
| Invitation expired or connection ended | Check the selected adapter. Share the same parent folder again and enter the new code privately within 10 minutes. Each code works once. |
| Connected but no files appear | Check the account and host folder. New computers need the matching key backup and password. [Recover your library](docs/RECOVERY.md#recover-wireless-files). |
| The host refuses an upload | Existing encrypted files count toward **Storage limit**. Allow room for the encrypted file and the host drive’s 64 MiB reserve. |
| **Free space** is disabled | Check every selected row. Each needs a linked original and a completed **Back up keys** step. A local drive session must also be finished first. |
| **No link** next to a file | The library has no linked local path. This is normal for imported records. Check the original folder before assuming a file is missing. |
| **Open in browser** is unavailable or playback stalls | Select one file and choose **Read**. Only selected formats support browser viewing. Try [a desktop viewer or verified copy](docs/USING-FILES.md#read-a-wireless-file). |
| **Open as folder** fails | Check rclone and the [driver for your platform](docs/USING-FILES.md#read-a-wireless-file), then restart Borrow Space. **Read** and **Save a copy** work without those tools. |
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
identifiers, invitations, viewer links, key backups and passwords.
