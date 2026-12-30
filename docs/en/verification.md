# Verification report

[Nederlands](../nl/verification.md) · [Documentation](README.md)

This page shows what has been tested for the current version, on which systems, and with what result. Every change also runs the
automated tests on Linux and Windows. Results up to version 1.4.3 are in [Earlier results](verification-history.md).

| Part | Tested on | Result |
| --- | --- | --- |
| Install, upgrade, go back and remove | A clean Ubuntu 24.04 server | [Passed](#25-december-2026-release-archive-of-144-on-a-standalone-server) |
| The same steps from 1.4.4 to 1.5 on other systems | Debian 12 and 13, Ubuntu 22.04, 24.04 and 26.04 in containers | [Passed after corrections](#27-december-2026-debian-and-ubuntu-versions) |
| Update from the console to the published 1.4.4, and removal of old versions | Ubuntu server | [Passed](#25-december-2026-the-published-144-and-old-versions) |
| Settings, update server and address check | Ubuntu server with two web workers | [Passed](#24-december-2026-settings-and-address-check-on-a-standalone-server) |
| Backup and restore | Ubuntu server | [Passed](#23-december-2026-backup-and-restore-of-a-node) |
| From 1.4.4 to 1.5: from the console, with the installer, and an HA pair in use | Debian 12 and 13, Ubuntu 24.04 in containers | [Passed](#30-december-2026-rehearsal-of-the-upgrade-from-144) |
| Console with a screen reader | NVDA with Chrome on Windows, operated by a script | [Passed after corrections](#29-december-2026-the-console-with-a-screen-reader) |
| Console on phones and tablets | Simulated iPhone, iPad and Android devices | [Passed](#24-december-2026-the-console-on-phones-and-tablets) |
| Protected HA: rule changes while the proxy is in use | Two nodes and a witness on Proxmox | [Passed after a correction](#25-december-2026-rule-changes-on-a-protected-ha-pair) |
| Filter lists, automatic backups and other functions of 1.5 | Ubuntu server, OpenSSH and Nextcloud | [Passed after corrections](#25-december-2026-filter-lists-backups-and-other-functions-of-15-on-a-server) |
| Every function that connects to another server, with UFW closed in both directions, and large filter lists | Debian 13 and Ubuntu 26.04 in containers | [Passed after corrections](#28-december-2026-every-function-with-a-closed-firewall) |
| Update to 1.5.0-dev.3, a list of 130,000 malware domains, temporary rules and blocked destinations | Debian 12 and 13, Ubuntu 24.04 and 26.04 in containers, and two nodes and a witness on Proxmox | [Passed after corrections](#28-december-2026-update-to-150-dev3-and-new-functions) |
| Protected HA on an overloaded hypervisor | Two nodes and a witness on Proxmox | [Passed after corrections](#29-december-2026-an-overloaded-cluster-and-new-functions) |
| Protected HA during a day with stalls | Two nodes and a witness on Proxmox | [One owner at a time](#30-december-2026-a-day-with-stalls-on-protected-ha) |
| Upgrade while rules change, device setup, access for scripts, rules with hours, weekly summary and import | Debian 13 and Ubuntu 26.04 in containers | [Passed after corrections](#29-december-2026-an-overloaded-cluster-and-new-functions) |
| Upgrade from 1.5.0-dev.1 to 1.5.0-dev.2, also from the console | Ubuntu server, and two nodes and a witness on Proxmox | [Passed](#27-december-2026-upgrade-to-150-dev2) |
| Shared accounts, filter lists and failover with 1.5 | Two nodes and a witness on Proxmox | [Passed](#25-december-2026-15-on-a-protected-ha-pair) |
| Protected HA: complete setup with one command, with 1.5 | Two nodes and a new witness on Proxmox | [Passed after a correction](#25-december-2026-set-up-protected-ha-with-one-command) |
| Protected HA: complete setup, power loss and network loss on other systems | Debian 12 and 13, Ubuntu 24.04 and 26.04 in containers | [Passed after corrections](#28-december-2026-protected-ha-on-debian-and-ubuntu) |
| Protected HA: fencing with the agents for VMware and physical servers, against a simulated vCenter and BMC | Debian 12 and 13, Ubuntu 24.04 and 26.04 in containers | [Passed after corrections](#28-december-2026-fencing-for-vmware-and-physical-servers) |
| Protected HA: failure of Pacemaker | Two nodes and a witness on Proxmox | [Passed after a correction](#24-december-2026-pacemaker-stops-while-a-node-has-the-vip) |
| Protected HA: failover, power loss, expired certificate | The same Proxmox lab | [Passed](#23-december-2026) |

**Not tested:** fencing on a real vCenter and on real physical servers, nodes on separate hypervisors, the console on a physical phone or tablet, and the console by someone who uses a screen reader every day. The
[requirements](requirements.md#what-has-been-tested) list every tested system.

## 30 December 2026: rehearsal of the upgrade from 1.4.4

Before 1.5.0 was published, its code was signed with a temporary key and offered by a release server of our own.
The published 1.4.4 was installed first, in containers.

**From the console of 1.4.4**, with UFW closed in both directions:

| System | New version active after | Failed proxy requests |
| --- | --- | --- |
| Debian 12 | 2 min 38 s | 0 of 234 |
| Debian 13 | 2 min 3 s | 0 of 185 |
| Ubuntu 24.04 | 2 min 40 s | 0 of 244 |

The rules, the proxy configuration, file permissions and the firewall stayed the same. A rule with a space, `^intern portal$`, stayed in the list with a warning.
Several systems were tested at the same time on one computer, so the times say little about a server.

**With the installer** on the same systems, with the code from before the last corrections: install 1.4.4, upgrade, go back to 1.4.4, upgrade again, remove and keep the data, install again over that data, and remove everything.
Every step passed, and the rules were the same each time. Ubuntu 22.04 and 26.04 passed the same steps from 1.5.0-dev.5, because 1.4.4 cannot be installed there.

**An HA pair without fencing** went from 1.4.4 to this version, first B and then A, while a client sent requests through the virtual IP all the time:

| System | Failed requests during both upgrades |
| --- | --- |
| Debian 13 | 0 of 512 |
| Ubuntu 24.04 | 0 of 673 |

The nodes had different versions for a few minutes, and the proxy kept working. When A lost power afterwards, B served clients after 3 seconds.

**Protected HA** was set up from the beginning with this code on Debian 12 and Ubuntu 26.04. When A lost power, B served clients after 9 seconds.
When B then lost its network, A did so after 15 seconds. Both times, the cluster was fully protected again within 40 seconds.

**Many changes at once:** three administrators and two scripts changed rules on a new installation, while a client used the proxy. At first, Tinyproxy restarted
again for each waiting change, until systemd refused to start it: 480 of 982 requests got no answer. Now one restart covers all changes that wait.
With the same load, 24 of 989 requests got no answer, and no rule was lost.

## 30 December 2026: a day with stalls on protected HA

The machine underneath Proxmox stalled at least eight times, sometimes for minutes. Nobody touched the cluster, which ran a build of 1.5.0-dev.5.
The logs show what it did:

| Time (UTC) | What happened |
| --- | --- |
| 02:24 | The virtual IP moved from A to B |
| 03:43 | Back to A. The move took 3 seconds |
| 04:32 to 04:41 | A stalled, and Pacemaker restarted there. A kept the virtual IP |
| 06:21 | From A to B |
| 10:24 to 10:33 | A stalled again. B kept the virtual IP |
| 12:36 | From B to A, after B failed its checks |
| 14:57 | B stopped answering. A switched it off, and had the virtual IP again after 21 seconds |

The logs of both nodes show that one node always stopped before the other started, 1 or 2 seconds later. After the last failure, A ran alone with the witness and
was still protected. When B was started again three hours later, the cluster was complete within a minute. Nobody measured how long clients had no proxy.

Three hours later, both nodes were upgraded to the code of 1.5.0, except for the correction of the session cookie. Installing took 7 minutes on A and 6 minutes on B. Clients had no proxy for 2 seconds during the
upgrade of B. During that of A, everything on the hypervisor stalled again, and the interruption was 25 seconds.

That evening, both nodes were upgraded to the final code of 1.5.0, again in about 7 minutes each. One of 3128 requests through the virtual IP got no answer.

At 04:41, the console on A warned for 22 seconds that both nodes might have the virtual IP. That was not so: Pacemaker had just restarted and did not know
yet that A had it. The warning stays, because in that state the console cannot tell the difference. The guide now
[explains what to do](protected-ha.md#both-nodes-may-have-the-virtual-ip).

## 29 December 2026: the console with a screen reader

A script operated the console with the keyboard on Windows, and recorded everything that the screen reader NVDA 2026.3 said. It signed in, added, checked,
switched off, edited and removed rules, and went through the settings, the proxy configuration and the filter lists.

| What was wrong in 1.5.0-dev.5 | Now |
| --- | --- |
| "Rule saved" and other messages were not read | Read after the window closes |
| While typing a new rule, the explanation and the result were read again after every letter | The result is read once, after typing |
| Enter in a rule that is not correct said nothing | Says what is wrong |
| The result of **Check an address** was read three times | Once |
| The buttons at every rule were only called "Edit" or "Remove" | They name the rule |
| After switching off or removing a rule, the keyboard started again at the top of the page | It stays at the same rule, or goes to the next one |

A browser test now checks this at every change. The trial used the English console and does not replace the experience of someone who uses a screen reader
every day.

## 29 December 2026: an overloaded cluster and new functions

**The hypervisor stopped responding** several times on 28 and 29 December. Every virtual machine was at 100% processor use without
doing any work, because the machine underneath Proxmox was overloaded. This showed how protected HA behaves without a planned test:

| Moment | What happened | Clients without a proxy |
| --- | --- | --- |
| 28 December | Node A stopped answering. The cluster switched it off and node B served clients for 13 hours. After a start by hand, A had the rules of B within 7 seconds, and the virtual IP went back to A | Not measured |
| 29 December, morning | The virtual IP moved from A to B | Not measured |
| 29 December, afternoon | A was switched off. B was then stopped for a moment as well, and the cluster kept the virtual IP away from B for 10 minutes | 9.5 minutes |

**Corrected:** the last remaining node now gets the virtual IP back after 1 minute. With A off and Tinyproxy on B frozen for 14 seconds,
clients had no proxy for 65 seconds.

**An upgrade in that state** stopped after half an hour, because 4 of the 1,037 checks of the installer took too long. The previous version
kept running, and [the documented recovery](protected-ha.md#after-an-interrupted-upgrade) took 2 seconds. **Corrected:** the installer tries
failed checks once more, and it builds and checks a release before it reserves maintenance.

**The second attempt** upgraded both nodes to a build of 1.5.0-dev.5, while the hypervisor stalled again during the upgrade of A:

| Part | Result |
| --- | --- |
| Node A, during the stalls | Completed in 21 minutes. A client that sent requests through the virtual IP all the time had no proxy three times for about a minute, and more often for 2 to 10 seconds |
| Node B, on a calm hypervisor | Completed in 6 minutes. At most one request failed, also when the virtual IP went back to A |
| Afterwards | Both nodes ran the new version, the cluster was protected and no service had failed |

**A third upgrade**, with the corrections and on a calm hypervisor, took 6 minutes for each node. A node was out of service for about 20 seconds
instead of all that time, and 2 of 3,008 requests failed: one at each takeover.

| Also checked on this pair | Result |
| --- | --- |
| Add a rule with a script, switch it off, and give it hours | In use through the virtual IP within 3 seconds. It opened 4 seconds after the minute and closed 2 seconds after it. Node B followed within 20 seconds |
| Crash of Tinyproxy on the active node, three times | It started again by itself. Clients missed the proxy for 2 to 3 seconds, and the virtual IP stayed where it was |

**Upgrade while the rules are being changed**, on Debian 13 and Ubuntu 26.04 in containers. A script added a rule every 2 seconds:

| Checked | Debian 13 | Ubuntu 26.04 |
| --- | --- | --- |
| Duration of the upgrade | 131 s | 128 s |
| Changes saved | 37 of 39 | 35 of 37 |
| Saved rules that were still there afterwards | All | All |

The refused changes fell in the last 20 seconds, when the installer sets file permissions and the console itself restarts. An upgrade without changes
interrupted the proxy for at most one request; the other refused requests fell exactly at a rule change.

**A reload of the rules can crash Tinyproxy.** A script changed the rules and let the real Tinyproxy reload them while clients sent requests:

| Rules | Clients at the same time | Crashes on Debian 13 (1.11.2) | Crashes on Ubuntu 26.04 (1.11.3) |
| --- | --- | --- | --- |
| 20 | 4 | 0 of 283 reloads | 0 of 283 reloads |
| 500 | 4 | 4 of 237 | 2 of 248 |
| 5,000 | 4 | 1 of 98 | 0 of 99 |
| 20 | 60 | 2 of 53 | 1 of 54 |
| 5,000 | 60 | 26 of 33 | 25 of 33 |

**Corrected:** ProxyPermit no longer uses the reload; [a rule change restarts the proxy](administration.md#open-connections-during-a-rule-change).
Tinyproxy also starts again by itself after a crash: it worked again within 1.5 seconds. A restart now refuses new connections for about
0.08 seconds instead of 0.15.

**One wrong rule could stop the proxy.** Random changes, and every rule after that on an installed server, showed that ProxyPermit accepted rules
that Tinyproxy reads differently:

| Rule | What Tinyproxy did | Now |
| --- | --- | --- |
| `(?i)abc[.]example`, `[[:foo:]]` or `zz\ y` | It did not start, so clients had no proxy until the rule was removed | Refused, with the reason |
| `^intern portal$` | It used only `^intern`, and so matched every name that starts with it | Refused, with the reason |
| A rule and description of more than 510 bytes | It read the end of the line as another rule | Refused, with the reason |

**From 1.4.4 with such a rule** in the list, on Debian 13. In 1.4.4, `^intern portal$` also opened `internet.example`. The upgrade took
125 seconds and left every rule as it was. Afterwards other rules could be added, and removing this one closed `internet.example` again.
The list now shows a warning at such a rule.

**Wrong input on every address of the console**, on Debian 13 and Ubuntu 26.04: thousands of requests with a wrong type, very long text or damaged
characters, also with the right password. Two addresses answered with a general error, without saving anything. **Corrected:** each address
now refuses such input with a reason.

**Accessibility:** axe-core 4.14 checked every page and window against WCAG 2.2 level AA, in both themes, on a large screen and on the size of a phone.
Grey text in the light theme had a contrast of 3.4 to 4.3 instead of 4.5, and the overview had no main landmark. **Corrected**, and part of the
automated tests. An automated check does not find everything, so [a screen reader](#29-december-2026-the-console-with-a-screen-reader) came next.

**Notation of the proxy configuration:** 2,609 lines went to the real Tinyproxy 1.11.2 and 1.11.3 and to the check of ProxyPermit. The earlier
check accepted 223 lines with which Tinyproxy does not start; the new one accepts none. On both servers, six such changes were refused while the
proxy kept running.

**New functions** on installed servers with Debian 13 and Ubuntu 26.04 in containers:

| Function | Result |
| --- | --- |
| Set up devices with a PAC file | Windows (WinHTTP), Chromium and Firefox use the proxy and the exceptions. 3,000 requests for the file took 1.9 s |
| Access for scripts | curl 8.18 and Ansible 2.22 add, repeat and remove rules. 1,000 rules took 0.3 s, and 30 changes at the same time were all saved |
| Switch a rule off and on | In use by the proxy after 0.7 s |
| Rules with hours | Opened and closed 2 to 5 seconds after the minute, in another time zone than the server |
| Weekly summary | One email, from the timer and on request. 6,000 refused requests were counted in 0.9 s |
| Import a list of 5,000 Squid rules | Checked in 0.6 s and imported in 1 s. Lines that block an address were refused on an allowlist |

**Update from the console** to the published and signed 1.5.0-dev.4 on an Ubuntu server: completed in 585 seconds on the overloaded hypervisor.

**Update from the console** from 1.5.0-dev.4 to the published 1.5.0-dev.5, on Debian 13 and Ubuntu 26.04 in containers, with UFW closed except
for DNS, HTTP and HTTPS. While the release had no signature yet, the console refused it. After signing, the update took about two minutes. None of
the 419 requests of a client failed, and the rules, settings, file permissions and firewall stayed the same.

## 28 December 2026: update to 1.5.0-dev.3 and new functions

**Update from the console** from 1.5.0-dev.2 to the published and signed 1.5.0-dev.3, with UFW closed except for DNS, HTTP and
HTTPS. A client kept using the proxy:

| System | Duration | Failed requests |
| --- | --- | --- |
| Debian 12 | 145 s | 0 of 246 |
| Debian 13 | 114 s | 0 of 200 |
| Ubuntu 24.04 | 149 s | 1 of 253 |

The console showed the right signer and refused a wrong password. Policy, settings and firewall stayed the same.

**Protected pair on Proxmox:** both nodes went to 1.5.0-dev.3 one at a time, in 5 minutes each. With a request every 0.2
seconds, 2 of 3,886 failed: one per move of the virtual IP, about 2.3 seconds each.

**A list of malware and phishing** (HaGeZi Threat Intelligence Feeds Mini, 130,537 domains) as a blocklist on new
installations of Debian 13 and Ubuntu 26.04, with UFW closed in both directions:

| Checked | Result |
| --- | --- |
| Download and make active | 1 s and 4 s |
| 25 listed domains and 10 of their subdomains, for each of three formats | All refused with 403 |
| Allowed website | 7 ms per request; Tinyproxy uses 440 MB |
| A list of 259,918 domains | Refused, the active rules stayed |

**The same list on the protected pair** (2 GB of memory and one processor per node, build of 1.5.0-dev.4): active on node A in
10 seconds and on node B 13 seconds later. Tinyproxy used 440 MB; 700 MB stayed available. All 25 listed domains were refused
through the virtual IP. The address then moved to B and back while two sites were requested in turn: 3 of 490 requests failed,
and the blocked site was never let through. A temporary rule ended on both nodes 13 seconds after its end time.

**Too little memory on one node:** with 430 to 480 MB free, node B kept its previous rules and gave memory as the reason,
while node A used the list. Once there was enough memory again, B followed within 18 seconds.

**Unused rules** on Debian 13 and Ubuntu 26.04: with 12,000 destinations and 2,000 rules, exactly the 1,900 rules that were
needed counted as used. This took 15 seconds in the background, and 0.4 seconds the next time. The stored record contained no
names, and with `LogLevel Warning` nothing was stored.

**Temporary rules** on Debian 13 and Ubuntu 26.04: a rule for one minute opened the website, and the proxy refused it again 1 to
4 seconds after the end time. The history and the audit log show the removal. With a draft waiting, the rule stayed and the
console said so; after discarding the draft it was gone within a minute.

**Blocked destinations:** 10,010 refused requests to 10,004 names were read from the journal in 0.5 seconds.

**Corrected:** a mail server or webhook that answers wrongly no longer causes repeated emails, `*.example.com` in a block list also
blocks `example.com`, the description of a rule may contain any text, and node B checks its own free memory.

## 28 December 2026: every function with a closed firewall

On Debian 13 and Ubuntu 26.04, UFW blocked incoming and outgoing traffic by default before the installation. Every other
server was real: a mail server, a web server, Keycloak, FreeRADIUS, syslog-ng, OpenSSH, WebDAV and Prometheus. Results were
the same on both systems.

| Function | With [the documented rules](requirements.md#outgoing-connections) |
| --- | --- |
| Website through the proxy | Allowed site works, other site gets 403 |
| Email over STARTTLS, and a signed webhook | Arrived. A stopped proxy was reported after 111 s, its recovery after 124 s |
| Company sign-in with Keycloak | System administrator and monitor got their role; an account without a role was refused |
| RADIUS | Roles worked; a wrong password was refused |
| Audit log over TLS | A failed sign-in arrived after about 20 s, without passwords or keys |
| Scheduled backup | Stored over SFTP and over WebDAV |
| Prometheus | Read the metrics |
| Update check | Found the latest release |

- **Without outgoing rules,** every function stopped with a message within 20 seconds, and the proxy and the console kept running.
- **Upgrade:** without outgoing rules, the installer stopped before it changed anything and named the connections it needs. With only
  DNS, HTTP and HTTPS open, the upgrade passed in 2 minutes.
- **Protected HA:** a complete setup on Debian 13 with UFW closed in both directions also passed. After a power loss, B served clients
  after 9.4 s, and after a network loss A did so after 14.5 s.

**Large filter lists,** as a blocklist, measured with an allowed website that passes every rule:

| List | Domains that became active | Time to activate | Median time per request | Memory of Tinyproxy |
| --- | --- | --- | --- | --- |
| None | 0 | - | 2 ms | 4 MB |
| 5,000 domains | 5,000 | 0.7 s | 2 ms | 23 MB |
| 20,000 domains | 20,000 | 2.0 s | 3 to 4 ms | 82 MB |
| 30,000 domains | 30,000 | 2.9 s | 4 to 5 ms | 122 MB |
| StevenBlack, 86,047 domains | 46,942 | 4.1 s | 4 ms | 156 MB |
| 60,000 domains, or HaGeZi Light with 101,095 | None: above the limit | - | Unchanged | Unchanged |

**Corrected:**

- A closed firewall, a wrong name and a closed port all gave the same message. Each now has its own.
- After a failed update check, the console repeated the old error for a minute.
- The installer showed only the output of pip when it could not download the Python packages.

## 28 December 2026: protected HA on Debian and Ubuntu

For each system, two nodes and a witness in containers got protection with `cluster_guide`, starting from a new HA pair.
A test server answered like the Proxmox API and really stopped the container of a node, so fencing used the same agent, certificate check and token as with Proxmox.

| Check | Debian 12 | Debian 13 | Ubuntu 24.04 | Ubuntu 26.04 |
| --- | --- | --- | --- | --- |
| Pacemaker | 2.1.5 | 3.0.0 | 2.1.6 | 3.0.1 |
| Certificates, keys and a fencing test in both directions | Passed | Passed | Passed | Passed |
| Activation, on both nodes together | 52 s | 49 s | 52 s | 55 s |
| Power loss of A: B served clients after | 9.4 s | 10.9 s | 8.5 s | 9.4 s |
| Network loss of B: A switched B off and served clients after | 14.5 s | 13.5 s | 13.3 s | 14.5 s |
| Protected again after the node returned | Passed | Passed | Passed | Passed |

**Daily use**, with one request about every 0.4 seconds to the shared address:

| Check | Debian 13 | Ubuntu 26.04 |
| --- | --- | --- |
| Upgrade B and then A: failed requests | 0 of 677 | 0 of 670 |
| Return the shared address to A | No failed requests | No failed requests |
| Go back to the previous version on A | 0 of 330 | 0 of 320 |
| Fence A, manage the rules on B, and start A again | A took over the rules in 14 s | A took over the rules in 17 s |

One upgrade of B failed on Debian 13, because the test computer had reached a system limit. B went back to its previous version by
itself while A kept serving clients. [The recovery step](protected-ha.md#after-an-interrupted-upgrade) then ended the maintenance.

**Corrected:**

- On Debian 13 and Ubuntu 26.04, the witness refused the request of node A, because OpenSSL 3.5 also prints the result of its own check.
- On the same systems, activation could stop with `Activation reply uncertain`. A fencing check of Pacemaker 3 ended just between reading and saving the configuration. ProxyPermit now sends the change again, but only when the cluster certainly refused it.
- With outgoing traffic closed in UFW, the fencing test could not reach Proxmox, because the firewall rule came only at activation. The rule is now added before the test.
- The setup asked for the Proxmox details first and only then reported a missing package. The [guide](protected-ha.md#finish-with-one-command) now names the package for each system.

All nodes ran on one computer. This does not replace a test on your own hypervisor.

## 28 December 2026: fencing for VMware and physical servers

The clusters of the previous test got other fencing, with the commands from the guide for
[VMware](protected-ha.md#fencing-on-vmware-vsphere) and [physical servers](protected-ha.md#fencing-on-physical-servers). The agents
came from the packages of each system. A small test program answered like a BMC (IPMI 2.0 with cipher suite 17) or like vCenter, and
really stopped the container of a node.

| Check | BMC: Debian 12 | BMC: Debian 13 | BMC: Ubuntu 24.04 | BMC: Ubuntu 26.04 | vCenter: Debian 13 | vCenter: Ubuntu 24.04 |
| --- | --- | --- | --- | --- | --- | --- |
| The console shows complete protection | Yes | Yes | Yes | Yes | Yes | Yes |
| Sudden stop: other node served clients after | 9.5 s | 8.4 s | 8.4 s | 9.5 s | 8.4 s | 9.4 s |
| Network loss: other node served clients after | 16.6 s | 15.6 s | 15.6 s | 15.6 s | 15.6 s | 15.6 s |

- **Node and fencing device lost together:** the other node did not take the address, as intended. It took over within 5 seconds after the
  BMC returned. After [confirming by hand](protected-ha.md#the-node-with-the-vip-failed-and-no-node-takes-over) that the node was
  off, this took about a minute.
- **Fencing device away for longer:** after ten failed attempts, Pacemaker waited for its next periodic check. With the new check every
  2 minutes, B took over 114 seconds after the simulated Proxmox server returned. Trying again by hand took 10 seconds.
- **Upgrade with BMC fencing:** first B, then A, with 0 of 799 failed requests on Debian 12 and 0 of 638 on Ubuntu 26.04.

**Corrected:**

- While a node and its fencing device were both lost, the console still showed complete protection, and no notification was sent.
  It now shows that clients may have no proxy, and why.
- After a longer failure of the fencing device, a takeover could wait up to 15 minutes. New clusters now wait at most about 2 minutes.
- ProxyPermit did not recognize a BMC without `pcmk_host_map`, which that setup does not need.
- With a common location rule for fencing, an upgrade could not be completed. The guide now advises against that rule.
- Fencing failed without `ipmitool`, which most systems do not install with the agent. The guide now names it.

This does not prove that the BMC of your server or your vCenter behaves the same. Test both directions before you rely on it.

## 27 December 2026: Debian and Ubuntu versions

A clean container with systemd for each system ran the installer of a development build after 1.5.0-dev.2. Every step ended
with an allowed and a blocked request through Tinyproxy and, if the console was installed, a sign-in with the right and a wrong password.

| System | Tinyproxy | Started with | Result |
| --- | --- | --- | --- |
| Debian 12 | 1.11.1 | The published 1.4.4 | Passed |
| Debian 13 | 1.11.2 | The published 1.4.4 | Passed |
| Ubuntu 24.04 | 1.11.1 | The published 1.4.4 | Passed |
| Ubuntu 22.04 | 1.11.0 | 1.5 | Passed after a correction |
| Ubuntu 26.04 | 1.11.3 | 1.5 | Passed after a correction |

The steps were: install, add a rule, upgrade, add another rule, go back, upgrade again, remove while keeping the data, install
over that data, remove everything, and a new clean installation. The proxy settings stayed the same during the upgrades, and
going back returned the earlier rules. Ubuntu 22.04 and 26.04 went back to the same version, because 1.4.4 cannot be installed there.

**Corrected:** a new installation stopped on two systems, also with 1.4.4.

- Tinyproxy 1.11.0 on Ubuntu 22.04 does not know the option `FilterType`. Its service also waits for a PID file. The installer now writes `FilterExtended` and `PidFile` there.
- The command `test` of Ubuntu 26.04 does not look at access lists (ACLs), so a check reported a readable file as unreadable. The installer now opens the file.

On Debian 13 with Tinyproxy 1.11.2 and filter reload turned on, an open connection survived three rule changes, and each rule worked right away.

### HA on every system

For each system, the installer set up a new pair of nodes in containers, with UFW on. The console then paired B with A.

| Check | Debian 12 | Debian 13 | Ubuntu 24.04 | Ubuntu 26.04 |
| --- | --- | --- | --- | --- |
| Pair B with a code; a rule from A works on both nodes | Passed | Passed | Passed | Passed |
| Other networks reach neither the proxy nor the synchronization port; B refuses changes of its own | Passed | Passed | Passed | Passed |
| Failed requests to the shared address while B and then A were upgraded, about two per second | 1 of 700 | 0 of 593 | 1 of 719 | 0 of 577 |
| Time until B served clients after A was cut off | 3.2 s | 3.2 s | 3.2 s | 3.2 s |
| A comes back and takes the address again | Passed | Passed | Passed | Passed |

**Corrected:**

- On Debian 12, the installer stopped: Keepalived 2.2.7 ends its own configuration check with a signal, although the configuration is correct.
- The installer did not open port 8443 on A for B. Pairing then failed with UFW on.
- UFW 0.36.1 on Ubuntu 22.04 cannot allow VRRP. The installer now says so before it changes the configuration. This system supports a standalone server only.

### Ubuntu 26.04 with AppArmor

Containers on a computer without AppArmor do not show what this protection blocks. A virtual machine with the official Ubuntu 26.04
image did: AppArmor refused Tinyproxy access to the filter, so the proxy stopped right after its start. The installer now allows the
files in `/etc/tinyproxy`. It also checks that Tinyproxy answers, and restores the previous state if it does not.
After this correction, installation, upgrade, rollback, removal and recovery passed on the virtual machine.

Recovery from the backup of a removal stopped at first, because a folder no longer existed. This is corrected too; 1.4.4 also has this fault.
On Debian 13 and Ubuntu 26.04, systemd then refused to start the console after several short jobs (`start-limit-hit`). The installer now removes that limit
for the two journals of ProxyPermit; three removals and recoveries in a row passed.

The containers share the Linux kernel of one computer, and both nodes of a pair ran on that computer. Protected HA was tested
[separately](#28-december-2026-protected-ha-on-debian-and-ubuntu).

## 27 December 2026: upgrade to 1.5.0-dev.2

This version has the new settings with recommended steps. It was installed with the installer over
1.5.0-dev.1, before publication.

| Check | Result |
| --- | --- |
| Upgrade a standalone Ubuntu 24.04 server | Settings, rules and accounts unchanged; no errors or restarts in the two days after it |
| Lose the SSH connection during that upgrade | The upgrade finished by itself |
| Upgrade A and then B of the protected Proxmox pair | About 5 minutes per node; both nodes healthy, with the same rules |
| Connect to the shared address during both upgrades, twice a second | 2 of 1,184 attempts failed, in the 3 seconds in which the address moved from B to A |
| Settings in the browser, with a processor slowed down five times | Passed, after fixing that all groups were visible for a moment while loading |

Automated browser tests covered the new settings on a test installation, not on these servers.

After publication, the standalone server went back to 1.5.0-dev.1 and was updated from the console:

| Check | Result |
| --- | --- |
| Compare the archive on GitHub with the tag `v1.5.0-dev.2` | All 453 files are identical |
| Update before the release was signed | Offered as a new version, but refused because the signature was missing |
| Confirm the update with a wrong password | Refused; nothing changed |
| Update after signing | Signature verified and installed in just under 5 minutes; the console was away for a few seconds |
| Proxy configuration, filter rules and server settings afterwards | Unchanged; no errors in the logs |

## 25 December 2026: the published 1.4.4 and old versions

Tested on an Ubuntu 24.04 server with HTTPS that had been upgraded 24 times before.

| Check | Result |
| --- | --- |
| Compare the archive on GitHub with the tag `v1.4.4` | All 367 files are identical |
| Update from the published 1.4.4-dev.1 to 1.4.4 in the console | Found on GitHub, signature verified, and installed in 3 minutes; the console was away for a few seconds |
| Confirm that update with a wrong password | Refused; nothing changed |
| Upgrade to a development build of 1.5 that removes old versions | 5 of 26 versions left, from 1.9 GB to 441 MB; all backups are still there |
| Go back to a version that was removed | Refused with an explanation; nothing changed |
| Settings, rules and accounts after each step | Unchanged |

The same build was installed on both nodes of the protected Proxmox pair:

| Check | Result |
| --- | --- |
| Remove old versions on both nodes | 5 versions left on each; returning to the previous version stays possible |
| Requests through the shared address while A, which had it, was upgraded | 2 of 1,707 failed; 3 seconds of interruption while the address moved to B |
| Synchronization on B while the rules are locked for an upgrade | First reported as failed every half minute; after the correction it waits without an error |

## 25 December 2026: filter lists, backups and other functions of 1.5 on a server

Tested with development builds of 1.5 on a disposable Ubuntu 24.04 server with HTTPS and
Tinyproxy 1.11.3. The timers of the installation did the work.

| Check | Result |
| --- | --- |
| A public list with 6,538 domains (AdAway) | Waited for review; accepted in 1.3 seconds and stored as 4,265 rules |
| Exclude a domain from that list | The domain and a name below it were allowed; the other rules stayed |
| Audit log to a log server that stopped for a while | Every waiting record arrived afterwards; none was lost or sent twice |
| Visitors to `http://` | Sent to the secure address, also after a restart; a port in use was reported |
| Keep the audit log 60 or 90 days and the traffic log 3 days | Applied to the logs of ProxyPermit only; a record of 45 days old stayed |
| Damaged settings file | Cleaning up stops, so nothing is deleted too early |
| Rollback to 1.4.4 and another upgrade | No services of 1.5 left behind; the settings returned after the upgrade |

| Automatic backup to | Result |
| --- | --- |
| OpenSSH on Ubuntu 24.04, with a key that only allows file transfer | Complete file, private permissions, opened with the passphrase |
| Nextcloud 35.0.4 over HTTPS, with an app password | Complete file, opened with the passphrase |
| Missing or wrong key, another server key, wrong password, no folder, no write access, closed port, unknown certificate | Each refused with its own explanation |

These runs found faults that the builds after them fix: the audit log ignored a longer
period, and a failed SFTP connection did not show the real reason.

## 25 December 2026: 1.5 on a protected HA pair

Tested with development builds of 1.5 on the Proxmox lab: two nodes with fencing and a
witness. Both nodes ran 1.4.4 at the start.

| Check | Result |
| --- | --- |
| Upgrade A, then B | Each node took about 5 minutes; rules kept synchronizing while A had 1.5 and B still 1.4.4 |
| Synchronize accounts, turned on for B only | B reported that A does not share its accounts yet |
| Synchronize accounts, turned on for both nodes | Accounts of A were on B within a minute; an account of B with the same name stayed as it was |
| Change a role or remove an account on A | B followed; the removed account could no longer sign in there |
| Sign in on B with an account of A while A was switched off | Passed |
| Accept a filter list with 4,265 rules on A | The same filter file on B; lists can be managed on A only |
| Measurements and the audit log to a log server, on both nodes | Passed; without the token, `/metrics` answers with 404 |
| Switch off A while it has the VIP | A was fenced, and B served clients after 11.6 seconds |

## 25 December 2026: set up protected HA with one command

A development build of 1.5 set up protection on two Proxmox nodes with ordinary HA and a server without a witness
service. Every step used `cluster_guide`; the blocks of text were pasted from one server to the next.

| Check | Result |
| --- | --- |
| Certificates and keys through the witness, A and B | Passed; the witness service was installed on the way |
| Token of Proxmox, and a fencing test in both directions | Passed; without the typed name of the node, nothing was switched off |
| Start activation on the node with the shared address | Asked for the block of the other node; nothing changed |
| Activation | The proxy was unreachable for 59 seconds |
| Switch off A afterwards | A was fenced, and B served clients after 10.6 seconds |

The first attempt found that a node refuses to continue just after a restart, because its clock is not
synchronized yet. The command now waits for that.

## 25 December 2026: the audit log on a central log server

Tested with a development build of 1.5. Python on Ubuntu sent 1,000 records at a time to servers in containers.

| Server and connection | Result |
| --- | --- |
| rsyslog 8.2312, TLS with length and with new lines | All records arrived, with the event, severity, user name and `id` |
| syslog-ng 4.13, TLS with length (`syslog`) and with new lines (`network`) | All records arrived |
| syslog-ng 4.13 over TCP, and both servers over UDP (3 records) | All records arrived |
| TCP to a port that expects TLS | Refused with a clear message; nothing is marked as sent |
| Server stopped | Reported as not reachable |

With syslog-ng, `HOST` shows the address of the sender unless `keep-hostname(yes)` is set; the field `node` in the record has
the name. Splunk and Microsoft Sentinel were not tested.

On 27 December 2026, a development build after 1.5.0-dev.2 was tested with Graylog 7.2.3 in a container:

| Connection | Result |
| --- | --- |
| TLS and TCP, both with length and with new lines (1,000 records each), and UDP (50 records) | All records arrived with the same content, also with special characters in the user name |
| Search by field with the [pipeline rule](logging.md#search-by-field-in-graylog) | Every field had the value that was sent |
| TCP to the TLS port, and a certificate that is not trusted | Refused with a clear message |
| TLS to a port without TLS | Stopped after 10 seconds. The message said that the server could not be reached; it now says to check the port and the protocol |

## 25 December 2026: release archive of 1.4.4 on a standalone server

A disposable Ubuntu 24.04 server ran the published archive of 1.4.3 and a locally built
archive of 1.4.4 with HTTPS and an allowlist. Every step ended with a sign-in through the
console and an allowed and a blocked request through Tinyproxy.

| Step | Result |
| --- | --- |
| Clean installation of 1.4.3 with three rules | Passed |
| Upgrade to 1.4.4 | Rules and Tinyproxy configuration unchanged; address check, removing two rules at once and undoing it worked |
| Rollback to 1.4.3 | Passed; the same configuration and rules |
| Removal with `--purge` after the rollback | No failed or remaining services; SSH and its firewall rule kept |
| Clean installation of 1.4.4 | Passed, including the new functions |
| Removal and a new installation right after it | Passed |
| Change a setting in the console, then install the same version again | Passed; the setting stays in use |
| Removal without `--purge`, then an installation over the kept data | Same accounts, rules, settings and certificate; certificate renewal is active again |
| Eight rule changes within a second | One restart; the proxy kept running |
| Eight rule changes, one every 0.8 seconds | Eight restarts; the proxy kept running |

These runs found six faults that this release fixes. After quick rule changes, systemd
refused to start Tinyproxy again (`start-limit-hit`), so the proxy stayed stopped; 1.4.3
has this fault too. A new installation right after a removal reported that the console port
was in use. A removal after a rollback left two service files behind. The daily certificate
check failed when it started during an installation. An installation over kept data stopped
and did not bring back certificate renewal. The checks during an upgrade read the settings
of the server, so after a change in the console they stopped the upgrade.

The tested archive has the SHA-256 digest below. Only this report
changed after it.

```text
fe978af864d7c5d9cad5f1ea434ae0fefea1bad90b9a3ba6a7688df773654849
```

## 25 December 2026: rule changes on a protected HA pair

Every rule change restarts Tinyproxy, which takes less than half a second. On the Proxmox lab pair, Tinyproxy was
restarted on the node with the shared address 1.3 seconds after each previous restart. Real changes
follow each other much more slowly.

| Check | Result |
| --- | --- |
| Before the correction | The address moved to the other node before the 10th restart, and this node could not take over for 10 minutes |
| After the correction in this release | The address stayed through all 150 restarts |
| Tinyproxy stops and does not return | The node released the address after 3.8 seconds; clients could continue on the other node after 8.6 seconds |
| Upgrade of a protected node that still has the earlier health checks | Both checks replaced |

## 24 December 2026: the console on phones and tablets

An automated test opens the console on five simulated devices: iPhone SE, iPhone 13 and iPad with
WebKit, the engine of Safari, and a Pixel 5 upright and sideways with Chromium. It covers English and
Dutch, and the light and dark theme.

| Check | Result |
| --- | --- |
| Pages and windows fit on the screen, also with wide letters | Passed |
| Buttons and links are at least 24 pixels high and wide | Passed |
| Selecting a field does not make Safari zoom in | Passed: the text is at least 16 pixels |
| Menu, rule windows, history and live logs open with a tap | Passed |
| Move a rule with a finger and with the arrow keys | Passed |

The first run found that **Close** fell outside the log window in Safari, and that rules could not be
moved with the keyboard. This release fixes both. A real drag was simulated on Android only: WebKit
offers no way to do that in a test, so there the test sends the events that a finger causes.

## 24 December 2026: measurements with Prometheus

Tested with a development build of 1.5, Tinyproxy 1.11.3 and Prometheus 3.17.0 over HTTPS
with a private certificate.

| Check | Result |
| --- | --- |
| `promtool check metrics` | No remarks |
| Three allowed and three blocked requests | Blocked requests counted three; requests increased |
| Tinyproxy stopped | `proxypermit_check_ok{check="proxy"}` became 0; the other measurements continued |
| Another token on the monitoring server | Refused; `up` became 0 |

The [trial on an HA pair](#25-december-2026-15-on-a-protected-ha-pair) also covered these measurements.

## 24 December 2026: company sign-in with Keycloak and RADIUS with FreeRADIUS

Tested with development builds of 1.5 and real servers in containers: Keycloak 26.8.4
and two FreeRADIUS 3.2.11 servers.

| Check with Keycloak | Result |
| --- | --- |
| Unknown realm or wrong client secret | Refused with an explanation |
| Users with the administrator role, the monitor role and no role | Right role; no access without a role |
| Confirming a sensitive change | Keycloak asked for a new sign-in, then the change was saved |
| Provider changes to another signing key (ES256) | Sign-in kept working |
| Role removed in Keycloak | No access at the next sign-in |

| Check with FreeRADIUS | Result |
| --- | --- |
| Test in the console with a right and a wrong password | Accepted with the role; refused |
| Shared secret of the other server | No answer, with an explanation; the backup server accepted |
| Role in `Filter-Id` and in `Class` | Right role for both |
| User without a matching value or without the attribute | No access |
| Password with accents and spaces, and a name with a domain | Accepted |
| First server stopped | The backup server took over within the same sign-in |
| Both servers stopped | RADIUS users got an explanation; the local administrator signed in |
| Confirming a change with a wrong and a right RADIUS password | Refused; saved |

No password, client secret or shared secret appeared in the audit log. Microsoft Entra
ID, Microsoft NPS and approval on a phone have not been tested. An automated test covers
an answer that arrives after several seconds.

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

After the [correction](protected-ha.md#pacemaker-stopped-after-a-failure), the same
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

## 23 December 2026: notifications

Tested with a development build on a standalone Ubuntu 24.04 server. The installed
timer ran the checks and an SMTP server on the same host received the messages.

| Time | Event |
| --- | --- |
| 17:27:17 | Tinyproxy and the console stopped |
| 17:29:14 | Two e-mails: the proxy and the console are not running |
| 17:29:15 | Both services started |
| 17:31:19 | Two e-mails: both problems are over |

The checks do not depend on the console, so its own failure is also reported.
Webhook messages, encrypted SMTP, sign-in to a mail server and the other conditions
are covered by automated tests. Delivery to a real Microsoft Teams, Slack, Mattermost
or Discord channel was not tested.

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
[shorter protected start](protected-ha.md#shorter-vip-start-on-a-protected-cluster)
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
