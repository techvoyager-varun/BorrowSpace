<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="HOW-IT-WORKS.md">How it works</a> &nbsp; · &nbsp; <a href="USING-FILES.md">Use a file</a> &nbsp; · &nbsp; <a href="RECOVERY.md">Recovery</a>
</p>

# Plan space for an update

[Install 0.7.0](INSTALL.md) · [Calculate the move](#calculate-the-move) · [Restore priority files](#restore-priority-files) · [What can change](#what-can-change)

An installer may need extra room to rebuild files. Some of that space
returns when the installation finishes. **Make space → Update calculator**
helps estimate both what to move now and whether you’ll have room for
everything later.

> [!IMPORTANT]
> **Make space** removes each original after verifying its copy on a spare
> drive. Those files are readable by anyone with access to that drive.
> Use a private drive and keep an independent backup.

## Calculate the move

1. Under **Make space**, select a folder of ordinary, backed-up files on
   the drive that needs room. Leave installed programs, games and system
   folders in place.
2. Choose **Update calculator**. Check the displayed source drive and
   choose **Refresh** if its free space has changed.
3. Enter the installer’s **total free space needed during update**.
   If it says you need 24 GB *more* and your drive already has 8 GB
   available, enter **32 GB**. The download size alone cannot tell you
   the peak requirement.
4. If you know how much larger the installation will be afterward, check
   **I know the permanent increase** and enter that amount. Otherwise,
   leave the box unchecked. Optionally add extra space to keep free.
5. Check the temporary move, expected free space after installation and
   any permanent shortfall. Choose **Set space to free**. This step
   leaves all files in place.
6. Select spare drives and choose **Preview moves**. With a known
   permanent increase, the preview estimates how many listed files
   can return using the smallest files first. It includes the actual
   sizes of whole files proposed for the move. Review the list and
   approve only the moves you intend.

Changing the source folder or editing the target manually clears the
calculator estimate. If free space drops too far for the update and
margin before you start moving, rerun the calculator.

### Worked example

| Before and after | Free space on the original drive |
| --- | ---: |
| Before moving anything | 8 GB |
| After temporarily moving 24 GB | 32 GB |
| After the installer finishes with an 11 GB permanent increase | 21 GB |
| Needed to bring all files back | 24 GB |
| **Additional permanent space needed** | **3 GB** |

Moving a further 3 GB temporarily would also add 3 GB to the return
queue. In this example you need to make **3 GB more space permanently**
or keep some files on the spare drive until they fit. This example uses
no extra margin. With a 2 GB margin the initial move becomes 26 GB and
the forecast return gap becomes 5 GB.

Suppose the 24 GB consists of **2, 3, 5, 6 and 8 GB** files. At 21 GB
free, **four of five** fit. The suggested set totals 16 GB. If the
8 GB file matters more than the 6 GB one, select it instead. That
choice totals 18 GB and still fits the estimate.

## Restore priority files

After the update, reconnect the original storage and spare drives.
Reopen Borrow Space and choose **Restore → Refresh**. Check the measured
free space and keep a separate backup.

Choose **What fits?** to see a suggested group based on current space.
Enter the extra space you want to leave free. Check this field again
after restarting the app because it resets to zero. The estimate
skips files already home and files marked **Needs attention**.

**Select files** rechecks the drive and highlights the suggested rows,
replacing your previous selection. This step leaves your files in place.
Review or change the selection, then choose **Restore selected**.

| Goal | Action |
| --- | --- |
| Return one or more important files first | Select the rows and choose **Restore selected**. Use Shift for a range or Ctrl on Windows and Linux, Command on macOS, for separate rows. |
| Bring back another group | Select the remaining files you want and choose **Restore selected** again. Already restored files stay home. |
| Finish the session | Choose **Restore files** or **Resume restore** once the rest will fit. |
| Use a copy while the original stays on a spare | Before starting a restore, select one row and choose **Save a copy**. [Read about working copies](USING-FILES.md). |

A selected restore uses the original paths and the same verification
checks as a full restore. The session remains open until every file is
accounted for. After a partial return or interruption you may see
**Restore paused** or **Resume to verify**. Keep all copies and the
recovery maps. Reconnect the same drives before resuming.

## What can change

- The calculator uses your inputs and free space measured on one drive.
  It does not inspect, start or change the installer. Other drives used
  by an installer need their own checks.
- The planner uses decimal GB and rounds the requested move up to a
  whole MB. Moving whole files may free more. Filesystem snapshots,
  temporary files and other apps may reduce the actual room available.
- The chosen margin is a planning allowance. It does not reserve disk
  space. Check free space again before installing and before restoring.
- The count uses file sizes. Filesystem overhead, missing spares,
  renamed files and failed verification can reduce what actually fits.
- If a file cannot be restored, keep both locations intact. Read the
  [recovery guide](RECOVERY.md) before retrying.

[Calculator tests](../tests/test_updates.py) · [Storage safety](../SECURITY.md)
