<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="docs/INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="docs/RECOVERY.md">Recovery</a>
</p>

# Get help with BorrowSpace

> [!WARNING]
> **A transfer stopped or a file appears missing?** Keep the original folder,
> spare drives, numbered folders and recovery maps intact. Choose **Pause**
> if the app is still working. Start with the [recovery guide](docs/RECOVERY.md).

## Common problems

| What you see | What to do |
| --- | --- |
| I downloaded source code or cannot find the EXE | Download [Windows Setup](docs/INSTALL.md#windows). After installation, open **Start → BorrowSpace**. |
| Windows cannot start the app | [Check the download](docs/INSTALL.md#verify-the-download). If Windows blocks it, leave protections enabled. For the [portable ZIP](docs/INSTALL.md#windows-portable), extract the whole folder and keep `_internal` beside the executable. |
| The Mac download will not open | The same ZIP contains code for both processors. The app is not notarized. Leave Gatekeeper on. See [Mac setup](docs/INSTALL.md#macos). |
| **Checksum mismatch** | Do not open the file. Download the same version again from the [official release](https://github.com/techvoyager-varun/BorrowSpace/releases/latest). If a fresh copy still fails, report the version and package name privately. |
| Linux reports a missing Qt platform plugin | Check [Ubuntu dependencies](docs/BUILD.md#ubuntu-dependencies). Extract the entire TAR.GZ on a local filesystem with permissions and links intact. |
| You need one parked file on another computer | [Find it on the right drive](docs/USING-FILES.md), copy it to a working folder and leave the parked version in place. |
| A drive is missing | Reconnect it, open it in File Explorer and choose **Refresh**. A spare must be on a different local volume from the source. Two folders on C: share the same free space. |
| **Preview moves** is disabled | Choose a source folder. Check the additional GB you entered against usable space on the selected drives. Each spare reserves 64 MiB. |
| A folder has fewer eligible files than expected | Empty files, hidden items, links and many system or cloud files are skipped. Select a smaller folder if the scan limit was reached. [See limits](SECURITY.md#before-your-first-move). |
| Files will not fit despite enough total space | A single file cannot span drives. A 13 GB file cannot fit on two drives with 8 GB free each. FAT32 has a per-file limit below 4 GiB. Try a different selection. |
| Small files take longer than a video | Each file needs a flush and a full read-back. Compare the [two-volume measurements](docs/PERFORMANCE.md). |
| **Resume to verify** or **Needs attention** | Reconnect the same drives and select the row for details. [Resolve the conflict](docs/RECOVERY.md#resolve-a-conflict) before resuming. |
| **Nothing to restore** but files are still on a spare | Check that you are using the same computer and account. Follow [manual recovery](docs/RECOVERY.md#manual-recovery) if the original journal is unavailable. |

## Contact the project

| For | Use |
| --- | --- |
| Possible data loss, exposed personal data or a security issue | [Private report](https://github.com/techvoyager-varun/BorrowSpace/security/advisories/new) |
| Questions about choosing drives or using the app | [Discussions](https://github.com/techvoyager-varun/BorrowSpace/discussions) |
| A reproducible bug or a feature request | [Issue templates](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose) |
| Tests, documentation or a fix | [Contribution guide](CONTRIBUTING.md) |

Share the app version, operating system, drive types and last action.
Replace file names and paths with invented examples. Keep personal files,
journals, recovery maps and drive identifiers out of reports.
