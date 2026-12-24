# Verification report

[Nederlands](../nl/verification.md) · [Documentation](README.md)

## 24 December 2026: release archive of 1.4.4 on a standalone server

A disposable Ubuntu 24.04 server ran the published archive of 1.4.3 and a locally built
archive of 1.4.4 with HTTPS and an allowlist. Every step ended with a sign-in through the
console and an allowed and a blocked request through Tinyproxy.

| Step | Result |
| --- | --- |
| Clean installation of 1.4.3 with three rules | Passed |
| Upgrade to 1.4.4 | Rules and Tinyproxy configuration unchanged; address check, removing two rules at once and undoing it worked |
| Rollback to 1.4.3 | Passed; the same configuration and rules |
| Removal with `--purge` | No failed or remaining services; SSH and its firewall rule kept |
| Clean installation of 1.4.4 | Passed, including the new functions |
| Removal and a new installation right after it | Passed |
| Eight rule changes within a second | Two restarts; the proxy kept running |
| Eight rule changes, one every 0.8 seconds | Eight restarts; the proxy kept running |

The first run found two faults that this release fixes. After quick rule changes, systemd
refused to start Tinyproxy again (`start-limit-hit`), so the proxy stayed stopped; 1.4.3
has this fault too. A new installation right after a removal reported that the console port
was in use.

The tested archive has this SHA-256 digest. The published archive differs from it only in
this report:

```text
8f86e9e3c9a2a7587acdacf78e184ba66a5546ad10cf8c914bf503041f9d7eff
```

## 24 December 2026: settings and address check on a standalone server

Tested through the console of a standalone Ubuntu server with two web workers and a
temporary administrator, on unreleased builds of 1.4.4-dev.2.

| Check | Result |
| --- | --- |
| Update server: a repository that does not exist | Refused; nothing saved |
| Update server: a public Forgejo repository | Saved in a file that only the service account can read; the installation job reads the same address |
| Backup without filter rules | The file name ends in `-partial`; restoring its settings leaves the rules unchanged |
| Wrong password or a value outside the range | Refused; nothing saved |
| Three failed attempts and a lockout of 10 seconds | The third attempt was blocked at once; a new attempt was possible after 11 seconds |
| New privacy contact | Shown in 12 of 12 requests, spread over the workers |
| **Check an address** for three allowed and two blocked names | The same answer as a request through Tinyproxy, five times out of five |

Real release sources on GitHub, Gitea and Forgejo were read as well. GitLab has another
interface and is refused.

## 24 December 2026: Pacemaker stops while a node has the VIP

On 23 December the hypervisor of the lab paused node B (8107) for almost a minute.
Pacemaker ended with a fatal error and stayed down, while Keepalived kept the VIP on a
node without quorum. When A started, it did not take over, so the VIP was never on two
nodes, but the cluster needed manual repair.

