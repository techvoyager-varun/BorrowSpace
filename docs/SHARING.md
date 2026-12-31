<p>
  <a href="../README.md"><img src="../src/borrowspace/assets/icon.png" width="20" alt=""> <strong>Borrow Space</strong></a>
  &nbsp; / &nbsp; <a href="WIRELESS.md">Whole files</a> &nbsp; · &nbsp; <a href="WIRELESS-DRIVE.md">Virtual drive</a> &nbsp; · &nbsp; <a href="PRIVACY.md">Privacy</a>
</p>

# Connect nearby and keep sharing

Want to leave the desktop in the other room while you work on your laptop?
[Install Borrow Space 0.6.0](INSTALL.md) on both computers. Use a private
Wi-Fi or Ethernet network you trust. Keep both computers awake.

**Make visible** and **Keep sharing** are independent choices. Both are off by default.
You can still use a private invitation and keep the Wireless window open.

## Connect nearby

1. **On the desktop with spare space**, open **Wireless**. Choose the
   private adapter and limit, then **Share space**. Select a private local
   folder. Use a separate folder for each borrower.
2. **Choose Make visible** and confirm. The desktop shows a temporary number
   for up to two minutes. Keep that window open.
3. **On the laptop**, choose the matching workflow below. Select the
   network adapter on the same subnet. Pick the number shown on the desktop
   and choose **Request access**.
4. **Compare codes on both computers.** Check all eight groups directly on
   the two screens. Both people must approve within one minute and before
   visibility expires. If the codes differ or the request was unexpected,
   decline it and stop discovery.
5. **Check Connected** on the desktop. For a virtual drive, compare the
   **Storage ID** on both computers before adding files. Repeat with a
   separate host for each additional location.

| What you need | Where to choose **Find nearby** on the laptop |
| --- | --- |
| [Store a whole file](WIRELESS.md) | **Wireless → This computer needs space** |
| [Split files across locations](WIRELESS-DRIVE.md) | **Virtual drive → Storage → Add computer** |
| Reconnect a location with an invitation | **Virtual drive → Storage**, select the original location and choose **Reconnect** |

> [!IMPORTANT]
> The short number in the list only helps you pick a computer. It proves
> no identity. Confirm the longer code before granting access. Approval
> transfers a single-use invitation. [Remembering a computer](TRUSTED.md)
> is a separate decision with its own four-group code.

### Find a trusted computer after its address changes

On the desktop choose **Wireless → Trusted sharing → Share again**, unlock
the pairing and choose **Make visible**. On the laptop open **Virtual drive →
Tools → Trusted computers**, select the offline storage ID, choose **Find
nearby**, pick the matching entry and choose **Use address**. Select
**Connect** and unlock your pairing. The saved certificates still have
to match. You can enter the private address manually instead.

## Keep sharing

Once connected, or while waiting for a previously trusted borrower, the
desktop can choose **Keep sharing** and confirm. Discovery stops. Closing
the main window now leaves the host running in this app session.

| To… | On the desktop |
| --- | --- |
| Check activity | Open the Borrow Space tray or menu bar icon to see connection status and space used. Without a tray, minimize the small sharing window. |
| Return to the sharing controls | Choose **Manage sharing** in the tray, **Manage** in the small window or open **Wireless**. Closing Wireless now stops access unless you choose **Keep sharing** again. |
| Stop access | Choose **Stop sharing** in the tray or sharing window. Closing the small sharing window also stops access. Leave any stored files in place. |
| Remove future access | Return to the sharing controls and choose **Revoke pairing** for a saved borrower. [Check both computers](TRUSTED.md#stop-or-revoke-access). |

A trusted host keeps waiting after a disconnect. A one-time invitation
does not create an ongoing permission. Quitting the app or restarting the
computer stops the host. Sharing never starts at login. This option applies
to lending storage. Keep the borrowing app and its active library open.

## Visibility and connection problems

- **Nothing appears.** Check the adapter on each computer, select **Listen
  again** if needed, and check the desktop's countdown. Guest Wi-Fi, VPNs
  and network isolation can prevent discovery. Use the private invitation
  instead of weakening firewall settings.
- **The request expired or was declined.** On 0.6.0 close the picker
  and open **Find nearby** again. In the maintenance build choose
  **Listen again** to refresh the available networks and start a new
  request. Compare the new code on both computers. **Stop discovery**
  ends visibility. **Stop sharing** also invalidates the invitation and
  ends current access. Use it if someone else may have obtained the code.
- **What can others see?** During discovery, local devices can observe
  the source address, a random label, connection mode and port. The host
  sends multicast announcements to `239.255.86.83` on UDP port `48621`
  with a hop limit of one. The announcements contain no computer name,
  folder path, storage ID, keys or invitation. The list stays in memory.
  [Read the privacy details](PRIVACY.md#nearby-discovery).
