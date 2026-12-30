<!-- The branded header uses intentional HTML for GitHub alignment and sizing. -->
<!-- markdownlint-disable MD033 MD041 -->
<p align="center">
  <img src="docs/assets/brand/logo.svg" width="88" height="88"
    alt="ProxyPermit logo">
</p>

<h1 align="center">ProxyPermit</h1>

<p align="center">A clear, secure web console for Tinyproxy.</p>

<p align="center">
  <a href="https://dantdmnl.github.io/ProxyPermit/en/">English docs</a> ·
  <a href="https://dantdmnl.github.io/ProxyPermit/nl/">
    Nederlandse documentatie</a> ·
  <a href="https://github.com/Dantdmnl/ProxyPermit/releases">Releases</a> ·
  <a href="https://github.com/Dantdmnl/ProxyPermit/issues">Report an issue</a> ·
  <a href="SECURITY.md">Security</a>
</p>
<!-- markdownlint-enable MD033 MD041 -->

ProxyPermit gives system administrators a web interface for managing Tinyproxy
on Linux. Control which clients may use the proxy, choose which destinations
they may reach, and review configuration changes before activating them.
Tinyproxy handles the proxy connections; ProxyPermit provides the management
console, accounts, audit trail and deployment tools.

Use it for a standalone proxy or a two-node setup with automatic policy
synchronization and a shared virtual IP. The interface and documentation are
available in **English and Dutch**, with light and dark themes.

![ProxyPermit management console](docs/assets/en/overview.png)

