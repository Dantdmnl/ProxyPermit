# Architecture

[Nederlands](../nl/architecture.md) · [Documentation](README.md)

**For:** developers, and administrators who want to know how the parts fit together.

## The parts

| Part | Task |
| --- | --- |
| Tinyproxy | Handles the traffic of your devices and applies the filter rules |
| ProxyPermit console | A web application (Flask) for accounts, rules, settings and logs. It never handles proxy traffic. |
| systemd | Starts both, restarts them after a failure and runs the scheduled jobs |
| Helpers with root rights | Do the few things the console may not do itself, such as restarting Tinyproxy or installing an update. They accept only fixed actions. |

The console and the proxy each have their own address, port and access rules. If the console stops, the proxy keeps
working with its last rules.

## From draft to active

1. A **draft** is stored apart from the files that Tinyproxy uses.
2. **Publishing** checks the draft, makes a restore point and replaces the configuration and the filter rules together.
3. [Tinyproxy restarts](administration.md#open-connections-during-a-rule-change). If that fails, the previous files return.
4. After a power failure halfway, the last confirmed version is restored before Tinyproxy starts.

If two people change the same thing, the second one gets a message instead of overwriting the first.

Tinyproxy sees only the name and port of an HTTPS website. The page and its contents are encrypted. Which settings are
available depends on the installed version of Tinyproxy.

## Contact with other systems

These jobs start only after an administrator turns them on. Each runs as a separate service with the limited account of the
console, so a slow or absent server never holds up the console or the proxy.

| Job | How often | If the other server does not answer |
| --- | --- | --- |
| [Filter lists](filter-lists.md) | Looks every 10 minutes for a list that is due | The last approved rules stay active |
| [Notifications](administration.md#receive-notifications) | Every minute | Tries again |
| [Audit log to a log server](logging.md#send-the-audit-log-to-a-log-server) | Every minute | Records wait on this server and are sent later |
| [Automatic backups](administration.md#make-backups-automatically) | Looks every 5 minutes for a planned backup | The file stays on this server and is sent again each hour |

Prometheus works the other way around: it [fetches the measurements](administration.md#monitor-with-prometheus) from the
console.

## Two servers

Two tasks are kept apart: **who changes the rules** and **who handles the traffic**.

- Node A is the only one that changes shared rules. B fetches them over an encrypted connection and applies them itself.
  It accepts only the certificate it was paired with, and never an older version of the rules. An extra signature would come
  from the same server A, so it would not add protection.
- Keepalived decides which node has the shared address. That can be B, without B being allowed to change rules.

With only two nodes, neither can tell whether the other has failed or only the connection between them. That is why there
are two forms:

| | Ordinary HA | Protected HA (experimental) |
| --- | --- | --- |
| Moves the address after a failure | Keepalived | Keepalived, controlled by Pacemaker |
| Two active nodes at the same time | Possible when the network between them fails | Prevented by a third server and fencing |
| Rules when A is off | Read only on B | An administrator can take over on B |

See [High availability](high-availability.md) and [Protected HA](protected-ha.md).

**Other solutions that people ask about:** Proxmox HA can start a virtual machine on another host, but does not check whether
the proxy works. A load balancer such as HAProxy is useful only if one server cannot handle the traffic. Older installations
can still use the earlier synchronization, in which both nodes could change rules; new ones do not.

## Why Tinyproxy

Tinyproxy is small and does one thing. Its limit is large lists: it compares every request with every rule, and each rule uses memory.
Squid stores a list of domains as a search tree. We measured Squid 7.7 on the computer that also gave the
[numbers for Tinyproxy](filter-lists.md#how-large-can-a-list-be):

| Domains | Extra time per request | Memory | Start time | Time to load a new list |
| ---: | ---: | ---: | ---: | ---: |
| 10,000 | not measurable | 27 MB | 0.1 s | 0.2 s |
| 100,000 | not measurable | 35 MB | 0.9 s | 1.6 s |
| 300,000 | not measurable | 54 MB | 2.9 s | 5.5 s |

Squid can also make an exception inside a list. Against that, it is much larger: a
[study from 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits) found 55 vulnerabilities, and
[new ones followed in 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html), mostly in functions that a
filtering proxy does not need.

**Not decided:** Squid as an optional second engine for very large lists. Tinyproxy then stays the default. Such an engine would have to
switch off caching, ICP, HTCP and cache digests. It affects the configuration, regular expressions, logs, installation, rollback and the
synchronization between two nodes, so all of those need tests.

## Web server

The console runs on Gunicorn. Granian, written in Rust, is an optional alternative for the same application. Both support
HTTPS and a reverse proxy; see [Choose a web server](installation.md#choose-a-web-server). We have not compared
their speed.

To run the console during development, install `requirements/granian.txt` and use:

```bash
python -m app.runtime.server --backend granian
```

`APP_BIND` and `APP_WORKERS` set the address and number of processes, and `--check` only shows the command. If Granian listens
on a Unix socket, give the reverse proxy access through its group, with mode `0660`.

## The code

| Folder | Contents |
| --- | --- |
| `app/core` | Rules, configuration, accounts and file locking, independent of the web framework |
| `app/web` | The web application: pages, sign-in, audit log and the link to systemd |
| `app/runtime` | Chooses the web server |
| `scripts/deploy` | Installation, upgrades and the helpers with root rights |
| `tests` | Tests for Python, JavaScript and the browser |

[Project layout](layout.md) has the complete list, and [Maintain the project](maintenance.md) shows how to run the tests.
