<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="HOW-IT-WORKS.md">How it works</a> &nbsp; · &nbsp; <a href="BUILD.md">Build</a>
</p>

# Transfer performance

[Offline access and resume](#offline-access-and-resume-in-050) · [Wireless virtual drive](#wireless-virtual-drive-in-040) · [Local virtual drive](#virtual-drive-in-030) · [Wireless whole files](#wireless-reads-in-020) · [Local moves](#local-drives-in-012) · [Recovery](#how-recovery-is-tested)

## Five locations in 0.6.0

The following functional checks used generated data on one Windows computer.
Three separate Linux host processes ran under Ubuntu on WSL. These checks
exercise network and disk behavior locally. They do not measure household
Wi-Fi throughput or establish the maximum number of physical computers.

| Check | Observed result |
| --- | --- |
| Interrupted 96 MiB import | Paused after 25 MiB. Restarted the library, reconnected hosts in a different order and resumed. The five locations held 16, 12, 16, 22 and 30 MiB of payload. |
| Access predictions | Every one of the 32 possible sets of locations reported the expected missing byte count. |
| Offline use | Prepared two Windows volumes, stopped all three hosts and reopened the library. All 120 random reads and the SHA-256 of a full export matched the generated file. |
| Reconnect and cleanup | Restored host access in a new order, released offline copies, verified the original distribution and checked that no cleanup remained. |
| Balance and replace | Three temporary Windows locations held a 16 MiB sample in 4, 6 and 6 MiB portions. After replacement, protection and simulated loss, a recovery kit restored the map and the exported bytes matched. |

The [virtual file reader](../src/borrowspace/pool/reader.py) keeps up to
eight 1 MiB blocks in RAM. It adapts the amount read ahead to sequential
access and recent read latency. A seek cancels speculative work for the
old position. Short interruptions can still cause buffering. Use
[offline preparation](STORAGE-TOOLS.md#prepare-for-a-trip) for reliable
access when the network or a host might disappear.

## Offline access and resume in 0.5.0

[Watch the offline demo](https://techvoyager-varun.github.io/BorrowSpace/#offline-demo) · [Try the workflow](STORAGE-TOOLS.md#prepare-for-a-trip) · [Resume a transfer](TRANSFERS.md) · [Automated checks](https://github.com/techvoyager-varun/BorrowSpace/actions/runs/52943361891)

How much needs to move before you disconnect? **Files → Check access**
counts the missing file bytes for the locations you select. The storage
plan also accounts for the cost of encrypting each new block.

| Test during 0.5.0 development | Result |
| --- | --- |
| Folder import on Windows and Ubuntu | Each run resumed a snapshot of 10,000 files after its first 1 MiB checkpoint. The export matched all paths and 5,000,000 bytes of file contents. |
| Transfer between Windows and Ubuntu under WSL | A 512 MiB file resumed after 13 MiB. Windows held 128 MiB and Ubuntu held 384 MiB. After offline preparation and host shutdown, all 200 random reads and a full export matched the source. |
| Offline preparation across two Windows volumes | An 80 MiB file needed 60 more blocks. After an interruption, 16 were reused and 44 were copied. Making one test folder unavailable then reported exactly 44 MiB missing. |
| Video playback on loopback | The 8,020,878-byte clip needed 4,194,304 bytes from the host. After preparation and host shutdown, the two local locations served playback and a seek. All 210 decoded frames matched. |

The Windows and Ubuntu guest shared hardware. The video uses simulated
drives and a TLS loopback connection. These checks measured correctness
and saved progress. To estimate playback performance, test the player,
drives and physical Wi-Fi connection you plan to use.

**20 GB planning example** · A simulated 19,074-block layout needed
15,000,389,632 more payload bytes and 400,568 bytes of encryption overhead.
The planned payload split was about 8.5 GB on the laptop and 11.5 GB on
USB. This was a capacity calculation. The earlier [20 GB write test](#what-we-measured)
used two local NTFS volumes.

## Wireless virtual drive in 0.4.0

[Set up both computers](WIRELESS-DRIVE.md) · [Watch the 37-second example](https://techvoyager-varun.github.io/BorrowSpace/#wireless-drive-demo) · [Run the tests](WIRELESS-DRIVE.md#developer-checks)

The video illustrates a **20 GB** download with a 5 GB laptop limit and
a 16 GB host limit. The measurements below used a **1 GiB** generated
stream on a Windows laptop and an Ubuntu guest on the same machine.
They used a private virtual adapter. Physical Wi-Fi speed depends on the
network, storage and player.

| Measurement | Result |
| --- | ---: |
| Payload on Windows | 256 MiB |
| Payload on Ubuntu | 768 MiB |
| Number of encrypted blocks | 1,024 |
| Total authentication tags and nonces | 28,672 bytes |
| Storage including encryption and verification | 17.83 MiB/s |
| Sequential reads in 256 KiB requests including hashing | 13.30 MiB/s |
| Largest observed reader cache | 8 blocks |

This was [one development run](https://github.com/techvoyager-varun/BorrowSpace/commit/c1232d7d81b11af4ed2e5997a2907069b25181ab)
with other work running concurrently. The read digest matched the source.
After closing the library and pairing again, verification passed. Deleting
the generated file left no test blocks on the host or pending cleanup.

| Additional check | Result |
| --- | --- |
| Playback | A generated 12-second clip and the [local drive demo](https://techvoyager-varun.github.io/BorrowSpace/virtual-drive.mp4) were each split between Windows and Ubuntu. Decoded frame hashes matched before and after seeking to 6.25 seconds. |
| Direct download | The downloader sent the public demo into mixed storage without staging a complete input file. A 128 KiB range across the split matched the original bytes. |
| Five locations | Three NTFS volumes and two sharing sessions on the same Ubuntu guest held one test file. An unrelated local file opened after one host stopped. After reconnecting, 170 seeks, an edit across a block boundary and a verified export succeeded. |
| Failed edit | [Interrupted write tests](../tests/test_pool_wireless.py) covered losing the reply before and after the host stored a replacement. The previous revision survived both cases. |

The locations in these tests share hardware. To assess your own connection,
use a backed-up file on two physical computers, verify it, seek in both
directions and compare the exported copy. Test with the player you use.
An average transfer rate cannot predict every pause or seek.

## Virtual drive in 0.3.0

The [virtual drive](VIRTUAL-DRIVE.md) writes encrypted blocks on several
local drives. A player seeking to the end of a movie can request just the
blocks covering that range. A player may also read ahead or cache the
entire file.

### What we measured

During development, a generated **20,000,000,000-byte** stream used
**19,074 blocks** across two Windows NTFS volumes. The test reopened
the catalog and read back the whole file. The SHA-256 matched the input.

| Measurement | Result |
| --- | ---: |
| Encrypted bytes on the first volume | 10,000,536,348 |
| Encrypted bytes on the second volume | 9,999,997,724 |
| Total nonce and authentication tag overhead | 534,072 bytes |
| Write, flush and read-back verification | 24.89 MiB/s |
| Read and hash after reopening the catalog | 45.49 MiB/s |

These figures come from one development run before the catalog lookup
optimization, with other work running on the computer. The byte counts
exclude filesystem allocation and the catalog. The stream came from
memory. Use a separate test to measure a USB drive or network download.

### Playback and recovery

| Test | Result |
| --- | --- |
| Playback | A generated 12-second H.264 movie occupied nine blocks across two local volumes. After removing the generated source, all 288 decoded frames from the browser link matched the original. |
| Seeking | A seek to 6.25 seconds returned 72 matching frames. A separate 128 KiB request across a drive boundary matched byte for byte. |
| Catalog recovery | A fresh library on Ubuntu under WSL recovered 1,024 generated files. All decrypted contents matched the originals. |

The [21-second walkthrough](https://techvoyager-varun.github.io/BorrowSpace/#virtual-drive-demo)
simulates the controls. To measure your own drives, follow the
[virtual drive benchmark instructions](BUILD.md#test-the-virtual-drive).
For the 20 GB workload, append `--bytes 20000000000` and leave more than
10 GB free on each of two volumes.

## Wireless reads in 0.2.0

Reading a few pages of a remote file can use much less bandwidth than
restoring the whole file. In a test with **128 MiB + 12,345 bytes** of
generated data, four 4 KiB reads transferred **536,681 bytes** of encrypted
file data. That counts authentication tags and excludes network framing.

| Where the reader jumped | What crossed the connection |
| :--- | ---: |
| Start | 262,160 bytes |
| 64 MiB into the file | 262,160 bytes |
| Last 4 KiB | 12,361 bytes |
| Back to the start, still in memory | 0 bytes |

The borrower ran on Windows and the host in an Ubuntu virtual machine
on the same computer. After reconnecting, the borrower checked the
remote copy against the original before removing it. A fresh library
recovered the keys from a backup, restored the file and matched its SHA-256.

### Small files over an encrypted connection

One Windows loopback run used **1,024 files of 16 KiB each** on two NTFS
volumes. Each file returned to its original path with identical contents.

| Operation | Elapsed time |
| :--- | ---: |
| Store encrypted copies and check them on the host | 47.00 s |
| Verify remotely and free the local space | 17.59 s |
| Bring files back, verify and release the host space | 54.27 s |

Neither test measured a physical Wi-Fi link. Distance, interference,
network latency and disk speed affect performance. **Free space** and
**Bring back** read complete files. Browsers and other apps can read
ahead or download a whole file, even if you only view one page.

[Wireless setup](WIRELESS.md) · [Storage tests](../tests/test_wireless_library.py) · [Range requests](../tests/test_wireless_access.py) · [Read-only folder tests](../tests/test_wireless_mount.py)

## Local drives in 0.1.2

**2,048 small files moved and restored in 70.4 seconds**, down from 250.8
seconds on the same Windows computer. This was a **72% reduction in elapsed
transfer time** in one paired run. The benchmark checked every file at both
destinations.

| Workload | 0.1.1 | 0.1.2 | Time saved |
| :--- | ---: | ---: | ---: |
| 2,048 files × 16 KiB · 32 MiB total | 250.778 s | 70.389 s | 180.389 s |
| 4 files · 96 MiB total | 1.467 s | 1.400 s | 0.067 s |

These totals add **Move** and **Restore**. The small difference for the
larger files is within the sort of variation expected between runs.
Choose a few large files when you can. Each file still needs an individual
flush, a complete read-back and recovery information.

## Where the time went

Windows x64, Python 3.12.10, two local NTFS volumes. Times are wall-clock
seconds. Both builds ran the same [benchmark](../tools/benchmark.py) with
the same generated bytes. Version 0.1.1 ran first.

| Files | Version | Scan | Preview | Move | Restore |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 2,048 × 16 KiB | 0.1.1 | 0.579 | 5.338 | 140.421 | 110.357 |
| 2,048 × 16 KiB | **0.1.2** | **0.486** | **2.281** | **38.186** | **32.203** |
| 8, 16, 24 and 48 MiB | 0.1.1 | 0.010 | 0.020 | 0.751 | 0.716 |
| 8, 16, 24 and 48 MiB | **0.1.2** | 0.008 | 0.008 | 0.760 | 0.640 |

Small-file throughput rose from **14.58 to 53.63 files/s** moving out and
**18.56 to 63.60 files/s** returning home. A separate run of the optimized
engine took 37.456 s out and 31.067 s back with 2,048 files. A repeat
after adding **Save a copy** took 37.972 s out and 32.751 s back.

> [!NOTE]
> These are observations from a working computer. Storage hardware, file
> cache, free space and other activity affect results. Different volumes
> can share one physical device. This test does not measure USB performance,
> cold-cache speeds or desktop rendering.

## How recovery is tested

| Check | What must be true |
| :--- | :--- |
| [Process exits during a move or restore](../tests/test_process_recovery.py) | A fresh Python process can reopen the journal and recover the generated files. |
| [Parallel transfers to two spares](../tests/test_parallel_drives.py) | Two large files can share a durable checkpoint. Pausing, an interrupted status update or a full destination preserves a complete copy of each. |
| [Virtual file edit interrupted](../tests/test_pool_store.py) | A fresh process sees one committed revision. Cleanup removes obsolete blocks and preserves the active map. |
| [Stale or damaged library backup](../tests/test_pool_recovery.py) | Recovery checks each block before committing a catalog. Failure leaves the destination library empty. |
| [Swap interrupted at six points](../tests/test_swap_crash.py) | Reopening preserves both files. If the storage map committed before the new kit was published, old blocks remain available until a fresh kit is saved. |
| [Offline checks](../tests/test_pool_availability.py) | Missing storage is reported for the chosen devices. A failed verification takes precedence over an older success. |
| [Interrupted transfer](../tests/test_pool_jobs.py) | Reopen the queue, check the source and reuse verified progress. A different source must not silently replace the original. |
| [One file fails in a group](../tests/test_groups.py) | Other files can finish. The app keeps a complete copy of each file. |
| [A user saves a working copy](../tests/test_access.py) | The app checks the staged and published copies. Edits stay separate after restore. |
| [Desktop selection and progress](../tests/test_large_ui.py) | A 50,000-row synthetic list can be sorted and filtered. Progress updates stay bounded. |

The process tests interrupt the worker after it writes verified files but
before the last status update. They cannot simulate every hardware fault
or a drive losing power.

## What changed in 0.1.2

- Files up to 1 MiB move in groups of at most eight. Workers overlap copy
  and verification while one coordinator commits the staged checksums
  together. In 0.1.2, larger files moved individually. Version 0.3.0
  can pair two consecutive large files using different spare drives.
- Each file still gets its own SHA-256, flush and read-back. Workers wait
  for a durable checkpoint before publishing new copies. See
  [the transfer sequence](HOW-IT-WORKS.md#3-copy-verify-and-release).
- Repeated folder checks reuse normalized Windows environment settings.
  Volume and file identities are checked again during the transfer.
- The desktop app keeps the latest progress update and builds search keys
  only when needed. The command-line timings exclude those UI changes.

## Reproduce the test

Use two existing, writable folders on **different local volumes**. Allow
at least 200 MiB free on each for this example. From the repository root
on C:, run the following in PowerShell with D: as the spare.

```powershell
uv sync --frozen --python 3.12
uv run --frozen python tools/benchmark.py --files 2048 --spare D:/
```

| Option | Purpose |
| --- | --- |
| `--source C:/Test` | Use a different existing source folder. The default is the current folder. |
| `--spare D:/Test` | Choose an existing folder on a separate local volume. Required. |
| `--case small` or `--case large` | Run one workload. The default runs both. |
| `--files 2048` | Set the number of 16 KiB files. The default is 500. Larger runs require more free space. |

The tool creates temporary folders and a separate journal. It scans only
its generated files. On normal exit it cleans up both temporary folders.

<details>
<summary><strong>Compare the previous engine with the same benchmark</strong></summary>

From a 0.1.2 checkout with the 0.1.1 tag available, use a fresh directory for
the previous source. The following example leaves that directory in your
temporary folder. It restores the prior Python search path when finished.

```powershell
$old = Join-Path $env:TEMP ("borrowspace-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $old | Out-Null
git archive --format=zip -o "$old\source.zip" v0.1.1 src
if ($LASTEXITCODE) { throw "Could not export v0.1.1." }
Expand-Archive -LiteralPath "$old\source.zip" -DestinationPath $old
$before = $env:PYTHONPATH
try {
    foreach ($src in @("$old\src", "$PWD\src")) {
        $env:PYTHONPATH = $src
        uv run --frozen python -B -c "import borrowspace as b; print(b.__version__, b.__file__)"
        uv run --frozen python -B tools/benchmark.py --files 2048 --spare D:/
        if ($LASTEXITCODE) { throw "Benchmark failed." }
    }
} finally {
    $env:PYTHONPATH = $before
}
```

Check the printed version and source path for each run before comparing
results. Keep the computer, paths and workloads the same.

</details>

## What `verified=yes` means

1. **Scan** found exactly the generated files. **Preview** included each
   source once and assigned unique destinations.
2. **Move** started the session, copied and verified the files and wrote
   recovery checkpoints. The benchmark then checked that the originals
   were absent and the spare held the recovery map and exactly the planned
   files. It independently checked each size and SHA-256 against the
   generated bytes.
3. The benchmark opened a **new journal connection** before **Restore**.
   Restore included cleanup. The benchmark checked that the spare folder
   was empty and every original path, size and hash matched.

Data generation, journal initialization and the independent checks are
outside the timers. Both directions include the app's own verification.
A failed check stops the run.