*Example installation with synthetic data. [See the console in
use](https://dantdmnl.github.io/ProxyPermit/en/user-guide/).*

## What you can do

- **Decide who goes where:** choose which networks may use the proxy and which
  destinations they may reach, with an allowlist or a blocklist. Import and export rules,
  subscribe to lists that others maintain, and check whether an address is allowed.
- **Change settings safely:** prepare a draft, see what changes, then activate it. If
  Tinyproxy does not accept it, the previous configuration returns.
- **See and undo changes:** the history shows who changed which rules, and brings back an
  earlier version.
- **Work with several people:** give each person their own account with the role monitor,
  proxy manager or system administrator, with optional two-factor authentication (2FA), or
  let them sign in with a company account or through RADIUS.
- **Follow what happens:** search live and stored logs, and see who signed in and from
  which address.
- **Connect it to your systems:** receive notifications by e-mail or chat, let Prometheus
  follow the node, and send the audit log to a central log server.
- **Maintain it from the browser:** install signed updates, make backups by hand or at a
  fixed time, manage HTTPS, and use your own name, logo and colour.

Tinyproxy sees the host name of an HTTPS connection, not the page inside it. A rule can
therefore allow or block a website, but not one page of it. See
[How filter rules work](docs/en/user-guide.md#how-filter-rules-work).

## One server or two

| Setup | How it works |
| --- | --- |
| Standalone | One Linux server runs the proxy and the console. |
| High availability (HA) | Two servers share one proxy address. If one fails, the other takes over. You change the rules on node A; node B receives them automatically over a secure connection. |

Each node has its own accounts, unless you let node B
[use the accounts of node A](docs/en/high-availability.md#use-the-same-accounts-on-both-nodes).

> [!IMPORTANT]
> Ordinary HA uses Keepalived. If the network between the two servers fails, both can use
> the shared address at the same time. [Protected HA](docs/en/protected-ha.md) prevents
> this with quorum and fencing, but is still experimental and needs separate preparation.

## New in version 1.5

- Subscribe to filter lists that others keep up to date, also against malware and phishing.
- Let a rule end by itself, work only at certain hours, or switch it off for a while.
- See what the filter blocked, and which rules nobody uses.
- Sign in with a company account or through RADIUS.
- Receive notifications, make automatic backups, and connect Prometheus and a log server.
- Let scripts manage rules, and let devices fetch the proxy settings themselves.

The [release notes](CHANGELOG.md) list every change and the earlier versions.

## Get started

You need a **Debian or Ubuntu** server with systemd, Python 3.10 or later, and root or
sudo access.

1. [Download, check and extract a release](docs/en/installation.md#download-and-check-a-release).
2. Run the installer in the extracted folder. It asks a few questions and shows the plan
   before it changes anything.

   ```bash
   sudo bash install.sh
   ```

3. Open the address that the installer shows and sign in. If it starts with
   `https://127.0.0.1`, open an SSH tunnel on your own computer first and keep it open:

   ```bash
   ssh -N -L 8444:127.0.0.1:8444 user@proxy-server
   ```

4. Allow your client networks under **Proxy configuration**, and
   [set up the devices](docs/en/device-setup.md). A new proxy listens only on the server itself until you change that.

To see the plan without installing, run `sudo bash install.sh --plan`. The
[installation guide](docs/en/installation.md) covers HTTPS, two servers, unattended
installation, upgrades and removal.

**Do you want to look around first?** The [demo](docs/en/layout.md#try-the-console-without-a-server) runs the
console on your own computer, without a proxy or a server. It also works on Windows.

## Documentation

| Topic | English | Nederlands |
| --- | --- | --- |
| Start here | [Documentation](https://dantdmnl.github.io/ProxyPermit/en/) | [Documentatie](https://dantdmnl.github.io/ProxyPermit/nl/) |
| First steps | [First steps](docs/en/getting-started.md) | [Eerste stappen](docs/nl/eerste-stappen.md) |
| Use the console | [User guide](docs/en/user-guide.md) | [Werkinstructie](docs/nl/werkinstructie.md) |
| Filter lists | [Filter lists](docs/en/filter-lists.md) | [Filterlijsten](docs/nl/filterlijsten.md) |
| Set up devices | [Set up devices](docs/en/device-setup.md) | [Apparaten instellen](docs/nl/apparaten-instellen.md) |
| Manage rules with a script | [Scripts and Ansible](docs/en/scripts.md) | [Scripts en Ansible](docs/nl/scripts.md) |
| Requirements | [Requirements](docs/en/requirements.md) | [Vereisten](docs/nl/vereisten.md) |
| Install, upgrade or remove | [Installation](docs/en/installation.md) | [Installatie](docs/nl/installatie.md) |
| Manage a server | [Administrator guide](docs/en/administration.md) | [Beheerdershandleiding](docs/nl/beheer.md) |
| Users and roles | [Roles](docs/en/roles.md) | [Rollen](docs/nl/rollen.md) |
| Logs and privacy | [Logging](docs/en/logging.md) | [Logging](docs/nl/logging.md) |
| Two servers | [High availability](docs/en/high-availability.md) | [Hoge beschikbaarheid](docs/nl/hoge-beschikbaarheid.md) |
| Solve a problem | [Troubleshooting](docs/en/troubleshooting.md) | [Problemen oplossen](docs/nl/problemen-oplossen.md) |
| Maintain the project | [Maintenance](docs/en/maintenance.md) | [Onderhoud](docs/nl/onderhoud.md) |
| What is coming | [Roadmap](docs/en/planned-work.md) | [Roadmap](docs/nl/vervolgwerk.md) |

The website follows the `main` branch and can describe work that is not released yet.
Every release contains the documentation for that version.

## Development

Use a virtual environment with Python 3.11 or later:

```bash
python -m pip install -r requirements/dev.txt
python scripts/check.py
```

On Windows, tests that need Linux are skipped; use WSL for those.
[Maintain the project](docs/en/maintenance.md) explains the browser tests, dependencies and releases,
[AGENTS.md](AGENTS.md) lists the working agreements, and the
[test lab](docs/en/vm-lab.md) helps you try installations on disposable servers. The
[verification report](docs/en/verification.md) shows what has been tested and what has not.

## Contribute and support the project

Finding ProxyPermit useful? [Give the project a
star](https://github.com/Dantdmnl/ProxyPermit) to help other administrators
discover it. Bug reports and improvements to the
[English and Dutch documentation](https://dantdmnl.github.io/ProxyPermit/) are
welcome too.

For a bug report, include the ProxyPermit version, deployment type, steps to
reproduce and the expected result. Remove passwords, pairing codes, tokens and
personal data from logs or screenshots before sharing them.

## License

ProxyPermit's own code is licensed under the [MIT License](LICENSE).
The separately bundled ClusterLabs fencing agent is **GPL-2.0-or-later**;
its [source, attribution and license](deploy/fence-agents/README.md) are included.
