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

Use CPython 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
The release targets Windows x64, Ubuntu 24.04 x64 and macOS. A single
universal Mac package includes both Apple silicon and Intel code.
On Ubuntu, check the [Qt dependencies](docs/BUILD.md#ubuntu-dependencies)
and use an X11 or XWayland desktop. Run these commands from the repository
root in PowerShell or a terminal.

```sh
uv sync --frozen --python 3.12
uv run --frozen python -m borrowspace
```

Choose **Try a sample** to explore the interface without moving files.
Normal launches use the current account's [local journal](docs/INSTALL.md#upgrade).
For an isolated start, use the smoke test below.

## Test file transfers

Use generated data in temporary folders and a separate temporary journal.
Keep personal files and active sessions out of tests and screenshots.

```sh
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen pytest -q -rs
uv run --frozen python -m borrowspace --smoke-test
```

- Check the [supported filesystems](docs/INSTALL.md#choose-compatible-drives).
  Use independent local volumes. On Ubuntu use ext4, XFS or Btrfs. On macOS
  use APFS volumes in separate containers.
- For recovery changes, follow the [interruption tests](tests/test_recovery.py).
  Simulate a failure, reopen the journal and check the bytes at both locations.
  Confirm unrelated files stay intact.
- For small-file changes, check [grouped transfers](tests/test_groups.py)
  during pause, failed checkpoints, low space and restore conflicts. Follow
  [the copy sequence](docs/HOW-IT-WORKS.md) to see which files must survive.
- Leave `BORROWSPACE_TEST_VOLUMES` unset for normal runs. The optional
  [physical test](tests/test_sessions.py) creates disposable subfolders in
  three writable locations, one on each volume. Separate paths with `;`
  on Windows or `:` on Ubuntu and macOS. Keep the drives connected during
  writes and run `uv run --frozen pytest -q tests/test_sessions.py::test_temporary_volumes`.
- For performance work, see the [two-volume benchmark](docs/PERFORMANCE.md).
  Compare runs using the same file count and volumes.

## Check packaging changes

Follow the [build guide](docs/BUILD.md#package-and-test-the-archive) on
the target operating system. The [CI matrix](.github/workflows/ci.yml)
builds three archives and checks the extracted app with offscreen and
native Qt. Linux uses Xvfb for the X11 test. The Mac job checks both
architectures and runs on Intel. The Linux and macOS jobs also
exercise a 1,024-file round trip on a temporary ext4 or APFS volume. These
checks complement manual tests with a separate physical drive.

If you change packaging, check file permissions, icons, Qt plugins and
notices in the extracted app. Report any launch restrictions as observed
and keep operating system protections enabled.

## Work on the website

Use Node 24 and an installed copy of Chrome for the browser tests.
From [site](site), run `npm ci` and `npm run dev` for a local preview.
Run `npm run build` followed by `npm test` to check the production files,
including the 3D demo, fallback view, reduced motion, recording playback
and all three platform links.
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
