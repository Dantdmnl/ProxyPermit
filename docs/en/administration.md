# Administrator guide

[Nederlands](../nl/beheer.md) · [Documentation](README.md)

For the person who manages the server: put ProxyPermit into use, change its settings, make
backups and install updates. For the daily work with rules, see the
[user guide](user-guide.md).

| What do you want to do? | Go to |
| --- | --- |
| Check a new installation | [Before you put it into use](#before-you-put-it-into-use) |
| Find a setting | [Find your way in Settings](#find-your-way-in-settings) |
| Decide when someone is locked out, and how long logs stay | [Sign-in protection, logs and privacy](#sign-in-protection-logs-and-privacy) |
| Let people sign in with their work account | [Company account](#sign-in-with-a-company-account) |
| Let people sign in through a RADIUS server | [RADIUS](#sign-in-through-radius) |
| Use your own name and logo | [House style](#use-your-own-house-style) |
| Get a message when something is wrong | [Notifications](#receive-notifications) |
| Follow the node in Prometheus | [Monitoring](#monitor-with-prometheus) |
| Send the audit log to a log server or SIEM | [Central log server](logging.md#send-the-audit-log-to-a-log-server) |
| Make or restore a backup | [Backup and restore](#backup-and-restore) |
| Make backups at a fixed time | [Automatic backups](#make-backups-automatically) |
| Install a new version | [Updates](#updates) |
| Keep access to the server and console | [Anti-lockout profile](#anti-lockout-profile) |
| Solve a problem | [Investigate a problem](#investigate-a-problem) |

Two servers? See [High availability](high-availability.md) for the settings that belong to it.

## Choose a deployment

| Setup | Rules and settings | Address for devices |
| --- | --- | --- |
| One server | One console | The address of the server |
| Two servers (HA) | Change rules on node A; B receives them | One shared address |

The [installation guide](installation.md) describes both. Write down the version, the
addresses and ports, the client network and the name of the installation backup.

## Before you put it into use

1. **Limit access to the console.** Use HTTPS, or an SSH tunnel, and allow only your
   management network.
2. **Give everyone their own account** with the right [role](roles.md). Sign in with each
   account once. Decide who restores access on the server when someone loses their
   authenticator.
3. **Limit who may use the proxy.** Allow only the networks of your own devices.
4. **Test real traffic** from an allowed device, as shown below. Also check that a device
   outside those networks is refused.
5. **Make a small change** and look it up in **Live logs**: you should see who made it. With
   two servers, make it on A and check that B received it.
6. **Download a backup** under **Settings → Backup and updates → Backup and restore**.

This tests the proxy with two addresses of your own; replace the examples:

```bash
proxy=http://192.0.2.10:3128
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://allowed.example/
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://blocked.example/
```

With an allowlist, the first address gives its normal page and the second gives
`HTTP 403`. Test an `https://` address as well if your devices use HTTPS. A console that
opens says nothing about the proxy, so do not skip this step.

## Change the proxy configuration

1. Write down which destinations must work after the change.
2. Open **Proxy configuration** and make the change. Choose **Validate draft**, solve what
   it reports, then choose **Save draft**. Nothing is active yet.
3. Choose **Publish and activate** at a quiet moment. The confirmation tells you whether the
   proxy restarts, which can interrupt connections.
4. Test the traffic again and look up the change in **Live logs**.

With two servers, publish on A. B receives and activates the change by itself.

**Current settings** on that page lists everything in your draft in plain words, such as the client networks with
access, the open ports and the route through another proxy:

- **Remove** takes a network, port or route out of the draft, and **Change** opens a single setting in the form.
- **Move up** appears where the order matters. For clients, the first network that matches counts. For routes, the last one.
- Passwords are never shown. The rules that keep management reachable are fixed.

You can still edit the complete file under **Native configuration**. Before publishing, ProxyPermit checks
whether Tinyproxy can read it, including quotes and comments.

## Optional filter reload

A reload applies filter changes without closing existing connections. It is
enabled for new installations and can be enabled on existing ones. ProxyPermit
chooses a reload only when all of these apply; otherwise it announces a restart,
which may interrupt connections:

- only filter rules or the filter's default action changed;
- Tinyproxy is version **1.11.1, 1.11.2 or 1.11.3**, which have been tested;
- the configuration has `Syslog On` and `LogLevel Notice`, `Connect` or `Info`,
  so that Tinyproxy can confirm the reload.

New installations use `LogLevel Warning` for privacy, so they still restart until
you choose `Notice` under **Proxy configuration**. `Notice` also records the names
of blocked destinations, without the client address, in the private traffic
journal. See [log settings](logging.md).

A reload that fails is reported and never falls back to a restart by itself.
Existing tunnels remain open: a new block does not close a connection that is
already established. Restart the service if a block must take effect at once.

To turn it on for an existing installation, set `TINYPROXY_RELOAD_ENABLED=true` in
`/etc/proxypermit/.env` and run an [installer upgrade](installation.md#upgrade-a-managed-installation).
The installer then lets Tinyproxy read its configuration and filter file. If you use your
own file permissions (ACLs) or another account for Tinyproxy, check that it can read them.
To always restart instead, set the option to `false` and restart the console.

## Find your way in Settings

**Settings** opens with **Get started**: the steps we recommend for this node, which of them are
done, and a button that opens the right place for each. The number in the menu shows how many are
left. The steps are advice: ProxyPermit also works without them.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Get started with the recommended steps and the groups](../assets/en/settings-start.png){ loading=lazy width="1078" height="1048" }
<figcaption>Each step says why it matters. The menu on the left holds everything else.</figcaption>
</figure>

| Group | What you find there |
| --- | --- |
| **My account** | Your password, 2FA and theme |
| **Users and sign-in** | Accounts and roles, sign-in protection, company account, RADIUS, [access for scripts](scripts.md) and recent sign-ins |
| **Console** | HTTPS, the redirect from `http://`, [automatic device setup](device-setup.md), the anti-lockout profile and the house style |
| **High availability** | The second node, policy synchronization and failover protection |
| **Notifications and logs** | Messages, monitoring, the central log server, and how long logs stay |
| **Backup and updates** | Backups, new versions and diagnostics |

You see only the groups that belong to your role. **Search** (Ctrl+K) finds every setting by name.

A function that is off shows **Set up**. Its form opens with everything it needs, in steps, and
nothing changes until you save. Only then does the console ask for your password and, if you use
2FA, your code. After a wrong password you can try again; what you filled in stays.

## Sign-in protection, logs and privacy

A system administrator changes these settings without access to the server. The first six are
under **Settings → Users and sign-in → Sign-in protection**, the others under
**Settings → Notifications and logs → Logs and privacy**:

| Setting | Name in `.env` | Default |
| --- | --- | --- |
| Lock out after failed sign-ins | `AUTH_LOGIN_RATE_LIMIT_ENABLED` | On |
| Failed attempts | `AUTH_LOGIN_MAX_ATTEMPTS` | 5 |
| Within (minutes) | `AUTH_LOGIN_WINDOW_SECONDS` | 5 minutes |
| Lockout (minutes) | `AUTH_LOGIN_LOCKOUT_SECONDS` | 2 minutes |
| Double the lockout each time | `AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED` | Off |
| Longest lockout (minutes) | `AUTH_LOGIN_MAX_LOCKOUT_SECONDS` | 15 minutes |
| IP addresses in logs and of sign-ins | `LOG_IP_MODE`, `SIGNIN_IP_MODE` | See [logging](logging.md#sign-ins-and-ip-addresses) |
| Filter rules in the audit log | `AUDIT_ENTRY_MODE` | A code instead of the rule |
| Privacy contact and policy address | `PRIVACY_CONTACT`, `PRIVACY_POLICY_URL` | Empty |
| Audit log, management logs, proxy traffic (days) | `AUDIT_LOG_RETENTION_DAYS`, `LOG_RETENTION_DAYS`, `PROXY_TRAFFIC_RETENTION_DAYS` | 30, 30 and 7 days |

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Changing the sign-in protection](../assets/en/server-settings.png){ loading=lazy width="496" height="358" }
<figcaption>The form starts with the values that are in use.</figcaption>
</figure>

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Changing how long logs stay and what they record](../assets/en/privacy-settings.png){ loading=lazy width="496" height="764" }
<figcaption>How long logs stay and what they record about people.</figcaption>
</figure>

A change works at once and is recorded in the audit log. Existing log records stay as they are, except when you shorten how long logs stay: an
hourly cleanup then deletes the older ones for good.

A setting changed here goes before the same name in `/etc/proxypermit/.env`; the
others keep following that file. The choices are in `console-settings.json`, next to
the session state in the ProxyPermit data folder. To return to `.env`, an operating
system administrator removes that file. This also resets the
[update server](#update-notice). On HA nodes, each node has its own settings.

## Use your own house style

Under **Settings → Console → House style**, a system administrator sets a name, an accent
colour, a logo and a text for the sign-in page. Everyone sees them, before and after
signing in. "ProxyPermit" stays visible in small text.

- **Accent colour:** used for buttons, links and the current page. ProxyPermit
  makes the colour darker for the light theme and lighter for the dark theme
  when text would otherwise be hard to read. The samples show the result.
- **Logo:** a PNG, JPEG, WebP or SVG image of at most 10 MB. Your browser removes
  empty edges and makes large images smaller. An SVG is converted to a PNG first,
  because SVG files can contain scripts; the server stores only PNG, JPEG or WebP.
- **Logo size:** small, medium or large. A medium or large logo gets its own row
  above the name in the sidebar and on the sign-in page.
- **Show the name with the logo:** turn this off if the logo already contains the
  name. For a wide logo it is off at first.
- **White background behind the logo:** use this if the logo has dark text. The
  sidebar is always dark.
- **Text on the sign-in page:** for example, how to reach the service desk. Anyone
  who can open the sign-in page can read it, so do not include internal details.

The preview shows your changes before you save them. The name also appears in the
browser tab, and a roughly square logo becomes the tab icon.

Clear the fields and choose **Remove** to return to the default. Changes are in
the audit log as `branding_changed`. The house style is stored on this node in
`/var/lib/proxypermit/branding.json`; on an HA pair, set it on both nodes.
`MANAGER_LOGO_URL` keeps working and shows a separate logo in the page header.

## Receive notifications

Under **Settings → Notifications and logs → Notifications**, a system administrator sets up messages by
e-mail, by webhook, or both. The node sends one message when a problem starts, a
daily reminder while it lasts, and one when it is over.

| Subject | You get a message when |
| --- | --- |
| Proxy, console and disk space | Tinyproxy does not answer or the console is not running for two checks in a row, or less than 5% of the disk is free |
| Filter lists (with the subject above) | a new version waits for you, a list could not be refreshed for a day, or the lists could not be applied |
| Automatic backup (with the first subject) | the last backup could not be made or sent |
| High availability | failover protection is incomplete, no standby node is available, or the nodes do not exchange policy |
| Expiring certificates and tokens | the certificate for management HTTPS or internal HA, the fencing credential or a [token for a script](scripts.md) expires soon (weekly reminder) |
| Blocked sign-ins | sign-in is blocked after repeated failures; at most one message per hour while it continues |
| New versions | a newer release is available, if the update check is on |

- **E-mail:** use STARTTLS (usually port 587) or TLS (465). The certificate of the mail server is verified. Without encryption, no user name or password can be used.
- **Webhook:** choose Microsoft Teams, Slack or Mattermost, or Discord. **Other (JSON)** sends `event`, `state`, `topic`, `title`, `text`, `node`, `version` and `time`. The address must use HTTPS and redirects are not followed.
- **Send test message** uses the saved settings and shows the answer of the mail server or webhook.

A systemd timer, `proxypermit-notify.timer`, checks the node every minute, separately
from the console. A failed message is tried again for up to a day. A node that is off
cannot send anything: on an HA pair the other node reports it, so set up notifications
on both. For a standalone server, also monitor it from another system.

The settings, including the mail password and the webhook address, are in
`/var/lib/proxypermit/notifications.json`, readable only by the service account. The
console never shows the password or the address again. A changed mail server asks for
the password again. Messages contain the name of the node; those about blocked sign-ins
also contain an existing account name and the IP address as recorded in the audit log.

For **Other (JSON)**, each request has the headers `X-ProxyPermit-Timestamp` and
`X-ProxyPermit-Signature`: `sha256=` followed by the HMAC-SHA256 of the timestamp, a
period and the body. The key is the `key` value of the webhook in the settings file.

### Receive a weekly summary

Choose a day under **Weekly summary** to get one message with the past seven days. It goes to the same
addresses as the other messages, around 08:00 in the time zone of the server. **Send summary now** sends
one within a few minutes, so you can see what it looks like. For example:

```text
There are no known problems on this node.
Refused requests: 1840, for 212 destinations.
Refused most: ads[.]example[.]com (411), tracker[.]example[.]net (230).
Changes to the filter rules: 3, with 4 added and 1 removed.
Temporary rules that end within a week: 2.
Rules that nobody used on 30 days with traffic: 5.
Failed sign-ins: 6. Blocked after repeated failures: 1.
```

- A line without anything to report is left out. A new version is mentioned if the update check is on.
- The names of destinations have brackets around the dots, so nobody opens them by accident and a mail server does not refuse the message.
- The message never names a device or an account. The names of refused destinations do leave this node; keep that in mind before you send the summary to a chat service.
- The proxy records refused requests only with `LogLevel Notice` or `Connect`. If traffic logs are kept for less than a week, the summary covers the days that are left.
- On an HA pair, each node counts its own traffic and sends its own summary.

## Sign in with a company account

People can sign in with their work account through OpenID Connect, for example
from Microsoft Entra ID or Keycloak. The identity provider checks the password and
2FA; a role in the directory decides what someone may do. Local accounts keep
working next to it. Keep at least one local system administrator, so that you can
still get in when the identity provider does not answer.

You need HTTPS for the console, and the server must reach the identity provider
over HTTPS.

1. Open **Settings → Users and sign-in → Company account** and choose **Set up**. Copy the redirect address.
2. Register ProxyPermit as a web application with the identity provider. Enter the
   redirect address there, for every address that people use to open the console.
3. Create a client secret and roles, and give people or groups a role.
4. Enter the issuer address, client ID, client secret and the values per role.
   Save and confirm with your password. ProxyPermit checks the identity provider first.
5. Test the button on the sign-in page in a private window.

For **Microsoft Entra ID**:

- Under **App registrations**, choose platform **Web** for the redirect address.
- The issuer address is `https://login.microsoftonline.com/TENANT_ID/v2.0`, with
  your own tenant ID.
- Under **App roles**, create for example `ProxyPermit.Admin`,
  `ProxyPermit.Manager` and `ProxyPermit.Monitor`. Assign them under
  **Enterprise applications → Users and groups**. Keep `roles` as the claim.
- Entra ID can also send groups. Use the claim `groups` and enter the object IDs.
  Someone in more than about 200 groups cannot sign in that way.
- Note when the client secret expires, and replace it in time.

For **Keycloak**, use `https://SERVER/realms/REALM` and the claim
`realm_access.roles`. Add the realm roles to the ID token in the client scope.

What to expect:

- The role is read at every sign-in. Someone without a matching value gets no access.
- A session ends after eight hours. Someone who is blocked in the directory can
  therefore keep an open session until then. To end it sooner, remove the account
  under **Users and roles**.
- A sensitive change, such as a restore or an update, asks for a new sign-in
  instead of a password. Entra ID reports the time of that sign-in only if you add
  the optional claim `auth_time`; ProxyPermit then checks it.
- Only a local system administrator can change these settings. Every change signs
  out all company accounts.
- The settings belong to one node. Set them up on both nodes of an HA pair.
  An encrypted [backup](#backup-and-restore) includes them.

If signing in fails, the sign-in page names the reason. The system log contains the
technical details.

## Sign in through RADIUS

People can sign in with the name and password of a RADIUS server, for example
Microsoft Network Policy Server (NPS) or FreeRADIUS. An attribute in the answer
decides what someone may do. Local accounts keep working, also when the server is
down. Keep at least one local system administrator.

If your directory supports OpenID Connect, prefer
[a company account](#sign-in-with-a-company-account): ProxyPermit then never sees
the password. RADIUS protects the password only with the shared secret, so use it on
a trusted management network or through a VPN.

1. On the RADIUS server, add this node as a client with its own address and a long
   random shared secret of at least 16 characters.
2. Let the server return the role in `Filter-Id` or `Class`, for example
   `ProxyPermit-Admin` for the members of a group.
3. Open **Settings → Users and sign-in → RADIUS** and choose **Set up**. Enter the server,
   the shared secret, the attribute and the values per role. Add a backup server if
   you have one.
4. Test with the name and password of a user. The result shows per server whether the
   sign-in was accepted, and which values and role came back. Nothing is saved.
5. Save and confirm with your password. Then sign in with a RADIUS user in a private window.

For **Microsoft NPS** (not tested by us; use the test in step 4):

- Install the current Windows updates. ProxyPermit refuses answers without a
  `Message-Authenticator`, the protection against
  [CVE-2024-3596](https://support.microsoft.com/help/5040268).
- Under **RADIUS Clients**, add the node and select **Access-Request messages must
  contain the Message-Authenticator attribute**.
- Create a network policy per role with the Windows group as a condition. You can add
  the condition **NAS Identifier** with the value `proxypermit`.
- Allow **Unencrypted authentication (PAP, SPAP)** as the authentication method for
  these policies only. RADIUS then encrypts the password with the shared secret.
- Under **Settings → Standard**, add `Filter-Id` with the value for the role.

For **FreeRADIUS**, use a version with the fix for CVE-2024-3596 and set
`require_message_authenticator = yes` for the client. Return the role from your
policy, for example:

```text
if (&LDAP-Group == "proxypermit-admins") {
    update reply { &Filter-Id := "ProxyPermit-Admin" }
}
```

What to expect:

- A name that exists as a local account always signs in locally. Its password is never
  sent to the RADIUS server, whatever capitals are used.
- A refusal is final. The backup server is asked only when the first server gives no
  usable answer. For a minute after that, the backup server is asked first.
- The server decides about 2FA. Approval on a phone works: set the waiting time to 60
  seconds. A server that asks for a code in a second step is not supported; some
  servers accept the code behind the password.
- The role is read at every sign-in, and a session ends after eight hours. To end it
  sooner, remove the account under **Users and roles**.
- A sensitive change, such as a restore or an update, asks for the RADIUS password again.
- The server receives the address of the browser as `Calling-Station-Id`, for its own log.
- Only a local system administrator can change these settings. Every change signs out
  all RADIUS users.
- The settings belong to one node. Set them up on both nodes of an HA pair, and register
  both nodes as a client. An encrypted [backup](#backup-and-restore) includes them.

| Message | What to check |
| --- | --- |
| The server did not answer | Address, port, UDP traffic, client registration and shared secret. A server gives no answer to a request with another secret. |
| Answered without a Message-Authenticator | Install the security updates of the RADIUS server. |
| Accepted, but no value gives a role | The attribute on the server and the values per role. |

The settings `ENABLE_RADIUS` and `RADIUS_*` in `.env` belong to older installations
with a single login. They have no effect when you use local accounts.

## Monitor with Prometheus

ProxyPermit can give measurements to Prometheus or another system that reads its text
format. This is off until you create a token. The token gives access to the
measurements only, not to rules, logs or settings.

1. Open **Settings → Notifications and logs → Monitoring**, choose **Create token** and confirm with your password.
   Copy the token; the console shows it once.
2. Save the token on the monitoring server in a file that only Prometheus can read.
   With the local CA of the installer, also copy `/etc/proxypermit/management-tls/ca.pem`.
3. Add the example from the console to `prometheus.yml`. The monitoring server needs
   access to the console port; check the firewall rules of the node.

| Measurement | Meaning |
| --- | --- |
| `proxypermit_check_ok{check="…"}` | 1 is good, 0 needs attention: `proxy`, `disk`, `certificate`, `token` (0 when a token for a script expires soon), `lists`, `rules` (0 when a rule stays active after its end time or does not follow its hours), `backup`, `signins` (0 for 15 minutes after a lockout), and on HA nodes `protection`, `standby` and `sync` |
| `proxypermit_tinyproxy_requests_total` | Requests since Tinyproxy started |
| `proxypermit_tinyproxy_denied_connections_total` | Requests blocked by the filter or the access list |
| `proxypermit_tinyproxy_open_connections` | Connections that are open now |
| `proxypermit_filter_rules`, `proxypermit_filter_changed_timestamp_seconds` | Number of rules that work now, and the last change |
| `proxypermit_filter_list_domains` | Active domains from [filter lists](filter-lists.md) |
| `proxypermit_certificate_expires_timestamp_seconds` | End of the console certificate and the internal HA certificate |
| `proxypermit_disk_free_ratio` | Free part of the disk, from 0 to 1 |
| `proxypermit_virtual_ip_active` | 1 on the node that has the virtual IP address |

A measurement without a known value is left out. The `tinyproxy` counters come from
Tinyproxy's own statistics page. With an allowlist, they appear only after you add the
rule `tinyproxy.stats`. Everyone who can use the proxy can then open that page and see
the same five numbers. The counters start again when Tinyproxy restarts, which
Prometheus takes into account.

Example alerts:

```yaml
groups:
  - name: proxypermit
    rules:
      - alert: ProxyPermitUnreachable
        expr: up{job="proxypermit"} == 0
        for: 5m
      - alert: ProxyPermitNeedsAttention
        expr: proxypermit_check_ok == 0
        for: 5m
      - alert: ProxyPermitCertificateExpires
        expr: proxypermit_certificate_expires_timestamp_seconds - time() < 14 * 86400
```

**Replace token** ends the old token at once. After you restore an encrypted
backup, the token from that time works again. Monitor both nodes of an HA pair on their own
address, not on the virtual IP address.

## Backup and restore

A backup from the console holds your settings and rules. A copy of the server files also
holds what belongs to that one machine, such as keys and certificates.

### Back up and restore from the console

Under **Settings → Backup and updates → Backup and restore**, a system administrator downloads one file
with the configuration of this node:

| Part | In the file | Restored from the console |
| --- | --- | --- |
| Filter rules | The complete list with descriptions | Yes |
| Filter lists | The addresses, options and exclusions, not the domains. A new list waits for your review again | Yes |
| Proxy configuration | Limits, access rules, filter mode, upstreams and logging. Proxy passwords only in an encrypted backup | Yes |
| House style | Name, logo, colour and sign-in text | Yes |
| Notifications | Encrypted backup only, with the mail password and webhook address | Yes |
| Connections | Encrypted backup only: company account, RADIUS, access for Prometheus and the central log server, with their secrets | Yes |
| Users and roles | Encrypted backup only, with password hashes and 2FA secrets | Yes |
| Server settings | Portable choices from `.env`, such as retention periods and sign-in limits | The update server, sign-in protection, retention and privacy; for the others the console shows the lines to set |

**Encrypted with a passphrase** protects the whole file with a passphrase of at least 12
characters (scrypt and AES-256-GCM). Store the passphrase separately: without it,
nobody can open the file. **Readable text** never holds accounts or passwords, but
anyone with the file can read the rest, such as your filter rules and network ranges. If the
address of a filter list contains a question mark, it may hold a key and needs an encrypted file.

Clear a part under **Contents** to leave it out, for example **Filter rules** when you
only want to copy the settings to another server. The name of such a file ends in
`-partial`. Keep an encrypted backup with every part to replace a server.

To restore, choose **Restore backup** and select the file. The console shows what
would change per part; nothing changes until you choose the parts and confirm with
your password and optional 2FA. If Tinyproxy does not accept the result, every part
returns to its previous state. The previous rules also remain under **History**.

- Company and RADIUS accounts are not in the file; they return when people sign in.
- Your own account stays as it is. Accounts that are not in the backup are removed, and accounts that change have to sign in again.
- A connection that is not in the backup stays as it is. After restoring the company account or RADIUS, people sign in again through it. Only a local administrator can restore connections.
- Rules for another filter mode are restored only together with the proxy configuration. Otherwise an allowlist could become a blocklist. If the backup has no proxy configuration, set the same mode first.
- Listener addresses, ports, file paths, certificates, encryption keys, the anti-lockout profile, the HA pairing, the redirect from `http://`, logs and change history are not in the file. A new server gets those from the installer.
- On a paired cluster, restore filter rules and proxy configuration on the node that manages the rules; the other node receives them. Restore accounts, house style, notifications and connections on each node. [Accounts from node A](high-availability.md#use-the-same-accounts-on-both-nodes) are in the backup of A only.

To replace a server, install ProxyPermit on the new one, sign in with the account the
installer creates and restore the complete backup. Then set the server settings shown,
and test sign-in and proxy traffic. Downloads and restores are in the audit log as
`backup_created` and `backup_restored`.

### Make backups automatically

Under **Settings → Backup and updates → Automatic backup**, a system administrator lets ProxyPermit make an
encrypted backup with every part, every day or every week. Choose the time in the time zone
of the server, and how many backups stay on the server.

1. Choose **Set up**, and then the moment and the number.
2. Enter a passphrase and keep it in a password manager. You need it to restore, and nobody can recover it: ProxyPermit stores a key made from it, not the passphrase itself.
3. Choose where a copy goes. A backup on the same server does not help when that server is lost.
4. Save, and choose **Back up now**. The console shows whether the file was made and sent.
5. Download one file under **Backups on this server** and open it with **Restore backup**. You see the differences without changing anything.

| Copy to | What you need |
| --- | --- |
| SFTP | An account on a server with SSH, and an existing folder. Add the public key that the console shows to `~/.ssh/authorized_keys` of that account. Choose **Check server** and compare the fingerprint with the server itself: ProxyPermit sends nothing to a server with another key. |
| WebDAV, such as Nextcloud | The `https://` address of an existing folder, a user name and an app password. The certificate must be trusted by this server. |

- Use an account for backups only, with access to that one folder. For SFTP, `restrict` and `command="internal-sftp"` before the key in `authorized_keys` leave only file transfer.
- ProxyPermit never removes files on the other system. Decide there how long they stay.
- When a copy cannot be sent, ProxyPermit tries again every hour and makes the next backup as planned. [Notifications](#receive-notifications) tell you about it.
- A change of the passphrase applies to new files. Keep the old one for as long as you keep the older files.
- On two servers, set this up on each node. The name of the file contains the name of the node.
- These settings are not part of a backup. Enter them again on a new server.

The audit log shows `automatic_backup_changed`, `automatic_backup_created`,
`automatic_backup_sent` and `automatic_backup_downloaded`.

### Back up the files of the server

Include these folders in the regular backup of the server:

| Folder | Contents |
| --- | --- |
| `/etc/proxypermit` | Settings, keys and certificates |
| `/var/lib/proxypermit` | Accounts, house style and the choices made in the console |
| `/etc/tinyproxy` | Proxy configuration, filter rules and their history |
| `/etc/keepalived` | The shared address, only with two servers |

A different path may be set in `/etc/proxypermit/.env`. These files contain password
hashes, 2FA secrets and keys, so limit who can read the backup. Keep a copy on another
system and try out a restore once.

The installer also makes a backup before every upgrade and shows its name. Use it to
[return to the previous version](installation.md#restore-from-a-backup).

## Updates

The console tells you when there is a new version, and can install it for you.

### Update notice

Once a day the console looks for a new version. System administrators then see a notice in the sidebar and under
**Settings → Backup and updates → Updates**, where you can also check at once. Nothing is installed by itself.

Only the version number is sent. If a check fails, the console tries again after an hour. A stable installation
hears only about stable releases and cannot install a test version (with `-dev` in its number) from the console. A test
version also hears about newer test versions, and about the stable release once it is out.

Choose **Update server** on the Updates card to turn the check off, for example on an
offline network, or to get releases from another server:

1. Choose **Another server** and paste the address of the repository, such as
   `https://git.example.org/team/proxypermit`. GitHub, Gitea and Forgejo work.
2. Confirm with your password and, if enabled, your authenticator code. The console
   reads the releases first and saves nothing when that fails.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Choosing another update server](../assets/en/update-server.png){ loading=lazy width="496" height="486" }
<figcaption>The address of the repository is enough; the console finds the releases.</figcaption>
</figure>

[Update from the console](#update-from-the-console) uses the same server, but installs
only releases that are signed with a key the installed version trusts. A copy of the
official releases keeps its signatures; a fork signs with its own key. The choice
applies to one node and is in the audit log as `update_source_changed`.

??? note "Set this in the configuration file"

    `UPDATE_CHECK=false` in `/etc/proxypermit/.env` turns the check off. `UPDATE_SOURCE` sets another address: the
    HTTPS address of the latest release in the format of GitHub, Gitea or Forgejo, such as
    `https://git.example.org/api/v1/repos/team/proxypermit/releases/latest`. Restart `proxypermit` after a change. A
    choice in the console goes first.

### Update from the console

A system administrator can install a release that the maintainer has signed:

1. Open **Settings → Backup and updates → Updates** and read the release notes.
2. Choose **Download and verify**. The node downloads the archive, checks the
   signature against the keys of the installed version, and shows the plan of the
   installer. Nothing is installed yet.
3. Choose **Review and install** within 30 minutes and confirm with your password
   and, if enabled, your authenticator code.
4. Wait a few minutes. The console restarts and the page continues by itself. The
   proxy can also restart briefly. Then choose **Reload page**.

The console runs the regular installer, with the same tests, backup and
automatic restore when the installation fails. The backup name is in the system
log, for a later [rollback](recovery.md). The audit log records who
verified and installed which version, and how it ended.

This does not work when:

- the release has no signature or is not newer than the installed version;
- the node belongs to a protected cluster; use
  [rolling maintenance](protected-ha.md#maintenance);
- the console is opened over plain HTTP, except through a local SSH tunnel;
- the installed version is 1.4.3 or older, or contains no signing key. Upgrade
  once with the installer first.

On an unprotected HA pair, update each node from its own console.

**Is this safe?** The console itself has no root rights. It can only start one fixed job, which checks the
administrator, the version and the signature again. Someone who changes the download or the release page therefore
cannot get anything installed. You do rely on the maintainer: a release signed with their key runs with root rights.

### Maintenance on an OS-protected cluster

Does your cluster use [protected HA](protected-ha.md)? Then use
[the maintenance steps on that page](protected-ha.md#maintenance) for updates, for returning to an older version and after
an interrupted upgrade.

## Anti-lockout profile

The anti-lockout profile makes sure that you cannot shut yourself out. It holds the networks
you manage the server from and the ports for SSH and the console. Changes in the console, or
rules that arrive from the other node, cannot remove that access.

The installer asks for these values. To set or extend them later, use the addresses and
ports that the server itself sees: with a reverse proxy, use its port, and with address
translation (NAT), the translated address. Keep a second session open while you do this.

```sh
sudo bash install.sh --upgrade --install-dir /opt/proxypermit \
  --management-cidr 192.0.2.8/32 --management-ssh-port 22 \
  --management-web-port 443 --plan
```

Check the plan and repeat the command with `--apply`. You can give the network and port
options more than once. Never use `0.0.0.0/0` or `::/0`: that opens management to everyone.

What the installer does with it:

- It stores the profile in `/etc/proxypermit/access-safety.json`. The console can read this
  file, but not change it.
- It adds firewall rules named `ProxyPermit SAFETY IN - ...` before your other UFW rules. It
  does not turn UFW on or change its default policy.
- It keeps an `Allow` line for your management networks at the top of the Tinyproxy access
  rules, because [Tinyproxy uses the first rule that matches](https://github.com/tinyproxy/tinyproxy/blob/master/src/acl.c).
  This line belongs to the node and is not copied to the other one.

New options add networks and ports; they never remove any. To remove an old one, change the
profile, the `Allow` line and the UFW rules together on the server, and test a second session
before you close the first. An administrator with root access can always bypass the profile.

### Why several nodes can show the same address

The profile lists the addresses you manage **from**, not the address of the node. Behind a
shared router or reverse proxy, every node sees the same source address, so the same value on
several nodes is normal. In that case, also limit access on that router or proxy.

## Investigate a problem

Start in the console with **Live logs**: filter by source and level, or choose **Search
server** to include older records. [Logging](logging.md) explains searching and how long
records are kept. [Troubleshooting](troubleshooting.md) lists common problems for every user.

On the server, these commands show the services and their messages:

```bash
sudo systemctl status proxypermit.service tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit -u proxypermit.service -n 100 --no-pager
sudo journalctl --namespace=proxypermit-traffic -u tinyproxy.service -n 100 --no-pager
# With two servers
sudo systemctl status keepalived.service --no-pager
ip -br -4 address
sudo journalctl --namespace=proxypermit -u keepalived.service -n 100 --no-pager
```

| Problem | Check |
| --- | --- |
| Signing in is temporarily blocked | Wait until the lockout ends. Set the limits under **Settings → Users and sign-in → Sign-in protection**. |
| The console cannot be reached | The service `proxypermit.service`, its port, and the SSH tunnel or reverse proxy. |
| The proxy unexpectedly answers `HTTP 403` | The allowed client networks, the filter mode, the rule itself, and whether the change is active. |
| The shared address does not move | Which node has it (`ip -br -4 address`), the Keepalived messages, and whether the nodes can reach each other. |
| The nodes have different rules | **Settings → High availability → Policy synchronization** on both nodes. |
| The console reports that quorum and fencing are not configured | Normal for ordinary HA; see [what it protects against](high-availability.md#understand-failover-protection). |

## When the console loses its connection

Every open page checks whether it can still reach the console. If not, a notice shows whether
your browser is offline or the console does not answer. It tries again every five seconds.

- What you typed stays on the page, so keep the tab open.
- You cannot save or open another page until the connection is back.
- Nothing is repeated by itself. Was the connection lost while saving? Check first whether the
  change was made.

This notice is about the console. The proxy can keep working in the meantime.

## What ProxyPermit does not do yet

- **Ordinary HA cannot rule out two active nodes.** See
  [failover protection](high-availability.md#understand-failover-protection).

The [verification report](verification.md) shows on which systems ProxyPermit has been tested.
