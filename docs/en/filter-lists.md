# Filter lists

[Nederlands](../nl/filterlijsten.md) · [Using the console](user-guide.md)

**For:** administrators who want to use lists of domains that others keep up to date, as in AdGuard Home or Pi-hole.

You give ProxyPermit the address of a list. It downloads the list regularly, checks it and adds the domains to the
filter. Your own rules stay separate: a list never changes them, and they are not mixed in the console, in an export or
under **History**.

| I want to | Go to |
| --- | --- |
| Follow a list | [Add a list](#add-a-list) |
| Keep a website reachable that a list blocks | [Exclude a domain](#exclude-a-domain) |
| Know why a change is not active | [What protects you](#what-protects-you) |
| Undo a bad update of a list | [Return to an earlier version](#return-to-an-earlier-version) |
| Use a very large list | [How large can a list be?](#how-large-can-a-list-be) |

![Filter lists with their status, and the exclusions](../assets/en/filter-lists.png){ loading=lazy width="1360" height="1078" }

## Before you start

- **Match the filter mode.** Tinyproxy uses either a blocklist or an allowlist. A list that blocks works only with a
  blocklist, and a list that allows only with an allowlist. ProxyPermit shows a list of the other kind, but does not use it.
- **Use the filter type ERE without URL filtering**, the default of ProxyPermit. You see this under **Proxy configuration**.
- **The node needs access to the list** over HTTPS on port 443, and DNS.
- **Choose a source that you trust.** The maintainer decides what is blocked or, with an allowlist, what is open. Also read
  the terms of use of the list.

## Add a list

You need the role of system administrator.

1. Open **Filter lists** and choose **Add list**.
2. Enter a name and the address of the list. Use the address of the text file itself, not of the web page about it.
3. Choose whether the list blocks or allows, and how often it is refreshed.
4. Choose **Save**. ProxyPermit downloads the list and shows what it found.
5. Look at the domains and choose **Use this version**. Until then, nothing is active.

ProxyPermit reads three kinds of lists. It skips every line that it cannot use and shows how many.

- **Domains:** `ads.example.com`
- **Hosts file:** `0.0.0.0 ads.example.com`
- **Adblock:** `||ads.example.com^`, and `@@||good.example.com^` as an exception

Only domain names are used, never expressions, paths or other instructions from the list.

## What protects you

| What happens | What ProxyPermit does |
| --- | --- |
| The download fails, is empty, is a web page or is larger than 16 MB | The last good version stays active, and ProxyPermit tries again |
| More than 25 percent of a list changes (and more than 10 domains) | The new version waits until you have looked at it |
| A list that allows gets new domains | The new version waits, unless you chose **Use small changes without asking** |
| All lists together have more domains than the limit | Nothing changes |
| Tinyproxy does not start with the new rules | The previous rules return automatically |
| You have a saved draft of the configuration or rules | The lists wait until you publish or discard the draft |
| Someone tries to change the filter mode while lists are active | The change is refused, because every rule would get the opposite meaning |

With [notifications](administration.md#receive-notifications), you get a message when a version waits for you, when a list
could not be refreshed for a day or when the lists could not be applied.

New rules can restart Tinyproxy, which ends open connections. That is why lists are refreshed **between 1:00 and 5:00**, in
the time zone of the server. Choose **Options → Refresh automatically** to change this. A version that you accept yourself
is used immediately. With [filter reload](administration.md#optional-filter-reload), connections stay open.

## Exclude a domain

An exclusion keeps a domain and its subdomains out of every list. Enter the domain under **Exclusions** and choose
**Exclude**. Your own rules still apply to it.

A list can contain a wider domain than the one you exclude. Suppose a list blocks `example.com` and you exclude
`cdn.example.com`. Tinyproxy cannot make an exception inside a rule, so you choose:

- **Leave out `example.com` completely:** the exclusion works, and the rest of `example.com` can also be reached.
- **Keep `example.com`:** the exclusion does nothing.

Until you choose, the outcome with the least access applies.

**Which list has a domain?** Choose **Check an address** on the Overview page. It names the list or your own rule.

## Return to an earlier version

Choose **Return to previous version** next to the list. New versions then wait until you accept one, because they probably
contain the same mistake. To stop using a list, choose **Edit** and clear **Use this list**, or choose **Remove**. The domains
leave the filter immediately.

The audit log records every new version, decision and change of the settings.

## With two servers

Manage the lists on node A. Node B gets the same rules with the shared policy and downloads nothing itself. While B manages
the rules because A is off, the lists stay as they are.

## How large can a list be?

Every domain uses memory in Tinyproxy and makes each request a little slower. The standard limit is 20,000 domains for all
lists together. You can set it from 1,000 to 50,000 under **Options**. The filter file can be at most 1 MB, which can be
reached earlier with long names.

These measurements are from Tinyproxy 1.11.3 on a computer with 16 cores, with a website that matches no rule. ProxyPermit
uses grouped rules.

| Domains | Rule layout | Extra time per request | Memory (RSS) | Start time |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | one per line | ≈ 0.5 ms | 13 MB | 0.05 s |
| 10,000 | one per line | ≈ 6 ms | 105 MB | 0.2 s |
| 50,000 | one per line | ≈ 32 ms | 516 MB | 0.9 s |
| 100,000 | one per line | ≈ 56 ms | 1,029 MB | 1.4 s |
| 10,000 | grouped, ≤ 500 bytes per line | < 1 ms | 63 MB | 0.1 s |
| 50,000 | grouped, ≤ 500 bytes per line | ≈ 1 ms | 304 MB | 0.4 s |
| 100,000 | grouped, ≤ 500 bytes per line | ≈ 3 ms | 603 MB | 0.6 s |

Popular lists are often larger: on 28 December 2026, the list of StevenBlack had about 86,000 domains, and those of HaGeZi
ran from about 100,000 to more than 300,000. ProxyPermit leaves out subdomains that another rule already covers, so the
list of StevenBlack became about 47,000 rules and fits when you set the limit to 50,000. For a larger list, put a DNS filter
in front of the proxy.

## Squid as an optional engine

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

## Sources

- [AdGuard Home filters](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules)
- [Adblock syntax](https://adguard-dns.io/kb/general/dns-filtering-syntax/)
- [Pi-hole lists and priority](https://docs.pi-hole.net/database/domain-database/)
- [Pi-hole allowlist and denylist](https://docs.pi-hole.net/guides/misc/allowlist-denylist/)
- [Tinyproxy parsing large configurations](https://sabotage-linux.neocities.org/blog/7)
- [Squid audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits)
- [Squid advisories 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)
