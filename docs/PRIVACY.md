<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="../SECURITY.md">Safety</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Privacy in Borrow Space

**Local moves and imports work offline.** The app has no sign-in,
analytics or automatic crash reporting. **Download** contacts the website
you choose. [Wireless](WIRELESS.md) and [Virtual drive → Add computer](WIRELESS-DRIVE.md)
connect to a computer you pair on your private network.
[Nearby discovery](#nearby-discovery) is optional.

**Borrow Space 0.8.0 [checks GitHub at startup](#checking-for-updates)**
unless you turn automatic checks off. Automatic package downloads are optional.

[Trusted computers](#trusted-computers) are optional for virtual drives. The host must
start sharing explicitly. While it shows **Waiting**, the paired borrower
can connect again without a new invitation. Choose **Stop sharing** to end access.

| Where you put a file | Who can read it |
| --- | --- |
| [Make space](#what-stays-on-disk) | Anyone who can read the spare folder can see the files, their names and the recovery map. |
| [Virtual drive](#virtual-drive) | The local catalog holds names and keys. A storage folder exposes encrypted parts, their sizes and activity. |
| [Virtual drive with a computer](#wireless-locations) | A paired computer can see the connecting address, encrypted part sizes and access patterns. The borrower holds the file names and keys. |
| [Whole-file Wireless](#wireless-storage) | The borrower keeps the names and keys. The host stores encrypted files and can see sizes, counts and access patterns. |
| [Working copy or viewer](#open-with) | Saved copies are ordinary files. A viewer can keep bytes it reads, even after you disconnect. |

## Virtual drive

| Location | What it contains |
| --- | --- |
| `pool.sqlite` in the [app data folder](INSTALL.md#where-recovery-data-lives) | File names, sizes, timestamps, folders, volume identifiers, block locations and **decryption keys**. Anyone who can read this database and the blocks can recover the data. Protect your account and system disk. |
| Each `BorrowSpace-pool-…` folder | A member identifier and encrypted blocks with random names. Someone with drive access can observe sizes, counts and activity. |
| `.bspool` library backup | A password-encrypted snapshot of the catalog and keys. Keep the password and independent file backups separately. |
| [Versioned kits](STORAGE-TOOLS.md#recover-intact-files) | Encrypted snapshots remain in the private folder you choose. Names include a timestamp and generation. A `.bspool.pending` file can remain after interruption. Leave it in place and use only completed kits for recovery. |
| **Save a copy** and **Add files** | Exports and original files remain ordinary files outside the encrypted library. A temporary export can survive a crash. |
| [Folder snapshots](FOLDERS.md) and [rescued files](RECOVERY.md#rescue-complete-files) | Exported files are readable. Exported or rescued `.bsfolder` items contain folder paths and contents. Keep them and any extracted files private. |
| [Check access](STORAGE-TOOLS.md#check-which-files-will-open) | The catalog records the latest offline and protection test for each file, including the storage IDs, revision and test time. These results stay out of recovery kits. Removing a file removes its test records. |
| [Offline and protection copies](STORAGE-TOOLS.md#keep-an-extra-copy) | Extra encrypted blocks occupy space on selected storage until released or removed. Their locations are part of new recovery kits. |

<a id="wireless-locations-in-the-040-preview"></a>

### Wireless locations

The [wireless virtual drive](WIRELESS-DRIVE.md) stores a folder identifier
in the local catalog. Invitations, network addresses and session credentials
are excluded from that catalog and its backup. Keep invitations private.
Someone with access to a clipboard manager may still see copied text.

- **Pairing.** A single-use invitation authorizes one borrower. The
  **Storage ID** on screen displays the first eight characters of the host
  folder’s identifier. It helps you choose the right folder. The app checks
  the full identifier when reconnecting.
- **Interrupted connection.** The paired computers hold a rotating
  reconnect credential in memory. After detecting a dropped connection the
  host of a one-time invitation waits up to 30 seconds. A read or explicit capacity check can retry
  once against the same pinned host and folder. **Stop sharing** ends the
  session. Returning later requires a fresh invitation unless you enabled
  trusted sharing on both computers.
- **Recovery.** The [encrypted library backup](WIRELESS-DRIVE.md#back-up-the-library)
  contains storage IDs, the block map and keys. Protect it separately from
  the password and preserve the encrypted folders on both computers.

The other computer can see the connecting address, encrypted block sizes,
counts and timing. It can stop sharing, delete blocks or refuse access.
It does not receive your catalog, filenames or file keys through this
protocol. Keep independent copies of important data.

Read-only access can keep eight verified blocks in memory. Sequential
reads can request up to six blocks ahead, depending on recent speed and
read size. Closing the reader releases its cache.

### Local mounts

Use [Mount drive](MOUNT.md) and [Open as folder](WIRELESS.md#open-as-folder)
only on a trusted computer. Borrow Space prefers a compatible installed
filesystem driver. With a driver, the mount worker exchanges data with
the desktop app over private pipes.

Windows WebClient and the macOS WebDAV client use a temporary address
on `127.0.0.1`. This creates no LAN share. Other users or apps on the
same computer may see the URL in system mount information. Anyone who
can use that address while the mount is active may read the selected
file or, for a writable drive, read, change or delete library files.
Keep the address out of screenshots, logs and support requests.

WebDAV and [Windows Cloud Files](#open-with) can cache entire files
in readable form. Close all viewers, then choose **Unmount** in Virtual
drive or **Close file** in Wireless. If the mount is busy, close any
preview panes and retry. Unmounting cannot erase copies already cached
by the system or another app.

[Mount settings](MOUNT.md) store the chosen mount mode in the library.
If you opt in, the app can reopen the mount at launch. A recovery kit
can contain folder names and paths inside the virtual drive. It excludes
mount preferences. [Automatic balance](BALANCE.md#automatic-balance)
rules last for one session and can change which devices hold a file.

### Nearby discovery

[Make visible](SHARING.md) advertises a temporary random number, mode and
port on the selected private network for up to two minutes. Other devices
can see your address. The announcements contain no invitation, saved
identity, path, storage ID or key. **Find nearby** listens for announcements
on UDP port 48621. It keeps results in memory and sends no probes.

When you request an invitation, the two computers exchange fresh public
certificates directly. Compare all eight groups on both screens. After
both approvals the host sends the invitation through the verified TLS
connection. A saved pairing uses discovery only to suggest an address.
It still verifies the certificates saved on both computers.

**Keep sharing** stops discovery and keeps the current host running after
the main window closes. The tray or small window can show connection
status and bytes used. Choose **Stop sharing** there to end access.

### Trusted computers

An invitation works once. [Remembering a computer](TRUSTED.md) requires a separate
approval for the same **Storage ID**. Before approving, compare the
displayed borrower certificate code on both computers.

| Where | What is visible or stored |
| --- | --- |
| Private network | Trusted sharing uses mutual TLS 1.3 on the selected private address, TCP port 48620. Each side verifies the other’s saved certificate. The host listens until you stop sharing. |
| Local app data | The `trusted` directory has one `.bst` record per role and shared folder. File names reveal the role and storage ID. The encrypted record contains this computer's private key, both public certificates and, on the borrower, the host’s original private address. |
| Passwords and backups | The app asks for a local password to unlock a pairing. Invitations and pairing records stay out of the library backup. The app never sends the local password or private key to the other computer. |
| Space requests | A host may request an amount of storage back for the current session. The borrower receives the remaining byte count when connecting or refreshing. The host does not receive the file list or chosen destinations. |
| Optional [automatic reconnect](TRUSTED.md#automatic-reconnect) | A local `.ask` file next to the pairing remembers only that the app should ask to unlock that location. It contains no password. After you unlock it, Borrow Space can retry that trusted computer while **Virtual drive** stays open. Cancel the prompt to skip the session. |

Trusted sharing does not start with the operating system. Certificates
expire after one year. **Forget** removes the local record and its reconnect preference, and **Revoke
pairing** also stops active trusted sharing on the host. If the borrower
computer is lost, revoke its access on the host. Keep the app data folder
out of cloud sync. Old copies of a pairing record can remain in OS backups.

### Downloads and viewers

**Download** makes an HTTPS request only after you start it. DNS providers
can see the requested domain. The site and any redirect destinations can
see your IP address and requests to them. Borrow Space does not keep a
download history or store URLs in the catalog. A URL can still be present
in the clipboard, browser history or the operating system.

[Files → Transfers](TRANSFERS.md#what-stays-on-disk) keeps unfinished jobs in
the local catalog. It records file names, sizes, source fingerprints,
keys, block locations and progress. A job can occupy storage while paused.
Resume or discard it explicitly. Recovery kits exclude unfinished jobs.

Browser access creates a temporary read-only link on this computer.
Keep the link private. [Open with…](#open-with) gives a viewer read-only
access to the selected file. A writable mount gives local apps access to the
whole library, including deletion. Close open files and unmount when you
finish. The operating system and other apps may retain cached data.
Deleting a file does not guarantee secure erasure of its bytes.

[Setup and library recovery](VIRTUAL-DRIVE.md) · [Storage design](HOW-IT-WORKS.md#virtual-drive)

## What stays on disk

| Location | Contents | How long it stays |
| --- | --- | --- |
| Local journal | Full paths, volume IDs, file metadata, SHA-256 checksums, progress and errors | While a session is active, including while paused or parked |
| Each spare drive | Readable files and a `RESTORE.json` map with a session ID, file sizes and paths | Until restore and cleanup succeed |
| **History** | Session start time, total bytes and number of files moved | Up to 20 completed sessions, or until you clear history |
| [Open with…](#open-with) preferences | File extension and viewer identifier or path | Until you [change or clear the choice](USING-FILES.md#remember-or-change-a-viewer). Clearing history leaves these preferences intact. |
| [WebDAV caches](#local-mounts) | Readable file data, potentially complete files | The operating system controls retention. Cached bytes may remain after unmounting. |
| [Temporary Windows file](#open-with) | The selected name and any bytes Windows caches in the local temporary folder, potentially the whole file | Until access closes and cleanup succeeds. A busy file or crash can leave readable data behind. |
| **Save a copy** or **Save and open…** folder | An independent, unencrypted working copy with the same filename | Until you remove it yourself, even after restoring the session |

Find `sessions.sqlite` in your [platform’s local data folder](INSTALL.md#where-recovery-data-lives).
Keep it intact until recovery finishes. The app needs the full paths to
restore your files automatically.

### What someone can see on a spare drive

- **Sessions started in 0.1.1 or later** use map version 2. It omits the
  source drive ID and top-level folder path. File names and subfolder names
  remain visible. A map may list planned files that have yet to arrive.
- **Sessions started in 0.1.0** keep version 1 maps after an upgrade. These
  contain full original paths and the source volume ID.
- **Interrupted transfers** can leave several copies, partial files or maps.
  Follow the [recovery guide](RECOVERY.md) before removing anything.

### After a restore or undo

Borrow Space removes the session's file records and keeps totals only.
Files marked **Never moved** are excluded. An undo with no moved files
leaves no summary. Opening an older journal converts completed 0.1.0 records
to summaries while preserving active recovery data.

Choose **History → Clear history** to remove those summaries. Active sessions
and files on your drives stay in place. The app uses
[SQLite secure deletion](https://www.sqlite.org/pragma.html#pragma_secure_delete)
to reduce remnants in the database. It cannot guarantee erasure from an SSD,
snapshots, backups or previous copies of the journal.

## Wireless storage

Opening **Wireless** lists local network adapters. **Share space** starts
a listener on the chosen private IPv4 address. **Connect** uses a single-use
invitation containing that address, a port, a certificate fingerprint and a
secret. The invitation expires after 10 minutes if unused. A paired connection
can last longer. No public directory is involved.

| Location | What stays there | When it changes |
| --- | --- | --- |
| Host’s `BorrowSpace Wireless` folder | A `vault-id` and randomly named, encrypted `.bsw` files | **Stop sharing** ends access. The files stay until returned. |
| Borrower’s `wireless.sqlite` | Names, sizes, modification times, checksums, storage IDs, file keys and key backup status | Kept beside `sessions.sqlite`. A successful **Bring back** or **Return space** removes that file’s record. |
| Linked local original | Its path, volume and file ID are also in `wireless.sqlite` | **Free space** clears the link after removing the verified original. |
| Your `.bskeys` backup | A password-protected snapshot of the connected library’s keys, names, checksums and metadata, without original paths or file contents | Remains wherever you saved it. Later changes do not update old backups. |

**Protect the borrower’s account.** Borrow Space does not encrypt the local
databases. Anyone with the library and matching host files can recover the
contents. Keep the key backup and password separate. **Clear history** only
removes local session summaries. It leaves wireless records and backups intact.

The borrower encrypts each file before sending it over TLS. The host sees
the borrower’s network address, transfer timing and which encrypted ranges
are read. The host can withhold, change or lose the stored data. Keep an
independent file backup and review the [trust limits](../SECURITY.md#wireless-storage).

## Opening a wireless file

**Read** fetches authenticated blocks on demand. Between reads the built-in
reader keeps up to 8 MiB of decrypted blocks in memory. **Open in browser**
makes one decrypted file available through a temporary HTTP link on
`127.0.0.1` on the borrowing computer. Keep that link private.
**Open as folder** provides one read-only path using the same
[desktop options](#open-with) as **Open with…**.

Browsers, players and other local programs can read the entire file, cache it,
download it or record its name and link. Close viewers, then choose **Close file**
to end access. Closing the file cannot erase a viewer’s history or copies.
Clipboard managers and clipboard sync can also retain invitations.

## Open with

In **Virtual drive** and **Wireless**, the [Open with…](USING-FILES.md#open-with)
list comes from this computer. Borrow Space stores a remembered extension
and app identifier or program path in the local `sessions.sqlite` database.
It leaves your system defaults unchanged. No viewer preferences are sent to
the computer sharing space.

- **Direct stream** passes the selected browser or player a temporary
  link on `127.0.0.1` as a launch argument. Other local programs may see
  that link and use it while active. A browser can retain the link in
  history or download the file. Borrow Space asks you to choose a browser
  before sending it a link unless you saved that choice for the file type.
- **Windows Cloud Files** can supply one temporary file on a fixed local
  NTFS drive outside synced folders. This requires no cloud account or
  upload. Windows can store some or all of the file in readable form in
  your temporary folder. Borrow Space tries to remove the temporary file
  when you end access. A crash or an app holding the file open can leave
  readable data on disk.
- **A read-only mount** exposes one file through a filesystem driver
  or [local WebDAV](#local-mounts). Other programs with access to the
  temporary path or WebDAV address can also read the file.
- **[Save and open…](USING-FILES.md#save-and-open)** writes a full,
  unencrypted copy in a folder you choose. It stays there even if the
  viewer fails to launch. Remove it yourself when finished.

Close the viewer, then choose **Close link** or **Unmount** in Virtual
drive, or **Close file** in Wireless. If a file is busy, close any apps
using it and retry. Ending access stops new requests through Borrow
Space. Viewers can retain history, cached data or extracted files.

## Other apps and devices

Choose private folders outside shared or synced locations. Borrow Space skips
many known cloud folders and offline placeholders, but custom sync locations
can still appear. File pickers, indexing, antivirus, backup tools and operating
systems may keep records or contact their own services. **Save a copy** leaves
a readable file in the folder you choose. Borrow Space does not add that path
to session history.

## Checking for updates

| App | When Borrow Space contacts GitHub |
| --- | --- |
| 0.6.0 and 0.6.1 | When you request an update check or enable the combined daily check and download option. |
| 0.6.2 and later | At each normal launch and daily while the app stays open, unless you disabled automatic checks. Package downloads require a separate choice. Your previous opt-in or opt-out carries over. |

To stop automatic requests in 0.6.2 or later, open **Guide → App updates**
and clear **Check for updates automatically** on each computer. **Check now**
still works. The app stores your choice and the last automatic download
attempt time in `update-check` in your
[app data folder](INSTALL.md#where-recovery-data-lives). If the file is
missing, startup checks default to on. If the file exists but cannot be
read or understood, automatic checks stay off.

Checks request release details from `api.github.com` over HTTPS. For a
newer version the app also requests a checksum list and its signature
from GitHub. GitHub can see your IP address, request time, client label
and requested files. Downloading a package reveals its target platform.
These requests contain no library records, local paths, pairing credentials
or file contents. [Learn how updates are verified](APP-UPDATES.md).

## Website and downloads

The [website demo](https://techvoyager-varun.github.io/BorrowSpace/) uses
fixed examples. It never opens your files. Reloading resets the simulation.
The [local move demo](https://techvoyager-varun.github.io/BorrowSpace/#demo),
[virtual drive walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo),
[wireless drive walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo),
[virtual drive overview](https://techvoyager-varun.github.io/BorrowSpace/#overview-demo),
[Open with walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#open-with-demo)
and [offline walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo)
are MP4 recordings served from the same site.
The site serves its own assets. All demos, downloads and verification
tools work with website counts disabled.

### Website counts

The [official website](https://techvoyager-varun.github.io/BorrowSpace/)
counts visits when the page becomes visible. No click or sign-in is needed.
These counts are separate from the desktop app.

| Activity | How the site counts it |
| --- | --- |
| Open the site | One visit per browser profile per UTC day. A background tab waits until you view it. |
| Reload or open another tab | The same browser shares its daily record across tabs. |
| Choose a download | The first package click of the day counts toward download interest. Each distinct package counts once that day. |
| [Exclude this browser](https://techvoyager-varun.github.io/BorrowSpace/#exclude-me) | The site saves the exclusion before counting and removes the daily record. Existing exclusions still apply. |

You can change this setting in the [website privacy controls](https://techvoyager-varun.github.io/BorrowSpace/#counts).
It applies to one browser profile. Clearing site data also clears the exclusion.
The site respects Global Privacy Control and Do Not Track. It skips known
automated browsers and does not count visits when local storage or the Web
Locks API for coordinating tabs is unavailable.

**What stays in the browser.** Local storage holds the UTC date and package
flags, replaced on the next counted day, plus any privacy choice you make.
There is no visitor ID.

**What reaches the counter.** The [website code](../site/src/counts.js) sends
the event type, a broad source such as GitHub or search, the package category,
the release version and two first-event flags. It sends no page URL, search
terms, raw referrer, cookies, file details or account identifier.

Cloudflare processes the network request, including the IP address, and
supplies an approximate country. The counter saves **daily totals only**,
in separate groups for sources, countries, packages and versions. It stores
no IP addresses, request headers or individual event history. The report
groups countries with fewer than five visits on a day together. Daily
totals expire after 400 days. Past totals cannot be traced back to an
individual browser. See [Cloudflare's privacy policy](https://www.cloudflare.com/privacypolicy/).

**How to read the numbers.** The same person may use more than one browser
or return on another day. Blocked requests and some automated traffic can
affect totals. A click cannot confirm that a download finished or that the app
was installed. Direct GitHub downloads and in-app updates bypass the website.
GitHub keeps separate package totals that can include tests and updates.
### Checking a package

**[Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)**
is optional. Select a Borrow Space download to compare its contents with
the published SHA-256. Your browser reads the selected package locally.
The page sends no file contents, filenames or hashes to a server. The
[checker](../site/src/verify.js) clears the selection and stores no result.

[GitHub Pages logs visitor IP addresses](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection).
Downloads, issues and discussions are covered by
[GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
You can install and use the app directly from GitHub without visiting the site.

## How we check this

[Desktop tests](../tests/test_privacy.py) check imports, remote file drops
and Python socket events during startup and a local file transfer.
[Discovery](../tests/test_nearby.py), [background sharing](../tests/test_sharing_ui.py),
[pairing](../tests/test_wireless_peer.py) and [virtual drive reconnection tests](../tests/test_pool_peer.py)
use loopback connections. [Mixed library tests](../tests/test_pool_wireless.py)
check the stored catalog, encrypted objects and recovery process.
[Trusted sharing tests](../tests/test_trusted_hosts.py) exercise approval,
reconnection, session limits and compatibility with older invitations.
[Wireless file tests](../tests/test_wireless_library.py) exercise key recovery,
changed files and on-demand reads.
[Download tests](../tests/test_pool_download.py) exercise HTTPS with
generated certificates and disposable data. [Virtual drive tests](../tests/test_pool_store.py)
cover file verification, cleanup and withholding incomplete imports.
[Browser tests](../site/tests/landing.mjs) inspect requests and browser
storage. [Counter tests](../site/tests/counts.mjs) check visibility, exclusions,
duplicate clicks and failures with intercepted requests.
[Journal tests](../tests/test_journal.py) cover migration, record
deletion and interrupted transactions. These checks cover specific behaviors
and cannot guarantee how every system is configured.

[Report sensitive issues privately](../SECURITY.md). Share invented examples
and leave out real files, paths, databases, maps, invitations, links and keys.
