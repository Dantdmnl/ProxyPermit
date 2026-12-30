# Protected HA (experimental)

[Nederlands](../nl/beveiligde-ha.md) · [Documentation](README.md)

Ordinary HA cannot rule out that both nodes use the shared address at the same time.
Protected HA can: Pacemaker and Corosync decide which node may continue, a third server
(the **witness**) breaks a tie, and **fencing** switches off a node before the other one
takes over.

**For:** an operating system administrator with two working, paired HA nodes. Start with
[Set up high availability](high-availability.md) if you do not have those yet.

!!! warning "Experimental"
    The normal HA setup does not install this protection, and an upgrade never turns it on.
    It has been tested in a Proxmox lab. Try it on servers you can restore first.

| What do you want to do? | Go to |
| --- | --- |
| Set up protection for an existing pair | [Prepare the cluster](#prepare-the-cluster) |
| Continue after an interruption | [Finish with one command](#finish-with-one-command) |
| Move the VIP back to A | [Return the VIP to A](#return-the-vip-to-a) |
| Change rules while A is off | [Manage filter rules on B](#manage-filter-rules-on-b-while-a-is-off) |
| Update or roll back a node | [Maintenance](#maintenance) |
| Find out why the VIP is down | [Check a stopped or failing VIP](#check-a-stopped-or-failing-vip) |
| Replace node B with a new server | [Replace node B](#replace-node-b-on-proxmox) |

## Prepare the cluster

Preparing changes nothing about your current HA: the shared address keeps working as it does
now. Plan a maintenance window for the last part, the activation.

**You need:**

- two paired nodes with working [ordinary HA](high-availability.md);
- a third, small Linux server as witness. It must not depend on the same host, power or
  network as the nodes; a separate IP address alone does not prove that;
- access to the Proxmox API, or one of the other [fencing platforms](#fencing-platforms);
- SSH access to all three servers that does not run through the shared address.

**In the console:**

1. Open the address of node A itself, not the shared address. Go to **Settings → High
   availability → Prepare split-brain protection** and choose **Proxmox VE**.
   **Required network connections** lists the ports to open.
2. Fill in the Proxmox VM IDs, the IPv4 addresses of the witness and the Proxmox API, and the
   hostname of the other node. Choose **Validate Proxmox plan**.
3. Read **Firewall rules at activation** if it is shown. Choose **Save plan on this node** and
   download the plan.
4. On B, choose **Proxmox VE** and **Import the plan from node A**. Compare the fingerprints
   and save the plan there too.
5. Choose **Prepare cluster packages** on each node and wait until it is finished. The new
   services stay off. The plan can no longer be changed on that node.

Confirm each change with your password and, if you use 2FA, your code. **Load saved plan** shows
the plan again. If the preparation fails, look in the log and start it again with the same plan:

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-cluster-web.service
```

### Finish with one command

The rest happens on the servers, over SSH. You run the same command on A, B and the witness. Each
time it does the next step on that server and tells you where to continue. The console cannot start
these steps, so someone who gets into the console cannot switch off a server.

On A and B:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_guide
```

For fencing through Proxmox, first install the library of the operating system on A and B:

```bash
sudo apt install fence-agents-common python3-pycurl
```

On Debian 12, the first package is called `fence-agents`.

On the witness, extract the same [release](installation.md) and run this in that folder. The witness needs an
active UFW firewall that lets your SSH connection in:

```bash
sudo python3 -m scripts.deploy.cluster_guide
```

**1. Certificates and keys.** The servers do not need access to each other over SSH. Each one shows a
block of text that you paste on the next one, including the `BEGIN` and `END` lines.

| Run it on | It does | Paste |
| --- | --- | --- |
| A | Makes the certificate request | Nothing yet |
| Witness | Installs the witness service and signs the request | The block of A |
| B | Makes its own key for this exchange | Nothing yet |
| A | Stores the certificate and makes the cluster key | The blocks of the witness and B |
| B | Stores the certificate and the cluster key | The second block of A |

The last block contains the keys of the cluster. It is encrypted, and only B can read it. Did you
close the window? Run the command on A with `--keys` to see it again.

**2. Fencing.** Plan a maintenance window. B continues with this step at once; run the command on A
when B is done. Each node:

1. asks for the [API token of Proxmox](#fencing-credentials-on-proxmox) that can switch off the
   other VM, and keeps it only when Proxmox confirms it;
2. asks you to type the name of the other node, and then switches that node off as if the power failed;
3. waits until you have started that VM again in Proxmox.

**3. Activation.** Begin on the node that does **not** have the shared address. It shows a block that
is valid for five minutes. Paste it on the other node, and then run the command on the first node
once more. Both nodes wait for each other and finish the setup. The proxy is unreachable for one or two minutes.

**Interrupted?** Run the command again: it continues where it stopped. When the setup is finished, it
shows the state of the cluster. If it refuses to continue, it names the reason; solve that first and
do not start Keepalived yourself.

The checks in the console look at one node only and expire after 90 seconds. They show what is
ready, but do not replace the test in which you really switch off a node.

## The separate steps

The command above does all of this for you. Use these steps to review what happens, or to repair a
setup that the command refuses to continue.

### Check the plan from the command line

You can also write the plan yourself. It contains no secrets. Use your own values, with A
first and B second:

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

Copy the same file to all three hosts. Run this on A and B, in the folder of the installed
application (`/opt/proxypermit/current`). The first command only checks; the second saves the
plan:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node --stage
```

On the witness, use `--role witness`, in the folder with the extracted release.

- `checkedHost` must be `a` on A, `b` on B and `witness` on the witness.
- `planHash` must be the same on all three hosts, even if the layout of the files differs.

The plan is saved in `/etc/proxypermit/cluster-plan.json`, readable by root only. The firewall,
Keepalived and Pacemaker do not change. Solve reported problems first, such as a clock that is
not synchronized or missing packages.

### Prepare the OS and witness

Did you use **Prepare cluster packages** in the console? Then the nodes are ready and only the
witness is left. Otherwise, run this on each node. The first command shows the plan, the second
installs the packages:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node --apply
```

On the witness, use `--role witness`. The cluster services stay off.

Keep an SSH session open to each host. Check that you can start a node again through Proxmox
itself, because the fencing test switches it off.

### Enroll the witness and verify peer fencing

These steps are for a new cluster with an empty certificate store. If a store already exists,
or a step was interrupted halfway, keep the files and find out first what they belong to.

**1. Prepare the witness.** Run this on the witness and copy the public CA file to
`/root/witness-ca.crt` on A and B:

```bash
sudo corosync-qnetd-certutil -i
sudo python3 -m scripts.deploy.cluster_witness --apply
sudo openssl x509 -in /etc/corosync/qnetd/nssdb/qnetd-cacert.crt -noout -sha256 -fingerprint
```

**2. Choose one operation ID** with `openssl rand -hex 16`. Set the variable `operation` to that
value on both nodes and run:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight workspace --operation "$operation"
```

`planHash` must be the same on both nodes. The output also gives `cluster`, the name for the
certificate, and `directory`, the private working folder.

**3. Create the certificate.** Transfer the files over SSH. The
[Corosync manual](https://manpages.debian.org/bookworm/corosync-qdevice/corosync-qdevice-net-certutil.8.en.html)
explains each command.

| Host | Command | Result |
| --- | --- | --- |
| A and B | `corosync-qdevice-net-certutil -i -c /root/witness-ca.crt` | The node trusts the witness |
| A | `corosync-qdevice-net-certutil -r -n "$cluster"` | A request; copy it to the witness |
| Witness | `corosync-qnetd-certutil -s -c /root/qdevice-net-node.crq -n "$cluster"` | A signed certificate; copy it to A |
| A | `corosync-qdevice-net-certutil -M -c FILE` | A PKCS#12 bundle; copy it to B |
| B | `corosync-qdevice-net-certutil -m -c FILE` | B has the same certificate |

The bundle contains a private key: keep it readable by root only. Some package versions report
an error on B although the import worked. The next step shows whether it did.

**4. Check the certificate and share the key.** Set `witness_ca_sha256` to the fingerprint from
step 1, the part after `=`. Run the first command on both nodes and compare `certificateHash`.
Run the second on A, copy `authkey` to the working folder on B, and run it on B as well:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight witness --operation "$operation" --ca-sha256 "$witness_ca_sha256"
sudo .venv/bin/python -m scripts.deploy.cluster_preflight key --operation "$operation"
```

**5. Test fencing in a maintenance window**, one node at a time:

1. Let the fencing agent on one node switch off the other.
2. On the node that is still running, record that the other is off:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-off --operation "$operation"
    ```

3. Start the other node through Proxmox and check its services.
4. Within ten minutes, record on the same node that it is back:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-on --operation "$operation"
    ```

5. Repeat this the other way round.

Both commands ask Proxmox for the real power state. If you change the agent, the token or the CA
afterwards, repeat the test.

### Reserve the nodes

A reservation hands a node over to the cluster: Keepalived stops there and can no longer start by
itself. Use this section for the first reservation and to continue after an interruption.

1. Plan a maintenance window and find out which node has the VIP.
2. Reserve the **other** node first. Use the same operation ID on both nodes:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_native --phase reserve --operation "$operation" --experimental
    ```

    The JSON report confirms that Keepalived is stopped and the VIP is not on that node.

3. Copy that report over SSH to the node with the VIP. Save it, readable by root only, as
   `/var/lib/proxypermit-cluster-bootstrap/<operation>/peer-reserved.json`. It is valid for five
   minutes; repeat step 2 for a new one.
4. Reserve the node with the VIP using the same command. It first compares the certificates and
   the key of both nodes. After this the VIP is down until you
   [activate the cluster](#activate-the-cluster).

**Interrupted?** Look at both nodes with `--phase status` and continue with the same operation
ID. After a restart, wait until `timedatectl show --property=NTPSynchronized` reports `yes`. If
the command says that the protection profile or the Keepalived settings have changed, find out
why before you continue.

### Activate the cluster

Each node reports which step comes next. You see this under **Settings → High availability → Protected HA migration
and recovery**, on the address of the node itself, or on the command line. The operation ID and
the plan fingerprint must be the same on both nodes; the phases may differ. If an ID differs, is
missing or has expired, stop and check both hosts over SSH.

Run this on A and B from the installed application directory:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native --phase status
```

This command changes nothing. Do what each node reports as its next step:

| Next step | What to do |
| --- | --- |
| `inspect-reservation` | Check the VIP owner, the two operation IDs and time synchronization. Resume the reservation on the standby before the VIP owner. |
| `transport` | Confirm that Keepalived is inactive and neither node owns the VIP. Prepare the reviewed Corosync transport with the shared key and the enrolled witness client certificates. |
| `start` | Compare the same plan on both nodes. Start the encrypted transport on each node. |
| `inspect-transport-and-pacemaker` | Confirm two-node membership and mutual TLS to the witness. Start Pacemaker on both nodes, then stage the stopped VIP configuration on each. |
| `activate` | Confirm both nodes see ready fencing and quorum with the VIP stopped. Activate once, then finalize on the other node. |
| `finalize` | The intended cluster configuration is active and the VIP has one healthy owner. Finish the operation on the node that reports this step. |
| `retry-activation` | The cluster configuration still has the VIP stopped, and the witness and fencing are ready. Review both nodes and retry on the node that requested activation. The command first repeats its checks. |
| `verify-fencing-test` | Review the fencing test receipt. Confirm a current power-off and recovery test before proceeding. |
| `inspect-vip-health` or `review` | Investigate Pacemaker and the node logs from the OS. Do not start Keepalived yourself and keep the recorded progress. |

To carry out a step, replace `--phase status` with `transport`, `start`, `pacemaker`, `seed`,
`activate`, `finalize` or `retry-activation`, and add `--operation "$operation" --experimental`.

## Fencing platforms

| Platform | Setup and test status |
| --- | --- |
| Proxmox VE with QEMU | ProxyPermit sets up the cluster configuration and firewall rules. Use certificate checks and a separate token per node that can only control the other VM. Tested in the Proxmox lab: migration, sudden power loss, a network split and going back to an older release. |
| VMware vSphere | Set up `fence_vmware_rest` yourself, with certificate checks and unique VM names. Give its account power control over these VMs only. ProxyPermit reads the resulting cluster configuration. [Example](#fencing-on-vmware-vsphere). Tested with a simulated vCenter, not yet on VMware. |
| KVM/libvirt | Set up `fence_virtd` on the host and `fence_xvm` in the cluster yourself. Use a separate management network and link each node to the UUID of its VM. Tested: ProxyPermit recognizes this in a running cluster. |
| Physical servers | Use one management controller (BMC) per server with `fence_ipmilan`, IPMIv2 LAN+, cipher suite 17 and the `onoff` method, on a separate network. If the BMC shares its power supply with the server, add a fencing method with its own power. [Example](#fencing-on-physical-servers). Tested with a simulated BMC, not yet on hardware. |

On platforms other than Proxmox you set up Corosync, the witness, Pacemaker and the VIP resource
yourself. Test that each node can switch off exactly the right server and that it stays off, and
that you can start it again in another way. An agent that is listed in the cluster does not prove
this.

More information: [VMware REST agent](https://github.com/ClusterLabs/fence-agents/blob/main/tests/data/metadata/fence_vmware_rest.xml),
[IPMI agent](https://github.com/ClusterLabs/fence-agents/blob/main/agents/ipmilan/fence_ipmilan.py),
[Pacemaker on fencing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/fencing.html#fence-devices)
and the [test results](verification.md).

### Fencing on VMware vSphere

This example uses vCenter on `vcenter.example.com`, with the VMs `proxy-a` and `proxy-b`.

1. Create a vCenter account with a role that can only power these two VMs on and off.
2. On both nodes, install the agent, and add the CA certificate of vCenter to the trusted certificates of the system:

   ```bash
   sudo apt install fence-agents-vmware-rest   # Debian 12: fence-agents
   sudo cp vcenter-ca.crt /usr/local/share/ca-certificates/
   sudo update-ca-certificates
   ```

3. On both nodes, save the password in a script that only root can read, for example `/etc/proxypermit-vmware/password`. Do
   this in the same way as in step 3 for [physical servers](#fencing-on-physical-servers).
4. On both nodes, check that the agent can see both VMs:

   ```bash
   sudo fence_vmware_rest --ip=vcenter.example.com --username=fence@vsphere.local \
     --password-script=/etc/proxypermit-vmware/password --ssl --ssl-secure --action=list
   ```

5. On one node, add the fencing. `pcmk_host_map` links the name of each node to the name of its VM:

   ```bash
   sudo pcs stonith create fence-vmware fence_vmware_rest ip=vcenter.example.com \
     username=fence@vsphere.local password_script=/etc/proxypermit-vmware/password ssl=1 ssl_secure=1 \
     pcmk_host_check=static-list pcmk_host_list="node-a node-b" \
     pcmk_host_map="node-a:proxy-a;node-b:proxy-b" op monitor interval=60s
   ```

6. Check with `sudo pcs stonith status` that it is `Started`, and test each direction during maintenance.

If vCenter is down, no node can be switched off and a takeover waits. So do not run vCenter only on the host of one of the
nodes.

### Fencing on physical servers

This example uses node A with its BMC on 10.0.1.11, and node B with its BMC on 10.0.1.12.

1. Create an account named `fence` on both BMCs. It needs the right to control the power, and nothing else.
2. On both nodes, install the agent and `ipmitool`. Without `ipmitool` the agent is present but cannot switch anything off,
   and most systems do not install it by themselves:

   ```bash
   sudo apt install fence-agents-ipmilan ipmitool   # Debian 12: fence-agents ipmitool
   ```

3. On both nodes, save the password in a script that only root can read, so that it does not appear in the cluster
   configuration:

   ```bash
   sudo install -d -m 700 /etc/proxypermit-bmc
   sudo install -m 700 /dev/null /etc/proxypermit-bmc/password
   sudoedit /etc/proxypermit-bmc/password
   ```

   Contents of the file:

   ```sh
   #!/bin/sh
   echo 'PASSWORD'
   ```

4. On one node, add fencing for both servers. Use the names that `crm_node -l` shows:

   ```bash
   sudo pcs stonith create fence-a fence_ipmilan ip=10.0.1.11 username=fence \
     password_script=/etc/proxypermit-bmc/password lanplus=1 cipher=17 method=onoff \
     pcmk_host_check=static-list pcmk_host_list=node-a op monitor interval=30s
   sudo pcs stonith create fence-b fence_ipmilan ip=10.0.1.12 username=fence \
     password_script=/etc/proxypermit-bmc/password lanplus=1 cipher=17 method=onoff \
     pcmk_host_check=static-list pcmk_host_list=node-b op monitor interval=30s
   ```

   Do not add a location rule that keeps `fence-a` away from node A, as some guides advise. Pacemaker already lets the
   other node do the switching off. With such a rule, an upgrade of B cannot be completed, because fencing of A stops while B
   is in maintenance.

5. Check with `sudo pcs stonith status` that both are `Started`; it does not matter on which node. Then test each direction
   during maintenance.

If UFW also closes outgoing traffic, allow UDP 623 to both BMCs. When a server and its BMC lose power together, the other
node cannot confirm that the server is off. It then does not take over the shared address, and clients have no proxy until
the BMC is back. Fencing with its own power, such as a switched power strip, prevents this.

## Daily use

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

- **Accounts:** let node B [use the accounts of A](high-availability.md#use-the-same-accounts-on-both-nodes), or create the same
  people on both nodes. Otherwise an account that exists only on A cannot sign in on B.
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

## Maintenance

### Update the nodes

Update one node at a time. The installer first builds and checks the new release while the node stays in
service. Then it moves the VIP to the other node and makes the change. Clients notice one short interruption
at most.

1. Check under **Settings → High availability → Failover protection** that the cluster is healthy.
2. Extract the new release on the node and run its installer. Add `--install-dir /your/path` if
   you use another folder:

    ```bash
    sudo bash install.sh --upgrade --cluster-maintenance --plan
    sudo bash install.sh --upgrade --cluster-maintenance --apply
    ```

3. Wait until **Failover protection** is healthy again, then update the other node.

During the change, only one node can serve the VIP. An error on that node, for example because the
hypervisor is overloaded and pauses it, then stops the VIP until the error expires after
[1 minute](#failure-timeout-and-automatic-updates).
Update at a quiet moment and do not put other heavy work on the hypervisor. To retry sooner, see
[Find the cause and retry](#find-the-cause-and-retry). If the installer reports **Cluster maintenance
was not released**, wait until the VIP works and follow
[After an interrupted upgrade](#after-an-interrupted-upgrade).

The installer refuses to start without quorum, a connected witness and working fencing. It leaves
the operating system packages, the Keepalived configuration and the cluster services as they are.
Rules are still changed on A, also while B has the VIP. After each start, A keeps its rules read
only until the cluster confirms that it manages them.

### Go back to the previous version

Use the backup name that the last upgrade showed, and the installer of that same upgrade:

```bash
sudo bash install.sh --rollback BACKUP_NAME --cluster-maintenance --plan
sudo bash install.sh --rollback BACKUP_NAME --cluster-maintenance --apply
```

The plan shows which version returns. Check in its release notes that it can read your current
data: accounts, rules, settings, fencing and firewall rules stay as they are now. This works only
after an upgrade that was completed with `--cluster-maintenance`.

### After an interrupted upgrade

The other node cannot start maintenance until this one is finished. First repair the installation
on this node; the installer shows where its backup is. Then let ProxyPermit check it and end the
maintenance:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_maintenance --recover
```

If this is refused, solve the reason that it gives. Do not delete
`/etc/proxypermit/cluster-maintenance.json`, do not clear the maintenance of the other node and do
not start Keepalived yourself. Restoring a full installation backup on a protected node cannot be
done with the installer; recover the cluster through the operating system.

### Remove a detached protected node

Use this when a node leaves the cluster for good, but its server stays. To put a new server in the
place of B, see [Replace node B](#replace-node-b-on-proxmox).

**Before you start**, keep SSH access to both nodes and access to the fencing platform.

1. Make sure that the other node has the VIP and keeps quorum. You arrange this in the cluster
   itself: the installer does not change the membership, witness or fencing of the other node.
2. On the node that leaves, stop and mask `pacemaker.service`, `corosync.service`,
   `corosync-qdevice.service` and `keepalived.service`.
3. Extract the release on that node, check the plan and apply it. It lists the services and
   firewall rules that will be removed:

    ```bash
    sudo bash install.sh --retire-ha --detached-ha --plan
    sudo bash install.sh --retire-ha --detached-ha --apply
    ```

The console on this node keeps working, and so do the firewall rules for management. If the step is
interrupted, check that the services are still masked and run it again, starting with `--plan`.
`alreadyRetired` means that it was finished. Keep the backup if a check fails.

To remove the console as well, check your SSH access first:

```bash
sudo bash install.sh --uninstall --detached-ha --plan
sudo bash install.sh --uninstall --detached-ha --apply
```

SSH settings, management firewall rules, the fencing agent, operating system packages, the rules and
the backups stay on the server.

If the installer refuses a saved draft because of its owner, permissions or links, check that file
by hand. Do not change the permissions of a whole folder at once.

## Check a stopped or failing VIP

Open an SSH connection to each node's own address. Compare cluster membership,
the resource owner and the journal around the first failure.

```bash
sudo crm_mon --one-shot --failcounts
sudo corosync-quorumtool -s
sudo journalctl --namespace=proxypermit -u pacemaker.service -u keepalived.service --since "30 minutes ago"
```

**After a full restart**, both nodes must see each other once before the cluster starts (`wait_for_all`), even if one of them can already
reach the witness. **Failover protection** tells you when it is waiting for this. Check that Corosync runs on both nodes and that they can reach
each other. Do not start Keepalived yourself. See the
[Corosync manual](https://manpages.debian.org/bookworm/corosync/votequorum.5.en.html).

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

### The node with the VIP failed and no node takes over

The Overview page shows **Clients may have no proxy**. The other node waits, because it cannot confirm that the failed server
is off. This happens when the fencing device is unreachable too, for example when a server and its BMC lose power together,
or when the Proxmox host is down.

1. Repair the connection to the fencing device if you can. The takeover then follows by itself, within 2 minutes on a cluster
   that was set up with 1.5 or later, and within 15 minutes on an older one. To try again at once, run this on the
   working node:

   ```bash
   sudo pcs stonith fence NODE --off
   ```

2. If that is not possible, go to the failed server. **Make sure that it is off**, for example by unplugging it. Do not
   rely on a ping or on a console that does not open: a server without a network can still be running.
3. Only then, confirm it on the working node with the name that `sudo crm_mon -1` shows:

   ```bash
   sudo pcs stonith confirm NODE
   ```

The working node takes over within about a minute. If you confirm this while the server still runs, both nodes can use the
same address.

### Both nodes may have the virtual IP

The Overview page shows **Both nodes may have the virtual IP** when Pacemaker reports two owners, or when a node has the address
while Pacemaker does not know that. The second case also happens for less than a minute after Pacemaker restarts on the node with the VIP:
it still has to check what is running. The warning then disappears by itself, and nothing is wrong.

If it stays for longer than a minute, run this on both nodes, with your own virtual IP:

```bash
sudo crm_mon --one-shot
ip -4 address show | grep -F VIRTUAL_IP
```

- **Only one node shows the address:** let Pacemaker check again with `sudo pcs resource refresh proxypermit-vip`.
- **Both nodes show the address:** switch off the node that `crm_mon` does not name as the owner, or B if it names both. Run `sudo pcs stonith fence NODE --off`
  on the other node. Find the cause before you start it again.

### Pacemaker stopped after a failure

Pacemaker stays down after a fatal error, for example when the hypervisor pauses
a node for almost a minute. ProxyPermit then stops Keepalived on that node, because
nothing guards the VIP against a second owner any more. It starts Pacemaker again
after 30 seconds. If the other node was running, it has usually powered off the
failed node and taken over the VIP by then.

Pacemaker starts the VIP only after the node has quorum. A node that runs alone may
wait for the other node first; follow the steps above. The proxy is unreachable
through the VIP until then. Do not start Keepalived yourself. The cause is in the log:

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-vip-release.service -u pacemaker.service -n 50
sudo crm_mon --one-shot
```

### Recover a node running alone automatically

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

On a cluster that you set up yourself, other quorum settings may apply. Write down the settings and
the number of votes when you test a cold start.

### Find the cause and retry

1. **Write down the errors first.** They disappear when you clean up. Use the time inside the error
   message: Pacemaker can report an old error again later.
2. **Read what the monitor found:** Keepalived in an unexpected state, a missing address, or a proxy
   that did not answer. After a timeout there may be no reason; compare the journal and the kernel
   log with the CPU, memory and storage load of the host.
3. **Solve the cause** and check quorum, the witness, fencing and the proxy on the node.
4. **Let Pacemaker try again** if old errors exclude both nodes. Do this for one node and replace
   `proxy-node-a` with its cluster name:

    ```bash
    sudo crm_resource --cleanup --resource proxypermit-vip --node proxy-node-a --operation monitor --interval 5s
    ```

5. Check that exactly one node has the VIP and test the proxy from a client.

This was tested in the [Proxmox lab](verification-history.md#vip-recovery-and-detached-node-removal-on-proxmox).

An upgrade also updates the program that monitors the VIP, unless you changed it yourself.

**An error that you can ignore:** `pacemaker-controld` sometimes logs `error receiving from setup sock … Transport endpoint
is not connected (107)`. ProxyPermit reads the cluster status every few seconds, and a connection can close just before
Pacemaker has finished setting it up. In the lab this happened about 20 to 40 times a day, without any effect on the status
or the VIP.
If the console also reports a problem, follow the steps above.

## Background: how the VIP moves

### Why the VIP can move back to A

Pacemaker prefers A, but leaves the VIP where it is as long as that node works well. After a failover, B therefore normally keeps it when A
returns: the preference for A counts for `100` and staying in place for `1000`.

Does it move back to A anyway? Then B usually had an error. One error excludes a node (`migration-threshold=1`). If A then has an error too,
neither node has the VIP, even though both are online. Compare the time of the move with the messages on B, and look at the error counters of both
nodes. This happened once [in the Proxmox lab](verification-history.md#vip-moved-from-b-to-a-after-a-monitor-timeout). Pacemaker explains
[placement](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/constraints.html) and
[error handling](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/operations.html).

### Try fencing again sooner

When fencing fails ten times, Pacemaker waits for its next periodic check before it tries again. By default that is
15 minutes. Clusters set up with 1.5 or later check every 2 minutes. On an older cluster, run this once on one node:

```bash
sudo crm_attribute --type crm_config --set-name proxypermit-bootstrap-options \
  --id proxypermit-option-cluster-recheck-interval --name cluster-recheck-interval --update 2min
```

Use the names as shown, so that ProxyPermit still recognizes its own configuration.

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
That failure expires after 1 minute (`failure-timeout=1min`). If the other node is
off, this decides how long clients have no proxy after an error on the node that is left.

**Clusters set up before 1.5.0-dev.5** use 10 minutes, or no limit at all. Shorten this once.
First update both nodes to 1.5.0-dev.5 or later, then run this on one of them. Use the names
as shown, so that ProxyPermit still recognizes its own configuration:

```bash
sudo crm_resource --resource proxypermit-vip --meta --set-name proxypermit-vip-options \
  --nvpair proxypermit-vip-failure-timeout --set-parameter failure-timeout --parameter-value 1min
```

The VIP monitor checks Keepalived, the address and the local proxy every
5 seconds and normally finishes within a second. A health probe that stalls for
2 seconds gets one more attempt, so a briefly paused guest no longer moves the
VIP. A proxy that refuses gets 3 seconds to return, because a published rule
change restarts it; only then does the monitor fail. Keepalived's own check, every
2 seconds, also tries again before it counts a refusal. New clusters
allow the monitor 20 seconds; clusters set up earlier keep 10 seconds and
receive the repeated probe with the next upgrade. Give protected nodes at least
2 vCPUs: on the 1-vCPU Proxmox lab pair, host contention paused the guests for
15 to 38 seconds.

Automatic package updates must not restart cluster services on the node that
holds the VIP. A restart releases the VIP, and without fencing or with an
excluded peer no node takes it over. Managed installations add
`/etc/needrestart/conf.d/proxypermit-cluster.conf`, so needrestart only lists
Pacemaker, Corosync, the quorum device and Keepalived after an update. Restart
them during planned [maintenance](#maintenance),
one node at a time.

## Replace node B on Proxmox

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

### Replace the node step by step

To replace standby B with a new VM, add `--replace-b NEW_VMID` to the original
`--cluster`, `--pool`, `--node-a` and `--node-b` values. The retired B VM must be
stopped. The helper first revokes every earlier B token, then moves A's
permission from the retired VM to the replacement and issues a newly named
token for the replacement, limited to VM A. A's existing token keeps its value
and gets the new expiry. The results are stored in `replace-NEW_VMID` inside
the existing credential directory. See the
[replacement trial](verification-history.md#permanent-standby-replacement-on-proxmox).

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

## Fencing credentials on Proxmox

### Renew a fencing token

Settings warns seven days before the token of a node expires. Renew it then: without a valid token
the node cannot switch off the other one.

1. Has it already expired? Keep the VIP on the other node until this is solved, and open the
   console on the address of the node itself.
2. Create a new token in Proxmox that can only control the other VM.
3. Put it in `/etc/proxypermit/proxmox-fencing.json`. Keep the file readable by root only and keep
   the CA file. Check that `target` is the ID of the other VM.
4. Check under **Failover protection** on both nodes that quorum and fencing are healthy and that
   one node has the VIP.

Are you still preparing the cluster? Then repeat the fencing test with the new token.

### Create access in a Proxmox lab

In a test lab, `scripts/dev/proxmox_fencing.py` creates the access for you. Run it on the Proxmox
host. Without `--apply` it only shows what it would do.

- It creates one user, one role and two tokens. Each token can only control the other VM, inside an
  existing pool. The role has `VM.Audit` and `VM.PowerMgmt`; the latter also allows starting and
  resetting that VM.
- It refuses existing accounts and output folders and checks the resulting permissions. After an
  error, it leaves everything in place so that you can look at it. It never switches off a VM.
- Tokens expire after 14 days, unless you choose otherwise. They are not renewed automatically.

**The fencing agent.** Some versions of `fence_pve` cannot use API tokens. ProxyPermit includes a
version that can, under its own name; the agent of your distribution stays in place. It can only
ask for the status and switch off the configured VM. View the plan and install it with:

```bash
sudo .venv/bin/python -m scripts.deploy.proxmox_fence
sudo .venv/bin/python -m scripts.deploy.proxmox_fence --apply
```

See [its source code and licence](https://github.com/Dantdmnl/ProxyPermit/tree/main/deploy/fence-agents).

**The files.** `/etc/proxypermit/proxmox-fencing.json` contains `version`, `host`, `pveNode`,
`target` (the other VM), `expires`, `tokenId` and `token`. Only root may read it, not the account of
the application. The CA is in `/etc/proxypermit/proxmox-fencing-ca.pem`, and `host` must match the
name in the certificate. Never switch off the certificate check, and never put a token in the
cluster configuration or on a command line.

Always test switching off and starting a node before you activate the cluster.
