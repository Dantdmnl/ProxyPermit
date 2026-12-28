# Roadmap

[Nederlands](../nl/vervolgwerk.md) · [Documentation](README.md)

What is coming, and what will it do for you? This page looks ahead. The
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) list what is already in
each version, and the [verification report](verification.md) shows what has been tested.

Updated on 28 December 2026, with **v1.4.4** as the starting point. There are no promised
dates, and the order can change.

## At a glance

| Topic | Status |
| --- | --- |
| [Notifications by email and chat](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Sign in with a company account or RADIUS](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Monitoring with Prometheus](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Send audit records to another system](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Clearer settings with recommended steps](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Protected HA](#protected-ha) | Experimental |
| [Scheduled backups](#backups-and-settings) | Built, planned for 1.5 |
| [Retention periods in the console](#backups-and-settings) | Built, planned for 1.5 |
| [Subscribe to filter lists](#subscribed-filter-lists) | Built, planned for 1.5 |
| [Send http:// to https://](#version-15-connect-to-your-organization) | Built, planned for 1.5 |
| [Synchronize accounts between nodes](#version-15-connect-to-your-organization) | Built, planned for 1.5 |

## Version 1.5: connect to your organization

**What you gain:** ProxyPermit fits in with the systems your organization already uses.

- **Notifications:** receive an email or a message in a chat channel when something needs
  attention, such as an expiring certificate or a proxy that stopped.
- **Company sign-in:** sign in with an account from an identity provider that supports
  OpenID Connect. Groups decide who gets which role.
- **RADIUS:** sign in through your own RADIUS server, with a second server as a backup.
- **Monitoring:** let Prometheus read the state of the proxy, certificates and HA.
- **From http:// to https://:** let the console send visitors who type an address without `https` to the secure
  address. This option is off by default.
- **Audit records elsewhere:** send the audit log to a central log server or SIEM.
- **One set of accounts for two nodes:** let node B [use the accounts of node A](high-availability.md#use-the-same-accounts-on-both-nodes).
- **Clearer settings:** [recommended steps](administration.md#find-your-way-in-settings) show what to do first, and
  every function is set up step by step.

All of this is built and can be tried in the
[test versions](https://github.com/Dantdmnl/ProxyPermit/releases). Before 1.5 becomes a stable version, we would like
someone to try:

- [ ] company sign-in with Microsoft Entra ID, and RADIUS with Microsoft NPS;
- [ ] notifications in Microsoft Teams, Slack or Discord;
- [x] the audit log in Graylog ([tested](verification.md#25-december-2026-the-audit-log-on-a-central-log-server));
- [ ] the audit log in Splunk or Microsoft Sentinel;
- [ ] the console on a physical phone or tablet.

Without such a test, the release notes say so for that part.

Local accounts always keep working, so you can still sign in when another system is down.

## Protected HA

**What you gain:** the other node takes over only when it is certain that the first one no
longer handles traffic.

[Protected HA](protected-ha.md) works in the Proxmox lab: takeover after a power loss or a
network failure, updates one node at a time, replacing a node, and changing rules on B while
A is off. It remains experimental until:

- [ ] more people have used it outside the lab;
- [ ] fencing has been tested on real VMware and physical servers ([simulated devices passed](verification.md#28-december-2026-fencing-for-vmware-and-physical-servers));
- [x] [one command](protected-ha.md#finish-with-one-command) guides the complete setup, including the witness. Built, planned for 1.5.

Ordinary HA with Keepalived is not experimental, but
[cannot prevent that both nodes are active](high-availability.md#understand-failover-protection)
when the network between them fails.

## Backups and settings

**What you gain:** fewer reasons to sign in on the server.

- [x] **Scheduled backups:** [make an encrypted backup regularly](administration.md#make-backups-automatically) and
  store it on another system. Built, planned for 1.5.
- [x] **Retention periods:** [choose in the console](administration.md#sign-in-protection-logs-and-privacy) how long logs
  stay. Built, planned for 1.5.

You can already [back up and restore a node](administration.md#back-up-and-restore-from-the-console)
yourself.

## Fitting into the company network

**What you gain:** ProxyPermit reports problems by itself and works with the systems
your organization already uses. Planned for version 1.5, in this order.

- [x] **Notifications:** [e-mail and webhook messages](administration.md#receive-notifications) about the proxy, HA, certificates, blocked sign-ins and new versions.
- [x] **Company sign-in:** [sign in through OpenID Connect](administration.md#sign-in-with-a-company-account), for example Microsoft Entra ID, with roles from the directory. A local recovery account stays available.
- [x] **RADIUS:** [sign in through a RADIUS server](administration.md#sign-in-through-radius) such as Microsoft NPS or FreeRADIUS, set up and tested in the console.
- [x] **Monitoring:** [read-only measurements](administration.md#monitor-with-prometheus) for Prometheus and similar systems.
- [x] **Filter lists:** [subscribe to lists of domains](filter-lists.md) that others keep up to date.
- [x] **From http:// to https://:** an [optional service](management-https.md#send-http-to-https) that only sends visitors to the secure address.
- [x] **Audit forwarding:** [send the audit log](logging.md#send-the-audit-log-to-a-log-server) to a central log server or SIEM.

## Subscribed filter lists

**What you gain:** subscribe to allow or block lists by URL, as in AdGuard Home or Pi-hole.
ProxyPermit refreshes them, keeps your own rules separate, and lets you exclude domains.

This is built and planned for 1.5. The [guide](filter-lists.md) explains how it works and what protects you against a bad
list. Tinyproxy handles about 20,000 domains well. For much larger lists, a second engine based on
[Squid](filter-lists.md#squid-as-an-optional-engine) is being considered.

## Topics for later investigation

These are ideas. It is not certain whether or how they will be built.

- **Post-quantum protection:** the console already uses
  [hybrid key exchange](management-https.md#tls-13-and-post-quantum-key-exchange) with
  OpenSSL 3.5. Granian and certificates follow when their software supports it widely.

## Discuss or contribute

Do you have a proposal or a problem? Open a
[GitHub issue](https://github.com/Dantdmnl/ProxyPermit/issues). Describe what you want to do,
your version, and whether you use one server or two. Leave out passwords, pairing codes,
keys and private logs.
