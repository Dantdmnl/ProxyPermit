# Administrator guide

[Nederlands](../nl/beheer.md) · [Documentation](README.md)

Use this guide to commission ProxyPermit and hand it over to operations. The
management console and the Tinyproxy listener have separate network and access
requirements.

## Choose a deployment

| Deployment | Management | Client traffic |
| --- | --- | --- |
| Standalone | One console and one policy | One Tinyproxy address |
| New HA cluster | A console and local policy on each node | One virtual IPv4 address shared through Keepalived |
| Existing cluster with synchronization | Existing node settings and separate filter synchronization | Existing virtual address |

Start on an isolated Debian or Ubuntu host with systemd. For HA, reserve two
static node addresses and an unused virtual IP. Follow the
[installation guide](installation.md). Record the release, ports, client network,
management address, and backup name in the change record.

## Commission the deployment

1. Review the installer plan. Use an SSH tunnel or HTTPS through a reverse
   proxy to reach the console. Restrict access to the management network, use
   a Secure session cookie with HTTPS, and trust forwarded headers only from
   your reverse proxy.
2. Create one account per administrator. Choose the appropriate [role](roles.md) for each account. Optional 2FA is available under **Settings**. Verify sign-in and
   identify who can restore access from the server if an authenticator is lost.
3. Restrict Tinyproxy to the intended client networks. From an authorized client,
   verify both an allowed and a blocked destination. Also check that an
   unauthorized client cannot forward traffic.
4. Publish a small change, retest client traffic, and find the actor and node in
   the audit log under **Live logs**. On paired HA nodes, publish on A and verify
   the matching applied revision on B.

Use two internal endpoints with known HTTP responses. Replace the examples.

```bash
proxy=http://192.0.2.10:3128
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://allowed.example/
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://blocked.example/
```

With an allowlist, expect the normal response from the first destination and
HTTP 403 from the second. Test HTTPS through CONNECT if clients use it.
Verify actual proxy traffic in addition to checking systemd and console health.

## Change proxy policy

1. Record which destinations must be reachable after the change.
2. Open **Proxy configuration**. Select **Validate draft**, review errors and
   warnings, then select **Save draft**.
3. Select **Publish and activate** during the maintenance window. Review the
   confirmation: the default restart may interrupt existing connections. A
   verified, enabled reload path preserves them for compatible filter changes.
4. Retest client traffic and verify the change in **Live logs**.

On paired managed HA nodes, publish shared policy on A. B retrieves and
activates it automatically; verify matching revisions before testing failover.
Unpaired nodes retain independent policy. Keep account and software maintenance
separate from policy publication.

## Optional filter reload

A reload applies filter changes without closing existing connections. It is
enabled for new installations and can be enabled on existing ones. ProxyPermit
chooses a reload only when all of these apply; otherwise it announces a restart,
which may interrupt connections:

- only filter rules or the filter's default action changed;
- Tinyproxy is version **1.11.1 or 1.11.3**, which have been tested;
- the configuration has `Syslog On` and `LogLevel Notice`, `Connect` or `Info`,
  so that Tinyproxy can confirm the reload.

New installations use `LogLevel Warning` for privacy, so they still restart until
you choose `Notice` under **Proxy configuration**. `Notice` also records the names
of blocked destinations, without the client address, in the private traffic
journal. See [log settings](logging.md).

A reload that fails is reported and never falls back to a restart by itself.
Existing tunnels remain open: a new block does not close a connection that is
already established. Restart the service if a block must take effect at once.

For an existing installation, have the OS administrator set
`TINYPROXY_RELOAD_ENABLED=true` in `/etc/proxypermit/.env`, then run the supported
installer upgrade. On a protected cluster, use the cluster-maintenance workflow
below. The installer grants Tinyproxy read-only ACL access to its native
configuration and filter file without adding it to the management group. Existing
custom ACL masks that block reading require OS review. Recheck permissions if you
change Tinyproxy's operating-system account. Set the option to `false` and restart
the web service to always use a restart.

