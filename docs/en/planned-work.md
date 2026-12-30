# Roadmap

[Nederlands](../nl/vervolgwerk.md) · [Documentation](README.md)

What is coming, and what will it do for you? The
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) list what is already in
each version, and the [verification report](verification.md) shows what has been tested.

Updated on 30 December 2026, with **v1.5.0** as the latest stable version. There are no promised
dates, and the order can change.

| Topic | Status |
| --- | --- |
| [Tests with systems that we do not have](#tests-with-systems-that-we-do-not-have) | Your experience helps |
| [Protected HA](#protected-ha) | Works, still experimental |
| [Much larger filter lists](#much-larger-filter-lists) | Being considered |
| [Post-quantum protection](#post-quantum-protection) | Partly there, waiting for other software |

## Tests with systems that we do not have

[Version 1.5](https://github.com/Dantdmnl/ProxyPermit/releases) connects ProxyPermit to the systems your organization already uses.
We tested it with software that we could install ourselves. These parts have not been tested:

- [ ] [company sign-in](administration.md#sign-in-with-a-company-account) with Microsoft Entra ID, and [RADIUS](administration.md#sign-in-through-radius) with Microsoft NPS. Keycloak and FreeRADIUS have been tested;
- [ ] [notifications](administration.md#receive-notifications) in Microsoft Teams, Slack or Discord. Email has been tested;
- [ ] the [audit log](logging.md#send-the-audit-log-to-a-log-server) in Splunk or Microsoft Sentinel. [Graylog has been tested](verification.md#25-december-2026-the-audit-log-on-a-central-log-server);
- [ ] the console on a physical phone or tablet;
- [ ] the console by someone who uses a screen reader every day, such as NVDA or VoiceOver. [A trial with NVDA passed after corrections](verification.md#29-december-2026-the-console-with-a-screen-reader).

Do you use one of these? [Tell us](https://github.com/Dantdmnl/ProxyPermit/issues) what works and what does not.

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
