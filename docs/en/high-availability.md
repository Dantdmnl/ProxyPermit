# Set up high availability

[Nederlands](../nl/hoge-beschikbaarheid.md) · [Documentation](README.md)

**For:** a system administrator with two working standalone nodes.
**Result:** clients use one shared proxy address and B automatically receives
policy published on A. Try this in the [VM lab](vm-lab.md) before production.

In the current development version, the sign-in screen and Settings identify
the management node as A or B. This
identity stays fixed when the virtual IP moves. Accounts and sessions are local
to each node. If the sign-in form detects a different node, the browser opens
a fresh form and asks you to sign in with that node's account.

If the VIP moves while the console is open, the page keeps the current form
visible and blocks further changes. Review or copy any unsaved settings before
choosing **Reopen management console**. After signing in, check the new node's
current settings before applying changes.

To add a recognizable public label, set `PROXYPERMIT_PUBLIC_NODE_LABEL` in the
node's protected `/etc/proxypermit/.env` and restart the management service
(`proxypermit.service`). Use up to 32 ASCII letters, digits, spaces, underscores
or hyphens, starting with a letter or digit. Choose a label suitable for people
who can reach the sign-in page.

!!! warning "Quorum and fencing are not configured automatically"
    This workflow sets up Keepalived and policy sync. It does not yet provide
    enforceable split-brain protection during network partitions. Read
    [Understand failover protection](#understand-failover-protection) before production use.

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

If B takes over traffic, it stays read only for shared policy. On a protected
cluster, an administrator can [manage filter rules on B](#manage-filter-rules-on-b-while-a-is-off)
while A is confirmed off. Accounts,
passwords, 2FA and host-specific settings stay local. HA is not a backup of
those files, and it does not protect against both servers losing power together.

## Prepare the network

Before continuing, read [Understand failover protection](#understand-failover-protection).

Before opening the setup form, collect these values from your network plan:

| Value | What to supply |
| --- | --- |
| A and B addresses | Two fixed IPv4 addresses on the HA network |
| Network interface | The connection on each server that carries the HA network; its name may differ between servers |
| VIP with prefix | A third, unused address reserved outside DHCP, including the subnet size |
| Allowed client network | The network whose devices should be able to use the proxy |
| VRRP ID | The same ID on both nodes, distinct from other VRRP groups on that network |

Use your real network values. A suggested VIP is not a reservation. The check
can detect a responding owner, but it cannot reserve an address or prove that a
silent device will never use it. Ask your network administrator if unsure.

Both hosts need active UFW with incoming traffic denied by default. Check that
your management access works and that the anti-lockout profile shows the right
sources and ports. Keep a second SSH session or console available. Conversion
adds narrow HA rules; it does not open unrestricted outbound internet access.

A's internal HA endpoint on port 8443 accepts only TLS 1.3, with hybrid
post-quantum key exchange where OpenSSL 3.5 or later is installed. Earlier
releases also accept TLS 1.3, so a rolling upgrade can start with either node.
The certificate pin is checked as before.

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

The existing setup is backed up before conversion. If conversion fails, read
the reported result before retrying. The [installation guide](installation.md#join-existing-standalone-nodes-through-the-web-interface)
explains recovery and service checks.

## Verify before handing over

- In **Settings**, the published and applied revisions should match. A revision
  is an identifier for a version of the shared policy. Allow time for B to fetch it.
- Publish one harmless test change on A. Confirm it appears on B, then restore it.
- Test an allowed and a blocked website from a real client using the **VIP**.
- In a maintenance window, stop A's proxy and verify that B takes over the VIP
  and serves that client. Restore A and check both status displays again.
- Record the management addresses, the VIP, recovery access and backup location.

The **Cluster** panel on the Overview page summarizes both nodes from the node
you are signed in to: its own role, proxy service and VIP, when the other node
last exchanged policy with it, failover protection and policy synchronization.
A node has no direct view of its peer. Without cluster protection, the panel
therefore reports VIP ownership only for the node you are signed in to. Only
system administrators see the node addresses and the link to Settings.

A matching revision proves policy agreement, not that client traffic works.
Do both checks. See [Troubleshooting](troubleshooting.md) if they disagree.

## Remove a node carefully

Revoking pairing requires your current administrator password and a fresh
authenticator code if you enabled 2FA.

To revoke synchronization, open **Settings → High availability → HA maintenance
→ Revoke pairing**. Revocation on A invalidates the peer credential;
revocation on B removes its local pairing. Check both nodes and revoke on both
before deliberately pairing them again. Their last active proxy policy remains
in place. Generate a new invitation on A and join from B; a new invitation
replaces any unused previous invitation. Redeemed and expired codes cannot be
used again. Keep the node clocks synchronized for invitations, 2FA and certificates.

Revoking a pairing stops synchronization; retiring a node stops its local HA
and proxy services. They are different actions. Before retirement, verify that
the other node already serves clients through the VIP. Follow
[Retire an HA node](installation.md#retire-an-ha-node). The console remains
available, and dedicated UFW anti-lockout rules are retained.

## Understand failover protection

The setup described here installs **Keepalived failover and automatic policy
synchronization**. It does not automatically install Pacemaker/Corosync, a witness
or fencing. Upgrades leave this choice to the administrator.

If the interface shows **Failover protection → Quorum and fencing are not
configured**, that is expected for this setup. It describes cluster protection,
not whether rules are synchronized. Check the policy revisions separately.

**Split brain** means both nodes act as the active node. If they lose contact
while both can still reach clients, VRRP alone cannot guarantee that only one
owns the VIP. Secure policy synchronization does not prevent this situation.

| Protection | Purpose | Current status |
| --- | --- | --- |
| Keepalived/VRRP | Move the VIP when a node or proxy becomes unavailable | Configured by the normal HA workflow |
| Quorum with an independent witness | Decide which side may continue after loss of contact | OS-prepared experimental integration; guided provisioning is planned |
| Fencing | Stop or power off a node before permitting an unsafe takeover | Requires platform-specific OS configuration and testing |

A witness must have an independent failure domain. Fencing credentials must be
limited to the intended nodes, and the power-off path must actually be tested.
ProxyPermit does not guess those settings or silently change your platform.

On an OS-prepared protected cluster, the console reports recent root-verified
evidence. Missing or expired evidence is shown as uncertain; it is never retained
as healthy indefinitely. When protection needs attention, Settings identifies
which checks could not be confirmed. For example, the witness connection can be
unconfirmed while the two proxy nodes together still have quorum. Use an actual
fencing test to validate takeover.

Protection can hold while no failover is possible: with the witness, one node
keeps quorum and the VIP when the other is off. Settings then adds **No standby
available** with the reason, and the cluster overview on the Overview page asks
for attention. The other node is offline, in standby or in maintenance mode, or
is excluded from the VIP after a failure. An exclusion ends by itself after the
`failure-timeout` (10 minutes on new clusters). To end it sooner, check the node
first, then run `sudo crm_resource --cleanup --resource proxypermit-vip`.
See [protected-cluster maintenance](administration.md#maintenance-on-an-os-protected-cluster)
and the [roadmap](planned-work.md) for the supported boundary and remaining work.

### Prepare a protected cluster (experimental)

System administrators can open **Settings → High availability → Prepare split-brain
protection**. The checks are local, root-exported and expire after 90 seconds.
They cover managed HA, the OS time-synchronization report, cluster packages,
the staged plan and the fencing agent. They do not enable quorum or prove that
the peer/witness is ready. Authentication and an actual power-off/recovery test
remain separate requirements; a copied plan never marks those tests complete.

Once a node is reserved for cluster-managed HA, this initial preparation panel
is hidden. Use the current **Failover protection** status instead. Experimental
OS-coordinated activation was verified in the disposable Proxmox lab; see the
[verification report](verification.md#native-quorum-activation-in-the-disposable-proxmox-lab).
The installed web helper saves the plan and prepares the fixed packages on
each node. The OS administrator handles witness enrollment, fencing and
activation.

1. Open the direct management address of A and choose **Proxmox VE**. See
   **Required network connections** for ports. For other platforms the console
   explains the available OS-managed options.
2. Enter the Proxmox VM IDs and the IPv4 addresses of the witness and Proxmox
   API. The node addresses and local OS hostname come from the installation.
   Enter the OS hostname of the other node and select **Validate Proxmox plan**.
3. Review **Firewall rules at activation** if shown, then select **Save plan
   on this node**. Download the plan. On B, choose **Proxmox VE** and use
   **Import the plan from node A**. Compare the fingerprints.
   Save it on B too. Use the same downloaded file on the witness.
4. After the saved fingerprint appears, select **Prepare cluster packages**
   on each node. Wait for local completion. The installation keeps the
   new cluster services inactive while ordinary HA continues. **Next on this
   node** shows when to continue over SSH with witness setup and fencing tests.

Confirm each change with your password and, when enabled, your authenticator
code. **Load saved plan** reopens the local plan for review. Once dependency
preparation begins, the plan is locked on that node.

In the development build, open **Witness enrollment and protected migration**
to see which host to use, the required network paths, and the next checks.
**Local witness enrollment and Corosync key recorded** confirms the matching
local preparation records. Before migration, the OS command verifies the
current certificate and compares the key with the peer’s evidence.

If a job fails, review the private systemd log. A failed preparation can
resume with the same plan.

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-cluster-web.service
```

The OS administrator can also write that same secret-free plan by hand:

```json
{
  "version": 1,
  "platform": "proxmox",
  "witness": "192.0.2.13",
  "fenceAddress": "192.0.2.100",
  "nodes": [
    {"name": "proxy-a", "address": "192.0.2.11", "target": "201"},
    {"name": "proxy-b", "address": "192.0.2.12", "target": "202"}
  ]
}
```

Use actual values, with A first and B second. The witness must be outside both
nodes' failure domain. An IP address alone cannot prove that independence.
Use the same JSON on all three hosts. To perform the local checks and staging
from the command line, run these commands in the installed directory:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node --stage
```

Expect `checkedHost: "a"` on A and `checkedHost: "b"` on B. On the witness,
use `--role witness` in both commands from the reviewed ProxyPermit application
directory. Expect `checkedHost: "witness"`. The witness needs only its own
planned address. A and B are also checked against their installed roles and
hostnames. Compare `planHash` on all three hosts before proceeding. It must
match even when the JSON files use different formatting.

Staging saves root-only `/etc/proxypermit/cluster-plan.json` without changing
UFW, Keepalived or Pacemaker. A reserved cluster uses its maintenance workflow.
Once dependency preparation starts, a different plan requires OS review.
An unsynchronized clock, missing dependencies or an agent without the required
authentication support must be resolved before activation.

### Prepare the OS and witness

If you are using the command line, preview dependency preparation on each
node and then apply it. Installation keeps the native cluster services inactive.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node --apply
```

Use `--role witness` on the witness. Before reserving a node, have the OS
administrator set up the mutually authenticated witness, enroll both
Corosync clients and verify the separate fencing power paths. Record the
power-off and recovery of both exact targets. Keep a direct administrative
session open to each host and check that you can restore it independently.
The preparation checklist in the web interface tracks local facts. The
site administrator coordinates these steps on the three hosts.

### Enroll the witness and verify peer fencing

On a new witness with an empty certificate store, initialize QNetd. Use
the reviewed ProxyPermit source directory on that host and keep direct
SSH available. Copy the public CA to A and B over authenticated SSH.

```bash
sudo corosync-qnetd-certutil -i
sudo python3 -m scripts.deploy.cluster_witness --apply
sudo openssl x509 -in /etc/corosync/qnetd/nssdb/qnetd-cacert.crt -noout -sha256 -fingerprint
```

Choose one operation ID with `openssl rand -hex 16` and set `operation` to
that value on both proxy nodes. Run the workspace command on A and B and
compare the plan hashes. Its `cluster` value is the certificate subject
and its `directory` is the private working directory.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight workspace --operation "$operation"
```

Use the [Corosync certificate enrollment procedure](https://manpages.debian.org/bookworm/corosync-qdevice/corosync-qdevice-net-certutil.8.en.html).
Initialize each new node's NSS store with the witness CA using
`corosync-qdevice-net-certutil -i -c /root/witness-ca.crt`. On A, generate
the request with `corosync-qdevice-net-certutil -r -n "$cluster"`. Transfer
the request to the witness and sign it there with
`corosync-qnetd-certutil -s -c /root/qdevice-net-node.crq -n "$cluster"`.
Import the signed certificate on A with `corosync-qdevice-net-certutil -M -c`.
Transfer the resulting root-only PKCS#12 bundle to B over authenticated SSH
and import it using `corosync-qdevice-net-certutil -m -c`. Both import
commands take the corresponding file after `-c`. These operations are
for a new dedicated cluster. Preserve an existing certificate store for OS
review if any phase is interrupted. Some package versions return an error
after importing on B. Continue only after the local ProxyPermit check below
confirms the expected certificate and key.

Set `witness_ca_sha256` to the value after `=` in the witness fingerprint
output and run the certificate check on both nodes. Compare `certificateHash`.
Then run the key command on A, transfer its private `authkey` to the
reported operation directory on B and run the key command on B too.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight witness --operation "$operation" --ca-sha256 "$witness_ca_sha256"
sudo .venv/bin/python -m scripts.deploy.cluster_preflight key --operation "$operation"
```

In a maintenance window, test the peer-only fencing agent from each node,
one peer at a time, using its configured Proxmox host and target. After
the agent turns the peer off, run `fence-off` from the surviving node.
Restore the peer through the independent Proxmox management channel, verify
its local services, then run `fence-on` on the same observer within ten
minutes. These commands query the authenticated power state of the planned
peer and record the result. Before migration, the test must be current
and use the same agent, credential and CA.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-off --operation "$operation"
sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-on --operation "$operation"
```

### Resume an interrupted reservation

Plan a maintenance window and keep direct OS access to both nodes. Verify
which node currently holds the VIP. Reserve the other node first, using the
same operation ID on both hosts and after completing dependency preparation
and the fencing test. Set `operation` to that shared operation ID and run:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native --phase reserve --operation "$operation" --experimental
```

The reservation phase emits a JSON report after it
confirms that Keepalived is inactive and the VIP is absent on that node.

Before reserving the current VIP owner, use a trusted SSH channel to transfer
the standby node’s JSON report. On the VIP owner, save it as root-only
`peer-reserved.json` in `/var/lib/proxypermit-cluster-bootstrap/<operation>/`.
The report is valid for five minutes. Run `--phase reserve` on the already
reserved node again to obtain a fresh observation if needed.
With the new preflight receipts, the VIP owner also compares both witness
fingerprints and the Corosync key fingerprint before stopping Keepalived.

If an interruption leaves a node in `reserving`, inspect both nodes with
`--phase status`, including who currently holds the VIP. Then resume with
the same operation ID. The reservation
blocks independent lifecycle actions as soon as the checkpoint exists.
If the local protection profile or the Keepalived override has changed,
resolve the difference through OS review before proceeding.
After restarting a node, wait for `timedatectl show --property=NTPSynchronized`
to report `yes` before resuming. The reservation command checks this again.

### Inspect an interrupted protected HA activation

On a reserved managed node, **Settings → Protected HA migration and recovery**
shows the local phase, operation ID and plan fingerprint from the latest OS
report. Open Settings using each node’s direct address and compare the two
identifiers. The phases may differ. If an identifier differs, is missing or
has expired, stop and check both hosts over SSH. On a fresh installation, the
HA settings guide you through creating A, joining B and checking synchronization
before protected cluster preparation.

Run this on A and B from the installed application directory:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native --phase status
```

Compare the operation ID, plan hash, and each host’s reported phase. The
command reads the checkpoint and live cluster without modifying either.
Use the next step reported by each node:

| Next step | What to do |
| --- | --- |
| `inspect-reservation` | Check the VIP owner, the two operation IDs and time synchronization. Resume the reservation on the standby before the VIP owner. |
| `transport` | Confirm that Keepalived is inactive and neither node owns the VIP. Prepare the reviewed Corosync transport with the shared key and the enrolled witness client certificates. |
| `start` | Compare the same plan on both nodes. Start the encrypted transport on each node. |
| `inspect-transport-and-pacemaker` | Confirm two-node membership and mutual TLS to the witness. Start Pacemaker on both nodes, then stage the stopped VIP configuration on each. |
| `activate` | Confirm both nodes see ready fencing and quorum with the VIP stopped. Activate once, then finalize on the other node. |
| `finalize` | The intended CIB is active and the VIP has one healthy owner. Finish the operation on the node that reports this step. |
| `retry-activation` | The intended CIB still has the VIP stopped and the witness and fencing are ready. Review both nodes and retry on the node that requested activation. The command rechecks the fencing test, maintenance reservation and CIB before writing. |
| `verify-fencing-test` | Review the fencing test receipt. Confirm a current power-off and recovery test before proceeding. |
| `inspect-vip-health` or `review` | Investigate Pacemaker and the node logs from the OS. Leave Keepalived under cluster control and retain the checkpoint. |

To perform a native step, replace `--phase status` with the approved phase
(`transport`, `start`, `pacemaker`, `seed`, `activate`, `finalize` or
`retry-activation`). Include `--operation "$operation" --experimental`,
using the ID confirmed on both nodes.

### Fencing platforms

| Platform | Provisioning and verification |
| --- | --- |
| Proxmox VE with QEMU | The native flow builds the CIB and scoped UFW rules. Use verified API TLS and restricted peer-only power credentials. Migration, abrupt shutdown, partition fencing and release rollback were exercised in the Proxmox lab. |
| VMware vSphere | An OS administrator can supply `fence_vmware_rest` with verified HTTPS and VM names that are unique in scope. Give the service identity power control only over the assigned VMs. ProxyPermit evaluates the resulting CIB. Live VMware fencing has yet to be verified. |
| KVM/libvirt | The OS administrator configures `fence_virtd` on the host and `fence_xvm` in the cluster. Restrict access to a dedicated management network and map each node to its exact VM UUID. ProxyPermit recognizes this provider in a live OS-managed cluster. The built-in setup remains specific to Proxmox. |
| Physical servers | Configure one directly addressable BMC per server with `fence_ipmilan`, IPMIv2 LAN+, cipher suite 17, and `onoff` power handling. Isolate the BMC network. If a BMC shares the server’s power supply, provide an independently powered fencing path and test loss of the supply. The application evaluates the resulting CIB. Hardware has yet to be verified in the lab. |

For the OS-managed adapters, provision Corosync, a client-authenticated TLS
witness, Pacemaker and the ProxyPermit VIP resource independently. Test that
the peer can switch off the exact target and keep it off, and that you can
restore the host through independent access. Agent availability in the CIB
does not prove those properties.

See the upstream [VMware REST fencing metadata](https://github.com/ClusterLabs/fence-agents/blob/main/tests/data/metadata/fence_vmware_rest.xml)
and [IPMI fencing agent](https://github.com/ClusterLabs/fence-agents/blob/main/agents/ipmilan/fence_ipmilan.py).
Pacemaker documents the [network and power requirements for fencing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/fencing.html#fence-devices).
See the [verification report](verification.md) for the live KVM/libvirt results.

### Why the VIP can move back to A

In protected HA, A is the preferred node when Pacemaker has to place the VIP.
After failover, a healthy B can continue serving it when A recovers. The
native profile assigns A a location score of `100` and gives the current
owner a resource stickiness score of `1000`.

If the VIP moves back to A, compare the move with the monitor and stop events
on B. In the [Proxmox lab trial](verification.md#vip-moved-from-b-to-a-after-a-monitor-timeout),
Pacemaker stopped the resource on B after a monitor timeout and recovered it
on A. The configured migration threshold of `1` made B ineligible for the VIP
after that failure. When a later monitor failure made A ineligible, neither
node served the VIP. Inspect both nodes’ failure counts even when both hosts
are online. See [Pacemaker resource placement](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/constraints.html)
and [failure handling](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/operations.html).

### Return the VIP to A

Move the VIP back to A only with the checked action on node A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_vip status
sudo .venv/bin/python -m scripts.deploy.cluster_vip return-to-a
```

`status` changes nothing. It shows where the VIP runs and what blocks a
return. `return-to-a` refuses unless all of these hold:

- the cluster is fully protected and the VIP runs only on B;
- both nodes are online and not in standby;
- Pacemaker recorded no VIP failure on A;
- the proxy on A passes its health check;
- the cluster configuration matches the enrolled plan.

It then adds a temporary location rule for A and waits until A serves the VIP
under full protection. The rule is always removed again, whether or not the
move succeeds; stickiness then keeps the VIP where it runs. Clients may notice
a short interruption while the VIP moves. If a failure on A is recorded, find
its cause first; `status` shows the cleanup command. Never use
`crm_resource --move` or `pcs resource move`: they leave a permanent placement
rule behind.

#### Return the VIP automatically

Policy changes are made on A. If your management network reaches only the VIP,
you can let A take the VIP back by itself. Set this in `/etc/proxypermit/.env`
on node A:

```ini
VIP_AUTO_RETURN=true
VIP_AUTO_RETURN_DELAY=15
```

A timer checks every minute and needs no restart after a change. The return
uses the same checks and the same temporary rule as `return-to-a`, and also
requires that:

- every check has passed without a break for `VIP_AUTO_RETURN_DELAY` minutes
  (5 to 1440, default 15);
- Pacemaker on A has been running at least as long, so a restarted or fenced A
  waits for a full period;
- B confirmed the policy revision that A published within the last 90 seconds,
  without a publication error.

Clients notice the same short interruption as with a manual return, so choose
a delay that fits your users. The audit log records `cluster_vip_auto_return_requested`
and `cluster_vip_auto_returned`, attributed to `automatic`.

If the VIP leaves A again within an hour of an automatic return, A stops
returning it and records `cluster_vip_auto_return_suspended`. A failed
automatic move does the same. Planned maintenance or standby of A does not
count. Find the cause, then run `return-to-a`; a successful manual return
re-enables the automatic return. `status` shows the setting, any suspension and
when the next return is possible.

### Manage filter rules on B while A is off

On a protected cluster, B can temporarily manage the filter rules when A is off.
Both nodes need a version with this function, and B must have fetched A's policy
at least once with it. Update both nodes before you need it.

**Take over on B.** Sign in on B as a system administrator. The cluster overview
shows **Manage rules here** when all of these hold:

- B has quorum, serves the VIP and has working fencing;
- the hypervisor confirmed that A is off, through fencing that happened after A
  left the cluster. An unreachable A is not enough;
- B has no pending changes, and its active rules are the ones it received from A.

Otherwise the overview names the missing condition. Confirm with your password
and optional 2FA. The takeover never happens by itself, because a change
published on A just before it failed may not have reached B. Afterwards everyone
who may edit rules can do so on B. Tinyproxy settings, accounts and HA settings
are still managed on their own node.

A normal shutdown of A does not involve fencing, so it gives no proof. If A must
stay off, let the cluster confirm it on B:

```bash
sudo stonith_admin --fence NODE_A_NAME
```

This cuts the power of A. Check the name with `sudo crm_mon -1` first. If B
itself restarts while A is off, it needs new proof in the same way.

**When A returns.** Start A as usual. On a protected cluster, A keeps its rules
read only after every start until the cluster confirms that it manages them. B
stops editing, offers its rules to A and waits until A has published them. Then
A manages the rules again. This normally takes less than a minute and needs no
action.

**When both nodes changed.** If A had published a change that B never received,
nothing is replaced automatically. A shows **Compare and choose**: a system
administrator sees which rules exist only on A or only on B and chooses one of
the two versions. The other version is replaced on both nodes; each node keeps a
backup of its own previous rules under **History**.

**When B does not come back.** If B is lost before it returned its rules, choose
**Continue with the rules of this node** on A. Changes made on B are then
replaced when it returns. Do this before you replace B permanently: `rotate-key`
refuses while B is still recorded as the manager.

On either node, this read-only command shows who manages the rules:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.policy_writer --status
```

If your own nginx configuration serves the internal HA endpoint, also allow
`/internal/ha/handback`; see `deploy/nginx/proxypermit-ha.conf.example`.

### Manage the cluster when only the VIP is reachable

If your management network allows only the VIP, you always reach the node that
currently serves it. Prepare this before you need it:

- **Accounts:** create the same people on A and on B. Accounts, passwords and 2FA
  are local, so an account that exists only on A cannot sign in on B.
- **SSH host keys:** each node has its own host key. After a VIP move, SSH warns
  that the key of the VIP changed. Do not switch that check off. Read the
  fingerprint on the console of each node with
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` and store both verified keys
  for the VIP address in `known_hosts`.
- **Return of the VIP:** turn on [automatic return](#return-the-vip-automatically).
  Once A is back it manages the rules again, but the VIP stays on B until it is
  moved. Until then, you cannot change rules through the VIP.
- **Both nodes changed:** the VIP then does not return by itself, because the nodes
  do not have the same rules. The choice between them is made on A. Someone with
  access to A itself first runs [`return-to-a`](#return-the-vip-to-a).

An SSH tunnel to the VIP, for example `ssh -L 8080:127.0.0.1:8080 USER@VIP`, ends
when the VIP moves. Open it again and sign in on the other node. The sign-in
page shows whether that is A or B.

### Check a stopped or failing VIP

Open an SSH connection to each node's own address. Compare cluster membership,
the resource owner and the journal around the first failure.

```bash
sudo crm_mon --one-shot --failcounts
sudo corosync-quorumtool -s
sudo journalctl --namespace=proxypermit -u pacemaker.service -u keepalived.service --since "30 minutes ago"
```

After a full cluster restart, the native Proxmox profile uses
`wait_for_all: 1`. Both proxy nodes must see each other before quorum can form
for the first time, even if one node can reach the witness. **Failover
protection** shows this specific wait when Corosync confirms it. Check that
Corosync is running on both proxy nodes and that they can reach each other on
the cluster network. If a node is unavailable, restore it or follow your OS
cluster recovery procedure. Keep the VIP under cluster control throughout
recovery. See [Corosync votequorum](https://manpages.debian.org/bookworm/corosync/votequorum.5.en.html).

The same wait returns when one node runs alone and loses the witness, even for
several seconds. The VIP then stays down after the witness is reachable again,
until the other node is back. Start the other node if you can. If B has to stay
off and A is blocked, run these steps on A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_replace status
sudo .venv/bin/python -m scripts.deploy.cluster_replace recover-quorum --retired-vm B_VMID
```

Continue only if `status` reports `recover-quorum` as the next step, and use its
`standbyTarget` as `B_VMID`. The command refuses unless the witness is connected
and Proxmox confirms that B is off. B is not removed and can rejoin later. There
is no such command for B: if B is blocked, bring A back.

#### Pacemaker stopped after a failure

Pacemaker stays down after a fatal error, for example when the hypervisor pauses
a node for almost a minute. ProxyPermit then stops Keepalived on that node, because
nothing guards the VIP against a second owner any more. If the other node has
quorum, it powers off the failed node and takes over the VIP. If no other node is
available, the proxy is unreachable through the VIP until you start Pacemaker again:

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-vip-release.service -u pacemaker.service -n 50
sudo systemctl start corosync.service corosync-qdevice.service pacemaker.service
sudo crm_mon --one-shot
```

Pacemaker starts the VIP only after it has quorum. If the node waits for the other
node, follow the steps above. Do not start Keepalived yourself.

#### Recover a node running alone automatically

A or B can lift this wait by itself. Set this in `/etc/proxypermit/.env` on both
nodes:

```ini
VIP_SURVIVOR_RECOVERY=true
```

A timer checks every 15 seconds and needs no restart after a change. A node
releases the wait only when:

- it had quorum earlier in the same Corosync run, so after a restart it still
  waits for the other node;
- the other node is not a cluster member, and the witness is connected;
- no cluster maintenance is in progress;
- its own fencing agent confirms through Proxmox that the other VM is off.

If Proxmox is unreachable or the other VM is running, the node stays blocked. The
VIP is still interrupted until the witness is reachable again and the checks have
passed. The audit log records `cluster_quorum_auto_recovery_requested` and
`cluster_quorum_auto_recovered`, attributed to `automatic`. After three releases
that Corosync does not confirm, the node stops trying until it has quorum again.

For an OS-managed cluster, check its configured quorum policy. The libvirt
test profile formed quorum with A and the witness while B was still off.
Record the configured policy and the observed votes when testing cold starts.

The VIP agent reports whether the Keepalived unit state was unexpected, the
address was missing, or the local Tinyproxy probe failed. If Pacemaker reports
a monitor timeout, the agent might have been stopped before it could report a
result. Fix the underlying issue and verify quorum and fencing before asking
Pacemaker to recover the VIP. Keepalived remains under Pacemaker control.

Record the execution time inside the monitor error as well as the journal
timestamp. Pacemaker can report the same retained failure again when it
recalculates placement. If several Pacemaker processes miss IPC responses
around the monitor failure, compare journal and guest kernel evidence with
host CPU scheduling, memory pressure and storage latency for that interval.
Preserve the original failcounts until you have captured the evidence.

If old monitor failures leave no eligible owner, record the failures first.
After checking quorum, witness connectivity, fencing and local proxy health,
ask Pacemaker to retry only the failed monitor on one eligible host. Replace
`proxy-node-a` with that host's cluster name.

```bash
sudo crm_resource --cleanup --resource proxypermit-vip --node proxy-node-a --operation monitor --interval 5s
```

Check both nodes for a single VIP owner, then test the proxy from a client.
This procedure was verified in the [Proxmox lab](verification.md#vip-recovery-and-detached-node-removal-on-proxmox).

A rolling cluster upgrade updates the installed VIP agent when it matches the
previous ProxyPermit release. An agent customized by the OS administrator
requires its own review and update.

### Shorter VIP start on a protected cluster

On a protected cluster, Pacemaker starts Keepalived on one node only, after
quorum and confirmed fencing. Waiting for another VRRP master serves no purpose
there. ProxyPermit therefore starts Keepalived with
`/etc/keepalived/proxypermit-protected.conf`, a copy of the generated
configuration with VRRP version 3 and an advertisement interval of 0.2 seconds
instead of 1. The systemd file
`/etc/systemd/system/keepalived.service.d/proxypermit-protected-start.conf`
selects it. A rolling upgrade adds both files while the node is in maintenance.
If the generated `keepalived.conf` or one of these files was changed, the
upgrade leaves everything as it is. Pairs without cluster protection keep the
interval of 1 second, because their nodes use the advertisements to choose the
VIP owner.

### Failure timeout and automatic updates

A single VIP failure excludes that node from the VIP (`migration-threshold=1`).
New clusters let that failure expire after 10 minutes (`failure-timeout=10min`),
so one monitor timeout no longer excludes the node until someone cleans up the
resource. On a cluster set up earlier, add the same timeout once on one node
after capturing the evidence; ProxyPermit recognizes both layouts. Name the
attribute set and attribute as shown. Without `--set-name`, Pacemaker creates a
separate set that ProxyPermit does not recognize as its own configuration:

```bash
sudo crm_resource --resource proxypermit-vip --meta --set-name proxypermit-vip-options \
  --nvpair proxypermit-vip-failure-timeout --set-parameter failure-timeout --parameter-value 10min
```

The VIP monitor checks Keepalived, the address and the local proxy every
5 seconds and normally finishes within a second. A health probe that stalls for
2 seconds gets one more attempt, so a briefly paused guest no longer moves the
VIP. A probe that answers with an error still fails immediately. New clusters
allow the monitor 20 seconds; clusters set up earlier keep 10 seconds and
receive the repeated probe with the next upgrade. Give protected nodes at least
2 vCPUs: on the 1-vCPU Proxmox lab pair, host contention paused the guests for
15 to 38 seconds.

Automatic package updates must not restart cluster services on the node that
holds the VIP. A restart releases the VIP, and without fencing or with an
excluded peer no node takes it over. Managed installations add
`/etc/needrestart/conf.d/proxypermit-cluster.conf`, so needrestart only lists
Pacemaker, Corosync, the quorum device and Keepalived after an update. Restart
them during planned [maintenance](administration.md#maintenance-on-an-os-protected-cluster),
one node at a time.

### Check a replacement standby on Proxmox

Run the check on A from the active release directory, using a root-only copy of the
protected cluster plan. In that copy, change only B's Proxmox VM ID. Keep B's node
name and network addresses so the proposed guest fills the same cluster slot.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native \
  --phase replacement-review --candidate-plan /root/replacement-plan.json
```

The command reads the local cluster state and reports whether A has confirmed
protection, owns the VIP and has an unreserved cluster configuration. A
`waiting-for-quorum` result means the cluster must recover quorum before this
procedure can continue. Keep the replacement disconnected from the cluster.

`initialSetupWouldUse` shows the cluster identity that initial enrollment would
derive from the changed plan. Use this to spot a change in witness identity before
attempting enrollment. A `reviewed` result confirms local checks only. Permanent
replacement still requires proving the former guest stays offline, revoking its
cluster and fencing access, and testing synchronization and VIP takeover with
the replacement.

### Recover after local Proxmox fencing credentials expire

Settings warns seven days before the local fencing credential expires. Renew it
then, so the cluster never runs without working fencing. If Settings reports an expired local fencing credential, use that node’s own
management address and keep it out of the VIP role while restoring protection.
Have the OS administrator renew the peer-only credential on the approved
Proxmox endpoint. Keep the local profile root-only, retain the verified CA
and verify the exact peer mapping. Check the agent's authenticated status
before making the node eligible again. Compare quorum, fencing readiness and
VIP ownership on both nodes. For evidence used by a pending migration, repeat
the fencing power-off and recovery checks with the renewed credential.

### Proxmox lab fencing credentials (experimental)

The optional `scripts/dev/proxmox_fencing.py` helper runs on the Proxmox host.
Its default is a scope preview. With explicit `--apply`, it creates a new user,
role and two privilege-separated tokens; each token can manage only the peer VM
in the reviewed existing pool. It refuses existing identities/output directories
and verifies effective permissions before allowing delegated file access.
Partial state is retained for root review after failure. It never powers off a VM.

To replace standby B with a new VM, add `--replace-b NEW_VMID` to the original
`--cluster`, `--pool`, `--node-a` and `--node-b` values. The retired B VM must be
stopped. The helper first revokes every earlier B token, then moves A's
permission from the retired VM to the replacement and issues a newly named
token for the replacement, limited to VM A. A's existing token keeps its value
and gets the new expiry. The results are stored in `replace-NEW_VMID` inside
the existing credential directory. See the
[replacement trial](verification.md#permanent-standby-replacement-on-proxmox).

On node A, run the guarded steps as root from the active release
(`cd /opt/proxypermit/current && sudo .venv/bin/python -m scripts.deploy.cluster_replace STEP`):

1. `status` is read-only. It shows the recorded standby VM, whether B is still a
   Corosync member, whether A waits for all nodes, and the next step.
2. `recover-quorum --retired-vm OLD_VMID` is needed only when A is blocked by
   WaitForAll after the retired B is gone. It refuses unless B is absent, the VM
   ID matches the recorded standby, the witness is connected and A's own fencing
   agent confirms through Proxmox that the VM is off. The release applies only to
   the running Corosync; every later cold start waits for all nodes again.
3. `retarget-fencing --scope FILE` uses the root-only `node-a-scope.json` from
   `replace-NEW_VMID`, which contains no secret. It requires quorum with the VIP
   on A and an unchanged cluster configuration. It updates A's profile, records
   the new target in `/etc/proxypermit/cluster-members.json` and changes the
   host map. If Proxmox rejects A's token for the new VM, the previous profile is
   restored and nothing else changes.
4. `bundle --target NEW_VMID` writes `replacement-NEW_VMID.json` to the operation
   folder. It contains the plan, the members record and the shared witness client
   certificate, but never the Corosync key. It is valid for one hour. Copy it to
   the new B as a root-only file (mode `0600`) over a trusted channel, and delete
   the copy when the join is finished.

Prepare the new B as a fresh VM with the same hostname and address as the retired
B, installed from the same release as A with `--mode ha --ha-node b`. Pair it with
A in Settings, install the fencing agent (`scripts.deploy.proxmox_fence --apply`),
make the Proxmox host name resolve to the fencing address, and enable UFW. Copy
`node-b.json` from `replace-NEW_VMID` to B as a root-only file. Then run on B:

5. `join --bundle FILE --token node-b.json`. With `--token`, `join` builds B's
   fencing profile from the token and the Proxmox endpoint and CA that A uses.
   It refuses until every condition holds: same release
   as A, the policy from the bundle is synchronized, network time works, the
   cluster packages are prepared, the Proxmox host name resolves to the fencing
   address, and B's own token confirms that A is on. If the packages are missing,
   `join` stores the plan and tells you to run
   `scripts.deploy.cluster_bootstrap --role node --apply`; then run `join` again.
   `join` reserves Keepalived, adds the cluster firewall rules and installs the
   Corosync configuration, the witness certificate and the members record.
   Corosync stays stopped: B gets the cluster key only when the key is rotated
   from A, so the retired B can never rejoin with its old key.

Then rotate the cluster key. Clients keep using the VIP on A throughout; in the
lab trial the rotation caused no failed client requests.

6. On A, `prepare-key` writes `next-authkey` to the operation folder and shows
   its SHA-256. Copy the file to B the same way as the bundle.
7. On B, `install-key --key FILE` checks B's fencing again, installs the key and
   starts Corosync and the quorum device. B then waits for A. It prints the
   `keySha256` value for the next step.
8. On A, `rotate-key --peer-key-sha256 VALUE` refuses unless the value matches
   A's prepared key. It sets maintenance mode in ProxyPermit's own cluster
   properties, so Pacemaker leaves the VIP running. It stops the cluster stack
   on A, keeps the old key in `previous-authkey`, starts Corosync with the new
   key and waits until B and the witness form quorum. Then it starts Pacemaker
   on A. If B does not appear within two minutes, the step stops with the VIP
   still on A; run it again to keep waiting.
9. On B, `start-cluster` starts Pacemaker once both nodes and the witness agree.
   It enables the cluster services at boot; Keepalived stays disabled.
10. On A, `finish` requires both nodes online in Pacemaker. It clears B's standby
    flag, turns maintenance mode off and waits until protection is confirmed.
    It then removes both key files. Destroy the retired VM only after this step.

Never use `pcs property set` for maintenance mode in this cluster. It writes a
second `maintenance-mode` property to another property set. ProxyPermit then
cannot tell which value applies and reports the cluster as degraded. `status`
names such duplicate properties and shows how to remove the extra copy.

The cluster name and witness certificate stay the same: they belong to the
enrolled plan, while the members file holds the current standby VM and every
retired one. Retired VM IDs can never be used as a standby again.

The role contains `VM.Audit` and `VM.PowerMgmt`; Proxmox's latter privilege also
permits starting/resetting that peer. It grants no host administration or access
to other guests. Tokens expire after 14 days by default: arrange replacement
before expiry. This helper prepares lab credentials, not production token rotation.

Some distribution versions of `fence_pve` lack API-token support. The opt-in
`scripts.deploy.proxmox_fence` module installs a separately named, pinned
ClusterLabs backport after checking its source hash. See
[the included source and license](https://github.com/Dantdmnl/ProxyPermit/tree/main/deploy/fence-agents).
The application account must not read `/etc/proxypermit/proxmox-fencing.json`.
That root-only profile contains `version`, `host`, `pveNode`, peer `target`,
token `expires`, `tokenId` and `token`. The fixed public CA file is
`/etc/proxypermit/proxmox-fencing-ca.pem`. The endpoint must match its certificate
hostname. Never enable unverified TLS or place tokens in CIB/CLI arguments.

The backport permits only status, monitor and off against the configured peer.
Plan its installation without `--apply`; install explicitly with `--apply`.
The distribution agent is preserved. Test the actual agent's off and recovery
path before enabling a protected cluster. Source integrity and metadata alone
do not establish working fencing.
