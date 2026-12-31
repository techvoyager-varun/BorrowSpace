<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="WIRELESS-DRIVE.md">Wireless virtual drive</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Remember a computer and request space back

[Install 0.6.0 on both computers](INSTALL.md#upgrade) · [Single-use invitations](WIRELESS-DRIVE.md#set-up-both-computers) · [Privacy](PRIVACY.md#trusted-computers)

[Pair](#pair-once) · [Reconnect](#connect-again) · [Automatic reconnect](#automatic-reconnect) · [Stop or revoke](#stop-or-revoke-access) · [Return space](#request-space-back) · [Troubleshooting](#if-something-goes-wrong)

The **host** lends space in one folder. The **borrower** opens a virtual
drive that uses it. You can keep using single-use invitations indefinitely.
Remembering a computer is optional and only available for virtual drives.

| Goal | Host | Borrower |
| --- | --- | --- |
| Connect once | **Wireless → Share space** | **Virtual drive → Storage → Add computer** |
| Pair for future sessions | Compare codes and approve the borrower | **Virtual drive → Tools → Trusted computers → Remember** |
| Connect again | **Wireless → Trusted sharing → Share again** | **Virtual drive → Tools → Trusted computers → Connect** |
| Reconnect after sleep | Keep **Share again** open | Enable **Automatic reconnect** for this storage ID, then unlock it |
| Get space back | **Request space back** during a connection | **Refresh**, then **Tools → Give space back** |

## Pair once

1. [Connect with a new invitation](WIRELESS-DRIVE.md#set-up-both-computers).
   For a registered folder, select its row in **Storage** and choose
   **Reconnect**. Choose **Add computer** only for a new storage location.
   Check the **Storage ID** on both screens. Use a private folder reserved
   for this borrower and a trusted private network.
2. On the borrower, open **Virtual drive → Tools → Trusted computers**.
   Select the connected storage ID and choose **Remember**. Enter a local
   pairing password of at least 12 characters twice. Keep the displayed code open.
3. On the host, choose **Approve pairing**. Compare all four groups of
   characters on both screens. If they differ or you did not expect a request,
   decline it, stop sharing and remove the pending pairing on the borrower.
4. If the code matches, approve it and choose a **separate local password**
   on the host. Never send either password. Both computers must finish setup.

> [!IMPORTANT]
> The comparison code identifies the requesting certificate. The initial
> invitation grants access to the current session even if you decline the
> request to remember a computer. **Stop sharing** ends that access.
> Use a different folder for each borrower. A connected borrower can
> read or remove stored objects it has the identifiers and checksums for.

## Connect again

1. On the host, open **Wireless**. Select the private adapter and storage
   limit, then **Trusted sharing**. Pick the storage ID, choose **Share again**,
   select the original parent folder and unlock the pairing.
2. On the borrower, open **Virtual drive → Tools → Trusted computers**.
   Select the offline storage ID. Leave the address blank unless the host's
   private IPv4 address changed. Choose **Connect** and unlock the local pairing.
   An address you enter applies only to this connection.
3. **Refresh** and **Verify** an existing file. Both computers must stay
   awake. Reopen any viewer or mount you closed.

The host listens only on the chosen private address, on TCP port 48620.
It waits for the paired borrower until you stop sharing, including after a
normal disconnect. [Keep sharing](SHARING.md#keep-sharing) leaves the host
running in the tray or a small window. Quitting stops the listener. A
one-time invitation uses a separate temporary port.

If the address changes, [find the trusted host nearby](SHARING.md#find-a-trusted-computer-after-its-address-changes).
The saved certificates still have to match. No password leaves either device.

## Automatic reconnect

The borrower can opt in for each trusted computer. Use this on a trusted
private network. The host still decides when to share, which folder to
share and how much space to offer.

1. **Host** · Start **Wireless → Trusted sharing → Share again** as described
   [above](#connect-again). Keep the host awake and the sharing window open.
2. **Borrower** · Open **Virtual drive → Tools → Trusted computers**. Select
   the saved storage ID, choose **Enable automatic reconnect**, confirm and
   enter your local pairing password. Only that storage ID gets permission.
3. **After sleep** · Return to the Virtual drive window. Close any preview
   or browser session and unmount the drive. While idle, Borrow Space checks
   the connection about every 20 seconds. When the host goes offline, retries
   start after 2 seconds and gradually slow to once a minute.
4. **After reopening Virtual drive** · Unlock each selected pairing again.
   **Cancel** skips that computer without contacting it. To retry later, open
   **Tools → Trusted computers → Resume automatic reconnect**. If the address
   changed, enter the new private IPv4 address before resuming. This override
   lasts only for this session.

**If the host changes address during a session**, on 0.6.0 close and
reopen Virtual drive after finishing any active work. Enter the new
address when resuming the pairing. In the maintenance build, select the
offline computer in **Trusted computers**, choose **Find nearby → Use
address** or type its new private address, then choose **Retry now**.
This uses the already unlocked pairing for this session only.

The borrower saves a small `.ask` preference beside the encrypted pairing.
Its filename identifies the storage ID. The preference contains no password
or address and cannot authorize a connection on its own. Closing Virtual drive
ends retries and releases the unlocked identity. Starting the app alone never
starts a connection.

> [!IMPORTANT]
> Reconnecting restores access to the host. It does not resume an interrupted
> write, reopen a mount or restart playback. Check the file, run **Verify**
> and review the interrupted operation before continuing.

## Stop or revoke access

| Action | What happens |
| --- | --- |
| Host chooses **Stop sharing** | Immediately ends the session. Saved pairings remain available for manual use later. |
| Borrower chooses **Storage → Disconnect** | Ends the connection and pauses retries for this session. The host can keep waiting for the borrower. |
| Borrower chooses **Tools → Trusted computers → Turn off automatic reconnect** | Disconnects that location and stops retries and future unlock prompts. The saved pairing still works with **Connect**. |
| Host chooses **Revoke pairing** while sharing | Stops sharing and removes the host’s saved approval. |
| Host chooses **Wireless → Trusted sharing → Forget** | Removes an inactive approval. No network connection is needed. |
| Borrower chooses **Tools → Trusted computers → Forget** | Stops retries, disconnects that location and removes both the local pairing and its preference. |

Forgetting applies on the computer where you do it. If a borrower device
is missing, revoke its approval **on the host**. For a clean reset, forget
the pairing on both computers and start again with a new invitation. Files,
the virtual drive catalog and recovery kits are separate from pairing records.

## Request space back

A request works during a virtual-drive session even if you have never saved
a pairing. It lowers the storage ceiling for this sharing session. It does
not delete files, move data by itself or give the host access to file names.

1. **Host** · Choose **Request space back** and enter an amount in GB, or
   choose **Request all** to stop accepting new writes and ask for all space
   in use. Both actions require stored data and a connected borrower
   running version 0.5.0 or later.
   If the folder holds 15 GB and you need 3 GB, request 3 GB. The target
   occupancy is about 12 GB. Further writes are limited to that target.
2. **Borrower** · Choose **Refresh**, then select the host row in
   **Storage** to see the remaining request. Connect another destination with enough space. Open
   **Tools → Give space back**, select the computer under **Return space on**,
   check the amount and destinations, then review the plan.
3. **Borrower** · Confirm only after checking the new locations and your
   independent backup. Keep all devices available. Transfers move whole
   encrypted blocks, so the returned amount can slightly exceed the request.
   Verify the files and save a current [library backup](WIRELESS-DRIVE.md#back-up-the-library).
4. **Borrower** · Choose **Refresh** to check the remaining amount.
   The host panel updates automatically. Verify free space on
   the host before relying on it. The host can choose **Cancel request** to
   lift this ceiling. For a lasting reduction, set a smaller limit when
   starting the next sharing session.

The request counts all stored objects in the host folder. A borrower can
move only eligible blocks in its own library. A paused transfer, an extra
offline copy or another library's objects can limit how much is available
to return. Preserve every original if a transfer stops. Reconnect and use
**Retry cleanup** for obsolete blocks after checking the new locations.

## If something goes wrong

| Symptom | Next step |
| --- | --- |
| Only **Share space** is present | Check that both computers run 0.6.0. Use a new invitation for older releases. |
| No **Remember** action | First connect an existing virtual drive using **Storage**. The whole-file **Wireless → Connect** workflow uses one-time invitations. |
| Cannot connect after pairing | Check that the host saved its approval, selected the right adapter and started **Share again**. Enter a changed private address without its port. Keep the firewall enabled. |
| Password forgotten, approval interrupted or certificate expired | Forget both records and start again using a fresh invitation. The credentials expire after one year. |
| Catalog lost | Use the [recovery guide](WIRELESS-DRIVE.md#recover-a-library) and a new invitation per host. Pairing credentials cannot restore data. |

[What stays on disk](PRIVACY.md#trusted-computers) · [Transport checks](../tests/test_trusted_hosts.py) · [Desktop workflow checks](../tests/test_trusted_dialog.py) · [Reconnect checks](../tests/test_reconnect.py)
