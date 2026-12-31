<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a> &nbsp; · &nbsp; <a href="BUILD.md#release-checks">Release checks</a>
</p>

# Update Borrow Space

Check your version in **Guide**. Update each computer separately.

| Your version | How to get an update |
| --- | --- |
| **0.6.2 or later** | Look for the [update notice](#update-from-the-notice) when you open Borrow Space. You can also choose **Guide → App updates → Check now**. |
| **0.6.0 or 0.6.1** | Open **Guide → App updates → Check now**. [Follow the steps below](#check-once). Automatic checks are off unless you enabled them. |
| **0.5.0 or earlier** | [Install a newer version manually](INSTALL.md#upgrade) once to get the in-app updater. |

**Before updating**, finish transfers and close any files in other apps.
In Borrow Space, choose **Close link**, **Unmount** or **Close file** and
stop sharing. Back up your files and save a fresh recovery kit.
Check the [library compatibility notes](INSTALL.md#what-changes-for-an-existing-library).

## Check once

In **0.6.0 and 0.6.1**, open **Guide → App updates**.

1. Choose **Check now** to see the latest stable version and package size.
2. Choose **Download update** and wait for verification. If the app already
   has a verified package, skip this step.
3. Choose **Install update** and confirm. On Windows, complete Setup.
4. Reopen Borrow Space and check the version in **Guide** before reconnecting
   storage.

## Update from the notice

Starting with **0.6.2**, Borrow Space checks GitHub in the background when
you open the app and daily while it stays open. The notice shows the
version and download size of a newer stable release.

| Choose | What happens |
| --- | --- |
| **Update now** | Borrow Space downloads and verifies the package, then closes to install it. Your operating system may ask for permission. Reopen the app afterward and check the version in **Guide**. |
| **Later** | Hide the notice for this version until you reopen the app. A dot next to **Guide** means the update is still available under **App updates**. |
| **Cancel** | Stop a check or download before installation starts. Wait for any network request to finish. |

**Windows portable** shows **Open Setup** for a separate installation.
To stay portable, [get the ZIP manually](INSTALL.md#windows-portable).
**Source checkouts** show **Install guide**.

## Automatic downloads

Open **Guide → App updates** on each computer to choose how it checks
for releases.

| Setting in 0.6.2 and later | Default | Effect |
| --- | --- | --- |
| **Check for updates automatically** | On | Clear this to stop startup and daily checks. You can still choose **Check now**. |
| **Download verified updates automatically** | Off | Enable this to fetch a package automatically up to once a day. You still choose when to install. |

**0.6.0 and 0.6.1** combine both options in **Check daily and download
verified updates automatically**. If you enabled that setting, both options
stay on after upgrading. An explicit opt-out stays off.

If you choose **Update now** from **Guide → App updates**, keep the dialog
open until installation starts. Closing it during that download cancels
the request. An automatic download can continue in the background.
Quitting Borrow Space discards temporary downloads. There is no scheduled
system task or separate updater service.

## What installation changes

| Platform | What to expect |
| --- | --- |
| Windows x64, installed | In 0.6.0 and 0.6.1, follow the Setup prompts. Starting with 0.6.2, **Update now** runs Setup with a progress window. |
| Windows x64, portable | Setup installs a separate copy. To stay portable, extract the [new ZIP](INSTALL.md#windows-portable) into a fresh folder. |
| macOS · Intel or Apple silicon | Borrow Space checks the bundle identifier, version and ad hoc signature. On a writable, supported filesystem it exchanges the app with the extracted replacement. The previous bundle stays in an adjacent folder. |
| Ubuntu x64 | The app checks the extracted folder and switches it into the same location. The old folder stays beside it. The Applications shortcut still points to the same path. |
| Source checkout | Follow the [build guide](BUILD.md). The updater cannot replace a checkout or a Python installation. |

The old app is useful for diagnosis. **An older version may be unable to
read a newer library.** Never overwrite your profile with an earlier copy
to make an old app launch. If the app is renamed, running from an archive,
on a read-only disk or in an unsupported location, follow the
[manual installation guide](INSTALL.md).

## Verification and privacy

The [release checker](../src/borrowspace/release_check.py) accepts stable
versions newer than the running version. It authenticates the exact bytes
of `SHA256SUMS.txt` with the built-in Ed25519 public key and detached
`SHA256SUMS.txt.sig`. Four versioned filenames must match. The platform
package must also match GitHub's digest, the advertised length and the
signed SHA-256 value. A mismatch stops the update.

The public key for this release is
`7ad58fc22d9d685ce78c30737291d6c218fc3e95dccd86b37b4500f269e17eb9`.

This signature covers the package list. Windows publisher signing and
Apple notarization remain separate. Keep operating system protections on.
The website also verifies the signature and package hashes before deployment.

Update requests go to GitHub over HTTPS. GitHub can see the network address,
time, client label and requested release files. Downloading a package
also reveals which platform it targets. The updater
sends no library items, keys, filenames from your storage, device ID,
account credentials or browser cookies. See [Privacy](PRIVACY.md).

## If an update stops

| Message or symptom | What to do |
| --- | --- |
| No notice at startup | Check **Guide → App updates**. If automatic checks are off, choose **Check now**. An unreadable or damaged preference file also turns off automatic checks. |
| Finish transfers, unmount drives and stop sharing | Close open files and links, stop background sharing and finish the active operation. Choose **Update now** again when the app is idle. |
| No newer stable version | Check the running version in Guide. Preview releases and older versions are ignored. |
| Couldn’t verify this release | Keep using the installed app. Wait for publication to finish and retry. If the error continues, [report the version and platform](../SECURITY.md) without including private data. |
| Update unavailable | Check space for the archive and extracted app. Try again after reconnecting. Networks that require a proxy can use [manual downloads](INSTALL.md). |
| Couldn’t install this update | Close the running app and use the official installer or archive. Retain your existing app data. Never bypass a system warning. |

Need room for a Windows or macOS update? See
[Plan space for an operating system update](UPDATES.md).
