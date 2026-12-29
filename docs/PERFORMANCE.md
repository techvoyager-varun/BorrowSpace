# Transfer performance

Run the benchmark from the repository root on one local volume. Choose an
existing, writable folder on a **different local volume** for the spare.
Allow at least 200 MiB free on each. In this PowerShell example the repository
is on C and the spare is D.

```powershell
uv sync --frozen
uv run --frozen python tools/benchmark.py --spare D:/
```

Use `--source` to change the source folder or `--case small` and `--case large`
to run one workload. The tool creates a temporary folder on each volume and
uses its own journal. It scans only its generated data and cleans up both
temporary folders on normal exit.

## Measurements

Windows x64, Python 3.12.10, two local NTFS volumes. Times are wall-clock
seconds. Each run uses the same seeded data.

| Build | Workload | Files | Bytes | Scan | Preview | Move | Restore |
|---|---|---:|---:|---:|---:|---:|---:|
| 0.1.0 | 16 KiB each | 500 | 8,192,000 | 2.588 | 8.807 | 85.431 | 40.328 |
| 0.1.0 | 8, 16, 24, 48 MiB | 4 | 100,663,296 | 0.022 | 0.027 | 1.029 | 0.878 |
| 0.1.1 | 16 KiB each | 500 | 8,192,000 | 0.169 | 1.334 | 55.244 | 65.601 |
| 0.1.1 | 8, 16, 24, 48 MiB | 4 | 100,663,296 | 0.046 | 0.051 | 1.364 | 1.186 |

**The number of files matters.** The 96 MiB workload took about 2.6 seconds
to move and restore in the second run. The 500 smaller files took about two
minutes, even though their combined size was much smaller. Every file needs
its own checks, disk flush and recovery records. Prefer a few large, backed-up
media files over folders containing thousands of small items.

These are individual runs on a working laptop with other processes active.
In this sample the small-file preview and move were quicker, but the restore
and large-file transfer were slower. A single run cannot establish a stable speedup.

**Scan** enumerates eligible files. **Preview** validates and plans all files.
**Move** includes starting the session and recording its checkpoints.
**Restore** includes session cleanup. Both directions include the engine's
copy, flush and read-back checks. Data generation, journal initialization
and a final independent SHA-256 check of every original path are outside the
timers. Only successful round trips print `verified=yes`.

Many small files exercise per-file metadata and journal operations. The
larger files move more bytes. The workloads have different totals, so
compare builds **within each workload**. Storage hardware, background activity
and the OS file cache affect results. Separate volumes can share one physical
device. These runs do not measure GUI responsiveness or cold-cache USB speeds.
