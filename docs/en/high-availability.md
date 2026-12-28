# Set up high availability

[Nederlands](../nl/hoge-beschikbaarheid.md) · [Documentation](README.md)

With two servers, devices use one shared proxy address. If one server fails, the other takes
over that address. You change the rules on one node; the other receives them automatically.

**For:** a system administrator with two working standalone servers. Try it in the
[test lab](vm-lab.md) first.

!!! warning "Both nodes can become active"
    If the network between the nodes fails, ordinary HA cannot prevent that both use the
    shared address. Read [Understand failover protection](#understand-failover-protection)
    before you put it into use.

## Understand what each node does

A node is one server. In this guide, **A** is where you change shared rules and
settings; **B** receives them automatically. **Keepalived** moves a shared virtual
IP address (the **VIP**) to the healthy node. Clients use the VIP as their proxy
address, so they do not need a different address after takeover.

These are two separate jobs:

| Job | How it works |
| --- | --- |
| Change and copy policy | Publish on A; B fetches and applies it automatically |
| Handle client traffic | The healthy node holding the VIP serves clients |

B stays read only, also while it handles the traffic. Only with
[protected HA](protected-ha.md#manage-filter-rules-on-b-while-a-is-off) can an administrator
change rules on B while A is off.

Settings of the server itself are not copied, and accounts only if you
[turn that on](#use-the-same-accounts-on-both-nodes). HA is therefore not a backup.

### Use the same accounts on both nodes

By default each node has its own accounts. To let everyone sign in on both nodes with the same password, 2FA and role:

1. On **node A**, open **Settings → Users and sign-in → Synchronize accounts between nodes** and choose **Turn on**.
2. On **node B**, do the same with an administrator account of node B itself. The received accounts appear right away, marked
   **From node A**.

From then on, node B looks for changes every minute.

- **Change these accounts on node A.** Someone you remove there also loses access to B. A new password, role or 2FA setting ends
  their sessions on B.
- **Keep your own administrator on node B.** Accounts of B itself stay as they are. If a name exists on both nodes, B uses its own
  account and shows the name.
- **If node A is off,** the received accounts keep working.
- **Turning it off** on either node removes the received accounts from B. If A will not return, choose **Keep the received
  accounts on this node** on B first.

The accounts travel over the secured connection between the paired nodes, never as readable passwords. Node B does receive the
password hashes and 2FA secrets, so protect B as well as A. Company and RADIUS accounts are not copied: set up that sign-in on
each node.

### See which node you are on

The sign-in page and **Settings** show whether you are on A or B. This stays the same when the
shared address moves. If it moves while you have the console open, the page keeps what you
typed and asks you to sign in again: choose **Reopen management console** and use your account
on that node.

To show a name of your own on the sign-in page, set `PROXYPERMIT_PUBLIC_NODE_LABEL` in
`/etc/proxypermit/.env` and restart `proxypermit.service`. Use at most 32 letters, digits,
spaces, underscores or hyphens. Everyone who can open the page can read it.

## Prepare the network

Before opening the setup form, collect these values from your network plan:

| Value | What to supply |
| --- | --- |
| A and B addresses | Two fixed IPv4 addresses on the HA network |
| Network interface | The connection on each server that carries the HA network; its name may differ between servers |
| VIP with prefix | A third, unused address reserved outside DHCP, including the subnet size |
| Allowed client network | The network whose devices should be able to use the proxy |
| VRRP ID | The same ID on both nodes, distinct from other VRRP groups on that network |

The console suggests a free address for the VIP, but cannot reserve it. Do that in your DHCP server or
address plan, or ask your network administrator.

On both servers, the firewall (UFW) must be on and deny incoming traffic by default. Check that the
[anti-lockout profile](administration.md#anti-lockout-profile) shows your own network, and keep a second
session open. The setup only adds the firewall rules that HA needs. This takes UFW 0.36.2 or later, so Ubuntu 22.04 cannot be used
for HA.

B fetches the rules from A over an encrypted connection on port 8443 (TLS 1.3). B recognizes A by its
certificate, so another server cannot take its place.

## Create A, then join B

1. On **A**, open **Settings → High availability → Set up HA** and choose
   **Create a new HA cluster**.
2. Select the detected HA connection. Check every filled value, enter B's fixed
   address, and review the VIP and allowed client network.
3. Review the proposed changes and firewall rules. Confirm with your current
   password and, if enabled, your authenticator code. Wait for completion and
   sign in again after the console restarts.
4. On A, choose **Add node** and copy the pairing code. It expires after ten
   minutes. Treat it like a password; do not paste it into logs or tickets.
5. On **B**, choose **Set up HA → Join using a pairing code**. Paste the code,
   select B's own HA connection, review the changes and confirm.
6. Wait for completion, then sign in on B again.

### If the setup fails

The console makes a backup first and returns to it when something goes wrong; installed packages stay.
Read the reported result before you try again.

| Message or situation | What to do |
| --- | --- |
| The configuration changed after your review | Review the new plan and confirm again. |
| Packages cannot be downloaded | Install `keepalived`, `ufw`, `openssl` and `iputils-arping` yourself. The setup does not open internet access. |
| The shared address is in use | Choose another one and reserve it. The check cannot see a device that is switched off. |
| A new attempt stays blocked | The earlier one may still be running; see below. |

```bash
sudo systemctl status proxypermit-ha-setup.service
sudo journalctl -u proxypermit-ha-setup.service
```

Has the service stopped and does the server work as before? Then remove
`/var/lib/proxypermit/ha-setup-request.json`, if it is still there, and start again.

## Verify before handing over

- In **Settings**, the published and applied revisions should match. A revision
  is an identifier for a version of the shared policy. Allow time for B to fetch it.
- Publish one harmless test change on A. Confirm it appears on B, then restore it.
- Test an allowed and a blocked website from a real client using the **VIP**.
- In a maintenance window, stop A's proxy and verify that B takes over the VIP
  and serves that client. Restore A and check both status displays again.
- Record the management addresses, the VIP, recovery access and backup location.

The **Cluster** panel on the Overview page shows both nodes: the role, the proxy, the VIP, the last contact
and the synchronization. A node cannot look inside the other one. Without protected HA, you therefore see who
has the VIP only for the node you are signed in to.

A matching revision proves policy agreement, not that client traffic works.
Do both checks. See [Troubleshooting](troubleshooting.md) if they disagree.

## Remove a node carefully

There are two different actions. For both, you need your password and, if you use 2FA, your code.

| Action | What it does | Use it to |
| --- | --- | --- |
| **Revoke pairing** | Stops copying the rules. Both proxies keep working with their last rules. | Pair the nodes again |
| **Retire this HA node** | Stops the proxy and HA services on this node | Take a server out of the pair |

**Pair again:** choose **Settings → High availability → HA maintenance → Revoke pairing** on both nodes.
Then create a new code on A and use it on B. A new code replaces an unused earlier one, and a code works once.
The clocks of both nodes must be right.

**Take a server out:** first check that the other node has the VIP. Then follow
[Retire an HA node](installation.md#retire-an-ha-node).

## Understand failover protection

The setup on this page installs Keepalived. It moves the shared address when a server or its
proxy fails. That covers most failures, but not every one.

**What can go wrong:** if the two nodes lose contact with each other while both still reach the
devices, each thinks the other has failed. Both then use the shared address. This is called
split-brain. Connections can fail until the network is repaired. The rules stay correct,
because only A can change them.

| Protection | What it does | Ordinary HA | Protected HA |
| --- | --- | --- | --- |
| Keepalived | Moves the address when a node or proxy fails | Yes | Yes |
| Quorum with a third server | Decides which node may continue | No | Yes |
| Fencing | Switches off a node before the other takes over | No | Yes |

**Settings → High availability → Failover protection** therefore shows **Quorum and fencing are not configured**
for ordinary HA. That is not an error, and it says nothing about the synchronization of rules.

Reduce the chance of split-brain with two separate network connections between the nodes. If
you must rule it out, use [protected HA](protected-ha.md). That is experimental, and an upgrade
never turns it on by itself.

## Renewing the HA peer key

B uses this key to fetch the rules from A. Renew it if someone else may have seen it, or as your own policy
requires. The proxy and its rules keep working.

1. Check that both nodes have the same version and that synchronization works.
2. On A, choose **Settings → High availability → Rotate peer key** and confirm with your password and, if
   you use 2FA, your code.
3. Wait until the console reports that it is finished. B receives the new key by itself.

If B does not respond within ten minutes, both keys are refused. Then [pair the nodes again](#remove-a-node-carefully).

??? note "Do you use your own nginx in front of port 8443?"

    Before you start, also allow `/internal/ha/credential-commit`, `/internal/ha/handback` and `/internal/ha/accounts`, next to
    `enroll` and `policy`. Keep the restriction to the address of the other node and deny every other path. Test with
    `sudo nginx -t` and reload nginx. See `deploy/nginx/proxypermit-ha.conf.example`.

## Renewing the internal HA certificate

This certificate protects the connection between the nodes. It is not the certificate of the website you manage
ProxyPermit with. It is valid for one year; the console warns 30 days before it expires.

Check first that both nodes have the same version and that synchronization works. Then run this on A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates plan
sudo .venv/bin/python -m scripts.deploy.ha_certificates stage
sudo .venv/bin/python -m scripts.deploy.ha_certificates activate
```

- `plan` shows what will happen and changes nothing.
- `stage` offers the new certificate to B.
- `activate` starts using it. If B has not received it yet, this is refused: wait a moment and try again.

The console restarts briefly; the proxy keeps running. Add `--install-dir /your/path` if you use another folder,
and `--tls-service nginx.service` to `stage` if your own nginx handles port 8443.

**Changed your mind?** Before `activate`, `cancel` withdraws the offer. After that you can only finish: do not put
back the old certificate. **Interrupted?** The server continues at the next start, or run `recover` and then
`activate`. If the nodes no longer accept each other, [pair them again](#remove-a-node-carefully).

### Replace an expired internal certificate

After the certificate expires, B refuses the connection and keeps using its last rules. `stage` no longer works.
Run on A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates replace-expired
```

This works only for a certificate that has expired or expires within eleven minutes. It shows the fingerprint (pin)
of the new certificate. Copy it over your own SSH connection and run on B:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates trust --pin NEW_PIN
```

B saves the pin only after it has received valid rules from A. Wait for the next synchronization and run `activate` on
A. The nodes stay paired.

The old certificate and keys are kept in `/etc/proxypermit/ha-tls/maintenance`, readable by root only. The audit log
records who did this.