## Troubleshoot a deployment

See [HA protection and its limits](high-availability.md#understand-failover-protection)
if the console says quorum and fencing are not configured. This does not indicate
a policy synchronization failure.

Open **Live logs** and filter by source and level. Type to filter loaded
entries or select **Search server** to include older entries. Expand an audit
entry to see details about the change. Use **Date range** to search retained
audit archives and journal history. Review incomplete-result notices. See
[logging, privacy and retention](logging.md) for storage limits and exports.

Check the services and journal on the host.

```bash
sudo systemctl status proxypermit.service tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit -u proxypermit.service -n 100 --no-pager
sudo journalctl --namespace=proxypermit-traffic -u tinyproxy.service -n 100 --no-pager
# On HA nodes
sudo systemctl status keepalived.service --no-pager
ip -br -4 address
sudo journalctl --namespace=proxypermit -u keepalived.service -n 100 --no-pager
```

| Symptom | Check |
| --- | --- |
| Sign-in is temporarily blocked | Wait for the lockout to expire. The limits are under **Settings → Sign-in protection and privacy**. Changing the language or opening a new tab leaves the server's expiry time in place. |
| Console is unreachable | Check the management unit, listening port, and SSH tunnel or TLS reverse proxy. |
| Unexpected HTTP 403 from the proxy | Check client access rules, filter mode, destination rule, and whether the draft was activated. |
| Failover fails | Check which node holds the virtual IP, Keepalived logs, and VRRP traffic. Retest client traffic through the virtual IP. |
| Nodes have different policies | Compare active configuration and filter files. On clusters with legacy sync, also check TLS and synchronization logs. |

## Use your own house style

Under **Settings → Appearance → House style**, a system administrator sets a
name, an accent colour, a logo and a text for the sign-in page. Everyone sees them, also on the sign-in page;
"ProxyPermit" stays visible in small text.

- **Accent colour:** used for buttons, links and the current page. ProxyPermit
  makes the colour darker for the light theme and lighter for the dark theme
  when text would otherwise be hard to read. The samples show the result.
- **Logo:** a PNG, JPEG, WebP or SVG image of at most 10 MB. Your browser removes
  empty edges and makes large images smaller. An SVG is converted to a PNG first,
  because SVG files can contain scripts; the server stores only PNG, JPEG or WebP.
- **Logo size:** small, medium or large. A medium or large logo gets its own row
  above the name in the sidebar and on the sign-in page.
- **Show the name with the logo:** turn this off if the logo already contains the
  name. For a wide logo it is off at first.
- **White background behind the logo:** use this if the logo has dark text. The
  sidebar is always dark.
- **Text on the sign-in page:** for example, how to reach the service desk. Anyone
  who can open the sign-in page can read it, so do not include internal details.

The preview shows your changes before you save them. The name also appears in the
browser tab, and a roughly square logo becomes the tab icon.

Clear the fields and choose **Remove** to return to the default. Changes are in
the audit log as `branding_changed`. The house style is stored on this node in
`/var/lib/proxypermit/branding.json`; on an HA pair, set it on both nodes.
`MANAGER_LOGO_URL` keeps working and shows a separate logo in the page header.

## Sign-in protection and privacy

Under **Settings → Sign-in protection and privacy**, a system administrator changes
these settings without access to the server:

| Setting | Name in `.env` | Default |
| --- | --- | --- |
| Lock out after failed sign-ins | `AUTH_LOGIN_RATE_LIMIT_ENABLED` | On |
| Failed attempts | `AUTH_LOGIN_MAX_ATTEMPTS` | 5 |
| Within (minutes) | `AUTH_LOGIN_WINDOW_SECONDS` | 5 minutes |
| Lockout (minutes) | `AUTH_LOGIN_LOCKOUT_SECONDS` | 2 minutes |
| Double the lockout each time | `AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED` | Off |
| Longest lockout (minutes) | `AUTH_LOGIN_MAX_LOCKOUT_SECONDS` | 15 minutes |
| IP addresses in logs and of sign-ins | `LOG_IP_MODE`, `SIGNIN_IP_MODE` | See [logging](logging.md#sign-ins-and-ip-addresses) |
| Filter rules in the audit log | `AUDIT_ENTRY_MODE` | A code instead of the rule |
| Privacy contact and policy address | `PRIVACY_CONTACT`, `PRIVACY_POLICY_URL` | Empty |

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Changing sign-in protection and privacy](../assets/en/server-settings.png){ loading=lazy width="496" height="936" }
<figcaption>The form starts with the values that are in use.</figcaption>
</figure>

A change works at once, needs your password and optional 2FA, and is recorded in the
audit log. Existing log records stay as they are.

A setting changed here goes before the same name in `/etc/proxypermit/.env`; the
others keep following that file. The choices are in `console-settings.json`, next to
the session state in the ProxyPermit data folder. To return to `.env`, an operating
system administrator removes that file. This also resets the
[update server](#update-notice). On HA nodes, each node has its own settings.

Retention periods are not on this card: they also change timers and journal limits,
which needs an [installer upgrade](logging.md#configure-and-verify).

## Backup, upgrade, and recovery

### Back up and restore from the console

Under **Settings → Backup and restore**, a system administrator downloads one file
with the configuration of this node:

| Part | In the file | Restored from the console |
| --- | --- | --- |
| Filter rules | The complete list with descriptions | Yes |
| Proxy configuration | Limits, access rules, filter mode, upstreams and logging. Proxy passwords only in an encrypted backup | Yes |
| House style | Name, logo, colour and sign-in text | Yes |
| Users and roles | Encrypted backup only, with password hashes and 2FA secrets | Yes |
| Server settings | Portable choices from `.env`, such as retention periods and sign-in limits | The update server, sign-in protection and privacy; for the others the console shows the lines to set |

**Encrypted with a passphrase** protects the whole file with a passphrase of at least 12
characters (scrypt and AES-256-GCM). Store the passphrase separately: without it,
nobody can open the file. **Readable text** never holds accounts or passwords, but
anyone with the file can read the rest, such as your filter rules and network ranges.

Clear a part under **Contents** to leave it out, for example **Filter rules** when you
only want to copy the settings to another server. The name of such a file ends in
`-partial`. Keep an encrypted backup with every part to replace a server.

To restore, choose **Restore backup** and select the file. The console shows what
would change per part; nothing changes until you choose the parts and confirm with
your password and optional 2FA. If Tinyproxy does not accept the result, every part
returns to its previous state. The previous rules also remain under **History**.

- Your own account stays as it is. Accounts that are not in the backup are removed, and accounts that change have to sign in again.
- Rules for another filter mode are restored only together with the proxy configuration. Otherwise an allowlist could become a blocklist. If the backup has no proxy configuration, set the same mode first.
- Listener addresses, ports, file paths, certificates, encryption keys, the anti-lockout profile, the HA pairing, logs and change history are not in the file. A new server gets those from the installer.
- On a paired cluster, restore filter rules and proxy configuration on the node that manages the rules; the other node receives them. Restore accounts and house style on each node.

To replace a server, install ProxyPermit on the new one, sign in with the account the
installer creates and restore the complete backup. Then set the server settings shown,
and test sign-in and proxy traffic. Downloads and restores are in the audit log as
`backup_created` and `backup_restored`.

### Back up the files of the server

The console backup does not replace a backup of the host. Back up installation settings, Tinyproxy configuration, filter rules, the account
file, keys, and relevant service state. Verify the paths in
`/etc/proxypermit/.env`. For HA, include Keepalived and node-specific state.
Restrict access to the backups because they can contain password hashes, 2FA
secrets, and sync secrets. Keep a copy off the node and practice recovery in a lab.

Review the [upgrade plan](installation.md#upgrade-a-managed-installation) and
record the current policy. The installer prints the backup name. Before
[restoring a backup](installation.md#restore-from-a-backup), review the affected
files and save any newer policy. Verify sign-in and proxy traffic again after
recovery.

### Update notice

Once a day the console asks the release source for its latest release. When a
newer version exists, system administrators see a notice in the sidebar and the
**Updates** card under Settings, which can also check immediately. The check
installs nothing. [Update from the console](#update-from-the-console) or use the
[installer](installation.md#upgrade-a-managed-installation); on a protected
cluster follow the rolling maintenance workflow. Development
builds are also offered prereleases; stable installations only stable releases.

The check sends only the installed version in its User-Agent and stores the
result in `/var/lib/proxypermit/update-check.json`. A failed check is retried
after an hour.

Choose **Update server** on the Updates card to turn the check off, for example on an
offline network, or to get releases from another server:

1. Choose **Another server** and paste the address of the repository, such as
   `https://git.example.org/team/proxypermit`. GitHub, Gitea and Forgejo work.
2. Confirm with your password and, if enabled, your authenticator code. The console
   reads the releases first and saves nothing when that fails.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Choosing another update server](../assets/en/update-server.png){ loading=lazy width="496" height="566" }
<figcaption>The address of the repository is enough; the console finds the releases.</figcaption>
</figure>

[Update from the console](#update-from-the-console) uses the same server, but installs
only releases that are signed with a key the installed version trusts. A copy of the
official releases keeps its signatures; a fork signs with its own key. The choice
applies to one node and is in the audit log as `update_source_changed`.

The starting values are in `/etc/proxypermit/.env`; restart `proxypermit` after a
change. A choice in the console goes before them:

- `UPDATE_CHECK=false` turns the check off, for example on an offline network.
- `UPDATE_SOURCE` points a fork or a successor maintainer at its own releases. It
  must be an HTTPS "latest release" endpoint with the GitHub, Gitea or Forgejo
  response format, such as
  `https://git.example.org/api/v1/repos/team/proxypermit/releases/latest`.
  Development builds read the list of recent releases at the same address,
  without `/latest`, because that endpoint leaves out prereleases.

### Update from the console

A system administrator can install a release that the maintainer has signed:

1. Open **Settings → Updates** and read the release notes.
2. Choose **Download and verify**. The node downloads the archive, checks the
   signature against the keys of the installed version, and shows the plan of the
   installer. Nothing is installed yet.
3. Choose **Review and install** within 30 minutes and confirm with your password
   and, if enabled, your authenticator code.
4. Wait a few minutes. The console restarts and the page continues by itself. The
   proxy can also restart briefly. Then choose **Reload page**.

The console runs the regular installer, with the same tests, backup and
automatic restore when the installation fails. The backup name is in the system
log, for a later [rollback](recovery.md). The audit log records who
verified and installed which version, and how it ended.

This does not work when:

- the release has no signature or is not newer than the installed version;
- the node belongs to a protected cluster; use
  [rolling maintenance](#maintenance-on-an-os-protected-cluster);
- the console is opened over plain HTTP, except through a local SSH tunnel;
- the installed version is 1.4.3 or older, or contains no signing key. Upgrade
  once with the installer first.

On an unprotected HA pair, update each node from its own console.

The web process never receives root access. It can only start the fixed service
`proxypermit-console-update.service`, which checks the administrator, version and
signature itself. A changed download, release page or CI system therefore cannot
provide an accepted update. The signature does not replace trust in the
maintainer: a release signed with their key runs as root.

## Current limits

- Three local roles are supported. Central identity and account replication
  are separate from the current local account model.
- Audit logs are local. Define collection and retention for your organization.
- VirtualBox HA and a separate KVM quorum/fencing prototype have been tested.
  The normal HA workflow does not provision that protected cluster. Validate
  installation, host loss, network partitions and recovery on your intended platform.
  [Verification report](verification.md)

## Connection loss

Every loaded page checks whether the management console is reachable. A connection notice distinguishes a browser without a network connection from an unavailable console. It also appears above open dialogs, supports light and dark themes, and checks again every five seconds during an outage. This check does not inspect Tinyproxy or the HA peer.

Your inputs and open dialogs remain on the current page. Navigation and new write requests are held while the console is unavailable. Recovery does not reload the page or repeat actions. If a write response was lost, check the current rules or settings before repeating the action: the server may already have applied it. Existing revision checks still protect concurrent changes.

Keep the tab open to retain unsaved input. This is connection recovery for an already loaded page, not offline administration. Opening or reloading a page still needs the server; credentials and management data are not stored in an offline cache.

## Anti-lockout profile

Pin the actual trusted management source networks and host-side SSH/web ports.
Use the reverse-proxy or relay listener port, not an unrelated public NAT port.
Keep an independent console and a second working management session available.
Replace the documentation address and installation path in this example:

```sh
sudo bash install.sh --upgrade --install-dir /opt/proxypermit \
  --management-cidr 192.0.2.8/32 --management-ssh-port 22 \
  --management-web-port 443 --plan
```

Review that plan and repeat with `--apply`. Repeat CIDR and port arguments when
necessary. Without an existing profile or an explicit network, an installing SSH
peer can supply the initial single-host source; local unattended installations
without either remain visibly unconfigured. Never substitute `0.0.0.0/0` or `::/0`.
The interactive installer asks for the trusted network and actual web port.

The root-owned `/etc/proxypermit/access-safety.json` is readable by the service
account but cannot be rewritten by the GUI. Additive UFW rules use the prefix
`ProxyPermit SAFETY IN - ...` and are inserted before ordinary rules. They are
checked in dry-run first; UFW activation and default policies are preserved.
Existing stateful return-traffic rules handle responses, without a broad new OUT
exception. Configuration, profile and firewall files are included in recovery.

The local Allow block is excluded from shared HA policy and policy-conflict
baselines, while native edit revisions still cover the complete file. A backup
keeps its own pinned management access when A publishes client rules. Restart
and rollback remain separate from draft saves. Ports/listeners and removal of
fixed exceptions are checked on the server, including incoming shared policy.

The GUI cannot change a pinned profile. Installer arguments add protected sources
and ports without removing existing ones. Plan removal of old exceptions through
out-of-band OS maintenance, reviewing the profile, native ACL block and owned UFW rules
together. Test a second management session before closing the original one.
This safeguards utility-managed changes; it cannot stop a root operator from
manually resetting the firewall or deleting the profile.

The local exception precedes shared ACLs because Tinyproxy stops at the first
matching client access rule; this is distinct from upstream routing order.
See the [Tinyproxy ACL implementation](https://github.com/tinyproxy/tinyproxy/blob/master/src/acl.c).

### Why management sources can be identical on several nodes

The profile lists allowed **source** addresses, not each node's own addresses.
In the VirtualBox lab, all three independent NAT connections report the forwarded
host connection as `10.0.2.2`. A `/32` protects that single observed source. This
is why the standalone and HA nodes can correctly show the same value. It does
not imply that their HA addresses or identities are identical. Behind a shared
NAT or reverse proxy, enforce any per-client network restrictions at that entry
point too; the source rule never replaces authentication or HTTPS.

## Renewing the HA peer key

Upgrade both nodes first and wait for successful automatic synchronization.
On A, open **Settings → High availability → Rotate peer key**. Confirm with your
current password and, if enabled for your account, a fresh authenticator code.
B receives the new key automatically through the existing pinned TLS connection.
It saves the candidate before asking A to revoke the old key. The interface shows
the transition and its completion; it never displays either peer key.

The transition expires after ten minutes. If it expires before B commits, both
keys are rejected and the nodes must be paired again. A lost commit response can
be retried with B's saved candidate. Policy and existing proxy connections remain
unchanged during key rotation. Certificate renewal is a separate operation.

If you use the older nginx-based internal TLS example, allow
`/internal/ha/credential-commit` and `/internal/ha/handback` alongside `enroll`
and `policy` before rotating.
Keep the peer source-address restriction and all other paths denied. Back up the
configuration, run `sudo nginx -t`, then reload nginx. The updated example is
`deploy/nginx/proxypermit-ha.conf.example`. The managed Gunicorn TLS endpoint
already restricts access to these four machine endpoints. Do not expose the
management interface through this internal listener.

## Renewing the internal HA certificate

This is an OS-administrator operation on A, separate from the certificate used
by the management website. Upgrade both nodes and check successful synchronization
first. The current internal certificate must remain valid for at least eleven
minutes. The following commands use the default installation directory:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates plan
sudo .venv/bin/python -m scripts.deploy.ha_certificates stage
sudo .venv/bin/python -m scripts.deploy.ha_certificates activate
```

Allow B to poll after staging. Activation refuses to commit until B has saved
the candidate pin; retry `activate` after the next synchronization if needed.
For an older nginx-based internal listener, add `--tls-service nginx.service` to
`stage`. With a custom installation path, also pass `--install-dir /your/path`.
Management restarts briefly; Tinyproxy and Keepalived are preserved.

Before commitment, `cancel` withdraws the offer without changing the active
certificate. After commitment, recovery must finish the new certificate; never
restore only the old certificate or old pin. An OS recovery unit completes an
interrupted commit at boot. Use `recover` to retry it manually, then `activate`
to obtain B's confirmation. An expired handover or changed peer may require
out-of-band review and pairing again. Verification is never disabled.

### Replace an expired internal certificate

New certificates are valid for one year. The Overview page and **Settings** warn on
both nodes from 30 days before the certificate expires; renew it then with the steps
above. After it expires, B refuses the connection and keeps its last policy, and
`stage` no longer works because B cannot learn the new certificate through the old
one. Run on A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates replace-expired
```

This works only when the certificate has expired or expires within eleven minutes.
It activates a new certificate and prints its pin. Copy the pin through your own
SSH connection and run on B:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates trust --pin NEW_PIN
```

B first connects to A with the new pin and its existing key, and saves the pin only
after receiving a valid policy. Wait for the next synchronization, then run
`activate` on A to confirm the replacement. The pairing itself does not change.

Candidate keys, original certificate/key/environment backups and the recovery
plan remain root-private under `/etc/proxypermit/ha-tls/maintenance`. Public
handover metadata is stored separately in
`/etc/proxypermit/ha-certificate-transition.json`; the web service does not need
access to a legacy private TLS directory. Maintenance events include the OS UID
and operation ID in the existing private audit log and follow its retention policy.

## Maintenance on an OS-protected cluster

This workflow is for an OS administrator who has already configured the tested
Pacemaker/Corosync resource, independent TLS witness and fencing. The normal HA
setup wizard does **not** provision these components yet. Keepalived must have
independent boot activation and automatic restarts disabled: Pacemaker owns it.

**Failover protection** in the interface shows recent root-verified cluster
evidence. It distinguishes protection not configured, uncertain state, degraded
protection, a stopped resource and conflicting ownership. Healthy evidence expires
after at most twenty seconds without a successful refresh. A configured fencer
must explicitly map both nodes to distinct targets and be monitored as available.
This does not replace a real fencing test or verify the independence of the
hypervisor, witness and power infrastructure.

For an app upgrade, extract the new release and run its installer on one node:

```bash
sudo bash install.sh --upgrade --cluster-maintenance --plan
sudo bash install.sh --upgrade --cluster-maintenance --apply
```

Use `--install-dir /your/path` for a custom installation. The installer requires
healthy quorum, witness and fencing, reserves maintenance for the whole cluster,
then puts this node in standby. Local changes start only after the peer owns the
protected VIP. OS packages, Keepalived configuration and cluster services are
preserved. After checking the manager and native proxy, it restores the exact
previous standby setting and releases the reservation. Wait for stable cluster
status before updating the second node. Shared policy is still published on A;
moving the VIP does not give B write authority. After each start, A keeps its
rules read only until the cluster confirms that it manages them.

To roll back the application release after a completed protected upgrade, use
the current backup name printed by that upgrade. Run the installer that
performed the upgrade from its extracted source directory:

```bash
sudo bash install.sh --rollback BACKUP_NAME --cluster-maintenance --plan
sudo bash install.sh --rollback BACKUP_NAME --cluster-maintenance --apply
```

Review the selected release before applying. The peer takes the VIP first.
The installer rebuilds the previous application release with current
configuration, accounts and filter rules, and keeps current fencing, firewall
rules and the management listener. Check that the previous application
version is compatible with current data before proceeding. This procedure
requires the protected-upgrade receipt written by the installer.

An interrupted or failed upgrade leaves the reservation in place. It has no
automatic expiry, so the other node cannot also enter maintenance. Review the
installer's backup manifest and repair the local installation first. Then use the
installed release to verify recovery:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_maintenance --recover
```

Recovery verifies local manager/proxy health, peer protection and matching
reservation ownership before restoring standby. Maintenance release retries
unconfirmed peer protection for up to 20 seconds before retaining the checkpoint
for recovery. It refuses changed operator
settings or an ambiguous checkpoint. Do not delete
`/etc/proxypermit/cluster-maintenance.json`, clear another node's reservation or
start Keepalived directly to bypass a refusal. Review unresolved cases through OS
cluster administration and out-of-band access. Restoring a full installation
backup still requires OS-managed cluster recovery.

### Remove a detached protected node

Keep direct SSH and management access to both nodes and independent recovery
access to the fencing platform. First arrange the surviving service through
OS cluster administration. Verify the peer is serving the VIP and will keep
quorum for the change. Stop the departing node's cluster participation. Its
`pacemaker.service`, `corosync.service`, `corosync-qdevice.service` and
`keepalived.service` must be inactive and persistently masked. The installer
does not edit the peer's cluster membership, witness or fencing topology.

Replacing a node with a different Proxmox VM ID requires a separate cluster
procedure. ProxyPermit derives the Corosync cluster name and witness enrollment
from the plan, which includes both VM IDs. A new ID changes that identity even
when the node keeps its hostname and IP address. Keep the retired VM isolated
and retain its recovery data until the replacement procedure has been verified.
See the [remaining replacement checks](planned-work.md#ha-with-protection-against-unsafe-takeover).

Use the release source on the detached node. **Settings → HA maintenance**
shows the read-only plan command. Review the owned firewall rules and services
in the plan before applying:

```bash
sudo bash install.sh --retire-ha --detached-ha --plan
sudo bash install.sh --retire-ha --detached-ha --apply
```

Retirement requires a native checkpoint and an absent local VIP. It verifies
that the peer's proxy and the local console remain reachable and removes only
the recorded HA and native cluster rules. Pinned management rules remain in
place. The local management console remains available after retirement.

If retirement is interrupted, confirm the local cluster services are still
masked and the peer is still serving the VIP. Rerun `--retire-ha --detached-ha
--plan` before reapplying. A completed retirement reports `alreadyRetired`.
An incomplete retirement retains the firewall rule record so the installer can
resume with the same scope. Keep the timestamped recovery backup if the checks
fail or a rule was edited.

To remove that console as well, verify SSH access, then review and apply:

```bash
sudo bash install.sh --uninstall --detached-ha --plan
sudo bash install.sh --uninstall --detached-ha --apply
```

The uninstaller checks retirement and verifies that the native services
remain masked. SSH settings, pinned firewall rules and the separately
installed fencing agent remain in place, along with OS packages, cluster
recovery records, policy and backups. Follow your cluster procedure to
replace the node or reconfigure the surviving deployment.

The installer also validates private native draft backups. It refuses symlinks,
linked files and legacy drafts with unsuitable ownership or permissions instead
of recursively changing application-writable paths as root. Review those files
through OS administration; do not apply a broad recursive permission command.
