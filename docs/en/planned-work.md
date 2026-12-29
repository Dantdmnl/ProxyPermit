# Roadmap

[Nederlands](../nl/vervolgwerk.md) · [Documentation](README.md)

What is coming, and what will it do for you? The
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) list what is already in
each version, and the [verification report](verification.md) shows what has been tested.

Updated on 29 December 2026, with **v1.4.4** as the latest stable version. There are no promised
dates, and the order can change.

| Topic | Status |
| --- | --- |
| [Version 1.5: connect to your organization](#version-15-connect-to-your-organization) | Built. You can try it in a test version |
| [Protected HA](#protected-ha) | Works, still experimental |
| [Much larger filter lists](#much-larger-filter-lists) | Being considered |
| [Post-quantum protection](#post-quantum-protection) | Partly there, waiting for other software |

## Version 1.5: connect to your organization

**What you gain:** ProxyPermit fits in with the systems your organization already uses, and you need to sign in on the
server less often. Everything below is built.

**Sign in and accounts**

- [Company account](administration.md#sign-in-with-a-company-account): sign in through OpenID Connect, for example with
  Microsoft Entra ID. Groups decide who gets which role.
- [RADIUS](administration.md#sign-in-through-radius): sign in through your own server, with a second one as a backup.
- [The same accounts on two nodes](high-availability.md#use-the-same-accounts-on-both-nodes): node B uses those of node A.

Local accounts always keep working, so you can still sign in when another system is down.

**Know what happens**

- [Notifications](administration.md#receive-notifications): an email or chat message when something needs attention, such as
  an expiring certificate or a proxy that stopped. If you want, also a [weekly summary](administration.md#receive-a-weekly-summary).
- [Monitoring](administration.md#monitor-with-prometheus): let Prometheus read the state of the proxy, certificates and HA.
- [Audit log elsewhere](logging.md#send-the-audit-log-to-a-log-server): send it to a central log server or SIEM.

**Daily management**

- [Temporary rules](user-guide.md#let-a-rule-end-by-itself): allow a website for an hour, a week or until a date.
- [Rules with hours](user-guide.md#let-a-rule-work-only-at-certain-times): allow or block a website only on certain days and hours.
- [Switch rules off](user-guide.md#switch-a-rule-off-for-a-while): stop using a rule without losing it.
- [Blocked destinations](user-guide.md#see-what-was-blocked): see what the filter refused, and make a rule from there.
- [Unused rules](user-guide.md#find-rules-that-nobody-uses): find and remove the rules that nobody needs any more.
- [Import from other programs](user-guide.md#import-or-export-rules): convert the rules of Squid, a hosts file or an ad blocker.
- [Filter lists](filter-lists.md): subscribe to lists of domains that others keep up to date, also against malware and phishing.
- [Proxy settings in plain words](administration.md#change-the-proxy-configuration): see, change and remove them without the configuration file.
- [Automatic device setup](device-setup.md): browsers and devices fetch the address of the proxy themselves.
- [Access for scripts](scripts.md): Ansible, a ticket system or your own script reads and changes rules.
- [Automatic backups](administration.md#make-backups-automatically): encrypted, and stored on another system if you want.
- [Retention periods](administration.md#sign-in-protection-logs-and-privacy): choose in the console how long logs stay.
- [Clearer settings](administration.md#find-your-way-in-settings): recommended steps show what to do first.
- [From http:// to https://](management-https.md#send-http-to-https): send visitors to the secure address.

### Before 1.5 becomes stable

You can try all of this in the [test versions](https://github.com/Dantdmnl/ProxyPermit/releases). Some parts need a system
that we do not have. If you do, your experience helps:

- [ ] company sign-in with Microsoft Entra ID, and RADIUS with Microsoft NPS;
- [ ] notifications in Microsoft Teams, Slack or Discord;
- [ ] the audit log in Splunk or Microsoft Sentinel. [Graylog has been tested](verification.md#25-december-2026-the-audit-log-on-a-central-log-server);
- [ ] the console on a physical phone or tablet;
- [ ] the console by someone who uses a screen reader every day, such as NVDA or VoiceOver. [A trial with NVDA passed after corrections](verification.md#29-december-2026-the-console-with-a-screen-reader).

Without such a test, the release notes say so for that part.

## Protected HA

**What you gain:** the other node takes over only when it is certain that the first one no
longer handles traffic.

[Protected HA](protected-ha.md) works in the Proxmox lab: takeover after a power loss or a
network failure, updates one node at a time, replacing a node, and changing rules on B while
A is off. With 1.5, [one command](protected-ha.md#finish-with-one-command) guides the complete setup, including the witness.

It remains experimental until:

- [ ] more people have used it outside the lab;
- [ ] fencing has been tested on real VMware and physical servers. [Simulated devices passed](verification.md#28-december-2026-fencing-for-vmware-and-physical-servers).

Ordinary HA with Keepalived is not experimental, but
[cannot prevent that both nodes are active](high-availability.md#understand-failover-protection)
when the network between them fails.

## Ideas for later

It is not certain whether or how these will be built.

### Much larger filter lists

All lists together may have 150,000 domains, and then need [several hundred MB of memory](filter-lists.md#how-large-can-a-list-be).
A second engine based on [Squid](filter-lists.md#squid-as-an-optional-engine) could handle more with less memory.

### Post-quantum protection

The console already uses
[hybrid key exchange](management-https.md#tls-13-and-post-quantum-key-exchange) with
OpenSSL 3.5. Granian and certificates follow when their software supports it widely.

## Discuss or contribute

Do you have a proposal or a problem? Open a
[GitHub issue](https://github.com/Dantdmnl/ProxyPermit/issues). Describe what you want to do,
your version, and whether you use one server or two. Leave out passwords, pairing codes,
keys and private logs.
