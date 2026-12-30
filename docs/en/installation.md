# Install ProxyPermit

[Nederlands](../nl/installatie.md) · [Documentation](README.md)

**For:** the system administrator who installs or maintains the server. To use a console that
already runs, start with [First steps](getting-started.md).

| What do you want to do? | Go to |
| --- | --- |
| Install one server | [Install on Debian or Ubuntu](#install-on-debian-or-ubuntu) |
| Use two servers with one shared address | [Two servers](#new-two-node-ha-cluster) |
| Add or recover an account | [Accounts and 2FA](#administrator-accounts-and-optional-2fa) |
| Install a new version or go back | [Upgrade and recover](#upgrade-migration-and-recovery) |
| Remove ProxyPermit | [Remove the console](#remove-the-management-console) |

**You need:**

- a server with Debian or Ubuntu, systemd and Python 3.10 or later; see
  [requirements and tested platforms](requirements.md);
- root or sudo access, and a second way into the server, such as the console of the hypervisor;
- the release you want to install; see [Download and check a release](#download-and-check-a-release).

Run the commands in the folder with `install.sh`. Replace the example addresses with your own.

## Download and check a release

Run this on the server, or on another computer and copy the folder. Use the number of the
[latest release](https://github.com/Dantdmnl/ProxyPermit/releases/latest):

```bash
version=1.5.0
base="https://github.com/Dantdmnl/ProxyPermit/releases/download/v$version"
curl -fLO "$base/proxypermit-$version.tar.gz"
curl -fLO "$base/proxypermit-$version.tar.gz.sha256"
curl -fLO "$base/proxypermit-$version.tar.gz.sig"
sha256sum -c "proxypermit-$version.tar.gz.sha256"
```

`OK` means that the download is complete. The signature also proves that the maintainer released this file:

```bash
curl -fLO https://raw.githubusercontent.com/Dantdmnl/ProxyPermit/main/deploy/release-signers
ssh-keygen -Y verify -f release-signers -I release -n proxypermit-release \
  -s "proxypermit-$version.tar.gz.sig" < "proxypermit-$version.tar.gz"
```

The answer must start with `Good "proxypermit-release" signature` and end with this fingerprint:

```text
SHA256:5BRL0tWGtbHVoXgdl7wUPmDSinj2QWU2DZsS+Nvthi8
```

Is it different? Then do not install the file, and [report it privately](https://github.com/Dantdmnl/ProxyPermit/security/policy).
Otherwise, extract it and open the folder:

```bash
tar -xzf "proxypermit-$version.tar.gz"
cd "proxypermit-$version"
```

Has the server no internet access? Download and check the files on another computer, and copy them.
The console checks the signature by itself when it [installs an update](administration.md#update-from-the-console).

## Install on Debian or Ubuntu

### Run the installer

```bash
bash install.sh
```

The wizard asks its questions, shows a plan and changes nothing until you confirm. As a regular
user, you are asked for sudo access after that. Press Enter to accept a suggested value. In the
review you can still change your answers, or choose **Discard plan and start over**.

The installer then:

1. asks for a password for the first administrator;
2. installs the packages it needs, and Tinyproxy;
3. builds ProxyPermit in its own folder and tests it;
4. starts the console and checks that it answers.

You see numbered phases with their duration. If a check fails, the installer shows which one, puts
back the previous state and names the backup folder with the full report, `release-checks.log`.

**Without questions:** look at the plan first, then apply it. Pass
`--admin-password-file /path/to/file` for a fully unattended installation, and make that file
readable by root only.

```bash
bash install.sh --plan
sudo bash install.sh --apply
```

### Protect management access

The wizard asks from which network you manage the server and which ports SSH and the console use.
This becomes the [anti-lockout profile](administration.md#anti-lockout-profile), so that you cannot
shut yourself out later.

- Enter the address that the server itself sees. Behind a router or reverse proxy, this can be a
  different address than that of your computer.
- Keep the network small. Do not enter a large network just to be safe.

Choose **Enable UFW after adding ProxyPermit rules** to turn on the firewall in the same step.
Incoming traffic must be denied by default. Check first whether other services on the server need
open ports. If you are connected over SSH, your own address must be inside the network you entered.

Without the wizard, use `--management-cidr`, `--management-ssh-port`, `--management-web-port` and
`--enable-ufw`. An upgrade never turns the firewall on or off.

### Open the console

Choose in the wizard how you will reach the console:

| Choice | Use it when | Address |
| --- | --- | --- |
| **Direct HTTPS** | You open the console from another computer | The address in the review, usually port 8444 |
| Loopback only | You use an SSH tunnel or a reverse proxy | `https://127.0.0.1:8444`, or port 8080 with HTTP |

**Direct HTTPS** needs a fixed IPv4 address and an active firewall. Without the wizard:

```bash
sudo bash install.sh --apply --manager-bind 192.0.2.10 \
  --manager-tls local-ca --management-cidr 192.0.2.8/32 --enable-ufw
```

**SSH tunnel:** forward the port that the installer shows and open the same port on your own
computer. For HTTP on port 8080:

```bash
ssh -L 8080:127.0.0.1:8080 user@server
```

**Reverse proxy:** see [Behind a reverse proxy](management-https.md#behind-a-reverse-proxy).

### HTTPS and HSTS

With HTTPS, you choose where the certificate comes from:

- **Local CA:** the installer creates a certificate and renews it. Compare the fingerprint that it
  shows and trust `/etc/proxypermit/management-tls/ca.pem` on the computers you manage from. Add
  every name and address you will use for the console.
- **Own certificate:** give the full paths of the certificate chain and the key, both in PEM format
  and owned by root. The key must not have a password and must be readable by root only (`0600`).
  See [how to renew it](management-https.md#replace-and-renew-your-own-certificate).

Without the wizard, use `--manager-tls local-ca`, or `--manager-tls custom` with `--manager-cert`
and `--manager-key`. Without these options, a new installation uses HTTP that can only be reached on
the server itself; the plan says so. Port 8443 is reserved for the connection between two nodes.

Over HTTPS, the console tells browsers to keep using HTTPS (HSTS). With the local CA this is off
until you have trusted the CA; see [HSTS](management-https.md#hsts).

### Allow your devices

After a new installation, only the server itself can use the proxy, and the allowlist is empty. In
the console, open **Proxy configuration** to choose the address on which the proxy listens and the
networks that may use it. Then add your first rules. [First steps](getting-started.md) shows how. An
existing Tinyproxy configuration is kept.

## New two-node HA cluster

Two servers share one address, so that the proxy keeps working if one fails. Read
[what this does and does not protect against](high-availability.md#understand-failover-protection)
first.

| Starting point | Route |
| --- | --- |
| Two servers with ProxyPermit, or you prefer the console | Install both as described above and follow [Set up high availability](high-availability.md) |
| Two new servers that you want to set up with one command | [Install new servers directly as a pair](#install-fresh-hosts-using-the-installer) |

### Install fresh hosts using the installer

You need two clean servers with fixed IPv4 addresses on the same network, a third free address for
the shared address (VIP) and a VRRP ID that nobody else uses on that network. The
[HA guide](high-availability.md#prepare-the-network) explains each value.

With the wizard, choose **Two-node HA** on both servers and check the values. Without it, run this on
both servers. Set `node=b` on the second one and use the interface name of each server:

```bash
node=a
iface=ens18
cluster=(
  --mode ha --ha-node "$node" --ha-interface "$iface"
  --ha-node-a 192.0.2.11 --ha-node-b 192.0.2.12
  --ha-vip 192.0.2.10/24 --ha-client-cidr 192.0.2.0/24 --ha-vrid 51
)
bash install.sh "${cluster[@]}" --plan
sudo bash install.sh "${cluster[@]}" --apply
```

Then:

1. Open the console of each node on its own address.
2. On A, choose **Settings → High availability → Add node** and use the code on B.
3. Publish your rules on A and check on B that they have arrived.
4. [Set your devices](device-setup.md) to the shared address, port 3128.

The installer adds these firewall rules. Their names start with **ProxyPermit HA**:

| Direction | Traffic |
| --- | --- |
| In | TCP 3128 from your client network to the shared address |
| In | VRRP (IP protocol 112) from the other node |
| Out | VRRP to the other node |
| In on A, out on B | TCP 8443 from B to A, to synchronize the rules |
| Out | TCP 3128 to the shared address, to check the proxy |

The addresses of a cluster cannot be changed during an upgrade.

### Retire an HA node

This takes one node out of the pair. Its console keeps working, but its proxy and HA services stop.

1. Plan a maintenance window. Check that the **other** node has the shared address and that devices
   can use the proxy through it.
2. On the node that leaves, open **Settings → High availability → HA maintenance → Retire this HA
   node**. Confirm the handover and enter your password and, if you use 2FA, your code.
3. Test the proxy again through the shared address.

The console refuses this if the other node does not have the address. If a step fails, the previous
state returns. The log shows the reason and the name of the backup:

```bash
sudo journalctl -u proxypermit-ha-retire.service -n 50 --no-pager
```

You can do the same on the server with `sudo bash install.sh --retire-ha --plan` and then `--apply`.
For a cluster with protected HA, follow
[Remove a detached node](protected-ha.md#remove-a-detached-protected-node).

## Administrator accounts and optional 2FA

The installer creates the first account, a system administrator. Add other people under **Settings**,
with a [role](roles.md) that fits their work. Everyone can turn on 2FA for their own account.

With two servers, create the accounts on both, or let node B
[use the accounts of node A](high-availability.md#use-the-same-accounts-on-both-nodes).

You can also manage accounts on the server, for example if nobody can sign in any more:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python scripts/tools/accounts.py list
sudo .venv/bin/python scripts/tools/accounts.py set alice --role admin
sudo .venv/bin/python scripts/tools/accounts.py set bob --role manager
```

`set` creates an account or gives an existing one a new password. Other actions:

| Command or option | Effect |
| --- | --- |
| `set USER --role ROLE` | The role of a new account: `admin`, `manager` or `monitor`. Without it, the account becomes a monitor. |
| `set USER --totp` | Also shows a new 2FA key, for example after someone lost their authenticator |
| `set USER --no-totp` | Also turns 2FA off |
| `role USER ROLE` | Changes only the role |
| `remove USER` | Removes the account |

A change signs that person out everywhere. Give a 2FA key only to the person it belongs to.

**Older installation with one shared login or RADIUS?** Create the accounts first and check with `list`
that there is at least one `admin`. Then set
`AUTH_ACCOUNTS_FILE=/var/lib/proxypermit/accounts.json` in `/etc/proxypermit/.env` and restart the
console.

## Upgrade, migration, and recovery

### Upgrade a managed installation

You can also [update from the console](administration.md#update-from-the-console). On the server:

1. Publish or discard drafts in the console. The installer does not overwrite them.
2. [Download and check the new release](#download-and-check-a-release) and open its folder.
3. Check the plan and apply it. Add `--install-dir` if you did not use the default folder:

    ```bash
    sudo bash install.sh --upgrade --plan
    sudo bash install.sh --upgrade --apply
    ```

4. Note the name of the backup that the installer shows.
5. Sign in and test the proxy with an allowed and a blocked address.

Accounts, passwords, 2FA, rules, settings and the address of the console stay the same. If the new
version does not work, the installer returns to the old one.

An upgrade keeps the last five versions, including the running one, and removes older copies of the
program (about 80 MB each). All backups of settings, rules and accounts stay.

- **Two servers:** upgrade one node at a time and test the proxy in between. Upgrade both before you
  renew the peer key or the internal certificate.
- **Protected HA:** use [the maintenance steps for that](protected-ha.md#maintenance) instead.
- **Still on HTTP?** The upgrade does not change that. You can
  [switch to HTTPS](management-https.md#use-the-web-interface) afterwards.

### Migrate an older installation

Do you have a version that was not installed with this installer? Then start without `--upgrade`:

```bash
bash install.sh --plan
sudo bash install.sh --apply
```

The installer looks for the existing settings, first in `/etc/proxypermit/.env` and then in the
installation and source folders. It keeps your settings, passwords, rules, Tinyproxy configuration
and the way the console is reached.

### Restore from a backup

The installer makes a backup before every change. This returns to the version and files from that
moment:

```bash
sudo bash install.sh --rollback BACKUP_NAME --plan
sudo bash install.sh --rollback BACKUP_NAME --apply
```

The backups are in `/opt/proxypermit/backups/`, each with a list of its contents. They contain secrets
and are readable by root only. Have you changed rules since then? Export them first, because the
backup replaces them. If the firewall rules have changed since the backup, the installer stops so that
you can look at them first.

You can return to the last five versions. For an older backup, the installer explains that its version
is no longer on the server and changes nothing. Its files remain in the backup folder.

Installed packages and system accounts stay. After a power failure during an installation, use the
list in the backup to restore the files yourself.

## Remove the management console

Run this from a folder outside the installation, for example the extracted release:

```bash
sudo bash install.sh --uninstall --plan
sudo bash install.sh --uninstall --apply
```

This removes the console only. The proxy keeps running with its rules, and your configuration,
accounts, logs, releases and backups stay. For two servers,
[retire the node](#retire-an-ha-node) first.

To use the console again, run `sudo bash install.sh --apply` without other options. It keeps the same
address, certificate, accounts and settings. You can also use the backup name to
[bring back the removed version](#restore-from-a-backup).

**Remove all data as well** with `--purge`. Export what you want to keep first:

```bash
sudo bash install.sh --uninstall --purge --plan
sudo bash install.sh --uninstall --purge --apply
```

This also deletes the accounts, settings, certificates, logs, releases and backups. The Tinyproxy
configuration, SSH, the firewall rules for management and the installed packages stay. A later
installation therefore starts with the existing filter list. For protected HA, add `--detached-ha`
after you have [removed the node from the cluster](protected-ha.md#remove-a-detached-protected-node).

## Choose a web server

The console runs on Gunicorn. You do not need to change this. Granian is an optional alternative; both
support HTTPS and a reverse proxy:

```bash
bash install.sh --server granian --plan
sudo bash install.sh --server granian --apply
```

An upgrade keeps your choice. [Architecture](architecture.md#web-server) explains the differences.
