<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="../CONTRIBUTING.md">Contributing</a> &nbsp; · &nbsp; <a href="PERFORMANCE.md">Benchmarks</a>
</p>

# Build Borrow Space

To use the prebuilt app, follow the [installation guide](INSTALL.md).
To build it yourself, install [CPython 3.12](https://www.python.org/downloads/)
and [uv](https://docs.astral.sh/uv/getting-started/installation/) on the
target operating system. Windows can produce both an installer and a portable ZIP.

**[Download 0.8.0](../README.md#downloads)** for the published app.
Record the commit with `git rev-parse HEAD` when sharing test results.
Keep local builds separate from downloaded packages.

| Build target | CI runner | Files written to `dist/` |
| --- | --- | --- |
| Windows x64 · Setup | `windows-latest` | `BorrowSpace-0.8.0-windows-x64-setup.exe` |
| Windows x64 · portable | `windows-latest` | `BorrowSpace-0.8.0-windows-x64.zip` |
| Ubuntu 24.04 x64 | `ubuntu-24.04` | `BorrowSpace-0.8.0-linux-x64.tar.gz` |
| macOS, Apple silicon and Intel | `macos-15-intel` builds the ZIP. Both it and `macos-26` run it. | `BorrowSpace-0.8.0-macos-universal2.zip` |

Use the [0.8.0 tag](https://github.com/techvoyager-varun/BorrowSpace/tree/v0.8.0)
for the matching source. Independently built binaries may differ from the
published downloads. The release checksums apply to GitHub's four packages.

> [!IMPORTANT]
> Test in a separate account with disposable files. A normal launch uses
> your account's existing library and [checks GitHub for updates](APP-UPDATES.md#automatic-downloads)
> unless automatic checks are off. Starting a resumable transfer, importing a
> folder or storing extra copies upgrades the catalog to [format 3](INSTALL.md#what-changes-for-an-existing-library),
> which 0.4.0 cannot open. Creating a directory in the writable mount
> upgrades the catalog to format 4. This requires 0.6.0 or later.

## App names in current builds

The app appears as **Borrow Space**. Release filenames, the repository
name and [recovery folders](INSTALL.md#where-recovery-data-lives) keep
their existing spelling. This lets users upgrade from the earlier
`BorrowSpace` app without relocating existing session data or keys.

| Platform | Where to find the app after building |
| --- | --- |
| Windows Setup | **Start → Borrow Space** and **Installed apps → Borrow Space**. The program runs from `%LOCALAPPDATA%\Programs\BorrowSpace\Borrow Space.exe`. |
| Windows portable | `Borrow Space\Borrow Space.exe` inside the extracted ZIP |
| macOS | `Borrow Space.app` inside the extracted ZIP |
| Ubuntu | `Borrow Space/Borrow Space` inside the extracted TAR.GZ. The packaged app offers [optional menu registration](INSTALL.md#ubuntu) in **Guide**. |

## Ubuntu dependencies

For Qt's X11 backend, use X11 or XWayland. The following packages match
the [CI workflow](../.github/workflows/ci.yml). The last command adds the
virtual display and authentication utility for headless native tests.

```sh
sudo apt-get update
sudo apt-get install --no-install-recommends \
  libegl1 libgl1 libxkbcommon0 libdbus-1-3 libx11-xcb1 libxcb-cursor0 \
  libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
  libxcb-render-util0 libxcb-shape0 libxcb-xfixes0 libxcb-xkb1 \
  libxkbcommon-x11-0 libxrender1 libfontconfig1 libsm6 libice6
sudo apt-get install --no-install-recommends xvfb xauth
```

## Run from source

From the repository root, select the installed interpreter for this shell.
CI uses uv 0.12.20 with Python downloads disabled.

**Windows PowerShell**

```powershell
$env:UV_PYTHON = "3.12"
$env:UV_PYTHON_PREFERENCE = "only-system"
$env:UV_PYTHON_DOWNLOADS = "never"
```

**Ubuntu**

```sh
export UV_PYTHON=3.12 UV_PYTHON_PREFERENCE=only-system UV_PYTHON_DOWNLOADS=never
```

**macOS**

Use the [Python 3.12.10 macOS 64-bit universal2 installer](https://www.python.org/downloads/release/python-31210/)
from python.org. Its framework includes both processor architectures.
Select it in Terminal and check that both are present.

```sh
framework=/Library/Frameworks/Python.framework/Versions/3.12
export UV_PYTHON="$framework/bin/python3.12"
export UV_PYTHON_PREFERENCE=only-system UV_PYTHON_DOWNLOADS=never
/usr/bin/lipo "$framework/Python" -verify_arch x86_64 arm64
```

**Intel Macs only** · Install the Xcode command line tools, Rust and
Homebrew’s `openssl@3` before syncing. The locked version of
[cryptography](https://cryptography.io/en/50.0.0/installation/) builds
from source on Intel. Use static libraries so the app can run on Macs
without Homebrew. Rebuild once if you have an existing environment.

```sh
export OPENSSL_DIR="$(brew --prefix openssl@3)"
export OPENSSL_STATIC=1 CRYPTOGRAPHY_BUILD_OPENSSL_NO_LEGACY=1
uv sync --frozen --no-cache --reinstall-package cryptography
```

Apple silicon uses the published arm64 wheel when running from source.

**All platforms** — Install the locked dependencies and launch the app.

```sh
uv sync --frozen
uv run --frozen python -m borrowspace
```

Choose **Try a sample** to explore a simulated move and restore. Close the
window before continuing.

## Check the build

```sh
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q -rs
uv run --frozen python -m borrowspace --smoke-test
uv run --frozen python -m borrowspace --wireless-smoke-test
```

The wireless check starts a loopback-only host in a temporary directory,
stores synthetic bytes through TLS, reads across a block boundary and
returns the host space. It requires neither Wi-Fi nor a mount. To test
**Open as folder** with a whole wireless file and a split virtual file,
set `BORROWSPACE_TEST_MOUNT=1` for the test process and run
`uv run --frozen pytest -q -rs tests/test_wireless_mount.py`.

The offline smoke test renders the sample screen and moves a generated
file out and back in a temporary folder. It also imports the file into a
virtual drive, reads a range, exports a verified copy and checks cleanup.
For tests across separate drives, see [Contributing](../CONTRIBUTING.md#test-file-transfers).

### Test the virtual drive

The [virtual drive](VIRTUAL-DRIVE.md) suite checks storage, recovery,
HTTPS imports, mount callbacks and the desktop UI with disposable files.
Run the [interruption and availability checks](../CONTRIBUTING.md#test-the-virtual-drive)
before packaging. Include a catalog upgrade and a recovery from a fresh
kit when testing with physical devices.

The [system client tests](../tests/test_native_mount.py) simulate
platform calls. Run them alongside the [local WebDAV server](../tests/test_local_dav.py)
and [writable library](../tests/test_dav_store.py) tests.

```sh
uv run --frozen pytest -q -rs tests/test_native_mount.py tests/test_local_dav.py tests/test_dav_store.py tests/test_native_access.py
```

For live WebDAV mounts, use a trusted Windows or macOS computer and set
the variable below before running the same command. The [integration
tests](../tests/test_native_access.py) use disposable files, check a
read-only path and exercise writes, renames, deletion and remounting.

| Platform | Command |
| --- | --- |
| Windows PowerShell | `$env:BORROWSPACE_TEST_NATIVE_MOUNT = "1"` |
| macOS | `export BORROWSPACE_TEST_NATIVE_MOUNT=1` |

The Windows WebClient service or built-in macOS WebDAV client must be
available. [WebDAV](PRIVACY.md#local-mounts) can cache readable files
and expose the mount URL to other local users. Omit it from test reports.
Windows may limit file access to 50,000,000 bytes.

For a [compatible filesystem driver](VIRTUAL-DRIVE.md#writable-mounts)
already on the computer, set `BORROWSPACE_TEST_POOL_MOUNT=1` and run
`uv run --frozen pytest -q -rs tests/test_pool_mount.py tests/test_file_mount.py`.
These tests cover writable drives and read-only access to ZIP entries.
On Ubuntu Desktop, the system FUSE 3 route needs `fusermount3` and
access to `/dev/fuse`. Minimal installations can lack these.

Run the [Windows temporary file tests](../tests/test_windows_file.py)
separately with `uv run --frozen pytest -q -rs tests/test_windows_file.py`.
These tests exercise the built-in Windows Cloud Files APIs directly.
Live tests need 64-bit Windows, Python 3.12.4 or later and a local, fixed
NTFS temporary folder outside sync roots. They exercise real temporary
files. Check the skip reasons before reporting coverage.

The [browser](../tests/test_browser_viewers.py), [folder snapshot](../tests/test_folder_open.py)
and [chooser](../tests/test_open_with.py) tests cover app selection,
bounded reads and explicit copy handling. A simulated viewer or loopback
test does not establish compatibility with a particular desktop application.

For an independent check on two local volumes, pass two existing folders
on different drives to the [pool benchmark](../tools/benchmark_pool.py).
It uses temporary subfolders, a generated stream and a fresh catalog
connection for the full readback. It does not download from a server.

```sh
uv run --frozen python tools/benchmark_pool.py /path/on/laptop /path/on/spare
```

## Package and test the archive

Run the command for your platform. These examples opt into the same second
smoke test that CI runs with the native Qt backend. For an offscreen-only
build, leave `BORROWSPACE_NATIVE_TEST` unset and run
`uv run --frozen python packaging/build.py`.

**Windows PowerShell**

Install [Inno Setup 6](https://jrsoftware.org/isdl.php) in its default
location under `Program Files (x86)` to build Setup. CI uses the compiler
on the Windows image. Omit `--windows-setup` for a portable ZIP only.

```powershell
$env:BORROWSPACE_NATIVE_TEST = "1"
uv run --frozen python packaging/build.py --windows-setup
```

**Ubuntu 24.04**

```sh
BORROWSPACE_NATIVE_TEST=1 xvfb-run -a uv run --frozen python packaging/build.py
```

**macOS**

Build the universal archive from an Intel Mac using the environment above.
To run the app or tests on Apple silicon, use the source instructions or
the universal ZIP. No compiler or Homebrew installation is needed to open it.

```sh
BORROWSPACE_NATIVE_TEST=1 uv run --frozen python packaging/build.py
```

The [build script](../packaging/build.py) checks the version against
`pyproject.toml` and runs PyInstaller with the [desktop specification](../packaging/BorrowSpace.spec).
It extracts the archive into a fresh folder, checks the executable,
assets, licenses and Qt plugins, then launches the extracted app.

The [Windows installer](../packaging/BorrowSpace.iss) uses that same staged
folder and reads its version from the executable. A clean Windows runner
[tests installation, upgrades and reinstalls](../packaging/test_setup.ps1), compares the installed
files with the ZIP, checks the Start shortcut and Installed apps version,
launches the GUI and runs the uninstaller. It checks that a fixture in
the separate app data folder survives. The test runs only on hosted CI.

### Inside the universal Mac archive

| Extension | Intel input | Apple silicon input |
| :--- | :--- | :--- |
| CFFI | CPython 3.12 x86_64 wheel | CPython 3.12 arm64 wheel |
| cryptography | Local Intel build with statically linked OpenSSL | PyCA arm64 wheel for the CPython 3.11 stable ABI, compatible with 3.12 |

The build checks each downloaded wheel’s size and SHA-256 against
[uv.lock](../uv.lock). It combines each pair of extensions with `lipo` in
a temporary folder before PyInstaller signs the app. The installed
extensions stay unchanged. A reference to a Homebrew OpenSSL library
means the Intel build needs the clean sync above.

Both Mac runners execute the Python suite. The Intel runner builds and
tests the ZIP. A separate Apple silicon job downloads that exact artifact
and checks its SHA-256. Both verify the ad hoc signature and both
architectures in every Mach-O file, then start the extracted app with
native Cocoa, offscreen Qt and the encrypted loopback test.

Each build writes `dist/SHA256SUMS.txt` with one line per download.
Use a fresh output directory to avoid mixing builds.

## Check a download manually

Prefer a graphical check? Use [Check my download](https://techvoyager-varun.github.io/BorrowSpace/#verify)
for the current release. To verify independently, save the package and its
matching [checksum file](https://github.com/techvoyager-varun/BorrowSpace/releases/download/v0.8.0/SHA256SUMS.txt)
in one folder. Run the matching command from that folder. On a mismatch
or error, stop. A hash match alone cannot identify the publisher.

<details>
<summary><strong>Windows · PowerShell</strong></summary>

Choose the setup filename below, or set `$file` to
`"BorrowSpace-0.8.0-windows-x64.zip"` for the portable build.

```powershell
& {
    $file = "BorrowSpace-0.8.0-windows-x64-setup.exe"
    $lines = @(Get-Content -LiteralPath ".\SHA256SUMS.txt" -ErrorAction Stop |
        Where-Object { $_.EndsWith("  $file", [StringComparison]::Ordinal) })
    if ($lines.Count -ne 1) { throw "Expected exactly one checksum for $file." }
    $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($lines[0] -ne "$hash  $file") { throw "Checksum mismatch. Do not open this file." }
    "Verified $file"
}
```

</details>

<details>
<summary><strong>Ubuntu and macOS · Terminal</strong></summary>

**Ubuntu**

```sh
archive=BorrowSpace-0.8.0-linux-x64.tar.gz
awk -v name="$archive" 'NF == 2 && $2 == name { line = $0; n++ }
    END { if (n == 1) print line }' SHA256SUMS.txt | sha256sum -c -
```

**macOS**

```sh
archive=BorrowSpace-0.8.0-macos-universal2.zip
awk -v name="$archive" 'NF == 2 && $2 == name { line = $0; n++ }
    END { if (n == 1) print line }' SHA256SUMS.txt | shasum -a 256 -c -
```

Expect **OK** beside the exact filename you downloaded.

</details>

## Recreate the walkthrough

### Take files offline

The [59-second video](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo)
uses the app's Qt controls, simulated drives and a TLS connection on one
computer. It demonstrates the checks in the app. For the actual test sizes,
see [offline verification](PERFORMANCE.md#offline-access-and-resume-in-050).

1. Split a generated video across a disposable virtual drive and a test
   host. Add another local drive that can hold the missing parts.
2. In **Files → Check access**, choose **Local only**, select the video and
   choose **Prepare offline**. Review the plan and run **Prepare and test**.
3. Stop sharing on the host. Choose **Refresh**, then **Files → Check
   access → Local only**. Select the video and choose **Test offline**.
   Open the video and seek near the end. Compare a saved copy with the
   generated original.

### Record the other walkthroughs

On Windows, install FFmpeg with the `libx264` encoder and put `ffmpeg` on
your path. Run the recorder for the walkthrough you need from the repository
root. Review the rendered media before committing it.

#### Open with

The [Open with recorder](../tools/record_open_with.py) renders the real Qt
picker with sample files and simulated viewers. It never launches a viewer
or mounts a drive. Use the desktop checks above for real file access.

```powershell
uv run --frozen python tools/record_open_with.py --stills "$env:TEMP\BorrowSpace-open-stills"
uv run --frozen python tools/record_open_with.py --output-dir "$env:TEMP\BorrowSpace-open-video"
```

Check the PDF viewer, **Unmount**, **Direct stream** and **Close link**
captions. Run the recorder without options to replace the
[MP4](../site/public/open-with.mp4) and [poster](../site/public/open-with.webp).
Keep the [website transcript](../site/index.html) in sync with the video.

#### Overview and storage locations

Use the [Overview recorder](../tools/record_overview.py) on Windows with
Segoe UI installed. Preview the key frames, then encode the full
[0.6.0 walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#overview-demo)
in a separate directory.

```powershell
uv run --frozen python tools/record_overview.py --stills "$env:TEMP\BorrowSpace-preview"
uv run --frozen python tools/record_overview.py --output-dir "$env:TEMP\BorrowSpace-video"
```

The recorder captures hidden Qt widgets. It creates a temporary library
with generated data, two simulated volumes and an in-memory computer.
The actual storage engine verifies the file, moves parts to the simulated
USB drive and checks the file bytes after the move. Timing is illustrative.

| Review point | Expected result |
| --- | --- |
| Overview | Select the Wi-Fi computer and search for `bay`. Only `Trip/Bay.mp4` remains. |
| Balance storage | The laptop starts with about 8.8 MB free. After a reviewed, one-time move, it has at least 18 MB free. |
| Mount settings | The example saves a fixed path. Automatic mounting stays off. |
| Output | A silent 38.5-second [H.264 video](../site/public/overview.mp4) and [WebP poster](../site/public/overview.webp), both 1600 × 900. |

After reviewing the preview, run `uv run --frozen python tools/record_overview.py`
without options to replace both files in `site/public`.

#### Historical walkthroughs

The next three scripts use the controls and sample data from 0.4.0.
To reproduce that interface, create a separate checkout in a new directory
and run the relevant command below from there.

```powershell
git worktree add --detach ..\BorrowSpace-video-040 v0.4.0
Set-Location ..\BorrowSpace-video-040
```

#### One file across two computers

```powershell
$env:QT_QPA_PLATFORM = "windows"
uv run --frozen python tools/record_wireless_drive.py
```

The [wireless drive recorder](../tools/record_wireless_drive.py) recreates
the [37-second video](../site/public/wireless-drive.mp4) and
[animated README preview](images/wireless-drive.gif). It uses fictional
data and compressed timing. Check the **5 GB** laptop limit, **16 GB** host
limit, masked invitation, direct download and recovery screen. Use
`--output-dir` with a separate directory to inspect a test render.

#### Move, restore and read over Wi-Fi

```powershell
$env:QT_QPA_PLATFORM = "windows"
uv run --frozen python tools/record_demo.py
```

The [recorder](../tools/record_demo.py) renders the Qt window with simulated
drives and a temporary journal. The wireless example connects two peers
over loopback and verifies the generated notes through the reader. It uses
a fictional network adapter and never displays an invitation.

The recorder replaces the header, screenshots and GIF under [docs/images](images)
and the [silent website video](../site/public/demo.mp4). Check the restore,
wireless screen and final document before committing updated media.

#### One file across two drives

```powershell
$env:QT_QPA_PLATFORM = "windows"
uv run --frozen python tools/record_virtual_drive.py
```

The [virtual drive recorder](../tools/record_virtual_drive.py) produces
the [silent 21-second walkthrough](../site/public/virtual-drive.mp4).
It simulates a 20 GB file on a laptop and an external drive. Check the
storage limits, download, browser prompt and recovery screen. The example
illustrates the controls and does not measure transfer speed.

## Release checks

### Assemble one release

Choose a successful [desktop CI](../.github/workflows/ci.yml) run on the release commit. Its
`BorrowSpace-windows-x64`, `BorrowSpace-linux-x64` and
`BorrowSpace-macos-universal2` artifacts are available for 14 days.
Use GitHub CLI from the repository root and replace `RUN_ID` with the
numeric run ID. Both folder names must be unused.

```sh
gh run download RUN_ID -D incoming
uv run --frozen python packaging/assemble.py incoming --output release
```

The [assembler](../packaging/assemble.py) checks the four filenames,
versions and checksums in `incoming/`. It verifies the copies in `release/`
and writes a single `SHA256SUMS.txt` sorted by filename. Missing, extra
or mismatched files stop assembly. Publication is a separate step.

### Sign the release

The official update key belongs to the maintainer. Build and verify the
packages on CI, then sign the assembled folder locally under the Windows
account that owns the key.

```powershell
uv run --frozen python packaging/sign_update.py release
```

The [signer](../packaging/sign_update.py) compares the stored public key
with the app, rehashes all four files and requires the exact checksum list.
It writes a detached 64-byte `SHA256SUMS.txt.sig`. Keep the Windows profile
and its protected signing identity backed up privately. Never commit,
upload or distribute private key material. A copy of the protected file
alone is insufficient for recovery on an unrelated account.

For a separate fork, use **your own** release service and project ID.
Run the signer with `--initialize` once in a separate Windows profile,
update the public key in the checker and website, then build that fork.
A new key cannot sign a compatible update for existing installations.
If the original signing identity is lost, distribute a new verified
manual installation and document the key change.

### Verify the release folder

- From `release/`, run `sha256sum -c SHA256SUMS.txt` on Ubuntu or
  `shasum -a 256 -c SHA256SUMS.txt` on macOS. Expect **four** successful
  results. Publish Setup, three archives, the checksum file and its detached signature together.
- Check that the site version, release tag, changelog and direct downloads
  agree. The [website workflow](../.github/workflows/pages.yml) checks public
  packages before deploying. If the release appeared after the main build,
  run **Website → Run workflow** on `main` after publication. Verify the
  [live download checker](https://techvoyager-varun.github.io/BorrowSpace/#verify)
  with an original package and a changed test copy.
- On each target, check the icon, layout, folder picker and drive list.
  Move and restore disposable files across independent volumes and compare
  their contents. Review [filesystem support](INSTALL.md#choose-compatible-drives)
  and [platform protections](INSTALL.md#verify-the-download) before testing.
- Keep the notices and licenses in every archive. Provide matching application
  sources, build instructions and Qt, PySide and Shiboken sources alongside
  the release. Check the links in `THIRD-PARTY-NOTICES.txt`, keep copies of
  those archives and review [Qt's LGPL guidance](https://www.qt.io/development/open-source-lgpl-obligations)
  and [third-party credits](https://doc.qt.io/qt-6/licenses-used-in-qt.html).

Qt and its bindings live under `_internal` on Windows and Ubuntu, and under
`Borrow Space.app/Contents/Frameworks` on macOS. To build with modified
bindings, install compatible wheels into `.venv` after syncing. Run
`.\.venv\Scripts\python.exe packaging/build.py` on Windows or
`.venv/bin/python packaging/build.py` on Ubuntu or macOS. Include the matching
changes and notices when distributing that build.
