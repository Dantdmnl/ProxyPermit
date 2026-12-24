# Recovery from the command line

[Nederlands](../nl/noodprocedures.md) · [Administrator guide](administration.md)

For when the console does not work or an installation was interrupted. Every command here needs root or sudo access.

- Connect to the **address of the server itself**, not to the shared address. If SSH does not work, use the console of the
  hypervisor or the server.
- Keep one session open while you test a new one.
- Write down the installed version, and keep the backups and recovery files until everything works again.

## Read the current state

```bash
cat /opt/proxypermit/current/VERSION
systemctl status proxypermit.service tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit -u proxypermit.service --since '30 minutes ago' --no-pager
```

On a protected cluster, check the cluster from **both** hosts:

```bash
sudo corosync-quorumtool -s
sudo crm_mon --one-shot --failcounts
ip -4 address show
```

Check quorum, fencing and which node has the VIP, and test the proxy from a device. If quorum or fencing is not certain, leave the VIP to
Pacemaker and first restore access to the servers.

If the console cannot read the status of Pacemaker, look at it separately. Corosync can still know about quorum while Pacemaker does
not know who has the VIP.

```bash
sudo systemctl status pacemaker.service corosync.service corosync-qdevice.service --no-pager
sudo journalctl --namespace=proxypermit -u pacemaker.service --since '30 minutes ago' --no-pager
```

## Choose the matching recovery operation

| Situation | What to do |
| --- | --- |
| The console does not start after an upgrade | [Restore the backup](installation.md#restore-from-a-backup) of before the upgrade |
| Nobody can sign in any more | [Set a new password or turn off 2FA](installation.md#administrator-accounts-and-optional-2fa) on the server |
| The rules are damaged after a power failure | [Interrupted publication](troubleshooting.md#tinyproxy-fails-to-start-after-an-interrupted-publication) |
| The internal HA certificate has expired | [Replace it](high-availability.md#replace-an-expired-internal-certificate) |

With protected HA:

| Situation | What to do |
| --- | --- |
| Activating the cluster was interrupted | Run `sudo .venv/bin/python -m scripts.deploy.cluster_native --phase status` on both nodes. It changes nothing. Follow the [table with steps](protected-ha.md#activate-the-cluster). |
| An upgrade or rollback was interrupted | Repair the console and proxy on the node. Look at the maintenance with `sudo .venv/bin/python -m scripts.deploy.cluster_maintenance --status` and end it with `--recover`. See [After an interrupted upgrade](protected-ha.md#after-an-interrupted-upgrade). |
| The new version does not work | [Go back to the previous version](protected-ha.md#go-back-to-the-previous-version) |
| The shared address is down | [Check a stopped or failing VIP](protected-ha.md#check-a-stopped-or-failing-vip) |
| A node must leave the cluster | [Remove a detached node](protected-ha.md#remove-a-detached-protected-node) |
| The fencing token has expired | [Renew the token](protected-ha.md#renew-a-fencing-token) |

Run the commands that start with `.venv` in the folder `/opt/proxypermit/current`.

Replace `BACKUP_NAME` with the name the installer showed. If you use another folder than `/opt/proxypermit`, open its `current` folder and add
`--install-dir`. For a server without protected HA, use [Restore from a backup](installation.md#restore-from-a-backup).

The maintenance status can also report:

- `reservation-mismatch`, or the recovery file of another node: compare both servers and keep the files.
- `peerServingProtectedVIP: false`: this node could not confirm that the other one has the VIP.
