<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="../CONTRIBUTING.md">Contributing</a> &nbsp; · &nbsp; <a href="PERFORMANCE.md">Benchmarks</a>
</p>

# Build BorrowSpace on Windows

BorrowSpace 0.1.2 ships as a portable Windows x64 ZIP. For a local build, use
[CPython 3.12 x64](https://www.python.org/downloads/windows/) with its
`LICENSE.txt` and [uv](https://docs.astral.sh/uv/getting-started/installation/).
The [CI workflow](../.github/workflows/ci.yml) also tests the source on Linux
and macOS.

## Run from source

Open PowerShell in the repository root. These settings tell uv to use your
installed Python for this shell. The first sync creates `.venv` from the lockfile.

```powershell
$env:UV_PYTHON = "3.12"
$env:UV_PYTHON_PREFERENCE = "only-system"
uv sync --frozen
uv run --frozen python -m borrowspace
```

Choose **Try a sample** to explore a simulated move and restore. Close the
window before continuing.

## Check the build

```powershell
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q
uv run --frozen python -m borrowspace --smoke-test
```

The smoke test renders the sample screen offscreen and moves a generated file
out and back within one temporary folder. For tests across separate drives,
see [Contributing](../CONTRIBUTING.md#test-file-transfers).

## Create the portable ZIP

```powershell
uv run --frozen python packaging/build.py
```

The [build script](../packaging/build.py) checks that `pyproject.toml` and
`borrowspace.__version__` agree. It packages the app, icon, Qt libraries
and notices, then extracts the ZIP and runs the bundled executable's smoke
test with a minimal search path. A successful build writes two files.

- `dist/BorrowSpace-0.1.2-windows-x64.zip`
- `dist/SHA256SUMS.txt`

## Verify the ZIP

Run this from the repository root. For a downloaded ZIP, put the matching
`SHA256SUMS.txt` in the same folder and set `$folder` to that folder instead.

```powershell
$folder = ".\dist"
$record = Get-Content -LiteralPath (Join-Path $folder "SHA256SUMS.txt") -Raw -ErrorAction Stop
$expected, $name = $record.Trim() -split '  ', 2
$zip = Join-Path $folder $name
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
if ($actual -ne $expected) { throw "The ZIP checksum does not match." }
"Verified $name"
```

Extract the entire ZIP and open `BorrowSpace\BorrowSpace.exe`. Keep `_internal`
beside the executable. The app is unsigned and runs without a separate Python
or Qt installation.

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

- The Windows CI job uploads `BorrowSpace-windows-x64` for 14 days. Extract
  that artifact to find the original ZIP and checksum. Publishing a release
  is a separate step.
- On a clean Windows x64 computer, check the icon, layout, folder picker and
  drive list. Move and restore disposable files across two volumes, then
  compare their contents.
- Keep the notices and licenses in the ZIP. Provide matching application
  sources, build instructions and Qt, PySide and Shiboken sources alongside
  the release. Check the links in `THIRD-PARTY-NOTICES.txt`, keep copies of
  those archives and review [Qt's LGPL guidance](https://www.qt.io/development/open-source-lgpl-obligations)
  and [third-party credits](https://doc.qt.io/qt-6/licenses-used-in-qt.html).

Qt and its bindings are replaceable under `_internal`. To build with modified
bindings, install compatible wheels into `.venv` after syncing and run
`.\.venv\Scripts\python.exe packaging/build.py` directly. Include the matching
changes and notices when distributing that build.
