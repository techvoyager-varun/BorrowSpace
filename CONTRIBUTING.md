<p>
  <a href="README.md"><img src="src/borrowspace/assets/icon.png" width="20" alt=""> <strong>BorrowSpace</strong></a>
  &nbsp; / &nbsp; <a href="docs/BUILD.md">Build</a> &nbsp; · &nbsp; <a href="CODE_OF_CONDUCT.md">Code of conduct</a>
</p>

# Contributing to BorrowSpace

A small example of a failed move, an unclear message or a confusing recovery
step can be as useful as a code change. [Open an issue](https://github.com/techvoyager-varun/BorrowSpace/issues/new/choose)
using invented names and sizes. For possible data loss or exposure of private
information, [report privately](SECURITY.md).

## Start the desktop app

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
From the repository root, run the following in PowerShell.

```powershell
uv sync --frozen --python 3.12
uv run --frozen python -m borrowspace
```

Choose **Try a sample** to explore the interface without moving files.
The [build guide](docs/BUILD.md) covers Windows x64 packaging, checksum
verification and the full set of source checks.

## Test file transfers

Use generated data in temporary folders and a separate temporary journal.
Keep personal files and active sessions out of tests and screenshots.

```powershell
uv run --frozen pytest -q
uv run --frozen python -m borrowspace --smoke-test
```

- For recovery changes, follow the [interruption tests](tests/test_recovery.py).
  Simulate a failure, reopen the journal and check the bytes at both locations.
  Confirm unrelated files stay intact.
- For small-file changes, check [grouped transfers](tests/test_groups.py)
  during pause, failed checkpoints, low space and restore conflicts. Follow
  [the copy sequence](docs/HOW-IT-WORKS.md) to see which files must survive.
- Leave `BORROWSPACE_TEST_VOLUMES` unset for normal runs. The optional
  [physical test](tests/test_sessions.py) uses three distinct local volumes.
  Choose disposable test locations and keep the drives connected during writes.
- For performance work, see the [two-volume benchmark](docs/PERFORMANCE.md).
  Compare runs using the same file count and volumes.

## Work on the website

Use Node 24 and an installed copy of Chrome for the browser tests.
From [site](site), run `npm ci` and `npm run dev` for a local preview.
Run `npm run build` followed by `npm test` to check the production files,
including the 3D demo, fallback view, reduced motion and download link.
The [walkthrough guide](docs/BUILD.md#recreate-the-walkthrough) explains
how to regenerate the animation using the desktop sample.

## Send a pull request

Keep the change focused. Describe what users will see, the commands you ran
and the platforms or filesystems you checked. Include a regression test for
a fix. If you change move order, journal records or recovery, explain what
happens after an interruption and update the [recovery guide](docs/RECOVERY.md).

Use a short Conventional Commit message such as
`fix(restore): keep both files when the original name is taken`.
See the [code of conduct](CODE_OF_CONDUCT.md) for how we work together.
