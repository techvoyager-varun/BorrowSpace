<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="VIRTUAL-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="STORAGE-TOOLS.md">Storage tools</a>
</p>

# Balance storage and replace a device

Open **Virtual drive → Overview** on the computer that owns the library.
Select a location to see which files use it. A location can be a local
volume, an external drive or a [connected computer](WIRELESS-DRIVE.md#use-more-than-one-host).

| Goal | Choose |
| --- | --- |
| Free some space on a laptop before an update | [Balance once](#balance-once) |
| Keep room available as you add files | [Automatic balance](#automatic-balance) |
| Retire a drive or move everything off a host | [Replace a device](#replace-a-device) |
| Recover after a drive goes missing | [Replace a missing device](#replace-a-missing-device) |
| Return a specific amount to a host | [Give space back](STORAGE-TOOLS.md#return-space) |
| Change where new files go first | [New file placement](STORAGE-TOOLS.md#choose-a-destination-for-new-files) |

> [!IMPORTANT]
> These operations move encrypted parts inside your virtual drive.
> Original files outside the library stay where they are. A moved file can
> require a different device to open. Keep a separate backup of the actual
> files and a current [recovery kit](VIRTUAL-DRIVE.md#recover-the-library)
> somewhere other than the device you plan to remove.

## Balance once

Suppose **Overview** shows 2 GB available on your laptop. You want 8 GB
available and have a USB drive with 10 GB free. Set the laptop goal to
**8 GB** and the USB reserve to **3 GB**. The preview will try to move
about **6 GB** to the USB drive. It can move less if some files need to
stay on the laptop.

1. In **Storage**, add or reconnect the locations. Close open files,
   unmount the virtual drive and close any active file link.
2. In **Overview**, select the location that needs room and choose
   **Balance storage**.
3. Check **Make room on**. Enter the total space you want left in
   **Keep available**. Enter 8 GB in this example, even though you only
   need to free another 6 GB.
4. Check one or more **Allowed destinations**. Enter a minimum in
   **Leave on each destination**. This applies separately to each one.
5. Leave automatic balancing unchecked. Select **Review**. Check the
   destination amounts, number of affected files and estimated shortfall.
   Choose **Balance once** or cancel.
6. Check the resulting capacity. Save a fresh kit in **Recovery**.
   Before unplugging anything, run **Files → Check access**.

**Available** reflects the library limit and the space the drive or host
can offer. Local drives keep a 64 MiB safety margin. Limits, filesystem
allocation and other applications can affect the actual free space.
Check your operating system's free-space display before starting an update.

### How the planner chooses parts

| It can move | It leaves in place |
| --- | --- |
| Primary parts on the chosen source | Files with any extra protection copies |
| Parts of a file that spans several connected locations | Files with a current successful offline test |
| Whole encrypted parts that fit above the destination reserve | Paused transfers and files with a disconnected primary location |

The planner considers larger parts first. Each part goes to an allowed
destination with the most usable space left. It stops when it reaches
the goal or runs out of eligible parts. A single part can take the total
slightly above the goal. A shortfall means you may need another destination
or a lower goal. A different set of parts or destinations requires a new
review before a one-time move.

## Automatic balance

1. Select **Tools → Versioned kits**. Choose a private folder with room
   for several kits and enter a password of at least 12 characters.
   Keep the folder available throughout the session.
2. Open **Overview → Balance storage**. Enter the same settings as for a
   one-time move. Check **Balance automatically while Virtual drive is open**.
3. Choose **Review**. The list includes every allowed destination, even
   those receiving no data on this pass. Select **Enable rule** to approve
   the first pass and future eligible files in this session.
4. To stop, return to **Balance storage → Turn off rule** or close
   **Virtual drive**. To change a rule, review and approve the new settings.
   Choosing **Balance once** replaces the active rule with a single pass.

| Question | Behavior |
| --- | --- |
| When does it run? | The first check runs immediately. Later checks run about once a minute while Virtual drive is open and idle. |
| Can it interrupt a film or a transfer? | Checks wait during a mount, an open file link, a transfer, reconnection or another dialog. |
| How much can it move? | Up to 1 GiB of file data per automatic pass. A large deficit may need several passes. |
| What if a host asks for its space back? | The rule refuses a destination with an outstanding request. Review the host's request in Storage. |
| What if a device goes offline or kits stop? | The rule stops when the change is detected. Reconnect the devices, check the kit and review the rule again. |
| What happens after a restart? | Automatic balancing stays off until you enable it again. Only one source rule is active per session. |

Each pass checks the new parts before switching the library map. With
versioned kits on, the app holds old parts until it publishes the new
kit. Keep an eye on the kit folder. Older snapshots stay there and can
refer to parts that have since moved.

## Replace a device

Use this when the **entire library allocation** on one device should
move to one replacement. Your other files and applications on the old
device stay where they are.

1. Keep the old device connected if possible. Add the new drive or
   computer in **Storage**. Its available space must cover the old
   location's used capacity, including extra copies and paused transfers.
2. In **Overview**, select the old location. Choose **Replace device**.
   Check **Old device** and **New device**, then select **Review**.
3. Review the bytes, files, extra parts and transfers. Confirm only if
   the identifiers match the intended devices. This turns off automatic
   balancing.
4. Keep both devices available while the app copies, verifies and
   rechecks the staged data. Wait for the map switch and cleanup to finish.
5. In **Files**, run **Verify** on important files. Repeat any
   [offline and protection checks](STORAGE-TOOLS.md#keep-an-extra-copy).
   Save a new kit away from the old device before disconnecting it.

A replacement can already hold other data. If it holds another copy of
the **same part**, choose a different device so both copies remain separate.
Use separate physical devices for protection. Two partitions of one disk
can fail together.

## Replace a missing device

Select the offline entry as **Old device**. Borrow Space can rebuild a
part only when another connected location holds a readable copy of it.
A file split across two devices without extra copies still needs both.

| Situation | What to do |
| --- | --- |
| Every missing part has a readable copy | Add a separate replacement. Review and confirm the offline replacement. |
| Any required part has no connected copy | Reconnect the old device or another copy. Use [Rescue files](STORAGE-TOOLS.md#recover-intact-files) to save intact files separately. |
| The missing device holds paused transfer data | Reconnect it and finish the [transfer](TRANSFERS.md). Keep the original source. |
| The old device turns up later | Its encrypted parts remain there. The library has forgotten that location and any pending cleanup there. Verify the replacement and backups before repurposing it. |

## If the operation stops

| Last result | Safe next step |
| --- | --- |
| Cancelled or interrupted during copying | Keep the original locations. Reopen the library, reconnect devices, run **Storage → Retry cleanup** if shown, then review again. |
| Storage changed before confirmation | Refresh the locations and review the new amounts. |
| The new map was saved but the kit failed | Keep all devices. Save a fresh kit in **Recovery** before cleanup or further changes. |
| New data was verified but old parts remain | Reconnect the old location. Use **Storage → Retry cleanup**. Once it is empty, select **Remove empty drive** and save a new kit. |

Never edit the managed storage folders by hand. If verification fails,
keep every copy and consult the [recovery guide](RECOVERY.md#recover-a-virtual-file).
