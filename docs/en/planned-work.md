# Roadmap

[Nederlands](../nl/vervolgwerk.md) · [Documentation](README.md)

Which improvements are coming, and what will they mean for administrators? The
main development priority is HA with protection against unsafe takeover.
Usability, HTTPS and logging are also areas of focus.

Updated on 24 December 2026, using **v1.4.4** as the baseline for released
features. There are no promised delivery dates, and the order may change.

**How to read this page:** a checked item is an implemented or experimentally
verified development step. It may still be unreleased. Unchecked items describe
remaining work. The [release notes](https://github.com/Dantdmnl/ProxyPermit/releases)
identify what has shipped; the [verification report](verification.md) records
technical test results and limitations.

## What you can use today

The following capabilities are included in v1.4.4:

| Capability | What it means for you |
| --- | --- |
| Two-node HA | Keepalived can move the shared virtual IP address (VIP) to the other node. Node A publishes filter rules and shared proxy settings; node B receives them automatically. Accounts and host settings stay local. |
| Peer-key rotation | You can renew the key used between nodes from A's interface, with password confirmation and an authenticator code when 2FA is enabled. Both nodes must support the feature. |
| Internal HA certificate renewal | An OS administrator can renew the synchronization connection's certificate through a controlled process. This is separate from HTTPS for the management website. |
| Filter reload without dropping connections | Enabled for new installations with Tinyproxy 1.11.1 and 1.11.3, and used once `LogLevel` is `Notice` or more detailed. Other settings still require a restart. |

There is also an **experimental integration with a cluster configured in advance
at OS level**, including protection status and maintenance one node at a time.
The normal HA wizard does not yet configure that cluster for you.

!!! warning "Ordinary HA does not yet rule out split-brain"
    During a network partition, both nodes can believe they should be active.
    This is called split-brain. Keepalived with two nodes alone cannot rule it
    out. Upgrading does not enable additional protection automatically. Read
    [HA setup and its limits](high-availability.md#understand-failover-protection)
    before choosing a production deployment.

## Added in v1.4.4

- **Updates from the console:** verify and install a signed release, with a review first. See [Update from the console](administration.md#update-from-the-console).
- **Backup and restore:** save a complete node, or only the parts you choose, in one file and restore it per part. See [Back up and restore from the console](administration.md#back-up-and-restore-from-the-console).
- **Change history:** see what changed in the filter rules and return to an earlier version. See [Review and undo rule changes](user-guide.md#review-and-undo-rule-changes).
- **Check an address and select rules:** see whether a site is allowed and by which rule, and remove several rules in one change. See [Check an address](user-guide.md#check-an-address).
- **Settings without server access:** change the update server, sign-in protection and privacy in the console. See [Sign-in protection and privacy](administration.md#sign-in-protection-and-privacy).
- **Sign-ins:** see who signed in, when, from which address and with which browser.
- **House style:** use your own name, logo and accent colour. See [Use your own house style](administration.md#use-your-own-house-style).
- **Search and workspace:** find pages, settings and rules with Ctrl+K. A docked log window keeps its place between pages.
- **Safer filter rules:** rules that match every destination are refused, and regular expressions no longer change on import, edit or export. See [How filter rules work](user-guide.md#how-filter-rules-work).
- **Your own certificate:** replace the management certificate with one checked command. See [Replace and renew your own certificate](management-https.md#replace-and-renew-your-own-certificate).
- **Protected clusters (experimental):** manage rules on B while A is off, faster failover, a VIP that moves when Pacemaker stops after a failure, and recovery from an expired internal certificate. See [Manage filter rules on B while A is off](high-availability.md#manage-filter-rules-on-b-while-a-is-off).

## Added in v1.4.3

- **TLS 1.3 for management and HA:** the console and the internal HA endpoint accept only TLS 1.3, so OpenSSL 3.5 and later negotiate hybrid post-quantum key exchange. Set `MANAGER_TLS_MIN_VERSION=1.2` if an older reverse proxy or monitoring system still needs TLS 1.2. See [TLS 1.3 and post-quantum key exchange](management-https.md#tls-13-and-post-quantum-key-exchange).
- **Update notice:** system administrators see when a newer release is available. Nothing is installed automatically. See [Update notice](administration.md#update-notice).
- **Automatic VIP return (optional):** on a protected cluster, A can take the VIP back by itself after a stable period, with protection against moving back and forth. See [automatic return](high-availability.md#return-the-vip-automatically).
- **No standby notice:** Settings and the Overview page show when protection holds but no failover is possible, for example while the other node is off.
- **More reliable protected clusters and policy changes:** a briefly paused node no longer loses the VIP, unattended updates no longer restart cluster services, and every step of a policy publication can be recovered after a crash, a full disk or power loss.

## Added in v1.4.2

- **Guided standby replacement:** an OS administrator replaces node B of a protected Proxmox cluster with checked steps on A and the new B. Fencing moves to the new VM, the Corosync key is rotated and the retired B cannot rejoin. Rehearsed on Proxmox with a fresh VM; see the [verification report](verification.md).
- **Return the VIP to A:** after a failover, one checked command moves the VIP back to A once the cluster is fully protected and A is healthy.
- **Cluster panel:** the Overview page of managed HA nodes shows both nodes, the VIP, the last policy exchange and failover protection.
- **A console that works like a workspace:** move dialogs by their title bar or the keyboard, and dock the log window below the page on wide screens.
- **Clearer installer and log searches:** numbered installer phases with live release-check progress, and log searches that also find older matches.

## Added in v1.4.1

- **Direct management HTTPS on a chosen address:** a fresh installation can serve the console over HTTPS on a selected server IPv4 address. A local CA certificate includes that address. The listener starts only when UFW is active with a restrictive incoming policy.
- **Restart the installation review:** discard a fresh-install or upgrade plan and start the wizard again with the settings detected on the host.

## Added in v1.4.0

- **Safer HA administration:** revoking pairing requires the administrator password again and a fresh authenticator code when 2FA is enabled. Protection status checks more strictly whether the cluster evidence is trustworthy.
- **Protected HA preparation:** system administrators can save and review a Proxmox plan and prepare the packages on each node in Settings. The OS administrator handles witness enrollment, fencing and activation.
- **Migration and recovery:** validate transport before moving the VIP and roll back an application release while the peer serves traffic. See the [verification report](verification.md) for the Proxmox test results.
- **Management HTTPS:** the fresh-install wizard suggests a local CA. System administrators can enable HTTPS and renew certificates from Settings. See [Management HTTPS](management-https.md).
- **Policy recovery and diagnostics:** ProxyPermit checks the recovery copies before Tinyproxy starts. The console shows when local recovery pauses policy synchronization and when Corosync is waiting for both proxy nodes before forming quorum.

Protected Corosync/Pacemaker setup remains experimental in
[v1.4.4](https://github.com/Dantdmnl/ProxyPermit/releases/tag/v1.4.4). Use a
recoverable test deployment for protected cluster provisioning and migration.

## HA with protection against unsafe takeover

**What you gain:** the other node takes over traffic only when it is safe to do
so. Setup guidance helps identify missing components and required permissions.

An independent **witness** helps decide which node may continue. Together with
the nodes, it enables a majority decision: **quorum**. **Fencing** can
power off an unreachable or frozen node before the other node receives the VIP.
This requires suitable infrastructure and limited access rights on the chosen
platform.

- [x] Provide an experimental cluster integration with quorum, a secure witness connection and fencing for configuration by the OS administrator.
- [x] Show protection status that stops reporting healthy when its evidence becomes stale.
- [x] Check prerequisites before activation and support maintenance one node at a time on a preconfigured cluster.
- [x] Prepare and download a validated, secret-free Proxmox plan for an existing managed HA pair from Settings.
- [x] Explain required access in Settings and let the second node check the same plan and fingerprint before OS preparation.
- [x] Save a reviewed Proxmox plan and prepare the fixed local cluster packages from Settings with reauthentication.
- [x] Verify the local node or witness before staging the plan, and preserve the staged plan once dependency preparation starts.
- [x] Inspect interrupted Proxmox activation and allow an explicit retry only while the reviewed VIP resource is still stopped.
- [x] Resume an interrupted migration reservation with fresh standby evidence and preserve existing reservation files if they differ.
- [x] Verify enrolled witness certificates and authenticated peer power observations, and compare the prepared transport fingerprints before moving the VIP.
- [x] Migrate an existing Keepalived pair to protected HA in a Proxmox lab and verify recovery from an interruption and a temporary witness outage.
- [x] Verify that a protected Proxmox pair retains exclusive VIP ownership and recovers after abrupt power loss of the active VM.
- [x] Explain creation and joining for ordinary HA in Settings and show the expiring migration phase on protected nodes.
- [x] Verify protected release rollback and automatic fencing of a partitioned VIP owner on Proxmox.
- [x] Verify that a network split without access to the witness removes the VIP from both nodes and recovers to a single owner.
- [x] Provide guarded local retirement and uninstall commands for a node already detached through OS cluster administration.
- [x] Verify a standby returning after several minutes offline and a separate policy catch-up after the standby misses a publication.
- [x] Document the provisioning boundary for vSphere, libvirt and physical servers and reject unsafe VMware TLS and IPMI fencing evidence.
- [x] Show role-specific guidance for creating A or joining B, and display fresh migration identifiers for comparison in Settings.
- [x] Keep detached retirement resumable after an interruption and make repeated completion safe.
- [x] Guide protected setup and enrollment in Settings for Proxmox. Show the witness, network access, permissions and local preparation checks. The OS administrator completes enrollment and activation.
- [x] Show the next local setup step for Proxmox and explain the available options for other platforms before showing platform-specific fields.
- [x] Guide controlled migration of an existing Proxmox HA pair and recovery from an interrupted migration. Verify both paths in the migration lab.
- [x] Verify that ProxyPermit recognizes an OS-managed KVM/libvirt cluster and that it fences a frozen VM before moving the VIP.
- [x] Verify single VIP ownership after delayed standby startup, fencing and rejoin on libvirt. Repeat the cold-start wait with the native quorum settings.
- [x] Verify local Proxmox fencing-token and witness-client certificate expiry in isolated checks on a live standby.
- [x] Verify local retirement and console uninstall on a detached protected Proxmox node while the peer serves the VIP and direct SSH remains available.
- [x] Verify controlled VIP recovery when retained monitor failures exclude both nodes. See the [Proxmox trial](verification.md#vip-recovery-and-detached-node-removal-on-proxmox).
- [x] Verify on Proxmox that a permanently replaced standby restores quorum, synchronizes policy and takes over the VIP, while the retired member can no longer join the cluster or fence either node. See the [replacement trial](verification.md#permanent-standby-replacement-on-proxmox).
- [x] Keep the cluster identity when the standby VM changes and guard quorum recovery and fencing retargeting on node A with `cluster_replace`.
- [x] Transfer the cluster files to the replacement B with a one-hour bundle without the cluster key, and let B join only when release, policy, time, packages and fencing of A are proven.
- [x] Rotate the cluster key and finish the replacement with guarded steps, so the retired B can never rejoin.
- [x] Rehearse the complete guided replacement on Proxmox with a fresh VM.
- [x] Guide a permanent standby replacement step by step, refusing each step until the previous one is proven: the retired VM is off, its credentials are revoked, clocks agree, fencing reaches only the peer, and the cluster identity and witness certificate are carried over.
- [x] Create the policy pull timer when node B is installed from the command line, and name a clock difference when a pairing code is rejected.
- [x] Return the VIP to A after recovery only through an explicit, checked action (`scripts.deploy.cluster_vip`).
- [ ] Support additional virtualization platforms and physical hosts, documenting each platform's capabilities and limitations.
- [x] Extend cluster recovery checks for power loss, network partitions and nodes returning after a long absence. See the [lab tests](verification.md#partitions-power-loss-and-a-long-absence-on-the-protected-proxmox-pair).
- [x] Show in the console when cluster protection holds but no standby is available, for example while the peer is off. See [failover protection](high-availability.md#understand-failover-protection).
- [x] Let a node running alone recover after it briefly loses the witness, as an option. By default the VIP stays down until the other node returns or an administrator runs `recover-quorum` on A. See [automatic recovery](high-availability.md#recover-a-node-running-alone-automatically).
- [x] Shorten failover after a power loss: a protected node now starts Keepalived without the wait of about 3.4 seconds for another master. A shorter quorum device timeout saves another 3 to 5 seconds but was rejected, because a node running alone then loses quorum sooner. See the [measurements](verification.md#shorter-vip-start-on-the-protected-proxmox-pair).
- [x] Diagnose the cause of intermittent VIP monitor timeouts: the 1-vCPU lab guests paused for 15 to 38 seconds under host contention. A stalled health probe now gets one more attempt, and new clusters allow the monitor 20 seconds. See the [diagnosis](verification.md#vip-monitor-timeouts-traced-to-paused-guests).
- [x] Keep the VIP movable after unattended updates: warn before fencing credentials expire, let a single VIP failure expire and keep needrestart from restarting cluster services. See the [lab incident](verification.md#vip-unavailable-after-automatic-updates-on-a-protected-proxmox-pair).

B remains read-only for shared proxy policy after traffic takeover, except for
[filter rules while A is confirmed off](high-availability.md#manage-filter-rules-on-b-while-a-is-off). A witness
should not depend on the same point of failure as the proxy nodes. See the
[HA guide](high-availability.md) for prerequisites and the
[acceptance checks](verification.md#protected-ha-acceptance-checks-for-v140) for
the evidence required for wider use.

## Faster, clearer logs

**What you gain:** investigate problems quickly, without long waits or having
to read the same messages repeatedly.

- [x] Open the log window faster with smaller pages and a bounded scan of recent records.
- [x] Pause live refresh while an administrator reads older entries, and refresh again at the top.
- [x] Refresh a short, overlapping window of live entries between full reads, with fallback when a partial update is incomplete.
- [x] Scope partial updates to the same node and signed-in user, and skip unchanged audit archives outside the requested time range.
- [x] Count only matching records toward the scan limit when searching, including audit and Tinyproxy archives, and let the journal match message text where systemd supports it.
- [x] Filter journal records by level at the source as well, without losing the level of warnings and errors that the console embeds in ordinary journal messages.
- [x] Group repeated certificate-trust messages per minute with a count and a short explanation. Raw records remain available for investigation.
- [x] Give recognized certificate validity, certificate rejection and negotiation failures their own labels and preserve the individual records.
- [x] Show when results were last fetched, flag potentially stale logs after a failed refresh or lost connection, and resume live refresh after reconnecting.

Role checks, redaction and retention limits remain in place: defaults are 30 days
for management/audit logs and 7 days for Tinyproxy/traffic logs. Certificate
verification will not be disabled to reduce messages. See [Logging](logging.md)
for the current capabilities.

## HTTPS management by default

**What you gain:** a secure management address on new installations and
certificate administration without needing the terminal for every operation.

- [x] Offer HTTPS with a certificate authority (CA) for each node, including controlled activation, expiry warnings, renewal and recovery.
- [x] Let system administrators perform these certificate operations through the web interface, with password confirmation and optional 2FA.
- [x] Suggest HTTPS with a local CA in the interactive wizard for new installations.
- [x] Review the default for unattended installations and guide existing HTTP installations through migration. Unattended installations keep HTTP on loopback, which the plan now states, and upgrades of an HTTP console point to the HTTPS migration.
- [x] Offer a local CA or an administrator-provided PEM certificate at installation and verify both in Ubuntu VMware guests.
- [x] Serve the console directly over HTTPS on a selected server IPv4 address at installation, only with an active, restrictive UFW policy.
- [x] Verify that a Keepalived pair retains its HTTPS configuration during an upgrade and when rolling back the standby. See the [VMware trial](verification.md#upgrade-and-rollback-on-a-keepalived-pair-with-https).
- [x] Automate renewal for externally issued certificates: an ACME client or PKI tool renews, and one checked command installs the result in the console. See [Replace and renew your own certificate](management-https.md#replace-and-renew-your-own-certificate).
- [x] Use host-only HSTS by default when it is enabled, reject invalid policy values and document how to clear a host policy over trusted HTTPS.
- [x] Verify cookies and redirects with additional reverse-proxy deployments: nginx, Caddy, HAProxy and Apache. See [Behind a reverse proxy](management-https.md#behind-a-reverse-proxy).
- [x] Verify that management HTTPS survives upgrade, rollback and recovery on standalone nodes. See the [Proxmox trial](verification.md#management-https-through-upgrade-renewal-and-rollback-on-a-standalone-node).
- [x] Verify the same on protected HA pairs, as already verified for Keepalived pairs. See the [protected trial](verification.md#management-https-through-protected-upgrades-and-rollback-on-proxmox).

A locally issued certificate must first be trusted on the computers used to
access the management interface. See [Management HTTPS](management-https.md).

## Post-quantum readiness

**What you gain:** management and HA traffic that is recorded today cannot be
decrypted later by a quantum computer, as soon as the operating system supports
hybrid post-quantum key exchange.

- [x] Keep the parts that a quantum computer does not meaningfully weaken: Corosync with aes256 and sha256, policy synchronization signed with HMAC-SHA256, Werkzeug password hashes and TOTP codes.
- [x] Require TLS 1.3 for the management console and HA replication, so OpenSSL can negotiate hybrid ML-KEM key exchange. Check that HA peers on mixed versions keep working during a rolling upgrade.
- [x] Use TLS 1.3 and an explicit group order (`X25519MLKEM768:X25519:prime256v1`) in the nginx examples.
- [x] Document which supported Debian and Ubuntu versions offer OpenSSL 3.5 or later, and add a check with `openssl s_client -groups X25519MLKEM768` to the verification report.
- [x] Generate HA certificates with the same key type and size in the HA setup and during certificate renewal.
- [ ] Offer hybrid key exchange on the console with Granian, as soon as its TLS library supports ML-KEM. Gunicorn already does with OpenSSL 3.5.

Only the TLS key exchange is exposed to "harvest now, decrypt later". OpenSSL
3.5 and later prefer hybrid X25519MLKEM768 by default, but only over TLS 1.3.
Debian 13 and Ubuntu 26.04 LTS ship OpenSSL 3.5; Debian 12, Ubuntu 22.04 and
Ubuntu 24.04 ship OpenSSL 3.0, which keeps classic key exchange even over
TLS 1.3. Certificates and their signatures remain classic for now. See
[TLS 1.3 and post-quantum key exchange](management-https.md#tls-13-and-post-quantum-key-exchange).

## Reliable policy changes and credential renewal

**What you gain:** filter rules and shared settings reach the other node
reliably. Key and certificate changes have a clear outcome, even when the
connection drops during an operation.

- [x] Support automatic policy synchronization and optional filter reload that preserves existing connections.
- [x] Renew peer keys and internal HA certificates through a controlled process, then remove trust in the previous keys or certificates.
- [x] Further secure revocation and re-pairing, including protection against invitation reuse.
- [x] Extend recovery checks for policy writes: crashes at every file operation, full disks, simultaneous changes and power loss during a write. See the [verification](verification.md#policy-publication-under-crashes-full-disks-simultaneous-writers-and-power-loss).
- [x] Interrupt a policy transfer between the protected lab nodes, including a power loss of B. See the [verification](verification.md#expired-internal-ha-certificate-and-interrupted-policy-transfers).
- [x] Warn 30 days before the internal HA certificate expires and [replace an expired one](administration.md#replace-an-expired-internal-certificate) without pairing again.
- [x] Clearly record who performed each administrative operation and whether it completed or requires recovery. Queued HTTPS, cluster preparation and HA setup jobs now get an [outcome record](logging.md#administrative-background-operations) attributed to their requester.
- [x] Enable filter reload for new installations, now that the reliability checks are complete. It takes effect once the administrator chooses `LogLevel Notice`; see [filter reload](administration.md#optional-filter-reload).

Existing connections stay open during reload. New filter rules therefore do
not close existing tunnels retroactively. See [Filter reload](administration.md#optional-filter-reload).

## Clearer management through the shared address

**What you gain:** after an HA takeover, know which node you are managing and
why you may need to sign in again.

- [x] Show A or B and an optional public label on the managed HA sign-in screen.
- [x] Show the fixed node identity alongside local VIP status in Settings.
- [x] Ask for a fresh sign-in when a node change is detected while signing in.
- [x] Explain a detected node change from an open management page and keep unsaved input visible until the administrator reopens the console.
- [x] Verify local accounts, optional 2FA and an open form in the mobile browser during a controlled VIP handoff.

Accounts and sessions are currently local. Traffic takeover does not
automatically make an account available on the other node.

### Managing policy when only the VIP is reachable

Some management networks allow access only to the VIP. B can keep serving traffic
after A recovers, while A manages the rules again. An administrator who then
reaches B through the VIP cannot add a rule until the VIP returns to A. Turn on
automatic return and prepare both nodes for this; see
[managing the cluster through the VIP](high-availability.md#manage-the-cluster-when-only-the-vip-is-reachable).

- [x] Make A the preferred node for management after recovery. Design automatic return of the VIP to A after a stable health window with confirmed quorum, fencing and current policy. Test that a node repeatedly dropping offline does not move the VIP back and forth. See [automatic return](high-availability.md#return-the-vip-automatically).
- [x] Let node B manage the filter rules while A is confirmed off, with one recorded writer at a time and a controlled return to A. See [managing filter rules on B](high-availability.md#manage-filter-rules-on-b-while-a-is-off).
- [x] Test this takeover on the protected Proxmox pair: a power loss of A, the return, a conflict and a second failure during the return. See the [trial](verification.md#managing-filter-rules-on-b-while-a-is-off).
- [x] Test from a management network that allows only the VIP: adding a rule after the takeover and after A returns, with local sign-in, role checks, audit attribution and protection against duplicate publication. See the [trial](verification.md#managing-the-cluster-through-the-vip-only).

How editing rules on B works:

1. **One writer, recorded by the cluster.** Pacemaker's replicated configuration
   records which node may write. Only a partition with quorum can change this, so
   both nodes see the same answer.
2. **An administrator takes over explicitly.** On B, a system administrator
   chooses to manage the rules there temporarily. This is never automatic: B may
   not have received the last change made on A.
3. **B needs proof that A cannot write.** B must have quorum and hold the VIP, and
   the hypervisor must confirm that A is off or was restarted by fencing since it
   left the cluster. An unreachable A is not proof.
4. **A waits after every start.** On a protected cluster, A stays read only after
   booting until the cluster confirms that A is the writer. It therefore cannot
   accept a change before it knows about the changes on B.
5. **Rules only.** B can change filter rules. Tinyproxy settings, accounts and
   HA settings keep their current owner.
6. **Return without silent loss.** When A is back, B offers its rules together with
   the version they were based on. A accepts them only if it has not published
   anything newer, and only then becomes the writer again. Otherwise an
   administrator compares both versions and chooses.

Pacemaker combines location preferences with the score for keeping a resource
on its current node. With the current settings, keeping the VIP on a healthy B
outweighs A’s location preference. Returning the VIP and handing over policy
write authority are distinct operations. [Pacemaker placement](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/constraints.html) · [Fencing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/fencing.html)

## A console that works like a workspace

**What you gain:** manage nodes, rules and logs side by side, in a web console
that feels like a hypervisor's management interface, on large screens and
small ones alike.

- [x] Move dialogs by their title bar on wide screens. They stay within the browser window, reopen centered and return to the center on a double-click. On narrow screens they stay fixed.
- [x] Resize the floating log window and remember its size per browser.
- [x] Dock the log window below the page, so you can follow logs while changing rules or settings. The panel keeps its height and stays open across pages in the same tab.
- [x] Show one cluster overview with both nodes, the VIP owner, protection status and policy synchronization on the Overview page, with a link to the HA settings for system administrators.
- [x] Move windows with Alt+Shift+arrow keys, recenter them with Alt+Shift+Home and change the docked log panel's height with the arrow keys on its upper edge.
- [x] Resize the floating log window from the keyboard with a resize button next to the dock button.
- [x] Find pages, settings and actions with Ctrl+K, and search the filter rules from any page.
- [x] Show recent changes next to the rules, and filter the rules by kind with the counters above the list.
- [x] [Review what changed in the rules and return to an earlier version](user-guide.md#review-and-undo-rule-changes).
- [x] Set [your own name, accent colour and logo](administration.md#use-your-own-house-style) for the console and its sign-in page.
- [x] Mark functions that are not available yet as planned, and explain what to use in the meantime.

Windows remain dialogs with the existing confirmation for unsaved input; moving
them does not change what a role may do.

## Backup and restore of a complete node

**What you gain:** download one file with everything you configured, and put it
back after a mistake or on a new server.

- [x] **One file:** filter rules, the proxy configuration, portable server settings, the house style and accounts with their roles, with the version that made it.
- [x] **Secrets only when encrypted:** password hashes, 2FA secrets and proxy passwords are included only in a backup protected with a passphrase.
- [x] **Review before restoring:** see what would change, choose the parts, and confirm with your password. If applying fails, the node returns to its previous state.
- [x] **Safe on another server:** the listener address, certificates, anti-lockout profile and HA pairing belong to the machine and are not in the file.
- [x] **Your choice of parts:** leave out the filter rules, for example, to copy only the settings.
- [x] **Server settings in the console:** change and restore the update server, [sign-in protection and privacy](administration.md#sign-in-protection-and-privacy).
- [ ] **Other server settings:** change retention periods and the other settings from `.env` in the console as well. For now the console shows the lines to set.
- [ ] **Scheduled backups:** make an encrypted backup regularly and store it outside the node.

See [back up and restore from the console](administration.md#back-up-and-restore-from-the-console).

## Subscribed filter lists

**What you gain:** like a DNS filter such as AdGuard Home or Pi-hole, you
subscribe to one or more allow or block lists by URL, with a refresh interval.
ProxyPermit converts them into Tinyproxy rules, keeps your own rules separate,
and lets you exclude domains from every list. An imported entry is never added
to the rules unchecked.

Nothing has been built yet. This section records the research and the
proposed design.

### What Tinyproxy allows

- Tinyproxy has one filter mode per node. With `FilterDefaultDeny Yes` the
  rules form an allowlist, otherwise a blocklist. A subscription therefore
  follows the node's mode: allow sources in allowlist mode, block sources in
  blocklist mode. A source of the other kind is shown but not applied.
- For each request, Tinyproxy compares the host with the compiled rules one
  after another, and the first match decides. There is no index, no negation and
  no exception syntax, so excluding a domain must happen while ProxyPermit
  generates the rules. Tinyproxy itself cannot do it. [filter.c](https://github.com/tinyproxy/tinyproxy/blob/master/src/filter.c)
- The filter file is read in lines of at most 512 bytes. A longer line is
  split, which produces broken rules. When a reload finds an invalid list,
  Tinyproxy keeps the previous one.

### Measurements

Tinyproxy 1.11.3 in WSL (Ubuntu, 16 cores) was measured in allowlist mode with
a host that matches no rule, so every rule is checked. Each figure is one run,
of 200 consecutive requests, and is indicative only.

| Domains | Rule layout | Extra time per request | Memory (RSS) | Start time |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | one per line | ≈ 0.5 ms | 13 MB | 0.05 s |
| 10,000 | one per line | ≈ 6 ms | 105 MB | 0.2 s |
| 50,000 | one per line | ≈ 32 ms | 516 MB | 0.9 s |
| 100,000 | one per line | ≈ 56 ms | 1,029 MB | 1.4 s |
| 10,000 | grouped, ≤ 500 bytes per line | < 1 ms | 63 MB | 0.1 s |
| 50,000 | grouped, ≤ 500 bytes per line | ≈ 1 ms | 304 MB | 0.4 s |
| 100,000 | grouped, ≤ 500 bytes per line | ≈ 3 ms | 603 MB | 0.6 s |

Grouping domains into alternations such as `(^|\.)(a\.com|b\.net)$` makes
matching fast, but memory still grows by about 6 KB per domain. Popular
blocklists contain tens of thousands to several hundred thousand domains. For
example, StevenBlack's unified hosts file has about 140,000 to 170,000 entries,
and HaGeZi Light to Pro range from about 40,000 to more than 300,000.
With Tinyproxy, ProxyPermit should therefore enforce a limit and say plainly
that a DNS filter in front of the proxy, or the Squid engine described below,
is the better fit for very large lists.

### Proposed design

- [ ] **Sources:** each source has a name, an HTTPS URL, a kind (allow or block),
  a refresh interval and an on/off switch. The default interval is 24 hours and
  the minimum is 1 hour; AdGuard Home checks every hour by default. Requests
  use conditional HTTP (`ETag`, `If-Modified-Since`), a time limit, a size limit
  and a limited number of HTTPS redirects. Each source records when it was last
  checked and last changed, its status, error and SHA-256, and its number of
  accepted and skipped lines.
- [ ] **Formats:** plain domain lists, hosts files (`0.0.0.0 domain`,
  `127.0.0.1 domain`) and the domain-only part of Adblock syntax (`||domain^`),
  with `@@||domain^` as an exception within the same list. Anything else is
  skipped and counted: cosmetic rules, paths, modifiers and regular
  expressions. Imported text never becomes a regular expression. Every domain
  is validated, converted to lowercase and punycode, escaped, de-duplicated and
  dropped when a parent domain already covers it.
- [ ] **Own rules stay separate:** manual rules and imported entries are
  generated into separate parts of the filter file. A list never changes or
  removes manual rules, and removing a source removes only its own entries.
- [ ] **Exclusions always win:** an exclusion applies to the domain and its
  subdomains and removes them from every source before rules are generated.
  Tinyproxy has no exception syntax, so if a list contains `example.com` and
  you exclude `cdn.example.com`, the administrator must choose between keeping
  `example.com`, which leaves the exclusion ineffective, and dropping the
  parent domain. ProxyPermit shows that choice instead of resolving it
  silently. As with Pi-hole, an exclusion beats any imported entry.
- [ ] **Change guard and review:** a refresh first produces a candidate with a
  difference from the active list. A failed download, an empty result, a
  result above the limit or an unusually large change, such as more than 25%,
  keeps the last good version and raises a warning. Allow sources need review
  by default, because a compromised allowlist opens access. Block sources may
  be applied automatically within the change guard. Activation uses the
  existing validation, draft, activation and rollback steps.
- [ ] **Limits with Tinyproxy:** the default limit is about 20,000 imported domains per node.
  An adjustable hard limit sits around 50,000, together with a memory estimate
  in the console. Above the limit nothing is applied.
- [ ] **Clarity:** the console shows the status of each source, a preview of
  the changes, and a domain lookup that shows which source or rule allows or
  blocks a domain. Every refresh, review and exclusion is recorded in the audit
  log with the administrator, counts and hash.
- [ ] **HA:** in a paired cluster only A fetches the lists. The generated
  result travels with the shared policy, and B never fetches anything itself,
  so both nodes enforce the same content. A standalone node fetches its own
  lists. A node without direct internet access can use a configured
  outbound proxy.

### Squid as an optional engine

Squid 7.7 was measured on the same machine with a domain list
(`acl … dstdomain "/path/list"`), which Squid stores as a search tree.

| Domains | Extra time per request | Memory (RSS) | Start time | Reconfiguration |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | not measurable | 26 MB | 0.08 s | 0.08 s |
| 10,000 | not measurable | 27 MB | 0.1 s | 0.2 s |
| 100,000 | not measurable | 35 MB | 0.9 s | 1.6 s |
| 300,000 | not measurable | 54 MB | 2.9 s | 5.5 s |

The reconfiguration column is the time until a new request was answered
after `squid -k reconfigure`.

Squid also evaluates allow and deny rules in a fixed order. An exclusion can
therefore precede a blocklist (`http_access allow excluded`, then
`http_access deny listed`), and excluding `cdn.example.com` keeps working
while `example.com` stays blocked. It does not need the choice that
Tinyproxy requires.

Squid is much larger than Tinyproxy. A 2023 audit reported 55 vulnerabilities,
many of which remained open at the time. The project says the high-impact
issues were fixed by 6.8. In 2026 there were more advisories for 7.x, fixed in
7.5 to 7.7, mostly in features that a filtering proxy does not need, such as
ICP and cache digests. Tinyproxy has also had serious bugs, such as
CVE-2023-49606 in 1.11.1. If ProxyPermit adds a Squid engine, it should
disable caching, ICP, HTCP and cache digests, and depend on the security
updates of the distribution.

- [ ] **Decide on an engine choice:** keep Tinyproxy as the default and
  investigate Squid as an optional engine for nodes that need large lists.
  This affects the configuration, the conversion of existing regex rules
  (Squid has `dstdom_regex`, which checks every rule in turn just as Tinyproxy
  does), logging, installation, rollback, HA policy synchronization and the
  verification on the Proxmox lab. Existing installations are not switched
  automatically.

Open questions before implementation: which role manages sources and which
manages exclusions, whether URL filtering (`FilterURLs`) is supported, and
whether a subscription should be able to switch the node's mode.
[AdGuard Home filters](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules) · [Adblock syntax](https://adguard-dns.io/kb/general/dns-filtering-syntax/) · [Pi-hole lists and priority](https://docs.pi-hole.net/database/domain-database/) · [Pi-hole allowlist and denylist](https://docs.pi-hole.net/guides/misc/allowlist-denylist/) · [Tinyproxy parsing large configurations](https://sabotage-linux.neocities.org/blog/7) · [Squid audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits) · [Squid advisories 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)

## Topics for later investigation

These are design topics; the eventual implementation has not been decided.

- [ ] **Optional account replication:** manage users across nodes, with explicit choices for existing usernames and preservation of local recovery accounts. Passwords and 2FA settings must not be silently overwritten.
- [x] **Update notice:** system administrators see when a newer release is available, from a configurable release source so a fork or a successor maintainer can point installations at its own releases. The daily check can be turned off for offline networks and never installs anything by itself.
- [x] **Guided updates:** install a release signed by the maintainer [from the console](administration.md#update-from-the-console), after an explicit administrator action. Protected clusters keep their rolling maintenance workflow.
- [ ] **Post-quantum certificates (ML-DSA):** switch management and HA certificates once browsers, OpenSSL and the supported distributions support them broadly.
- [ ] **Additional message signing:** assess whether it demonstrably strengthens the existing secure synchronization and what it means for key management and recovery.

## Discuss or contribute

Report a reproducible problem or discuss a proposal through
[GitHub issues](https://github.com/Dantdmnl/ProxyPermit/issues). Describe what you
are trying to do, your version and whether you use standalone or HA deployment.
Do not share passwords, pairing codes, keys or unredacted private logs.
