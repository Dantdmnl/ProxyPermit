# Troubleshooting

[Nederlands](../nl/problemen-oplossen.md) · [Documentation](README.md)

Find your problem below. Did the connection drop while you were saving? Check first whether the change was made, before
you repeat it.

| Problem | Go to |
| --- | --- |
| The console does not open | [Console](#the-console-does-not-open) |
| You cannot sign in | [Signing in](#sign-in-is-blocked-or-a-2fa-code-is-rejected) |
| A website is blocked | [Blocked website](#a-website-is-blocked-unexpectedly) |
| A change has no effect | [Change not active](#a-saved-change-is-not-active) |
| The proxy does not start | [Interrupted publication](#tinyproxy-fails-to-start-after-an-interrupted-publication) |
| You cannot edit rules | [On B](#i-cannot-edit-rules-on-b) or [on A](#rules-on-a-are-read-only-after-a-restart) |
| Two nodes do not agree | [Revisions and VIP](#the-nodes-show-different-revisions-or-the-vip-does-not-move) |
| Email, a list, a sign-in server or a backup server cannot be reached | [Other servers](#another-server-cannot-be-reached) |
| Logs are missing | [Older logs](#older-logs-are-missing) |

To recover a server or cluster over SSH, use [Recovery from the command line](recovery.md).

## The console does not open

1. Check the address supplied by your administrator. The console and proxy port
   are different services.
2. Check your VPN, management-network connection or SSH tunnel.
3. If the page was already open, wait for the connection notice to clear.
   Unsaved text stays in that tab; reloading can lose it.
4. If it stays unavailable, ask the host administrator to check the web service.
   Do not expose the console publicly as a workaround.

## Sign-in is blocked or a 2FA code is rejected

Wait until the displayed retry time. Switching language does not reset the
server's lockout. Check the username and keyboard layout before trying again.

For 2FA, use a current code and check that your authenticator device has the
correct time. If the authenticator is lost, contact the administrator responsible
for recovery. Never put a password, 2FA secret or setup QR code in a ticket.

## A website is blocked unexpectedly

Check these separately:

1. **Client access:** is this device's source network allowed to use the proxy?
2. **Filter mode:** is the list allowing matches or blocking matches?
3. **Destination rule:** is the correct domain present, including subdomains if needed?
4. **Activation:** did you publish the configuration or save with restart enabled?
5. **Client setup:** is the device using the intended proxy address and port?

The quickest check: choose [**Check an address**](user-guide.md#check-an-address) on the Overview page. It shows which rule
allows or blocks the address.

Does a website only half work? [Blocked destinations](user-guide.md#see-what-was-blocked) shows which other names were refused.

An `HTTP 403` means that the proxy refused the request, but not why. Does the check allow the address? Then look in
**Live logs**, choose Tinyproxy as the source, and compare with a website that does work.

## A saved change is not active

Open **Proxy configuration → Your draft**. A saved draft does nothing until you choose **Publish and activate**. Did that
fail? Then the previous configuration is still active, and the message tells you why.

If someone else changed the file, load the latest version and make your change again.

### Tinyproxy fails to start after an interrupted publication

If a publication is interrupted, for example by a power failure, ProxyPermit restores the last confirmed rules and
configuration before Tinyproxy starts. Usually you do not have to do anything.

| Message | What it means and what to do |
| --- | --- |
| **Policy recovery required** | Restoring did not work. Your drafts are kept, but you cannot change anything until a system administrator has checked the node. Upgrades, rollbacks and removal wait as well. |
| The new policy is active, but ProxyPermit **could not confirm that the publication completed** | Usually the disk is full. Free some space first. Until this is solved, a restart can bring back the previous rules. |

With two servers, **Policy synchronization** shows that it is waiting. Solve this on the node that has the problem.

Run these commands through direct SSH to the affected node.

```bash
sudo systemctl status tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit-traffic -u tinyproxy.service -b --no-pager
sudo df -h /etc/tinyproxy
sudo df -i /etc/tinyproxy
```

1. **Disk full?** Free up space. Check both the space (`df -h`) and the number of files (`df -i`).
2. **No permission?** The service account `proxypermit` must be able to read and write the folder `/etc/tinyproxy` and its
   backups.
3. **Backup damaged or missing?** Keep the folder `/etc/tinyproxy/.proxypermit-config-backups` and look at the files in it
   before you restart anything.
4. Start the service again. With protected HA, first follow [Recovery](recovery.md).
5. Test an allowed and a blocked address before you publish again.

## I cannot edit rules on B

That is how it works: with two servers, you change shared rules on A, also while B has the shared address. If A does not work,
repair it. Do not remove the pairing just to be able to edit.

With protected HA, a system administrator can
[manage the rules on B](protected-ha.md#manage-filter-rules-on-b-while-a-is-off) while A is off. The cluster overview shows what
is still missing for that.

## Rules on A are read only after a restart

On a protected cluster, A waits until the cluster confirms that it manages the
rules. This takes a few seconds once A has joined. If it stays that way, check
the cluster overview on A: quorum may be missing, or B may still be returning
its rules or waiting for your choice.

## The nodes show different revisions or the VIP does not move

**Different revisions.** A revision is the version of the shared rules. B fetches a new one after a moment. Does it stay
different? Check on both nodes the last contact and any error, and whether the change was really published on A.

**The shared address does not move.** Check on the servers which node has it, and test the proxy through that address. The
[administrator guide](administration.md#investigate-a-problem) has the commands.

**With protected HA**, also look at the cluster on each node:

```bash
sudo corosync-quorumtool -s
sudo crm_mon --one-shot --failcounts
```

If it shows `WaitForAll` with `Activity blocked`, or the VIP has stopped while the proxy works, continue at
[Check a stopped or failing VIP](protected-ha.md#check-a-stopped-or-failing-vip).

## Another server cannot be reached

The message of a test button or a filter list gives the cause:

| Message | What to do |
| --- | --- |
| The name of the server could not be resolved | Check the name, and the DNS server of this node with `getent hosts NAME`. |
| The server did not answer | Usually a firewall drops the connection. Check the address and port, the firewall of this node and those on the way. |
| The server refused the connection | The server is there, but nothing listens on this port. Check the port and the service. |
| The firewall of this node blocks this outgoing connection | Add an outgoing rule. |

[Outgoing connections](requirements.md#outgoing-connections) lists what each function needs, with the UFW rules.

## Older logs are missing

Audit and management logs are kept for 30 days and proxy traffic for 7 days, or shorter if the storage limit is reached. Check the
chosen source and choose a shorter period. If the console says that a result is incomplete, there may be more. See
[Logging](logging.md).

## What to include in a support request

If you are a system administrator, open **Settings → Backup and updates → Diagnostics** and
download the JSON report. It contains a snapshot of the local proxy service
and the latest validated cluster status. It excludes logs, proxy rules, account
data and credentials. Capture a report from each node's direct management
address if you are investigating failover.

Include the installed version, node, approximate time and time zone, page/action,
exact error and whether real proxy traffic still works. Say what you expected
and what happened. Remove credentials, pairing codes, 2FA data and unnecessary
client addresses or destination details from attachments.
