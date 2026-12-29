# Building BorrowSpace

The first portable build targets **64-bit Windows on x86-64**. Linux and macOS run
the source tests in CI. Build Windows binaries on Windows with a standard CPython
3.12 x64 installation from [python.org](https://www.python.org/downloads/windows/)
and [uv](https://docs.astral.sh/uv/getting-started/installation/).
The Python installation must include its `LICENSE.txt`.

## Check the source

Run these commands from the repository root in PowerShell. The environment
variables apply to the current shell. CI uses uv 0.12.20.

```powershell
$env:UV_PYTHON = "3.12"
$env:UV_PYTHON_DOWNLOADS = "never"
$env:UV_PYTHON_PREFERENCE = "only-system"
uv sync --frozen
uv run --frozen ruff check .
uv run --frozen ruff format --check .
$previousQtPlatform = $env:QT_QPA_PLATFORM
$env:QT_QPA_PLATFORM = "offscreen"
uv run --frozen pytest -q
uv run --frozen python -m borrowspace --smoke-test
$env:QT_QPA_PLATFORM = $previousQtPlatform
```

To open the desktop application interactively, run
`uv run --frozen python -m borrowspace` without the offscreen setting.

## Create the portable ZIP

```powershell
uv run --frozen python packaging/build.py
```

The build checks the version in `pyproject.toml` against `borrowspace.__version__`.
Use an `X.Y.Z` release version in both places. PyInstaller embeds the application
icon and Windows file version, then collects the Qt libraries, assets and notices
in one folder. The script extracts its ZIP to a second location and runs
`BorrowSpace.exe --smoke-test` offscreen with a minimal search path and a
60-second timeout. Only a successful run replaces the output files.

For version 0.1.0 the outputs are `dist/BorrowSpace-0.1.0-windows-x64.zip` and
`dist/SHA256SUMS.txt`. The checksum file covers the ZIP from the most recent
successful build. Verify the pair together in PowerShell.

```powershell
$expected, $name = (Get-Content -Raw dist/SHA256SUMS.txt).Trim() -split '  ', 2
$actual = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path dist $name)).Hash
if ($actual -ne $expected) { throw "The ZIP checksum does not match." }
```

Extract the whole ZIP before opening `BorrowSpace\BorrowSpace.exe`. Keep the
`_internal` directory beside the executable. The target computer does not need
Python, uv or a separate Qt installation.

## Before distributing a build

1. Download the `BorrowSpace-windows-x64` artifact from a successful
   [CI run](../.github/workflows/ci.yml). Unpack the Actions wrapper to get the
   original ZIP and checksum. CI retains the artifact for 14 days and never
   creates a release. The executable is unsigned.
2. Verify the checksum and open the extracted program on a clean Windows x64
   system. Check the icon, layout, file picker and drive list. Move and restore
   disposable test files on two volumes and compare their contents. The offscreen
   test opens the sample screen and moves a generated file out and back within
   one temporary folder. The multi-volume test is separate.
3. Keep the notices and licenses in the ZIP. Provide the matching application
   source, build instructions and corresponding Qt, PySide and Shiboken sources
   alongside the release. Review [Qt's LGPL guidance](https://www.qt.io/development/open-source-lgpl-obligations)
   and [third-party attributions](https://doc.qt.io/qt-6/licenses-used-in-qt.html)
   for the actual modules included. Check the versioned source links in
   `THIRD-PARTY-NOTICES.txt` and retain a copy of those archives. Include any
   modifications and additional asset licenses when applicable.

The package keeps the Qt, PySide and Shiboken files replaceable under
`_internal`. To rebuild with modified bindings, install compatible wheels in
the project environment after syncing, then run
`.\.venv\Scripts\python.exe packaging/build.py` directly so uv will leave
the replacements in place. Update the accompanying source and notices to match.
