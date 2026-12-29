<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="../CONTRIBUTING.md">Contributing</a> &nbsp; · &nbsp; <a href="PERFORMANCE.md">Benchmarks</a>
</p>

# Build BorrowSpace 0.1.2

To use the prebuilt app, follow the [installation guide](INSTALL.md).
To build it yourself, install [CPython 3.12](https://www.python.org/downloads/)
and [uv](https://docs.astral.sh/uv/getting-started/installation/) on the
target operating system. Each build produces one archive.

| Build target | CI runner | Archive written to `dist/` |
| --- | --- | --- |
| Windows x64 | `windows-latest` | `BorrowSpace-0.1.2-windows-x64.zip` |
| Ubuntu 24.04 x64 | `ubuntu-24.04` | `BorrowSpace-0.1.2-linux-x64.tar.gz` |
| macOS, Apple silicon and Intel | `macos-15-intel` | `BorrowSpace-0.1.2-macos-universal2.zip` |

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
export UV_PYTHON=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12
export UV_PYTHON_PREFERENCE=only-system UV_PYTHON_DOWNLOADS=never
/usr/bin/lipo -verify_arch x86_64 arm64 "$UV_PYTHON"
```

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
```

The smoke test renders the sample screen offscreen and moves a generated file
out and back within one temporary folder. For tests across separate drives,
see [Contributing](../CONTRIBUTING.md#test-file-transfers).

## Package and test the archive

Run the command for your platform. These examples opt into the same second
smoke test that CI runs with the native Qt backend. For an offscreen-only
build, leave `BORROWSPACE_NATIVE_TEST` unset and run
`uv run --frozen python packaging/build.py`.

**Windows PowerShell**

```powershell
$env:BORROWSPACE_NATIVE_TEST = "1"
uv run --frozen python packaging/build.py
```

**Ubuntu 24.04**

```sh
BORROWSPACE_NATIVE_TEST=1 xvfb-run -a uv run --frozen python packaging/build.py
```

**macOS**

```sh
BORROWSPACE_NATIVE_TEST=1 uv run --frozen python packaging/build.py
```

The [build script](../packaging/build.py) checks the version against
`pyproject.toml` and runs PyInstaller with the [desktop specification](../packaging/BorrowSpace.spec).
It extracts the archive into a fresh folder, checks the executable,
assets, licenses and Qt plugins, then launches the extracted app.

On macOS, PyInstaller builds one `universal2` app. CI checks every bundled
Mach-O binary with `/usr/bin/lipo -verify_arch x86_64 arm64`, verifies the
ad hoc signature with `codesign` and runs the app on Intel. The Apple
silicon code is checked for inclusion but has no native CI run.

After the checks pass, `dist/` contains the archive and a one-line
`SHA256SUMS.txt` for that build. Run the [checksum command for your platform](INSTALL.md#verify-the-download)
from `dist/`. The same command works with the three-line release file.

## Recreate the walkthrough

On Windows, install FFmpeg with the `libx264` encoder and put `ffmpeg` on
your path. From the repository root, render the sample with Windows fonts.

```powershell
$env:QT_QPA_PLATFORM = "windows"
uv run --frozen python tools/record_demo.py
```

The [recorder](../tools/record_demo.py) renders the Qt window with simulated
drives and a temporary journal. It captures only the app's own widgets.
It replaces the README header and GIF under [docs/images](images) and the
[silent website video](../site/public/demo.mp4). Watch the complete loop
and check the final restore before committing updated media.

## Release checks

### Assemble one release

Choose a successful **BorrowSpace CI** run on the release commit. Its
`BorrowSpace-windows-x64`, `BorrowSpace-linux-x64` and
`BorrowSpace-macos-universal2` artifacts are available for 14 days.
Use GitHub CLI from the repository root and replace `RUN_ID` with the
numeric run ID. Both folder names must be unused.

```sh
gh run download RUN_ID -D incoming
uv run --frozen python packaging/assemble.py incoming --output release
```

The [assembler](../packaging/assemble.py) checks the three filenames,
versions and checksums in `incoming/`. It verifies the copies in `release/`
and writes a single `SHA256SUMS.txt` sorted by filename. Missing, extra
or mismatched files stop assembly. Publication is a separate step.

### Verify the release folder

- From `release/`, run `sha256sum -c SHA256SUMS.txt` on Ubuntu or
  `shasum -a 256 -c SHA256SUMS.txt` on macOS. Expect **three** successful
  results. Publish the three archives and the combined checksum file together.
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
`BorrowSpace.app/Contents/Frameworks` on macOS. To build with modified
bindings, install compatible wheels into `.venv` after syncing. Run
`.\.venv\Scripts\python.exe packaging/build.py` on Windows or
`.venv/bin/python packaging/build.py` on Ubuntu or macOS. Include the matching
changes and notices when distributing that build.
