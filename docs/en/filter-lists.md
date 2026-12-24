# Filter lists: research and design

[Nederlands](../nl/filterlijsten.md) · [Roadmap](planned-work.md#subscribed-filter-lists)

The idea: like AdGuard Home or Pi-hole, subscribe to allow or block lists by URL and
refresh them on a schedule. This page records the research and the proposed design.
**Nothing has been built yet.**

## What Tinyproxy allows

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

## Measurements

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

## Proposed design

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

## Open questions

Open questions before implementation: which role manages sources and which
manages exclusions, whether URL filtering (`FilterURLs`) is supported, and
whether a subscription should be able to switch the node's mode.

## Sources

- [AdGuard Home filters](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules)
- [Adblock syntax](https://adguard-dns.io/kb/general/dns-filtering-syntax/)
- [Pi-hole lists and priority](https://docs.pi-hole.net/database/domain-database/)
- [Pi-hole allowlist and denylist](https://docs.pi-hole.net/guides/misc/allowlist-denylist/)
- [Tinyproxy parsing large configurations](https://sabotage-linux.neocities.org/blog/7)
- [Squid audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits)
- [Squid advisories 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)
