# Requirements and tested platforms

[Nederlands](../nl/vereisten.md) · [Installation](installation.md) · [Verification](verification.md)

## What you need

| Deployment | Host and network requirements |
| --- | --- |
| Standalone | One Debian or Ubuntu host with systemd, Bash, Python 3.10 or later, and root or sudo access. Provide access to the OS package repositories and to the Python package source used by the installer. |
| Managed two-node HA | Two Linux hosts with static IPv4 addresses, a free virtual IPv4 address (VIP) outside DHCP, direct SSH and management access to both nodes, and a client subnet that can reach the VIP. Use the [HA network checklist](high-availability.md). |
| Protected HA (experimental) | The managed pair, synchronized time, an independent witness and a fencing path that still works when a node is unreachable. Use [the protected HA guide](protected-ha.md) to check the network and failure domains before setup. |

## What is installed

| Component | Dependencies and purpose |
| --- | --- |
| OS packages | The normal installer uses APT for `python3-venv`, `tinyproxy`, `sudo`, `logrotate`, `ufw` and `acl`. Tinyproxy handles proxy traffic. Systemd manages services and journals. The installer adds `keepalived` when creating a managed HA pair. |
| Management console | The installer creates a Python virtual environment. Flask and Werkzeug provide the web application, Gunicorn is the default server, and Granian is an optional server. Requests and python-dotenv handle HTTP and configuration. PyOTP and Segno support optional authenticator-based 2FA, PyJWT checks optional company sign-ins, and pyrad supports optional RADIUS. The exact pins are in [the release requirements files](https://github.com/Dantdmnl/ProxyPermit/tree/main/requirements). |
| Protected HA nodes | The preparation tool installs `pacemaker`, `pacemaker-cli-utils`, `corosync`, `corosync-qdevice`, `pcs` and `libnss3-tools`. The fencing agent and its runtime depend on the platform. The native Proxmox workflow supplies a pinned ClusterLabs-derived agent which uses the OS fencing Python library and PycURL. |
| Witness | `corosync-qnetd` and `libnss3-tools` on its own Linux host. Use mutual TLS between qdevice and QNetd. The witness needs no proxy, web console or fencing token. |
| Development and documentation | `requirements/dev.txt` lists development dependencies. Browser tests use Node.js and Playwright with Chromium and WebKit. The [docs build](documentation-site.md) uses Python 3.11 or later, `requirements/docs.txt`, Node.js 24 and the npm lockfile in `scripts/docs`. These tools run on development systems and CI. |

Optional features have narrower compatibility requirements. In particular, the
[connection-preserving filter reload](administration.md#optional-filter-reload)
has been verified with Tinyproxy **1.11.1, 1.11.2 and 1.11.3**. Ubuntu 22.04 has 1.11.0; ProxyPermit restarts it
after a rule change.

Managed HA needs UFW **0.36.2 or later**, because older versions cannot allow VRRP. Use Debian 12 or 13, or
Ubuntu 24.04 or 26.04. Ubuntu 22.04 supports a standalone server only.

On Ubuntu 26.04, AppArmor limits which files Tinyproxy can read. The installer allows the files in
`/etc/tinyproxy` in `/etc/apparmor.d/local/tinyproxy`. For files in another folder, such as your own error pages, add a
rule there yourself.

## Outgoing connections

A new UFW installation blocks incoming traffic and allows outgoing traffic. If your policy also closes outgoing traffic,
allow what this server needs. Leave out the functions that you do not use.

| For | Destination | Port |
| --- | --- | --- |
| Names (always) | Your DNS servers | 53, UDP and TCP |
| The proxy itself | The websites that clients may visit | 80 and 443, TCP, and other ports that you allow with `ConnectPort` |
| Correct time | Your NTP servers | 123, UDP |
| Installing and upgrading | The package sources of the system, `pypi.org` and `files.pythonhosted.org` | 443, TCP; 80 for some package sources |
| Checking for and downloading updates | `github.com`, `api.github.com` and the servers they refer to, or your own update server | 443, TCP |
| Filter lists | The servers of your lists | 443, TCP |
| Email notifications | Your mail server | 587, 465 or 25, TCP |
| Webhook | The server of the webhook | 443, TCP |
| Company sign-in | Your identity provider | 443, TCP |
| RADIUS | Your RADIUS servers | 1812, UDP |
| Sending audit records | Your log server | 6514 for TLS, 514 for plain syslog |
| Scheduled backups | Your backup server | 22 for SFTP, 443 for WebDAV |

The ports are the usual ones; use the port that you entered in the settings. Prometheus connects to the console itself, so
it needs an incoming rule only.

Example for a server with a proxy, a mail server on 10.0.0.25 and a log server on 10.0.0.30:

```bash
sudo ufw allow out 53
sudo ufw allow out 123/udp
sudo ufw allow out 80,443/tcp
sudo ufw allow out to 10.0.0.25 port 587 proto tcp
sudo ufw allow out to 10.0.0.30 port 6514 proto tcp
sudo ufw default deny outgoing
```

Add the rules before the last command. For managed HA, the installer adds the outgoing rules between the nodes itself.
After a change, use the test button of each function under **Settings**. The message says whether the name, the port or a firewall is the problem.

## Network paths for managed HA

| Source and destination | Traffic |
| --- | --- |
| Allowed clients → VIP | TCP 3128 for the managed Tinyproxy listener. |
| A ↔ B | VRRP for ordinary HA. For the protected profile, allow UDP 5405 for Corosync. |
| B → A | TCP 8443 for the managed policy synchronization service. |
| A and B → witness | TCP 5403 for QNetd with mutual TLS. |
| A and B → Proxmox API | TCP 8006 for the native Proxmox fencing adapter, with certificate verification and peer-only credentials. |
| Administrators → each node | Direct SSH and the configured console endpoint. Use each node’s own address during maintenance. |

Review the installer’s generated firewall plan for the exact interfaces and
addresses. Ensure both the witness and the fencing path survive the failures
the cluster is expected to handle.

## What has been tested

| Environment | Scope of verification |
| --- | --- |
| Linux CI and Windows CI | The configured Python test matrix is Linux 3.10, 3.12 and 3.14 and Windows 3.14. The root suite runs in an Ubuntu 24.04 container. Windows covers application and browser development. Installation targets Linux. |
| Debian 12 and 13, Ubuntu 22.04, 24.04 and 26.04 | Installation, upgrade, rollback and removal of a standalone server, in [containers with systemd](verification.md#27-december-2026-debian-and-ubuntu-versions). Ubuntu 22.04 and 26.04 need ProxyPermit 1.5 or later for a new installation. Ordinary and [protected HA](verification.md#28-december-2026-protected-ha-on-debian-and-ubuntu) in containers, except on Ubuntu 22.04. |
| Ubuntu WSL 2 and VirtualBox | Standalone integration on Ubuntu 26.04.1 in WSL 2, and installation, pairing, synchronization and ordinary HA on Ubuntu 24.04 VirtualBox guests. |
| Proxmox VE with Ubuntu 24.04 guests | Standalone and protected HA lab trials, including interrupted migration, guest fencing, partition recovery and rolling release rollback. The nodes and witness shared a hypervisor in these trials. |
| KVM/libvirt with Ubuntu 24.04 guests | An OS-managed protected HA lab using `fence_xvm` and `fence_virtd`. The lab verified fencing, VIP ownership and recovery after a temporary fencer outage. The administrator provisions and maintains the cluster. |
| VMware vSphere and physical servers with IPMIv2 | ProxyPermit checks supported fencing evidence from OS-managed clusters. The real agents were tested [against a simulated vCenter and BMC](verification.md#28-december-2026-fencing-for-vmware-and-physical-servers). Trials on real vCenter servers and hardware remain open. |

The [verification report](verification.md) records dates, tested scenarios and
the limits of each test. The [roadmap](planned-work.md) tracks the remaining
release work. For an installed older version, use the documentation bundled
with that release.
