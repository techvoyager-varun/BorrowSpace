<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="INSTALL.md">Install</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a> &nbsp; · &nbsp; <a href="BUILD.md#release-checks">Release checks</a>
</p>

# Update Borrow Space

**Coming from 0.5.0 or earlier?** [Install the current version](INSTALL.md#upgrade)
once. Starting with 0.6.0, open **Guide → App updates** to check for the next
stable release. To make room for a Windows or macOS update instead, see
[Plan space for an operating system update](UPDATES.md).

## Check once

1. Choose **Check now**. Borrow Space contacts the public GitHub release
   service. It shows the new version and package size when one is available.
2. Choose **Download update**. Wait for the app to report that the package
   is verified. Closing the update dialog lets the task continue. Closing
   Borrow Space discards the temporary download.
3. Finish transfers, close file links, unmount the virtual drive and stop
   any background sharing. Back up your files and save a fresh recovery kit.
   Check the [library compatibility notes](INSTALL.md#what-changes-for-an-existing-library).
4. Choose **Install update**, read the prompt and confirm. Reopen the app
   after installation. Check the version in **Guide** before reconnecting
   storage.

## Automatic downloads

Turn on **Check daily and download verified updates automatically** to check
at launch and then when a day has elapsed while the app is running. The app
checks whether an update is due once an hour. A dot beside **Guide** means
a download is ready. You still choose when to install.

| Preference | Default | What stays on the computer |
| --- | --- | --- |
| Daily checks | Off | A local setting and the time of the last scheduled check |
| Download | On request | A temporary folder for this launch, removed on a normal exit |
| Installation | Requires confirmation | Windows Setup or the previous Mac or Linux app folder, as described below |

Clear the checkbox to stop automatic checks. Use **Cancel** to interrupt
an active download. A network request may need to finish before the app
closes. There is no scheduled system task or separate updater service.

## What installation changes

| Platform | After you confirm |
| --- | --- |
| Windows x64 | The app checks the package again, places Setup in a new folder under Downloads and opens it. Complete Setup. A portable installation stays separate. To keep using a portable copy, [download the ZIP](INSTALL.md#windows-portable) manually. |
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
time, client label and requested file, including its platform. The updater
sends no library items, keys, filenames from your storage, device ID,
account credentials or browser cookies. See [Privacy](PRIVACY.md).

## If an update stops

| Message or symptom | What to do |
| --- | --- |
| No newer stable version | Check the running version in Guide. Preview releases and older versions are ignored. |
| Unable to verify the release | Keep using the installed app. Wait for publication to finish and retry. If the error continues, [report the version and platform](../SECURITY.md) without including private data. |
| Update unavailable | Check space for the archive and extracted app. Try again after reconnecting. Networks that require a proxy can use [manual downloads](INSTALL.md). |
| Installation unavailable | Close the running app and use the official installer or archive. Retain your existing app data. Never bypass a system warning. |