After the [correction](high-availability.md#pacemaker-stopped-after-a-failure), the same
error was caused on purpose: A was powered off, B had the VIP, and the Pacemaker
controller on B was made to end with the same fatal exit code.

| Moment | Observation on B |
| --- | --- |
| 1 second | Pacemaker is down; the release service starts |
| 2 seconds | Keepalived is stopped and the VIP is gone |
| 32 seconds | Pacemaker is active again. Without quorum it does not start the VIP |
| A powered on again | Both nodes online, VIP on A, without manual steps |

The same error on A while B was running: B confirmed through the hypervisor that A was
off 4 seconds later and had the VIP after 6 seconds.

When only one part of Pacemaker crashed, Pacemaker restarted it by itself and the
release service did nothing. In one variant with a permanently failing attribute
daemon, Pacemaker kept trying to stop and the VIP stayed on that node, which still had
quorum; restarting the node solved it.

## 23 December 2026: backup and restore of a node

Tested with a development build of 1.4.4-dev.1 on a standalone Ubuntu server and on
a paired, protected cluster. Both cluster nodes were upgraded with rolling maintenance
first. The trial used the console API with a temporary administrator.

| Check | Result |
| --- | --- |
| Complete backup compared with the same node | No differences in any part |
| Restore the filter rules after adding a rule by hand | The file is identical to the original; Tinyproxy active |
| Restore the proxy configuration after changing `Timeout` | The original settings are back; Tinyproxy active |
| Restore rules on node A | Applied on A; node B had them within 30 seconds, for both a restore that added a rule and one that removed it |
| Restore shared policy on node B | Refused with a reference to the primary node |

The standalone server used a restart to apply the rules, because connection-preserving
reload was off there. Restoring accounts and the house style, a wrong passphrase, a
changed file, a stale review and the return to the previous state after a failed
activation are covered by automated tests, not by this trial.

## 23 December 2026

### Upgrade, removal and clean installation on Ubuntu 24.04

A standalone Proxmox VM (8100) that still ran 1.4.0-dev.2 was upgraded to a source
build of 1.4.4-dev.1. ProxyPermit was then removed with `--uninstall --purge`, and
installed again without existing configuration, with direct HTTPS and a local CA.

| Trial | Result |
| --- | --- |
| Upgrade from 1.4.0-dev.2 | Services active, no failed units. Accounts, 121 filter rules and the Tinyproxy configuration were unchanged |
| Installation during automatic Ubuntu updates | The first attempt stopped after two minutes because apt was locked, without installing anything. The installer now waits and says so; a held lock of 8 seconds was waited for |
| Clean installation | Completed in 2 minutes and 12 seconds with all 651 release checks. HTTPS verified against the local CA, filter reload enabled |
| Empty allowlist, then one rule | Every destination was refused (403). After adding `example.com` that name was reachable and `www.example.com` was still refused |
| Reload with `LogLevel Notice` | A rule was added while an HTTPS tunnel was open. Tinyproxy kept the same process and the tunnel kept working |
| Removal of the clean installation | No failed service, unit file or drop-in folder of ProxyPermit was left. The first removal had left a failed certificate renewal and six empty folders; this was corrected. Installing again worked |

Tinyproxy itself stayed installed; its previous configuration was moved aside, so
this did not test the installation of the package.

### Managing the cluster through the VIP only

The same Proxmox pair was managed by a client whose firewall refused both node
addresses and allowed only the VIP. It used an SSH tunnel to the VIP, with the
verified host keys of both nodes and the certificate check of the console on.
Each node had its own local administrator, manager and monitor accounts.
`VIP_AUTO_RETURN_DELAY` was 5 minutes.

| Trial | Result |
| --- | --- |
| Roles on both nodes | The manager could add rules. The monitor was refused (403), and the manager could not take over rule management (403) |
| Power loss of A | The client reached B through the VIP. Rules could be added there after the takeover by an administrator |
| A is back, the VIP is still on B | B refused changes (409) and showed the current rules |
| VIP back on A | The manager could add rules again. Adding a rule from B a second time was refused, and both nodes had identical rules with each rule once |
| Both nodes changed | The VIP stayed on B. After `return-to-a` by the OS administrator, the conflict was compared and resolved through the VIP |
| Two takeovers at the same moment | One was started and the other refused (409) |
| Power loss 2 seconds after a change on A | The rule and its audit record with the user name were both kept |
| Automatic return after a restart of A | The VIP was back on A 7 minutes after power-on: one stable period of 5 minutes plus startup. Before the correction this took 11 minutes |
| Upgrade of A after an automatic return | The automatic return stayed active |

The last four rows were run with corrections for errors that the first trial
found. Both simultaneous takeovers were reported as started, although only one
node could write. An audit record of 25 seconds before the power loss was gone
while the rule remained. The return took twice the configured time. An upgrade of
A suspended the automatic return.

### Managing filter rules on B while A is off

The protected Proxmox pair (A 8104, B 8107, witness 8106) was upgraded to a source
build of 1.4.4-dev.1 with rolling maintenance. Rules were read and changed through
the API of each node's own console, with a local administrator account.

| Trial | Result |
| --- | --- |
| Power loss of A | B refused rule changes until the takeover. It offered the takeover 8 seconds after it lost contact and managed the rules within 7 seconds of the confirmation |
| A returns | A refused changes from its first request after booting. It published the rules of B and managed them again about 40 seconds after it became reachable |
| A fails again during the return | B paused editing at once and continued only after new fencing, 9 seconds later. No rule was lost |
| A had published a rule that B never received | Nothing was replaced. A showed one rule that existed only on A and two only on B, and refused changes. After choosing B, both nodes had the same rules within 40 seconds |
| Normal shutdown of A | B refused with "the hypervisor has not confirmed that it is off". After `stonith_admin --fence` on B, the takeover was available within 4 seconds |
| Choosing the rules of A | A kept its rules and B replaced its own with them |

The trial found two errors that were then corrected and tried again. The release
checks of the installer read the real cluster reservation of the node and stopped
the first upgrade before the switch. After a quick return, B waited up to three
minutes before it fetched policy again.

Not tested: fencing platforms other than Proxmox.

### Rule history and restore on a real proxy

The Ubuntu 24.04 lab VM (standalone, HTTPS, allowlist) was upgraded from 1.4.3 to
a test build with the change history. A request for `example.com` through
Tinyproxy showed whether each change took effect.

| Step | Filter file | Request through the proxy |
| --- | --- | --- |
| Start | original | 403 |
| Rule for `example.com` added | changed | 200 |
| Restore with an outdated revision | unchanged; refused (409) | not repeated |
| Rules from before the change restored | identical to the original | 403 |

The four versions stored by 1.4.3 were listed, without a user name, and the oldest
was restored. The audit log recorded each change with its version. Afterwards the
VM was rolled back to its original release. Restoring on a paired HA node was
tested with unit tests only.

### Update from the console with a signed release

On the Ubuntu 24.04 lab VM (standalone, HTTPS), the console installed a test
release 1.4.4 over a test build of 1.4.3. A local HTTPS server provided the
release, signed with a temporary key. The requests used the console's own API.

| Attempt | Result |
| --- | --- |
| Release without a signature | refused by the console |
| Signature from another key | refused by the root service |
| Correct signature | verified in 2 seconds; the plan was shown |
| Installation with a wrong password | refused (401) |
| Installation with the correct password | 1.4.4 active after 2 min 12 s, including 576 release tests |

The console did not respond for about 15 seconds. The audit log recorded the
attempts and their outcome. Afterwards two installer rollbacks restored the
original release; settings, accounts, proxy configuration and rules were
identical to the start. A failing installer was not provoked in this run, and no
signed GitHub release existed yet.

On 23 December the same VM installed the first signed GitHub release. It went from an
unreleased build of 1.4.4 to 1.4.4-dev.1 in 3 minutes and 19 seconds. All services were
active afterwards, the filter still allowed and refused the same names, and the audit log
held the steps with the user name.

The published archive of 1.4.3 was also compared with the local tag: all 282 files
and permissions matched.

### Shorter VIP start on the protected Proxmox pair

The pair (A 8104, B 8107, witness 8106; Keepalived 2.2.8) received the
[shorter protected start](high-availability.md#shorter-vip-start-on-a-protected-cluster)
through a rolling upgrade. Afterwards both nodes used the new configuration, the
cluster was `protected` and the standby was available. Each measurement was made
once.

| Measurement | Interval of 1 s | Interval of 0.2 s |
| --- | --- | --- |
| Keepalived start until it became master, during the rolling upgrade | 3.8 s (B) | 0.8 s (A) |
| Keepalived start until it became master, after a power loss of B | not measured | 0.8 s (A) |
| Time without a proxy after a power loss of A | 15.6 s | 13.5 s |
| Time without a proxy after a power loss of B | 19.1 s | 10.5 s |

The shorter start saves about 3 seconds. The rest of the difference in the last
two rows comes from the wait for the witness vote, which depends on the moment
of the last heartbeat. The values for 1 second come from the
[earlier measurement](#failover-time-after-a-power-loss-and-a-node-running-alone).
After each test the stopped node rejoined, and the cluster was protected again
with one VIP owner.

### Management console behind four reverse proxies

An isolated console (Flask development server, `MANAGER_SCHEME=http`,
`PROXY_FIX_ENABLED=true`, `SESSION_COOKIE_SECURE` not set) ran on loopback on an
Ubuntu 24.04 lab VM. nginx 1.24, Caddy 2.6, HAProxy 2.8 and Apache 2.4 handled
HTTPS in front of it on non-standard ports, with the headers from
[Behind a reverse proxy](management-https.md#behind-a-reverse-proxy).
The client and the proxies ran on the same host.

| Check | nginx, Caddy, HAProxy and Apache |
| --- | --- |
| Sign-in from the console's own origin | accepted |
| Sign-in from another origin | refused (403) |
| Change request from another origin with a forged `X-Forwarded-Host` | refused (403) |
| Forged `X-Forwarded-Host` and `X-Forwarded-Port` from the console's own origin | ignored |
| Forged `X-Forwarded-For` | ignored; the audit log had the address seen by the proxy |
| HSTS and the language cookie | sent; cookie marked `Secure` |
| Redirect of a monitor from `/proxy` to `/settings` | stayed on the public address and port |

In the first run the session cookie was not marked `Secure` with any of the
proxies. The console now does this whenever the request arrived over HTTPS; the
second run confirmed it. In the first run, Caddy also passed on a forged
`X-Forwarded-Port`. The console then refused that request. The documented
configuration removes the header.

### Replacing an administrator-provided management certificate

On the standby node of the protected lab pair, the local CA certificate was
temporarily replaced by a certificate of our own, laid out with links as Certbot
does in `/etc/letsencrypt/live`. The new command then ran from the feature branch.
No real ACME server was used; the hook was started by hand with `RENEWED_LINEAGE`.

| Situation | Result |
| --- | --- |
| Node still using its local CA | refused |
| Certificate that is already active | accepted without a restart |
| Certificate for another name | refused, listing the missing names |
| Without `--apply` | checked only; the console kept the old certificate |
| Service cannot start with the new pair | previous certificate and configuration restored; console active |
| Certbot hook for another certificate | skipped |
| Certbot hook for the console certificate, 45 days | active after 3.4 seconds; Settings data showed the new expiry date |
| Command killed (`SIGKILL`) while the console restarted | the console came up with the new certificate; repeating the command reported it as active |

Afterwards the original configuration and certificates were restored and compared.
The VIP stayed on A throughout.

## 22 December 2026

### Expired internal HA certificate and interrupted policy transfers

During these tests the internal HA certificate of the lab pair, created for 30
days, expired. B then refused every synchronization and kept its last policy, but
the console had given no warning and B reported only `request-failed`. The pair
was upgraded to the feature branch with the certificate still expired:

| Step | Result |
| --- | --- |
| B's next synchronization | refused, now with the reason `certificate-expired` |
| `replace-expired` on B | refused: runs only on A |
| `replace-expired` on A | new certificate active, valid for one year |
| `trust` on B with a wrong or incomplete pin | refused; previous trust kept |
| `trust` on B with the pin from A | accepted after a verified policy reply; B synchronized |
| `activate` on A | replacement confirmed by B |
| `replace-expired` on A again | refused: the certificate is still valid |

A then offered B a changed policy of about 184 KB with 4,000 extra rules, without
changing A's own active files. On B, a firewall rule dropped A's packets after a
set number of bytes.

| Interruption | Result on B |
| --- | --- |
| After 500, 3,500, 9,000, 30,000, 100,000 and 170,000 bytes | every attempt failed after about 6 s; configuration, filter, pairing and applied revision unchanged; no leftover files; Tinyproxy kept running |
| Packets dropped for about 3 s, then restored | the same transfer completed and the policy was activated |
| VM stopped hard while a transfer was stalled at 100,000 bytes | after the restart B fetched and activated the complete new policy |

Afterwards the original policy was offered again. Both nodes had the same filter,
`protected` status and the VIP on A.

### Automatic quorum recovery on a node running alone

Both nodes of the protected pair were upgraded to the feature branch, A first,
and got `VIP_SURVIVOR_RECOVERY=true`. One node was stopped hard, and the
connection between the remaining node and the witness was then blocked for 12
seconds. A probe on the witness watched the VIP.

| Situation | Result |
| --- | --- |
| A alone, witness blocked for 12 s | quorum released about 7 s after the witness was reachable again; VIP away for 20.6 s in total |
| B alone, witness blocked for 12 s | quorum released about 17 s after the witness was reachable again; VIP away for 27.6 s in total |
| B restarted while A was off | the timer ran seven times without releasing anything; B stayed blocked with 2 of 3 votes until A returned |

Both recoveries were recorded in the audit log as a request and a result,
attributed to `automatic`. Refusals for a peer that is running, an unreachable
Proxmox and ongoing maintenance are covered by unit tests, not by this lab run.
Afterwards the option was switched off again, with both nodes online, 3 votes
and the VIP on A.

### Failover time after a power loss, and a node running alone

Measured on the protected Proxmox pair (A 8104, B 8107, witness 8106) with
release 1.4.3. A probe on the witness opened a connection through the VIP
about every 0.1 seconds while the VIP owner was stopped hard through the
Proxmox API.

After losing a member, Corosync needs 6.6 seconds to confirm it. It then waits
for the vote of the quorum device. The witness gives that vote only after it has
declared the dead node lost: 1.5 times the heartbeat of 8 seconds, so 12
seconds after the node's last message. Pacemaker requests fencing after that.
For comparison, the test also set `quorum.device.timeout` to 6 seconds instead
of the default 10, which gives a heartbeat of 4.8 seconds.

| Quorum device timeout | Stopped node | Wait for the witness vote | Time without a proxy |
| --- | --- | --- | --- |
| 10 s (default) | A | 3.4 s | 15.6 s |
| 10 s (default) | B | 5.6 s | 19.1 s |
| 6 s (test only) | A | 0.6 s | 13.5 s |
| 6 s (test only) | B | 0.6 s | 13.5 s |

The shorter timeout is **not** adopted, because of what happens while one node
runs alone. With B off, only the connection between A and the witness was
blocked for a few seconds:

| Quorum device timeout | Connection blocked | Result on A |
| --- | --- | --- |
| 6 s (test only) | 3 s | quorum lost after 3.7 s |
| 10 s (default) | 7 s | quorum lost after 8.5 s |
| 10 s (default), Corosync freshly started | 12 s | quorum lost after 12.9 s |

In all three cases A did not regain quorum after the witness was reachable
again. `wait_for_all` applies again once quorum is lost, so A had 2 of 3 votes
but stayed blocked, and the VIP stayed down. `cluster_replace recover-quorum`
confirmed through Proxmox that B was off and brought the VIP back on A in 14
seconds. B then rejoined normally and the VIP stayed on A. Each interruption was
measured once, so the times indicate the order of magnitude, not a limit.

During the test, `corosync.conf` on A was emptied by the test procedure itself:
its backup had not reached the disk before a hard stop. The file was rebuilt and
matched the hash recorded at setup. Both nodes ended the test with the original
configuration, 3 votes and the VIP on A.

## 21 December 2026

### Release 1.4.3 on disposable Proxmox VMs

The candidate archive was built from the release commit and checked with
`sha256sum -c` on every VM. The published archive
(`908fbe6426634ec3f6af75c67c89d3c920594429d644d769a02b78349eb24a04`) has the
same content; it differs from the local Windows build only in line endings and
one executable bit.

| Test | Platform | Result |
| --- | --- | --- |
| Upgrade 1.4.2 → 1.4.3 | Standalone 8105, HTTPS console with Granian | Sign-in, filter list and Tinyproxy unchanged; `google.com` allowed, `example.com` blocked; TLS 1.2 now refused, TLS 1.3 accepted; no duplicate `.env` keys |
| Rollback to 1.4.2 | Same VM | 1.4.2 active, TLS 1.2 accepted again, new timer units removed, sign-in and policy intact |
| Rolling upgrade to 1.4.3 | Protected pair 8104/8107 | Both nodes on 1.4.3, `protected` with standby `available`, proxy served through the VIP |
| Uninstall of 1.4.0-dev.2 with `--purge` | Ubuntu 24.04 VM 8100 | Data removed; SSH and the pinned management rules kept; new SSH session worked |
| Clean installation of 1.4.3 | Same VM, HTTP on loopback | Wrong password refused, admin sign-in accepted; a rule added in the console allowed `kernel.org` (403 → 301) while `example.com` stayed blocked; audit records for sign-in, rule and activation |
| Uninstall of 1.4.3 | Same VM | Services and timers removed; SSH and its firewall rule kept; retained logs keep their retention timers |

The purge kept the Tinyproxy configuration as documented, so the clean
installation started with the earlier filter list. The installation guide now
says so. Afterwards VM 8100 was restored to its snapshot from before the test.

### Automatic VIP return on the protected Proxmox pair

Both nodes were upgraded to the feature branch, A first. A got
`VIP_AUTO_RETURN=true` with the shortest delay of 5 minutes, and a probe on the
witness sent a proxy request through the VIP every second.

| Step | Result |
| --- | --- |
| VIP moved to B through a temporary standby of A | A started its window at the first tick after leaving standby |
| End of the window | A returned the VIP after exactly 5 minutes; 2 probe requests missed (about 5 s); no temporary rule left behind |
| Simulated VIP failure on A within the hour (`crm_resource --fail`) | VIP on B; A suspended automatic return at the next tick and recorded `cluster_vip_auto_return_suspended` |
| Failure cleaned up on A | the VIP stayed on B while suspended |
| `cluster_vip return-to-a` | VIP on A, suspension lifted |

The audit log attributed the automatic events to `automatic`. Afterwards the
setting was removed again. The health check that runs every minute wrote two
PAM session lines per minute to the log; the console now hides them as routine.

### Missing standby on the protected Proxmox pair

The pair (A 8104, B 8107, witness 8106) was upgraded to the main branch with
`--upgrade --cluster-maintenance`, A first. A recorded the `standby` value of its
status export every 2 seconds. The console's own status reader returned the
same value.

| Situation | Status on A | Proxy through the VIP |
| --- | --- | --- |
| Both nodes online | `protected`, standby `available` | served |
| B in standby during its upgrade | `protected`, standby `standby` | served by A |
| B shut down through the Proxmox API | `protected`, standby `offline` | served by A |
| B started again | standby `available` after it rejoined | served by A |
| A simulated VIP failure on B (`crm_resource --fail`) | `protected`, standby `excluded` | served by A |
| After `crm_resource --cleanup` | standby `available` | served by A |

Before this change, A reported only `protected` in each of these situations.
The failure marked protection as `degraded` for a few seconds, until Pacemaker had
handled it.

### Partitions, power loss and a long absence on the protected Proxmox pair

The protected pair (A 8104, B 8107, witness 8106) was first upgraded with
`--upgrade --cluster-maintenance` to the main branch, A first. Both upgrades
replaced the VIP agent, because it matched the previous release. B's upgrade
moved the VIP to A, and the probe missed 2 requests (about 4 seconds). The CIB
then received the 20-second VIP monitor, and ProxyPermit's own comparison
recognized the result as its configuration. Throughout the tests, a probe on the
witness sent a proxy request through the VIP every second.

To create a partition, an nftables table on one node dropped only Corosync
(UDP 5405) and the quorum device (TCP 5403). SSH stayed reachable, and the table
disappeared with the fenced node's restart.

| Test | Membership lost | Fenced | VIP served again | Proxy requests missed |
| --- | --- | --- | --- | --- |
| Partition of B, without the VIP | after 6.3 s | after 16 s (fence 2.5 s) | stayed on A | none |
| Partition of A, the VIP owner | after 6.4 s | after 15 s (fence 3 s) | on B after 21 s | 2 (about 5 s) |
| Hard stop of B, the VIP owner | after about 5 s | after about 12 s (fence 0.7 s) | on A after about 17 s | 6 (about 16 s) |

A partitioned VIP owner kept serving until it was fenced, so the proxy was only
unavailable between the power-off and the VIP start on the peer. In every test
the node without quorum was powered off by the other node and the VIP was never
served twice. Each fenced node was started through the Proxmox API and rejoined
after 40 to 52 seconds, without moving the VIP back.

After the hard stop, B stayed off for 15 minutes. A kept quorum with the
witness, and the probe missed no requests. B rejoined 47 seconds after its
start, the VIP stayed on A, both nodes reported `protected` with a current
fencing credential, and B's policy was `synchronized` at A's revision.

Two points for follow-up work came up:

- In all three tests, Pacemaker requested fencing about 6 seconds after losing
  the member, and the VIP start then took another 5 to 6 seconds while
  Keepalived waited as backup. Together these account for most of the 16
  seconds without a proxy after a power loss.
- While B was off, A reported cluster protection as `protected`. That state means
  that no unsafe takeover is possible, not that a standby is available. The
  console showed the peer as out of contact, but the protection label did not
  say that a failover was impossible.

## 19 December 2026

### VIP monitor timeouts traced to paused guests

The Pacemaker logs of the protected Proxmox pair (A 8104, B 8107, each 1 vCPU and
2 GB) contain six VIP monitor timeouts of 10 seconds since 22 November, and on
18 December a health probe that exceeded its 2-second limit. That last failure
moved the VIP to B. Without a failure timeout in the lab CIB, A stayed excluded
until 19 December.

- A monitor run normally takes 0.1 to 0.7 seconds, and the health probe about
  0.1 seconds.
- Before each timeout, the guest journal is silent for 15 to 38 seconds. The
  5-second status timer did not fire and a status run took 16 seconds instead
  of under 1. At 16:02 on 13 December, the guest kernel reported workqueue items
  that held the CPU for more than 10 ms.
- The host's 30-minute maxima show CPU contention at the November incidents
  (84% busy, CPU pressure 18% against a median of 17% and 1.1) and during the
  13 December upgrades (75%). The 6 December incidents had no host pressure in
  these coarse samples. The guests' own CPU pressure is 6 to 13% at rest.
- Proxmox ran no backup or snapshot of these VMs at those times.

Conclusion: the single vCPU guests paused, mostly because of host contention,
and one pause of more than 2 seconds was enough for a failover. The agent now
gives a stalled health probe one more attempt and ends a timed-out command with
its whole process group. Previously a grandchild that held the output pipe
could extend a run without limit. New clusters allow the monitor 20 seconds,
and the HA documentation recommends at least 2 vCPUs.

On the lab pair, `failure-timeout=10min` was added to ProxyPermit's own attribute
set and A's failures were cleaned up; the VIP stayed on B and both nodes reported
`protected`. The documented command for adding the timeout created a separate
attribute set that ProxyPermit did not recognize; it now names the set and
attribute, and attribute order no longer matters. The new agent's monitor ran
20 times on each node with the expected results (A not running, B running) in a
median of 0.1 and 0.2 seconds. The lab CIB keeps the 10-second monitor until
the nodes run the new release.

### Policy publication under crashes, full disks, simultaneous writers and power loss

`scripts/dev/check_policy_faults.py` publishes a configuration and filter pair
the way the console does, on isolated files. In WSL and on the lab node 8105:

- **Crashes:** stopping the publication with `os._exit` before each of its 45
  file operations, then running the start-up recovery, left the complete
  previous pair 38 times and the complete new pair 7 times, never a mix. A
  later publication succeeded every time. Two defects were found and fixed. A
  draft left by a crash after activation blocked the next publication as
  changed outside ProxyPermit. Temporary files and unused rollback copies
  accumulated in `/etc/tinyproxy`.
- **Disk full:** an injected ENOSPC at each of the 45 operations kept a
  complete pair live. Failures after activation used to report a generic save
  error while the new policy was already running. Cleanup failures no longer
  fail a publication. A failure at the commit step now says that the new policy
  is active but unconfirmed. On a real 256 KiB tmpfs, 40 publications failed for
  lack of space and kept the previous pair.
- **Simultaneous writers:** 6, 8 and 10 processes published from the same
  revision and retried on conflicts. Each activated one complete pair, in a
  linear order.
- **Power loss:** on 8105 the checker published numbered policies without end,
  and `echo b > /proc/sysrq-trigger` rebooted the VM without writing its page
  cache. That was done four times, after 4 to 20 seconds and 21 to 238
  confirmed publications. Every time, the live pair was complete and no older
  than the last confirmed publication. Twice the cut fell inside a publication
  and recovery restored the previous pair. Tinyproxy and ProxyPermit started
  normally. The Proxmox API was not used, because 8105 has no disposable-lab
  marker.

## 13 December 2026

### Management HTTPS through protected upgrades and rollback on Proxmox

The protected Proxmox pair (A 8104, B 8107) was upgraded from 1.4.1 to a source
archive of the main branch with `--upgrade --cluster-maintenance`, B first.
A probe on the witness sent a proxy request through the VIP about every second.
B's upgrade, without the VIP, caused no failed requests; A's upgrade moved the
VIP to B with about 5 seconds without the proxy. The `.env` files stayed
byte-identical; B already held four earlier migration blocks.

`management_tls enable --dns localhost --ip 127.0.0.1 --apply` then switched
each loopback console to HTTPS with its own node CA, without changing the
listener or the cluster state. On B, which held the VIP:

- a second protected upgrade moved the VIP to A with about 5 seconds without
  the proxy and kept the certificate fingerprint;
- a forced renewal issued a new certificate under the same CA;
- a protected rollback with that upgrade's backup kept the renewed certificate,
  HTTPS and `/connection` (204), without interrupting the proxy;
- `management_tls recover --apply` with nothing pending changed nothing.

Both nodes reported `protected` with a current credential and no failcounts
afterwards. `cluster_maintenance --recover` without a local checkpoint refused
with only a generic message; it now names the missing checkpoint.

### Management HTTPS through upgrade, renewal and rollback on a standalone node

Standalone node 8105 on Proxmox ran 1.4.2 with Granian and direct HTTPS on
10.0.0.240:8444 with a local CA and active UFW. It was upgraded from a source
archive of the main branch: the release checks passed (503 tests), the
listener, scheme and certificate fingerprint stayed the same, `/connection`
answered 204 with validation against the node CA, and TLS 1.2 was now refused.
The renewal timer stayed active and the needrestart drop-in was installed.
A forced renewal (`renew --force --apply`) issued a new server certificate
under the same CA without other changes. Rolling back with the upgrade backup
restored the 1.4.2 release and removed the drop-in; the renewed certificate
stayed bound and HTTPS kept working. `management_tls recover --apply` with
nothing pending changed nothing.

The upgrade appended the settings it already found in `.env` once more, under
a second migration header. The values were identical, but each upgrade made
the file longer, and a later duplicate overrides an administrator's edit of
the first line. The installer now appends only settings whose effective value
changes. The protected Proxmox pair showed three `APP_SERVER` lines.

### VIP unavailable after automatic updates on a protected Proxmox pair

The protected Proxmox pair (A 8104, B 8107, both 1.4.1) was left running
unattended from 5 December. Its local fencing credentials expired on 7 December
at 20:57 UTC; Settings reported this from then on, but nobody looked, and the
fencing resource failed to start on both nodes on 9 and 12 December.
On 10 December at 06:59 UTC, unattended-upgrades updated dbus and libc on B, the
VIP owner. needrestart then restarted `pacemaker.service` and
`keepalived.service` on B twice within 23 seconds. B released the VIP cleanly,
but A could not take it over: a single VIP monitor timeout on A from 6 December
still counted against `migration-threshold=1`. Pacemaker then tried to fence B
ten times between 07:00 and 07:15; every attempt failed on the expired
credential. No node held the VIP from 06:59:57 until B rejoined at about
07:20, roughly 20 minutes. On 13 December the VIP was on B, A was still
excluded and the fencing resource was stopped.

ProxyPermit now warns seven days before a local fencing credential expires,
new clusters let a VIP failure expire after 10 minutes, and managed
installations keep needrestart from restarting Pacemaker, Corosync, the
quorum device and Keepalived. See
[Failure timeout and automatic updates](high-availability.md#failure-timeout-and-automatic-updates).
Recovery the same day: the OS administrator extended both peer-only tokens on
Proxmox by 30 days without changing their values, and only the `expires` field
of each root-only local profile was updated. The agent reported each peer as
`ON`. After capturing the failcounts, the fencing resource and then only A's
VIP monitor failure were cleaned up. Fencing started on A, no failcounts
remained, the VIP stayed on B, and both nodes reported `protected` with a
current credential. The ten failed fencing actions remain in Pacemaker's
history as evidence.

The power-off test followed. A probe on A sent one proxy request through the
VIP about every second. At 14:20:21 UTC, `stonith_admin --fence` on A asked
Pacemaker to fence B, the VIP owner. The agent powered off VM 8107 in
8 seconds, and Proxmox reported it stopped. The VIP started on A at 14:20:40.
The probe failed from 14:20:22 to 14:20:34 and succeeded again from 14:20:36:
about 14 seconds without the proxy. VM 8107 was then started through the
Proxmox API and B rejoined the cluster after about 50 seconds; the VIP stayed
on A. No new failcounts appeared, B's ProxyPermit, Tinyproxy and cluster
services were active, and both nodes reported `protected` with a current
credential. The Proxmox host clock ran about two minutes behind the nodes;
compare host and guest logs with that offset.

## 6 December 2026

### TLS 1.3 and hybrid post-quantum key exchange

On Ubuntu 26.04.1 LTS with OpenSSL 3.5.5 (WSL), each listener was started from
the working tree with a generated RSA 3072 certificate and probed with
`openssl s_client`:

| Listener | TLS 1.2 client | `-tls1_3 -groups X25519MLKEM768` |
| --- | --- | --- |
| HA endpoint: Gunicorn in the release directory without `--config` | Refused (protocol version alert) | TLS 1.3, X25519MLKEM768 |
| Console: Gunicorn with `deploy/gunicorn.conf.py` | Refused | TLS 1.3, X25519MLKEM768 |
| Console with `MANAGER_TLS_MIN_VERSION=1.2` | Accepted | TLS 1.3, X25519MLKEM768 |
| Console: Granian 2.8.9 | Refused | Handshake failure; a default client negotiated TLS 1.3 with X25519 |

`MANAGER_TLS_MIN_VERSION=1.0` stopped Gunicorn at startup with
`MANAGER_TLS_MIN_VERSION must be 1.3 or 1.2.`. On the Ubuntu 24.04 lab node
(OpenSSL 3.0.13), the group list `X25519MLKEM768:X25519:prime256v1` was rejected,
also with a `?` prefix, so the nginx examples keep it commented out. The nginx
examples themselves were not started.

The automated tests connect the new HA client to a server that accepts TLS 1.2
and 1.3, as an earlier release does, and confirm TLS 1.3 for both handshakes. A
server limited to TLS 1.2 is refused before the pin is checked or the bearer
token is sent.

## 5 December 2026

### Guided standby replacement on Proxmox with a fresh VM

The Proxmox lab cluster (node A, standby B and a witness VM) replaced its standby
with a freshly created VM using only the guided `cluster_replace` steps. Before
the trial, A and B were upgraded through `--upgrade --cluster-maintenance`; the
VIP stayed reachable and all release checks passed.

1. The retired B was powered off. `status` on A proposed `retarget`; the lab
   fencing helper moved fencing to the new VM and `retarget-fencing` confirmed
   its power state with A's own token.
2. `bundle` on A and a standard install and pairing on the new B followed. The
   bundled policy was synchronized before `join` accepted it.
3. `join` refused in turn, each time with the next concrete step: the firewall
   was off, package preparation was missing, the fencing agent was missing and
   the Proxmox node name did not resolve. After those were fixed, it reserved
   Keepalived, opened the cluster ports and installed the cluster files with
   Corosync stopped.
4. `prepare-key` and `install-key` followed. `rotate-key` with a wrong hash was
   refused; the real rotation took six seconds and left the cluster quorate
   with three votes and the VIP on A.
5. `start-cluster` on B and `finish` on A reported full protection.

A probe on the witness requested the proxy through the VIP every three seconds.
All 2,247 requests during the replacement succeeded. After a hard stop of A, B
fenced A with its own new token and took over the VIP after about twelve
seconds (five failed probes). Once A was started again, both nodes rejoined and
`cluster_vip return-to-a` moved the VIP back with about three seconds of
interruption, leaving no location rule behind.

The trial led to these fixes: isolated member records in the cluster tests, so
upgrades after a replacement no longer fail their release checks; acceptance of
the OS defaults for the qdevice certificate store; clear guidance when package
preparation or the fencing agent is missing; and `join --token` that can be
repeated with the same token.

### Permanent standby replacement on Proxmox

The protected migration pair on Proxmox had lost its original B (VM 8105).
A (VM 8104) still had two votes and a connected witness, but `WaitForAll`
blocked quorum and the VIP was stopped. VM 8108 replaced B at the same name
and address. All three guests had a snapshot before the trial.

| Time (UTC) | Step and result |
| --- | --- |
| 16:34 | A's authenticated fencing agent reported `Status: OFF` for VM 8105. `quorum.cancel_wait_for_all` was set at runtime on A only. A became quorate after 13 seconds, Pacemaker fenced the retired B through the agent and started the VIP on A. |
| 16:39 | VM 8108 received the same 1.4.0-dev.1 release as A and was installed as HA node B. Its Keepalived stayed BACKUP; A kept the VIP. |
| 16:43 | On A, revoking the pairing invalidated the retired B's replication credential. A new pairing code was rejected on 8108 until its clock was synchronized: 8108 was two minutes behind because its default NTP servers were unreachable from the lab network. |
| 16:45 | After joining, 8108 applied A's revision. A new allowed destination published on A was applied by 8108 within 9 seconds. Both whitelists had the same checksum. Through the VIP, the allowed destination returned 200 and another destination 403. |
| 16:47 | As root on the Proxmox host, `scripts/dev/proxmox_fencing.py --replace-b 8108` revoked the retired B token first, moved A's peer-only permission from 8105 to 8108 and issued a new token for 8108 limited to VM 8104. A's local profile and the Pacemaker host map were updated to 8108. |
| 16:53 | With Pacemaker in maintenance mode, a new Corosync key was installed on A and 8108 and both transports were started. The cluster was quorate with three votes and a TLS-authenticated witness. 168 client requests through the VIP during the restart all returned 200. |
| 16:55 | After maintenance mode ended and the retained standby attribute of the old B was cleared, both nodes reported `protected` with one VIP owner. |
| 16:58 | A was powered off abruptly through Proxmox. 8108 fenced A with its own token and took over the VIP. Clients had no proxy connection for about 17 seconds. After A was restarted, both nodes were online and the VIP stayed on 8108. |

Proxmox rejected the retired B token with HTTP 401 and accepted the new token.
The retired VM still holds the earlier witness client certificate, which qnetd
cannot revoke. Without the rotated Corosync key it cannot join the membership.
Keep it powered off and destroy its disk once the replacement is accepted.

The trial found these gaps:

- A command-line HA installation of node B did not create the policy pull
  timer. Pairing succeeded, but no policy was applied until the timer was
  added as the web HA setup does.
- The pairing error did not say that a clock difference caused the rejection.
- `pcs property set` added a second `maintenance-mode` property. ProxyPermit
  treats duplicate cluster properties as unsafe and reported `degraded` until
  the extra property was removed.
- 8108 needed the fencing library package and a host entry for the Proxmox
  API name before the pinned fencing agent could be installed.
- The cluster name is derived from the plan, including the VM ID of B. The
  existing name and witness certificate were therefore copied from A. The
  stored plan on A still names VM 8105.

These steps were performed manually. A guided replacement workflow with
these checks remains open.

## 30 November 2026

### Replacement guest and quorum check on Proxmox

At 21:55 UTC, VM 8108 was reachable over SSH with its pinned host key at the
standby address. Cloud-init had finished and the guest agent was running.
Proxmox confirmed that VMs 8105 and 8107 were stopped before 8108 started.

A read-only replacement review on A returned `waiting-for-quorum`. A had
two votes and a connected witness, but Corosync still blocked quorum under
`WaitForAll`. A did not hold the VIP. The review also confirmed that treating
the replacement plan as a fresh setup would derive a different witness
cluster identity. VM 8108 was left outside the cluster. Credential revocation,
policy synchronization and VIP takeover by 8108 remain unverified.

### Local rehearsal of the 1.4.0 release archive

An isolated release copy passed the `v1.4.0` version check, archive manifest
verification, standalone HTTP and HTTPS plans, the two-node HA plan and all
415 isolated Linux tests as root. The tested archive had this SHA-256 digest:

```text
2dc290c37e99437168d90c7b981e6c0ffd6e652d52b5eb43476046304b54d3ff
```

- On the standalone Ubuntu VM, restored v1.3.0, upgraded to 1.4.0, rolled back
  to v1.3.0 and upgraded again. Sign-in, an allowed destination and a blocked
  destination passed at each stage. The active configuration and filter
  checksums matched. Uninstall preserved both files, SSH and the pinned UFW
  management rules, and left Tinyproxy active.
- On a fresh Ubuntu QEMU guest, installed the same archive with a local CA
  and UFW enabled. After reboot, SSH was reachable, HTTPS accepted the node
  CA, the session cookie was secure, and Tinyproxy returned HTTP 200 and 403
  for the allowed and blocked test destinations.
- In isolated Linux network namespaces, real Tinyproxy and Keepalived used
  the candidate configuration. Both nodes accepted optional 2FA and rejected
  a reused code. After the active Tinyproxy process stopped, the same proxy
  address forwarded a new HTTP request from the other node in 3.3 seconds.

The protected Proxmox replacement trial remains open. The archive was used
locally for this rehearsal.

### Partial cluster status while the Proxmox controller was unavailable

The candidate status collector ran read-only on the isolated migration node.
It correctly left protection unconfirmed when Pacemaker could not answer,
identified the unavailable subsystem and retained Corosync's independently
confirmed startup wait. The current fencing map still pointed to VM 8105.
VM 8107 had not been enrolled. The lab API delegation had expired.
The operator then requested a graceful shutdown on the Proxmox host. The
QEMU Guest Agent timed out, and Proxmox subsequently reported VM 8107 as
stopped. A still reported two votes, active WaitForAll and no quorum or VIP.

### Cold start and fencing on an OS-managed libvirt pair

From 17:46 to 17:48 UTC on the private libvirt lab, A and the witness formed
quorum with two votes while B was powered off. The VIP was absent at that
observation. After B started, both nodes confirmed quorum and could reach
the VIP with a single owner after 26.8 seconds. Freezing the owner caused
libvirt fencing to power it off before the other node took over. The VIP
was reachable on the surviving node after 13.3 seconds. Restarting the
fenced VM restored three votes while the VIP still had one owner.

### Cold start with the native quorum settings on libvirt

At 17:51 UTC, adding only `wait_for_all: 1` to the existing OS-managed
profile still allowed quorum with A and the witness. In a second trial at
17:54–17:56 UTC, the guest runtime confirmed `wait_for_all: 1`, explicit
`expected_votes: 3` and one explicit witness vote, as in the native profile.
With B still off, A reported two votes, active WaitForAll, no quorum and no
VIP. Within 24.6 seconds of starting B, both nodes confirmed quorum and TCP
reachability of the VIP with a single owner. The original Corosync files
were restored and their checksums matched before the lab was stopped.

### Retained VIP monitor errors and recent Pacemaker IPC delays

At 16:54 UTC on the isolated Proxmox migration node A, Pacemaker logged delayed
IPC responses from the fencing, executor and attribute processes. Later
scheduler messages referred to VIP monitor failures recorded on 23 and 24
November. Those later messages did not record new executions of the VIP
monitor. A still lacked quorum and the replacement B refused SSH. The kernel
journal returned no matching OOM, watchdog lockup or unstable-clock reports
for the inspected period. The underlying cause and live replacement trial
remain open.

### Live refresh and audit archive reads

Playwright verified that scrolling back pauses refresh and that returning to
the top resumes it. A partial update preserved older visible rows, refreshed
the count of repeated certificate alerts and fell back to a full read when
coverage was incomplete or the log view moved to a different node. Certificate
validity errors stayed visible as individual redacted records.

In a local WSL benchmark with 35,000 synthetic records in five audit archives
and 50 current records, the median of four requests for the latest two
minutes was 117.1 ms before caching archive ranges and 1.4 ms with unchanged
ranges cached. The 50 returned records matched exactly. This measures audit
archive reading on the lab machine. Journal and network time vary by host.

## 27 November 2026

### Installation backup restore with pending policy recovery

On the standalone Ubuntu QEMU guest, the candidate installer refused to
restore an installation backup while a temporary policy checkpoint existed.
The current release link, active policy and both services stayed in place.
After removing the test checkpoint, the installer restored the previous
release. Both services were active and both policy checksums still matched.
A separate regression test covers a checkpoint appearing during shutdown
of the console and standby policy writer.

### Managed upgrade with pending policy recovery

On the standalone Ubuntu QEMU guest, added a temporary recovery marker and
ran the upgrade from the candidate archive. The installer refused before
creating a backup. The release link and checksums of both active policy
files were unchanged, and the management service and Tinyproxy stayed active.
After removing the temporary marker, the same archive upgraded successfully
with the existing policy lock. Both files still matched their original
checksums, and the installer ran all 407 isolated tests successfully.

### Protected Proxmox restart with one proxy node unavailable

Node A reported two votes and no quorum. Corosync confirmed that it was
still waiting for both proxy nodes, while the witness reported a live TLS
connection. No node held the VIP. The retired node B was powered off. The
replacement VM reached the Ubuntu serial login after an orderly restart,
but SSH and the guest agent remained unavailable. Replacement enrollment
and failover remain unverified.

Used the observed Corosync status format in a regression test. The browser
test verifies that both languages show the specific quorum wait and that
the administrator's diagnostic download includes it.

### Damaged rollback copy during service startup

On the Ubuntu QEMU lab, used a temporary systemd unit and separate policy
files. The unit's pre-start check rejected a deliberately altered rollback
copy and preserved both policy files and their checkpoints. Restoring the
original copy let the unit start after both policy files had recovered.

## Protected HA acceptance checks for v1.4.0

Run these scenarios on a recoverable test deployment with direct management
access to both proxy hosts, independent access to the witness and a way to
restore fenced hosts. Record the version, platform, UTC start and end times,
time to restore client traffic, fencing result and VIP ownership as seen on both nodes.

| Scenario | Pass criteria | Current evidence |
| --- | --- | --- |
| Loss of the active host or its power feed | The surviving host fences the exact target when required, keeps quorum and serves the VIP. From a client, check an allowed destination and a blocked destination after takeover. | Abrupt loss of a VM verified on Proxmox. Independent physical host and power failure remain open. |
| Partition across cluster and witness links | No more than one VIP owner. With no quorum on either node, neither serves the VIP. If fencing is required and its management path is unavailable, verify that the other node waits. | VM partition and loss of quorum verified on Proxmox. A frozen owner with an unavailable fencer was tested on libvirt. |
| Standby returns after a long absence | Keep direct management access and check time, witness certificate and fencing authentication before making the node eligible. Compare active policy on A and B and verify B applies the latest revision. Include a run spanning credential expiry. | Standby rejoin, policy catch-up and rejection of expired fencing tokens and witness certificates were tested separately. Recovery and takeover after an absence spanning expiry remain open. |
| Retirement, removal and recovery | Verify the peer continues serving the VIP and direct SSH remains reachable. Compare firewall rules before and after. Interrupt retirement, resume it, and confirm the uninstaller only accepts completed retirement. | Local detachment, retirement and console removal verified on Proxmox. Interruption and resumption are covered by isolated regression tests. Removing a member from cluster configuration and replacing it remain open. |

Repeat the relevant scenarios for each platform and failure domain. A lab with
both nodes and a witness on one hypervisor can verify guest failures and
partitions, while a host-failure trial requires separate infrastructure.

## 25 November 2026

### Interrupted policy publication followed by a Tinyproxy restart

On the Ubuntu QEMU guest, killed the publication worker with `SIGKILL` in
two independent fixtures. When the worker stopped after replacing the
configuration and before replacing the filter, the disk retained a mixed
configuration and filter. When it stopped after replacing both files but
before activating the service, the running Tinyproxy kept returning HTTP 200
for the previously allowed destination. Restarting Tinyproxy from disk changed
that response to HTTP 403, applying the unconfirmed filter. The stored rollback
files restored the original policy in both fixtures when applied explicitly.
This first trial tested worker failure and exposed the missing automatic
recovery step before Tinyproxy starts.

### Recovery before Tinyproxy starts

Upgraded the standalone QEMU lab through the normal installer. Repeated
the worker interruption before filter replacement, after it, and after the
worker had requested and completed a service restart. In each case a
subsequent systemd restart restored the original configuration and filter
before launching the new Tinyproxy process. Both files matched the baseline
and HTTP 200 and 403 were restored for the allowed and blocked destinations.

Also cut power to the disposable QEMU guest after the unconfirmed pair had
been written. After boot, Tinyproxy again returned HTTP 200 and 403 for the
same destinations. Both policy files matched hashes recorded on the host
before the test. The boot journal showed recovery before Tinyproxy started.

### Protected Proxmox lab inspection

Node A had no quorum and did not hold the VIP. The witness accepted connections
and supplied a vote, while Corosync still reported `WaitForAll` and blocked
cluster activity. The newest retained VIP monitor timeout coincided with
Pacemaker IPC timeouts. VM 8107 still refused SSH, so replacement enrollment
and its failover could not be tested. Cluster policy and fencing were kept intact.

### Disk-full error during policy publication

Ran an isolated Tinyproxy process on the Ubuntu QEMU guest with its policy
files on a 160 KiB tmpfs. After the configuration replacement, filled the
filesystem before publishing the filter. The actual filter write failed
with `ENOSPC`. ProxyPermit restored both original files from reserved
rollback copies, kept the same Tinyproxy process running and still returned
HTTP 200 for the allowed destination and HTTP 403 for the blocked one.
The browser API regression also checked that the filter draft remained
available and could be published once space was available.

### Recovery from an expired management certificate

On the standalone QEMU candidate, temporarily served an expired leaf
certificate signed by the existing node CA. A client that trusted that CA
rejected the leaf as expired. The regular renewal command detected that
renewal was due, issued a new leaf and restored the HTTPS liveness endpoint.
The same client accepted the new certificate with its existing CA trust.

### Reboot with UFW enabled and management HTTPS

On the same candidate, verified that the stored firewall rule covered the
actual SSH client address before enabling UFW with a default inbound deny
policy. After a normal guest reboot, a new SSH session succeeded with UFW
active. The management endpoint answered over HTTPS with the same CA, the
renewal timer was active, and the Tinyproxy requests still returned HTTP 200
and 403 for the allowed and denied destinations respectively.

## 24 November 2026 at 17:39–17:53 UTC

### Standalone release archive on Ubuntu 24.04.5

Used two clean QEMU guests. Verified the checksum of the published v1.3.0
archive and the checksum and file manifest of a locally built
`1.4.0-dev.2` candidate. Candidate SHA-256:

```text
e18430bba5ca7d5455ad3be8eff441519944aacabab057c0c23357a1db709cf1
```

- Both clean installations passed sign-in and two Tinyproxy requests. The
  allowed origin returned HTTP 200 and the blocked destination returned HTTP 403.
- Upgraded v1.3.0, rolled back to v1.3.0 and upgraded again. After each step,
  sign-in and both proxy requests passed. The original filter checksum matched.
- Uninstalled the candidate. The console stopped, Tinyproxy and a new SSH
  session remained available, and the filter checksum and recorded UFW
  management rules matched the baseline.
- On the other guest, moved the HTTP console to HTTPS on the same port.
  Sign-in worked with the node CA and a secure session cookie. Forced renewal
  changed the server certificate while preserving the CA.

The candidate installer ran all 394 Python tests as root with no skips.
Repeat these checks against the final stable release archive.

## 24 November 2026 at 17:08–17:16 UTC

### Replacement power-off and VIP monitor recovery on Proxmox

The detached original B shut down normally. The clean replacement booted on
B's address and accepted SSH with its pinned key. It had no cluster services
or VIP. The test token powered it off through the Proxmox API. The separate
lab account started it again, and Proxmox reported it running. The guest
answered on the expected MAC address, but its SSH port refused connections
and the guest-agent network query failed. Guest recovery is still open.

A retained quorum with the witness. During the trial, the VIP monitor
returned an error without an exit reason and Pacemaker stopped the VIP.
After the local proxy health probe and old peer's fenced status passed,
clearing only A's five-second VIP monitor failure restored service. A proxy
request from the witness then received the expected HTTP 403. The cause of
the monitor error remains open. The updated agent correctly formatted an
isolated probe error on A. The active Pacemaker configuration and installed
agent were left in place. Cluster enrollment and failover on the replacement
remain unverified.

## 24 November 2026 at 17:04–17:06 UTC

### Preflight for replacing node B on Proxmox

A and the witness had quorum with two of three votes. A still held the VIP.
A clean replacement VM was provisioned and left powered off because it has
the same network settings as B. The detached original was retained for
recovery. Changing only B's VM ID in an offline plan changed the generated
Corosync cluster name. Since that name also identifies witness enrollment,
the initial setup procedure cannot be reused for this change on a running
protected cluster. For each new fencing token, the Proxmox API returned the
peer's power state and denied status requests for its own VM, the old B and
the witness. Membership, witness enrollment and live fencing were left in
place. Power-off fencing, replacement and failover still require verification.

## 24 November 2026 at 16:46–16:51 UTC

### VIP recovery and detached-node removal on Proxmox

Both nodes were online with three votes, while retained monitor failures had
left the VIP stopped. Each Tinyproxy probe and both peer-specific fencing
status checks passed. Clearing only A's failed 5-second VIP monitor let
Pacemaker restore the VIP on A. A request from the witness then received the
expected Tinyproxy denial. The cause of the original timeouts remains open.

Around the VIP timeout on B, Pacemaker reported that its scheduler,
controller, executor and other local processes stopped responding to IPC.
On A, the scheduler missed an IPC check before its VIP timeout, and the
controller missed one around the fencing monitor timeout on 24 November.
The timeouts therefore coincided with wider process delays. The logs do not
identify what caused those delays.

B was placed in standby and its cluster services were stopped and persistently
masked. The installer refused removal before local retirement completed. The
retirement removed seven recorded HA rules and kept the local console and
pinned SSH and management rules. Repeating retirement made no changes. The
subsequent uninstall left policy, service masks and the OS fencing agent in
place. A had quorum with the witness and served the VIP at each checkpoint,
and a fresh SSH connection to B succeeded after uninstall. Cluster membership
was preserved for recovery.

## 24 November 2026 at 16:28–16:35 UTC

### Upgrade and rollback on a Keepalived pair with HTTPS

On two Ubuntu 24.04 VMware guests, upgraded B, restored its previous release
from the installer backup, then upgraded B again before upgrading A. A used
Granian with the local CA. B used Gunicorn with an administrator-provided PEM
certificate. The first upgrade attempt exposed a test fixture that read the
running host's systemd unit. The installer kept the earlier release active.
After isolating that fixture, the installer passed all 388 tests on the guests.

Both consoles answered over HTTPS after the upgrade, the certificates or trust
root and the account, filter and firewall files were preserved, and B
acknowledged A's full published revision. A held the VIP before and after the
trial. This trial covered ordinary Keepalived HA.

## 23 November 2026 at 12:38–16:44 UTC

### VIP moved from B to A after a monitor timeout

| Time (UTC) | Pacemaker event |
| --- | --- |
| 12:38:35 | B’s VIP monitor exceeded its 10-second timeout. Pacemaker recorded a failure count of `1`, excluded B and scheduled recovery on A. |
| 12:38:42 | Pacemaker confirmed the successful VIP start on A after stopping the resource on B. |
| 12:53:44–12:53:46 | The monitor on A also timed out. With B still excluded, Pacemaker stopped the VIP on A. |
| 16:44 | Both hosts were online. Pacemaker still showed the VIP stopped and both failure counts were retained. |

The installed lab policy preferred A with a score of `100`, retained the
current owner with stickiness `1000`, and used a migration threshold of `1`.
The move to A was recovery from B’s monitor failure. The reason the monitor
process did not finish within its timeout remains open.

## 23 November 2026 at 12:15–12:18 UTC

### Recovery commands and a stopped Proxmox VIP

The candidate's `cluster_maintenance --status` ran on both assigned Proxmox
nodes and reported no reservation. The detached retirement and uninstall
guards refused the still-attached standby. The lab was running an older
development build and the proxy VIP was already stopped.

Pacemaker showed historical VIP monitor errors for both nodes. Both loopback
Tinyproxy health probes passed, quorum and fencing were confirmed, and no
maintenance lease existed. The operator cleared the failure counters for the
VIP resource only. Pacemaker returned the VIP to service. At 12:17:58 UTC,
both nodes reported one owner, B, and reached the proxy port. The reason for
the older monitor errors remains open. This trial did not detach or uninstall
either live node.

## 23 November 2026 at 11:56–12:04 UTC

### Proxmox fencing credential expiry

The actual fencing agent on the standby VM reported its peer as online with
the existing credential. With a past expiry in a private mount namespace, the
same read-only status action failed. The live profile stayed byte-for-byte
unchanged and the peer continued serving the VIP. Automated checks also
verify that the expired local credential prevents a healthy claim from the
management interface even when the shared fencer appears ready. With live
Corosync and Pacemaker evidence, the new status code reported `protected`
with the real profile, `degraded` with the expired copy, and `protected`
again with the real profile. In all three checks the VIP had one owner.

On the same standby, OpenSSL accepted the enrolled public witness-client
chain at the current time and rejected it with a verification time after the
client certificate expired. The proxy at the VIP remained reachable. These
two checks isolate expiry without changing a live token, certificate or clock.
They provide no timing measurement for recovery after an actual offline period.

## 23 November 2026 at 11:28–11:35 UTC

### KVM/libvirt fencing and return

In the disposable OS-managed libvirt lab, A initially served the VIP
through the KVM guests. After A was suspended at 11:29:17 UTC, the host confirmed
it had been fenced before B took the VIP. The TCP proxy listener on B was
reachable 19.1 seconds after suspension. A then restarted and remained without
the VIP. Both nodes reported a single owner and an available proxy listener.

After rejoining, A's qdevice snapshot still showed two expected votes even
though votequorum showed three and mutual TLS with the witness was active. The
updated status code confirmed protection on both live nodes using the current
votequorum report. Regression tests cover missing quorum and missing client TLS.

At 11:34:36 UTC, the lab fencer was stopped and the new VIP owner B was
suspended. A did not serve the VIP during 24 seconds of observation. When the
fencer returned, B was seen powered off and A served the proxy port within
seven seconds. After B returned, both nodes reported one owner and a reachable
proxy. The witness and VMs shared one hypervisor throughout these tests.

## 23 November 2026 at 11:12–11:17 UTC

### Returning a missing Proxmox node

On the existing protected `v1.4.0-dev.1` lab, B was online and connected to
the witness while A was powered off. B reported no quorum and no VIP owner.
After starting A at 11:12:21 UTC, quorum and the two healthy Pacemaker resources
were observed by 11:16:37. A held the only VIP at the 11:17 check. Both nodes
reported a ready fencer, reached the proxy TCP listener at the VIP, and had the
same filter-file hash. The observation samples bound the recovery time. The
offline duration and behavior across expiry were outside this check.

## 22 November 2026

### Live checks for protected HA preflight

On the Proxmox test pair, the preflight checked both local NSS certificate
stores against the witness CA. Both nodes returned the same client
fingerprint and rejected an incorrect CA fingerprint. A separate live
fencing test used the peer-only agent to turn off the standby VM. The new
preflight recorded authenticated OFF and ON observations after the VM was
restored independently. The surviving node kept the virtual IP.

Regression tests cover missing or differing transport proofs before
reservation, changed or expired fencing evidence, and exclusion of
preflight files from release archives.

### Network split with no quorum

The lab blocked only the witness and Corosync peer traffic while keeping
SSH open. Once both nodes lost quorum, neither held the virtual IP. After
removing the temporary rules, both nodes returned to protected status
with one VIP owner and unchanged configuration, filter rules and accounts.
This test used the existing protected Proxmox cluster and its shared host.

### Preparing protected HA from Settings

The browser tests review the plan and firewall preview, confirm local
staging, prepare packages, and reload the saved fields. The isolated Linux
worker writes and reads back a root-only plan. Tests cover expired or
changed plans, the node identity, roles, CSRF, reauthentication and duplicate
requests. The systemd unit and its single allowed sudo command were checked
on Linux. This verification used an isolated worker and browser, with
package installation simulated.

### Migrating an existing HA pair on Proxmox

A separate lab with two proxy nodes and a witness VM migrated from Keepalived
to protected HA with Pacemaker. The lab started with a paired HA deployment
whose active filter rules had already synchronized. Each node powered off its
peer through Proxmox. After each test, the stopped VM was restarted through
independent lab access.

The migration on B was interrupted just before Keepalived would stop and
resumed with the same migration ID. A kept the VIP until B was ready for the
handoff. A refused to proceed when its clock was still unsynchronized after
a reboot. Once its clock was synchronized, A also rejected an expired
confirmation from B. With a fresh confirmation, both nodes completed the
migration. Both reported quorum, a connected witness and fencing readiness.
Exactly one node held the VIP. Both nodes could reach the proxy port at the
VIP. The filter rules, Tinyproxy configuration and local accounts remained
unchanged on each node.

When the witness service was stopped temporarily, both nodes retained quorum
and the VIP stayed on the same node. After restarting the service, both nodes
reported full protection again. All three VMs ran on one Proxmox host.
Complete host loss, network partitions and a node returning after a long
absence were outside the scope of this test.

### Active-node power loss after migration

In the protected lab, the peer's fencing agent powered off the active Proxmox
guest A. The independent Proxmox API confirmed that A was off. B took over
with quorum and accepted a TCP connection to the proxy port on the VIP. The
test observed takeover within 17 seconds of issuing the power-off command.
After A restarted, both nodes reported protection and exactly one VIP owner.
The local accounts, Tinyproxy configuration and filter rules were unchanged.

The updated resource agent was also run in read-only monitor mode on both
live guests. It recognized A's healthy VIP and B's inactive service. The
power-loss test used the previously installed cluster agent.

### Network partition and protected release rollback

The Proxmox lab cut only the active node's Corosync traffic to its peer and
its TLS witness connection. Direct SSH and access to the Proxmox API remained
available. Pacemaker fenced the isolated node. The independent Proxmox API
confirmed it was powered off, and the other node held the VIP with quorum and
accepted a TCP connection on the proxy port. Both nodes returned to protected
status after recovery. Configuration, filters and local accounts were unchanged.

In the same lab, B was upgraded under a cluster reservation, then rolled back
to the application source associated with the current upgrade receipt. A
retained the VIP. Both nodes reported protection and the hashes of the
Tinyproxy configuration, filter rules and local accounts were unchanged.

### Standby return and policy reconciliation

B rejoined the protected lab after more than five minutes offline. In a
separate trial, B was stopped again for longer than the status freshness
window. A kept the VIP and published a new revision with a temporary filter
comment. When B returned, it applied that revision without taking the VIP.
A then published the original policy again. Both nodes returned to their
original Tinyproxy configuration, filter rules and account data.

These trials used the same Proxmox host. A longer absence spanning
certificate or fencing-token expiration, total host loss and live fencing
with other platforms still require verification.

### Protected HA planning and recovery of the original lab

The current development build was tested locally. The Settings planner used
the configured A and B addresses, downloaded JSON in the format accepted by
the OS validator and rejected a witness configured on the VIP. Browser tests
covered both languages, themes and viewport sizes. Permission tests confirmed
that only a system administrator with a valid CSRF token can validate a plan.

In the existing Proxmox lab, Pacemaker had stopped the VIP after monitor
timeouts left a failure count on each node. Both nodes reported quorum, a
connected witness, fencing readiness and no VIP owner. After checking local
Tinyproxy health and confirming there was no maintenance reservation, the OS
operator cleared the recorded failures for the VIP resource. Pacemaker restored
the VIP on A. Both nodes then reported protection and exactly one owner.
The standalone lab VM could reach Tinyproxy at the VIP. The original cause
of the monitor timeouts remains unconfirmed. Later checks found new monitor
failures on both nodes and the original VIP was stopped again. The migration
and power-loss tests were run on the separate lab.

## 18 November 2026 — management access during a VIP handoff

In the development lab, rolling maintenance moved the shared management address
from A to B. HTTPS validated against the lab CA bundle throughout the successful
requests. B rejected requests from a stale A page and rejected A's session cookie.
Signing in with B's local administrator account restored access at the same URL.
The reverse handoff was also tested in a Dutch mobile browser session. An
open form retained its draft on the old page until the operator reopened the
console. The browser then showed A and completed sign-in with a temporary
local account and 2FA. The fixture account was removed after the test.

The development work below is included in **v1.4.0-dev.1**, a prerelease for
testing. Historical entries describe the state at the time of each test.
The final release-candidate checks passed 342 Python tests on Linux, Windows
tests with expected platform skips, both settings/HA browser suites, workflow
lint, installer plans and the strict documentation build. See the
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases/tag/v1.4.0-dev.1)
for the scope and known limitations at the time of this preview.

## 17 November 2026 — management security and cluster preparation

### Protected-cluster preparation and Proxmox fencing

The next build adds root-exported, expiring local prerequisite checks and
secret-free staged node/witness plans. Browser tests cover NL/EN, both themes,
mobile/desktop, evidence expiry and administrator-only access. These checks
do not configure Pacemaker, a witness or quorum, and never claim that a copied
plan proves working fencing. The full root Linux suite passes 324 tests.

On the Proxmox lab, a host-root helper created two privilege-separated tokens
and verified their effective permissions: each token can manage only its peer
VM, with no host administration or access to other guests. Tokens were placed
only in node-local root-only files after explicit approval. The separately named,
hash-pinned ClusterLabs agent verified the Proxmox CA and certificate hostname.
It refused requests for other targets and unverified TLS in isolated tests.
Live checks also rejected a wrong CA and wrong target, restored the correct CA
and verified that failure output contained no token.

A's real agent powered B off, and B's agent then powered A off in a separate
test. The hypervisor confirmed each stopped VM, the surviving node owned the
VIP, and independent lab API recovery restored all application services. Native
filter/configuration/account hashes stayed unchanged; the web account could
not read either token. These are agent off/recovery tests, not a completed
protected-cluster partition matrix. Guided quorum/witness activation remains open. The power-test
prerequisite is not automatically signed off by these external lab scripts.

The experimental backport preserves the distribution agent and includes its
GPL source/license and exact upstream revision. Lab tokens expire after 14 days;
production credential renewal and cluster lifecycle work remain open.

### Native quorum activation in the disposable Proxmox lab

All four lab guests now use a responding NTP source through the existing OS
time service. The source was checked against independently verified HTTPS Date
responses before configuration; the guest OS reports synchronized network time.
The Proxmox host and gateway time configuration were not changed.

Root-only tooling prepared packages with cluster daemons initially masked and
disabled. The existing witness CA signed the cluster client certificate; private
bundles and a fresh 1024-byte Corosync key were transferred only through trusted
SSH into root-only storage. Qnetd requires TLS and a client certificate, listens
on the witness address and accepts only the two nodes through its firewall.
The witness retains its private management journal for at most 30 days/100 MiB.
No remote PCSD administration service or cluster password was enabled.

The standby was drained before the current owner. Durable reservations prevent
independent Keepalived startup while setup is incomplete. Both nodes then
confirmed encrypted Corosync transport, two members, three expected votes and
an authenticated witness connection. Pacemaker received only a fresh, empty
configuration, with fencing required and the VIP initially stopped. Activation
was a separate, version-checked step after both nodes confirmed safe policy and
ready fencing. Both subsequently reported protected status with exclusive VIP
ownership; independent Keepalived boot activation remains disabled.

A suspended active VM was powered off by its peer's native fencing agent.
Independent hypervisor checks confirmed it was stopped before the peer acquired
the healthy VIP. Independent recovery restored the VM, both nodes returned to
protected status and native filter/configuration/account hashes stayed unchanged.
Stopping the witness with both members connected retained quorum and exclusive
VIP ownership while protection status became degraded; restarting it restored
protected status.

An additional run verified the unavailable-fencing case. A temporary guest-only
deny rule was first proven to block a fresh connection to the fencing API. After
the active VM was suspended, its peer withheld VIP takeover for 45 seconds.
Removing only the test rule allowed fencing to complete; independent hypervisor
confirmation again preceded observed VIP ownership. Both nodes recovered with
one owner and unchanged native policy/accounts. An earlier attempt that did not
actually install its conflicting test rule was rejected as invalid evidence.

These are experimental, operator-coordinated lab results. They do not complete
GUI provisioning, all interrupted-setup/recovery paths or the Proxmox partition
matrix. All lab guests share one physical host; an independent production
witness and fencing failure domain are still necessary.

The final regression run passed 340 Python tests without skips, lint and
installer type checks. Frontend checks ran on Windows because the WSL image has
no Node executable; Linux version/shell checks passed separately. Settings
Playwright and the strict NL/EN documentation build passed. Supported sequential
cluster-maintenance upgrades then passed on A and B, alongside a normal upgrade
on the standalone node. Live browser checks confirmed CA-verified HTTPS,
synchronized policy and fresh protected status on both HA nodes. No test firewall
rule, maintenance checkpoint or fencing token in CIB/audit records remained.

The final time check also caught an unreachable member of the lab's DNS time
pool after reboot. The guest-only drop-in now tries a freshly verified responding
endpoint first, with fallback entries; all four guests again reported synchronized
time. This is lab configuration, not a hardcoded time server in the installer.

### Management HTTPS and browser reliability

The standalone Proxmox node passed the complete browser workflow: prepare a
certificate, download the public CA, acknowledge trust, activate HTTPS and follow
the secure address. The resulting cookie was Secure/HttpOnly. Each of the three
application nodes also renewed its certificate through Settings with fresh admin
authentication. CA verification passed independently, the CA stayed unchanged,
and audit records identified the requesting administrator. Proxy process IDs,
native configuration, filters and accounts stayed unchanged during TLS jobs.

Real testing exposed a stop-timeout mismatch. The managed web service now uses
mixed systemd termination and a bounded Gunicorn grace period. Direct Gunicorn
TLS uses threaded workers. Both supported servers passed parallel, CA-verified
asset requests while six idle TCP preconnections remained open, plus the existing
HTTP/HTTPS account, optional 2FA, audit and configuration checks.

Browser regressions deliberately blocked `rules.js`: both languages showed a
reload action without a `RuleView` exception, and recovered after reloading.
HTTPS dialogs passed both languages/themes, mobile/desktop, focus, dirty-input
confirmation and role restrictions. A lost activation reply offered the secure
address without repeating the request. Log regressions preserve raw history and
redaction while grouping repeated client trust alerts and retaining other errors.
The Linux suite passes 324 tests without skips; lint, installer types, frontend
checks and the strict documentation build pass. These changes remain unreleased.

## 16 November 2026 — fresh Proxmox lab

Four disposable Ubuntu 24.04 VMs were created in a dedicated Proxmox pool:
a standalone node, two HA nodes and a prepared witness host. The supported
installer installed v1.3.0 on the three application nodes. Existing guests,
host networking and the upstream firewall were left unchanged. Management
interfaces remained bound to guest loopback and were accessed through SSH tunnels.

The browser workflow converted A from standalone to managed HA and joined B
with a one-time invitation, after reviewing the network plan and confirming the
administrator password. Guest UFW rules were applied. Separate administrator
passwords remained valid. Filter additions and removals, and a published shared
Tinyproxy setting, replicated automatically from A to B. Direct rule changes on B
were refused. All temporary policy changes were reverted.

Stopping Tinyproxy on A moved the VIP to B, which answered a real proxy request.
Starting Tinyproxy again restored the preferred owner A; exactly one node owned
the VIP and both nodes' services were healthy afterward. This checks service
failure, not network partitions or physical-host failure. The witness is prepared
only: quorum and fencing are **not configured** in this lab.

Fresh GUI conversion exposed a v1.3.0 permissions bug: the root helper's private
umask made a public Keepalived systemd directory inaccessible to the application,
causing the settings page to return HTTP 500. A local, unreleased correction keeps
new public metadata directories traversable and narrowly repairs the exact
installer-owned affected directory. Unreadable cluster reservations now block
independent service control without breaking the settings page. The supported
upgrade applied this correction to all three application nodes before the tests
above completed. The published v1.3.0 tag was not changed.

Linux checks passed all 286 Python tests without skips, plus lint and installer
type checks. The settings and HA Playwright suites passed both languages, both
themes, keyboard interaction and small viewports.

### Pairing lifecycle and protection evidence

The next local build requires confirmed revocation and administrator
reauthentication on either node, including fresh optional TOTP. Isolated tests
check missing CSRF/confirmation, wrong passwords and TOTP replay. Playwright
checks both languages and themes, mobile/desktop, focus, retaining input after
failure, discard confirmation, successful revocation and redacted actor audit.

On the Proxmox pair, revocation rejected the previous peer credential. Both
nodes were re-paired successfully. Expired, superseded and replayed invitations
were refused; two simultaneous join requests produced exactly one successful
join. Native filter/configuration bytes and separate local credentials remained
unchanged, and automatic synchronization resumed. The live expiry test uses an
unambiguous past timestamp; isolated tests also advance the issuer clock beyond
the original invitation lifetime.

Protection-status regressions reject duplicate targets across separate fencing
devices, mismatched running agent types, disabled or rule-driven devices and
Proxmox mappings without verified TLS or explicit numeric guest IDs. These are
status-evidence checks, not proof that Proxmox power fencing has been exercised.
The Linux Python suite now passes 290 tests without skips.

Ubuntu 24.04's packaged `fence_pve` in this lab does not expose API-token
authentication. The lab-pool automation token was not copied to the proxy nodes.
Proxmox fencing, witness activation and protected-cluster provisioning remain open.

Time-source checks found no external NTP replies and an answering gateway clock
with a similar offset. The four guest clocks received a one-time, forward-only
correction from the trusted workstation after comparison with a verified HTTPS
Date response. The Proxmox host and NTP configurations were not changed. This is
a lab correction, not continuous time synchronization; a reliable time source
remains an operating prerequisite, especially for 2FA and certificate transitions.

### Management HTTPS

The next local build serves management HTTPS directly, without a reverse proxy,
on the standalone node and both Proxmox HA nodes. Each node has a different CA;
the application account cannot read its CA key. Enabling and renewing TLS left
the Tinyproxy PID unchanged. A subsequent supported app upgrade preserved the
standalone HTTPS listener and certificate binding.

The standalone fault tests forced early renewal, served an intentionally expired
leaf and confirmed client rejection, then restored valid HTTPS through the normal
renewal service. The CA stayed unchanged. A prepared interruption checkpoint was
recovered by the real systemd boot guard. Injected readiness failure restored the
previous valid HTTPS configuration. Native proxy files and accounts stayed unchanged.
These were controlled certificate/service fault injections, not a physical power-cut test.

Browser checks on all three nodes verified CA trust independently, HTTPS login,
Secure/HttpOnly/SameSite session cookies, NL/EN, both themes and a mobile viewport.
A temporary rule published through HTTPS replicated to B and was removed; the
original filter revision and healthy synchronization were restored. Browser test
trust was limited to the expected certificate public keys, without altering the
workstation trust store. The public node CA files were exported over trusted SSH.

The Linux suite passes 302 Python tests, lint, installer types and shell checks.
Both two-worker WSGI backends passed real HTTP and CA-verified HTTPS account,
2FA, audit and configuration tests, including HSTS and secure-cookie checks.
The strict documentation build and localized responsive browser regressions pass.
Installer self-tests now isolate managed TLS discovery from the host's real profile.

HTTPS remains opt-in; default installation, guided CA import/replacement and ACME
are still open. HSTS is not enabled automatically for the private node CA.

## 6 November 2026

Ubuntu 26.04.1 LTS on WSL 2 ran systemd, Python 3.14.4, and Tinyproxy 1.11.3.
The tests covered Gunicorn 26.2.0 and Granian 2.8.7 with two workers, real HTTP
requests, sign-in, configuration writes, CSRF, revision conflicts, and assets.
The installer deployed Granian, upgraded to Gunicorn while preserving settings,
and rolled back to the previous release. Tinyproxy returned HTTP 403 for a
blocked destination and HTTP 200 for an allowed destination. File writes and
restarts worked under the service account.

A listener configured only in the systemd unit was lost on upgrade. The
installer now migrates it into the environment and probes the configured HTTP
endpoint, Unix socket, or local TLS endpoint. The TLS probe checks reachability.

The initial run passed 44 Python tests. After reorganizing the repository,
58 Python tests and JavaScript locale and rendering checks passed. Both HTTP
servers were retested. The workflow passed local actionlint validation, and
pip-audit reported no known vulnerabilities in the production dependencies at
the time. The hosted workflow was still pending.

## 8 November 2026

- The installer upgraded the standalone WSL installation at
  `/opt/proxypermit-integration`. Windows could open the console on loopback
  port 8098. The unauthenticated configuration API returned 401. Real proxy
  traffic returned 403 before adding a test rule and 200 afterward. The
  original rules were restored.
- A two-node lab with hand-configured network namespaces verified console
  access and proxy traffic on both nodes. After Tinyproxy stopped on node A,
  node B took over and served a new request through the virtual IP after 2.1 s.
- A separate lab checked both installer-generated Keepalived configurations
  with `--config-test`. With the generated health check, a request through the
  same virtual IP returned 200 after 3.2 s when Tinyproxy stopped on node A.

The failover tests shared one WSL host. Outstanding checks include Ubuntu
24.04, upgrade from a production legacy cluster, Nginx/TLS client access,
and a full HA install and network-partition test on separate Linux hosts.

## Reproduce the checks

```bash
python scripts/dev/test.py
python scripts/dev/check_server.py --backend gunicorn
python scripts/dev/check_server.py --backend granian
```

The HA lab requires a Linux test host with Tinyproxy, Keepalived, iproute2, and
the dependencies in `requirements/granian.txt`. Start it from the repository
root with the virtual environment in `.venv`.

```bash
sudo unshare --mount --propagation private .venv/bin/python scripts/dev/ha_lab.py --hold
```

Two isolated network namespaces use a dedicated bridge. The consoles listen on
loopback ports 8101 and 8102 and the proxy on port 8130. The startup test covers
2FA sign-in, replay rejection, and new HTTP traffic after failover. The lab
prints paths to root-only credential files. The management consoles use demo
mode to avoid restarting host services. Tinyproxy and Keepalived run as real
processes. The lab does not exercise automatic policy synchronization.

## 11 November 2026: managed HA and log retention

Two disposable Ubuntu 24.04 VirtualBox guests were converted from standalone
through reviewed GUI plans and a one-time pairing code. Both retained UFW
incoming/outgoing deny defaults. Published filters and shared Tinyproxy settings
arrived automatically on B. Actual proxy requests passed through the VIP on A
and after failover to B. Automatic failure recovery and manual standalone
recovery were exercised. These VMs share one physical host; this does not prove
physical host-loss recovery, fencing, or partition safety.

The new audit and journal retention services ran on a real guest. Synthetic
31-day records were removed from both active and rotated audit files, while
2-day records remained searchable through a UTC date range. The operational
and Tinyproxy journal namespaces were readable through the authenticated API.
Vacuuming those namespaces preserved a sentinel in the default host journal.
Both namespace budgets and successful maintenance service results were checked.

Regression tests cover parallel audit writers/rotation, age and size cleanup,
archive reads across rotation, anchored pagination, malformed records,
IPv4/IPv6 and credential redaction, private-log path restrictions, access
control, and public notices. Playwright covers NL/EN, both themes, mobile logs,
date-filter requests, history/live transitions, and destructive-button contrast.
The deployment organization must still validate its own privacy notice,
external logs, backup/export retention, network plan, and workload.

## 12 November 2026

### Operator workflows and HA responsiveness

The working build was checked with the full project checks and isolated browser
fixtures. The Windows Python suite runs 144 tests with 7 platform-specific skips;
the Linux installer runs the full suite during each lab upgrade. Playwright covers
EN/NL, light/dark themes, small viewports, keyboard interaction, backup write
blocking and the reviewed filter-mode draft workflow. Documentation screenshots
are generated from isolated fixtures with `PP_DOC_SCREENSHOTS=1`.

On the running VirtualBox lab, rule order was changed on A and verified in B's
already-open page without manual reload, then restored. Tinyproxy on A was
temporarily stopped with SIGSTOP while Keepalived stayed active. B acquired the
VIP, its page reported the active role, and a client received an HTTP response
through the VIP. A resumed automatically, recovered the preferred VIP and the
backup display returned to standby. A separate rescue timer also sent SIGCONT.
The standalone GUI activated the opposite filter mode and restored its original
configuration. Both HA nodes remained paired and policy synchronization recovered.

These checks do not establish production availability across a physical network
partition, upstream outage or shared hypervisor failure. Account replication and
granular roles were still separate work at this stage. The later [role implementation](roles.md) adds restricted local access.

### Anti-lockout and visible drafts

The standalone and both HA lab nodes were upgraded with a reviewed single-host
management source, their actual SSH/web ports and a root-owned safety profile
(mode 0640, service-group readable). Existing firewall activation state was kept.
The empty-firewall installation path exposed an invalid numeric insert position;
it rolled back, and the corrected prepend operation passed on that same host.

Authenticated API attempts to remove the protected Allow block, change the pinned
proxy port or put a Deny before the management exceptions were rejected without
changing the active file or creating a draft. A shared Timeout change was then
published on A, reconciled on B with B's local safety block intact, and restored
on both nodes. The complete real failover/recovery and rule-order checks passed
again after the upgrades. Dedicated UFW safety rules are excluded from HA cleanup.

Browser checks cover unsaved/saved/active draft states, the redacted difference
view, save/discard actions and the existing theme/language/mobile matrix.
The installer review and non-root handoff retain the explicit protected addresses
and host-side ports. Windows checks run 144 Python tests with 7 platform skips.
Destination filters and proxy authentication still apply: this protects the
configured network access, not arbitrary routing or upstream policy changes.

The final Linux run passed all 144 Python tests without skips, the shell checks,
and isolated HTTP/account/2FA/audit/save checks with both Gunicorn and Granian
(two workers each). The extra backend was installed in a separate test venv;
the live deployment dependencies were kept intact.

### Local account roles

The Windows suite passes 153 Python tests (7 platform-specific skips); the Linux
installer runs all 153 without skips. The complete checks also pass for typing,
Python quality, frontend contracts, shell syntax and isolated HTTP/account/2FA
checks with Gunicorn and Granian. Browser coverage includes monitor and proxy
manager interfaces, NL/EN, both themes, mobile layout, role selection and session
revocation. Existing role-less accounts retain administrator access.

The three VirtualBox nodes were upgraded. Temporary monitor accounts were
created through the authenticated API, promoted and removed again. The old
sessions became invalid while passwords remained usable. Monitors could not
read native configuration or restart Tinyproxy; proxy managers could restart
standalone Tinyproxy but could not administer HA or accounts. The paired backup
kept shared policy read only, and both HA status panels remained synchronized.
Attempts to change the service user were rejected without creating a draft or
changing active files. Isolated tests also cover protected system drafts,
optional monitor 2FA and last-administrator protection in the CLI.

All three SSH connections report `10.0.2.2` as their source through VirtualBox
NAT. The shared management-source display is therefore expected in this lab;
it is not each node's own IP address. Source restrictions do not replace sign-in.

Monitor rule-layout regression checks cover full-width text at 320, 390 and
1440 pixels in both languages and themes. Filter exports are now reserved for
proxy/system administrators; direct monitor export requests return 403. These
checks passed on all three lab nodes using temporary accounts that were removed.

## Documentation website

The Zensical site builds with `--clean --strict`, including link and anchor
validation. The same build was checked from a generated release archive.
Playwright checks cover English/Dutch guides, light/dark mode, desktop/mobile
layout, translation links, real search results and keyboard closing. The local
preview uses the `/ProxyPermit/` project prefix to check Pages-relative paths.
Actionlint validates the Pages workflow. This prepares publication; it does not
mean GitHub Pages has already been enabled or deployed.

## Release documentation and historical Actions cleanup

The release instructions now separate preparation, CI, tagging, GitHub Release
assets and Pages deployment. Account-migration examples explicitly create an
admin before enabling local accounts. A strict documentation build is a required
dependency of release packaging. Actionlint, version checks and clean/strict
Zensical builds passed, including a build from the generated source archive.

On 12 November 2026, 39 completed runs of the obsolete Pylint workflow were
removed. A before/after inventory confirmed that all 46 current workflow runs
and 61 current artifacts were retained. No current artifacts belonged to the
obsolete runs. An old commit still resolved directly by SHA afterwards: Actions
cleanup does not erase GitHub source history. These changes do not create a
release, move a stable tag or establish a new remote CI result.

## 13 November 2026 — 1.2.1 regression checks

The Windows run passed 159 Python tests (seven platform-specific skips), frontend
checks, Pylint, installer type checks for Windows/Linux and the Granian HTTP
integration checks. Isolated browser tests confirmed that stale edits and
deletions preserve the newer rule, including a background refresh while the
editor or confirmation is open. The check runs in English and Dutch.

Regression tests also cover simultaneous edits from one revision, drafts or a
changed filter mode appearing before a waiting write obtains its lock, malformed
requests and import skip counts. Existing HA tests cover primary publication,
standby write rejection and authenticated policy transfer. These checks do not
constitute a new failover test on separate VMs.

The strict documentation build and screenshot-viewer checks cover both languages,
both themes and 390/1440-pixel widths. Screenshots use isolated test data.

A separate Linux virtual environment with the current requirements also passed
159 Python tests (one root-only skip). The older WSL service environment still
had pyrad 2.4; its RADIUS test failures disappeared with the required 2.6.0 in
the isolated environment. No service environment was modified.


## 15 November 2026

### Reload verification

The isolated Linux checks passed 191 tests. The Windows run passed the same
suite with 15 POSIX/root-specific skips, plus quality, type and frontend checks.
The installer was also upgraded successfully from a private source directory.

The standalone node and both VirtualBox HA nodes passed a real service-account
reload check: a fresh start/completion pair in the private journal, the same
systemd invocation and process ID, and a successful local HTTP probe. The check
rejects old startup messages. Native read ACLs survive atomic edits and rollback;
Tinyproxy does not receive access to management secrets through group membership.

An isolated Tinyproxy probe on versions 1.11.1 and 1.11.3 kept an HTTP transfer
and a CONNECT tunnel open through three reloads and allowlist/blocklist changes.
New requests followed the changed policy:

```bash
python3 scripts/dev/check_reload.py
```

The probe uses its own temporary files, ports and process. It does not reload
the installed service. For managed HA verification, use disposable nodes: record
`systemctl show tinyproxy.service -p MainPID -p InvocationID` on both nodes,
add a temporary `.invalid` domain through A with automatic activation enabled,
wait for B's matching revision, then remove the same rule. Both process IDs must
remain unchanged and both revisions must converge after each operation.


The authenticated A → B test passed for both addition and removal. Both Tinyproxy
process IDs stayed unchanged, the original filter bytes were restored and both
nodes returned to the original shared revision. OS checks on all three VMs
confirmed native config/filter read-only access for Tinyproxy and denied reads
of the management environment, account file and existing peer credentials.

These reload checks do not prove split-brain protection. Quorum/fencing and
partition-failure tests remain open in the [roadmap](planned-work.md).

### Key rotation and TLS verification

The isolated Linux suite passed all 208 tests with no skips. The Windows suite
passed with 19 platform- or OpenSSL-dependent tests skipped. Rotation tests cover
old-key revocation, transition expiry, concurrent requests and recovery after a
lost commit response. This does not yet verify the complete browser-driven key
rotation on two VMs.

TLS tests use real local connections with temporary generated certificates.
A first handshake checks the previously trusted SHA-256 pin without an HTTP
request or peer key. A second handshake validates the pinned certificate with
OpenSSL, including validity dates and signature; the pin is then checked again.
Only then may the peer key be sent. The pin identifies the node; hostname checks
and system CAs are not used for this purpose. A wrong pin, an expired certificate
and a certificate switch between handshakes are rejected. Controlled certificate
renewal and pin migration remain open, as do additional storage-failure and
restart tests for key rotation.

### Extended HA verification

The Linux suite now passes 231 tests without skips, including storage-failure,
optional fresh-TOTP, VIP-resource and publication-order checks. Both the existing
Playwright settings suite and the new isolated HA-security suite passed. The HA
suite covers NL/EN, both themes, mobile/desktop, focus, dirty-dialog dismissal,
incorrect passwords and monitor-role restrictions.

A real browser-driven key rotation passed on the VirtualBox HA pair. B confirmed
the new key automatically; the old key returned 403 and the new key returned 200.
The primary's filters and Tinyproxy process ID remained unchanged. The first run
exposed an outdated nginx path restriction; after updating only the internal
commit path, the complete test passed. See the upgrade note in
[Administration](administration.md#renewing-the-ha-peer-key).

A separate disposable KVM/libvirt prototype used two Ubuntu 24.04 nodes,
Pacemaker/Corosync, a TLS qdevice witness and the standard `fence_xvm` agent.
The host fencer was restricted to the two proxy VM UUIDs and source addresses;
the witness had no fencing key. Tests passed for a hung proxy, recovery without
automatic failback, a leftover VIP after killing Keepalived, witness loss with
both peers connected, asymmetric/full peer partitions and a frozen node while
the fencer was unavailable. Takeover was withheld until fencing was available;
the frozen VM was then powered off before a healthy VIP appeared on the peer.

This verifies the prototype's tested failure scenarios, not production integration.
The normal HA wizard and existing ProxyPermit nodes do not enable it automatically.
Platform adapters, complete lifecycle integration, broader fault coverage, certificate
renewal and management HTTPS remain open. Restoring an entire old OS image must
be quarantined through the platform until its cluster state has been reviewed;
guest software cannot protect against a restore that also removes its guards.

The final Linux run passed 247 tests without skips, plus shell checks and real
Gunicorn/Granian HTTP checks with two workers. The real HA pair also passed a
publication-order regression: B refused a temporarily restored lower sequence,
kept its native filter and Tinyproxy process, and synchronized after the original
publication was restored.

Internal certificate renewal then passed on that pair. B confirmed the new pin
and removed the old pin from its allowed set. Both Tinyproxy and Keepalived
process IDs and both filter files stayed unchanged. Peer-key rotation also passed
over the renewed TLS connection. OS-UID audit attribution and absence of the peer
key from audit records were verified. The completed recovery path was idempotent.

The separate KVM prototype's three VMs share one workstation; these tests do not
cover failure of that shared physical host. They were restarted for the maintenance tests below.
The existing standalone and two VirtualBox HA nodes remain running. Default HTTPS
for the management website is still planned; internal HA TLS renewal does not
enable HTTPS on that website.

#### Cluster status and rolling-maintenance verification

The separate KVM pair now runs real installer-managed ProxyPermit services on
top of its OS-prepared cluster. Both nodes passed the supported
`--upgrade --cluster-maintenance` path. Checks compared package versions,
Keepalived configuration and health helper, cluster configuration and profile,
native proxy configuration, filter file and accounts before and after each
upgrade; all were preserved. The application release changed on both nodes.

The active node handed the VIP to its peer before local changes. A second
maintenance request was rejected while the first reservation existed. A process
exit left the checkpoint and matching reservation intact; explicit recovery
restored standby. A separate failed post-maintenance health check also retained
the reservation. The real root recovery CLI then verified manager/proxy health
and peer protection before releasing it.

Root status export was checked on both nodes. The application account could read
only the reduced status and was denied CIB access. Witness loss changed the status
to degraded; stopping the exporter made its healthy evidence expire to unknown.
Isolated tests also reject fencing maps without distinct coverage of both nodes,
conflicting VIP ownership, malformed evidence and untrusted file permissions.
Playwright passed NL/EN, both themes, small and large viewports, keyboard/focus,
dirty-dialog handling, reauthentication and monitor restrictions.

These checks do not enable automatic production cluster provisioning. Other
platform adapters, cluster-aware removal/rollback and the remaining interruption
matrix are still open. See [Follow-up work](planned-work.md).

The latest Linux run passed all 280 Python tests without skips. Lint and installer
type checks passed, as did shell checks and the real two-worker Gunicorn and
Granian HTTP suites. The strict documentation build also passed. Fresh-install
testing found and fixed backup-directory preparation before the unprivileged
import; installer self-tests now isolate both cluster reservation and certificate
transition state from the host. Mutable native draft backups are validated
without recursive privileged ownership migration.
