# Contributing to BorrowSpace

BorrowSpace moves real files. The most valuable contributions make an interrupted
move easier to understand, verify or recover.

For an ordinary bug, [open an issue](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose)
with a small example. For possible data loss or a privacy problem, use
[private reporting](SECURITY.md). Replace names, paths and drive IDs with
invented examples before sharing anything.

## Set up and test

Start with Python 3.12 and uv. The [build guide](docs/BUILD.md) covers setup,
the full CI checks and Windows packaging. For a quick check from the repo root
in PowerShell, run the following commands.

```powershell
uv sync --frozen
uv run --frozen ruff check .
uv run --frozen ruff format --check .
$env:QT_QPA_PLATFORM = "offscreen"
uv run --frozen pytest -q
uv run --frozen python -m borrowspace --smoke-test
```

Use a fresh shell to open the visible app with `uv run --frozen python -m borrowspace`.
**Try a sample** exercises the interface without moving files.

## Test with generated files only

- Create disposable files under pytest's `tmp_path` or `tmp_path_factory`.
  Use a separate temporary journal. Keep personal folders and real sessions
  out of tests, recordings and screenshots.
- For recovery work, follow [test_recovery.py](tests/test_recovery.py).
  Simulate drive changes and interruptions, reopen the journal, then check
  the bytes at both paths. Include an assertion that unrelated files survived.
- Leave `BORROWSPACE_TEST_VOLUMES` unset for normal runs. The optional
  [physical test](tests/test_sessions.py) creates temporary folders and moves
  generated files across three distinct volumes. Use only dedicated test
  locations you control. Simulate outages in code. Keep devices connected
  during writes.

## Check the website

From `site/`, use Node 24 and an installed copy of Chrome. Run `npm ci`,
`npm run build`, then `npm test`. The browser tests check the production
files at the same subpath used by GitHub Pages. They cover the 3D demo, the
static fallback, reduced motion, the download URL and small screens.
Use `npm run dev` for a local preview while editing.

## Open a pull request

Use Conventional Commits with a short description, for example
`fix(restore): keep both copies when the original path is occupied`.
Use `feat`, `fix`, `test`, `docs`, `build`, `ci` or `chore` to describe the change.

Keep the change focused. Explain the user-visible outcome and list the checks
you ran, including which platforms and filesystems you tested. Add a regression
test for a fix. If a change affects move order, journal records or recovery,
explain what happens if the app closes halfway through and update the
[recovery guide](docs/RECOVERY.md). Windows x64 is the first release target.
CI also exercises source builds on Linux and macOS.
