# Logging, privacy and retention

[Nederlands](../nl/logging.md) · [Documentation](README.md)

This page explains which logs ProxyPermit keeps, how you search them, and what to arrange for privacy.

| What do you want to do? | Go to |
| --- | --- |
| Find an event | [Search the logs](#search-dates-and-archives) |
| See who signed in and from where | [Sign-ins and IP addresses](#sign-ins-and-ip-addresses) |
| Keep a copy on a log server or in a SIEM | [Send the audit log](#send-the-audit-log-to-a-log-server) |
| Know what is recorded about people | [Personal data](#personal-data-and-the-notice) |
| Change how long logs are kept | [Change the settings](#configure-and-verify) |

## What is retained

| Log | Kept for | Storage limit |
| --- | --- | --- |
| Audit log: who signed in or changed something | 30 days | 12 MiB |
| Messages of ProxyPermit and Keepalived | 30 days | 100 MiB |
| Messages and optional traffic of Tinyproxy | 7 days | 32 MiB |

These are maximums: when a storage limit is reached, the oldest lines go first. An hourly job removes
expired lines, also from archives. If the server was off, it catches up after the start. Only the logs of
ProxyPermit are cleaned up, never those of other programs.

**Which traffic is recorded?** That depends on `LogLevel`. Change it under **Proxy configuration → Choose what is recorded**:

| Level | Records |
| --- | --- |
| `Warning` | Problems only. Default for a new installation. |
| `Notice` | Also the names of blocked destinations. Needed to [reload filters](administration.md#optional-filter-reload). |
| `Connect` or `Info` | Also the addresses of devices and the destinations they visit. This is personal data. |

An upgrade keeps your own level.

## Keep logs in view

On a wide screen, the log window can float above the page or be docked below it.

- **Move:** drag the title bar, or press Alt+Shift with an arrow key. Alt+Shift+Home centres the window.
- **Resize:** drag the lower-right corner, or use the button that maximizes the window. With that button
  selected, the arrow keys also work.
- **Dock:** choose the button next to the close button. Drag the upper edge to change the height.

A docked window stays open when you go to another page, with the same filters and position. The browser
remembers the size. On a narrow screen, logs always fill the width.

## Search, dates and archives

**Live logs** opens with the newest lines and refreshes by itself. To look further back:

- **Search server** searches all logs that are kept, including archives.
- A search reads the system journals for at most four seconds, so the console stays available. When it
  needs longer, you see the newest matches and a notice that the results are incomplete. Choose a source
  or a shorter period to search further back.
- **Date range** shows a period in your own time zone. **Back to live** returns to the newest lines.
- **Browse retained logs** goes through older lines without a search.

You can combine these with the filters for source, severity and text.

**Refreshing pauses** while you scroll back or have a line open. Return to the top and close the line to
continue. The footer shows when the logs were last fetched. If the connection fails, the lines stay visible
and are marked as possibly out of date.

**Incomplete result?** The console says so when a source could not be read or when there was too much to
search at once. Choose a shorter period or one source. The number of results shown is therefore not always the
number of lines that exist.

**Some lines are grouped or hidden** to keep the view clear:

| Lines | How to see them |
| --- | --- |
| Checks by the server itself | **Show health checks** |
| Repeated warnings about a certificate that a client does not trust, and routine start and finish lines | **View and export → Show routine and repeated messages** |

Warnings, errors and failed checks are always shown. A download contains what you see on the page.

**Logs in a file:** the console also reads `/var/log/tinyproxy/tinyproxy.log` and its archives. Your system's
own log rotation decides how long that file is kept. Other locations are not shown in the console.

## Send the audit log to a log server

ProxyPermit can send a copy of the audit log to a central log server or SIEM, such as rsyslog, syslog-ng,
Graylog, Splunk or Microsoft Sentinel with its log forwarder. The copy stays available when the node is lost, and someone who
takes over the node cannot erase it. This is off by default. Only a system administrator can change it.

1. On the log server, open an input for syslog over TLS. The usual port is 6514.
2. Open **Settings → Notifications and logs → Central log server** and choose **Set up**.
3. Enter the server and port. If its certificate comes from your own CA, paste the CA certificate.
4. Choose **Send test message** and check on the server that `audit_forward_test` arrived.
5. Save and confirm with your password.

New records follow within a minute. What was recorded earlier is not sent. The last record that a server receives tells who
turned this off or chose another server.

| Setting | When to use it |
| --- | --- |
| TLS | Always, if the server supports it. ProxyPermit checks the certificate and the name of the server. |
| TCP or UDP | Only on a network that you trust: others can read the records. With UDP, nobody notices a lost message. |
| End every message with a new line | When messages stay away or stick together, for example in Splunk or Logstash. Without this, the length comes before each message (RFC 6587). |

**What does the server receive?** One syslog message (RFC 5424) per record, with the program name `proxypermit`, the event as
message type and all fields as JSON, including user names and [IP addresses](#personal-data-and-the-notice). Only the audit
log is sent, not the traffic of Tinyproxy. You decide on the server how long it keeps the copy; tell your users if that is
longer than on the node.

**When the server is down**, records wait on the node and follow later. After 15 minutes you get a
[notification](administration.md#receive-notifications), if you use those. Records still expire on the node after the normal
retention period; the console says so when that happened before they were sent. A server does not confirm that it stored a
message, so records from the last moments before a failure can be missing or arrive twice. Each record has its own `id`.

On an HA pair, set this up on both nodes. An encrypted [backup](administration.md#backup-and-restore) includes the settings.

### Search by field in Graylog

Use a **Syslog TCP** input with TLS. It accepts messages with a length and with a new line. Graylog puts the event and the
JSON in one text field. To search by user or event, create this pipeline rule and connect the pipeline to the stream that
receives the messages:

```text
rule "ProxyPermit audit log"
when
  to_string($message.application_name) == "proxypermit"
then
  let json = regex("(\\{.*\\})$", to_string($message.message));
  set_fields(to_map(parse_json(to_string(json["0"]))), "proxypermit_");
end
```

After that, `proxypermit_event:login_failed` finds failed sign-ins, for example. The other fields start with `proxypermit_`
too.

## Administrative background operations

Some actions continue in the background, such as setting up HTTPS or HA. The audit log then has two lines:

1. the request, for example `management_https_queued`, `cluster_web_preparation_queued` or
   `ha_setup_requested`;
2. the result, `admin_operation_finished`, with who asked for it and the same `request_id`.

`outcome` in the second line is `completed`, or `requires-recovery` if the action failed or reported nothing for
a day. In the latter case, follow the recovery steps of that action, such as
[HTTPS renewal and recovery](management-https.md#renewal-and-recovery). The result is recorded when someone
next uses the console. The path and IP address are `-`, because no visitor caused this line.

When B temporarily manages the rules, B records `policy_takeover_queued` and `policy_takeover_finished`. A
records `policy_handback_accepted`, `policy_handback_conflict` and `policy_handback_resolved`. All have the same
`request_id`.

## Personal data and the notice

| Item | In the audit log |
| --- | --- |
| User name, time and action | Yes, to show who changed something |
| IP address | Shortened to the network by default, except for [sign-ins on new installations](#sign-ins-and-ip-addresses) |
| Contents of filter rules | As a code by default; descriptions are not recorded |
| Passwords, 2FA codes, tokens and cookies | Never |

Only people with an account can read the logs. A downloaded log is no longer deleted automatically: store it
with care and delete it in time.

**Tell people about it.** A short notice appears when signing in and in the log window. The page `/privacy`
explains what is recorded and for how long, without showing names or addresses. Add your own contact and policy
under **Settings → Notifications and logs → Logs and privacy**.

**Before you put it into use**, arrange what the law requires in your organization. ProxyPermit helps with
limited storage and shortened addresses, but does not make an installation GDPR compliant by itself.

- Decide who is responsible, for what purpose and on what legal basis you keep the logs, and who may see them
  ([GDPR Articles 5 and 13](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/)). The law does not set a fixed
  period; see the
  [explanation of the Irish regulator](https://www.dataprotection.ie/en/faqs/responsibilities-data-controllers/how-long-should-personal-data-be-held-meet-obligations-imposed-gdpr).
- Do you record web traffic of employees? Check whether a data protection impact assessment (DPIA) is required
  ([GDPR Article 35](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/)). Regulators, including the Dutch one,
  name systematic monitoring of employees as an example.
- In the Netherlands, the works council must consent to a system that can monitor employees
  ([Works Councils Act, Article 27(1)(k) and (l)](https://wetten.overheid.nl/BWBR0002747)).

## Sign-ins and IP addresses

**Settings → Users and sign-in → Sign-ins** lists successful and failed sign-ins on this node: the
user, time, IP address, browser and operating system family, and whether 2FA or
RADIUS was used. System administrators see every account; other users see only
their own. The list comes from the audit log and follows its retention period.

- **New address** marks a sign-in from an address that user did not use before
  within the retention period. A changed address can be harmless, for example
  through DHCP or a VPN.
- A name that is not an existing account is shown as **Unknown username**, because
  people sometimes type a password there. The audit log keeps the entered text.
  A name that did sign in before is shown with **Removed account**.
- Behind a reverse proxy, the address is only correct when the trusted proxy
  headers are configured. Otherwise you see the address of the proxy itself.
- Names from `CLIENT_IP_MAP_PATH` or `CLIENT_IP_MAP_JSON` appear next to full addresses.

`SIGNIN_IP_MODE` controls the address of sign-in attempts separately from other
events:

| Value | Recorded for sign-in attempts |
| --- | --- |
| `full` | The full address. Default for new installations. |
| `masked` | The network only: /24 for IPv4, /64 for IPv6. |
| `hash` | A code; the same address always gives the same code. |
| empty | Follows `LOG_IP_MODE`. Upgraded installations keep this. |

Change it under **Settings → Notifications and logs → Logs and privacy**; it works at once. You can
also edit `/etc/proxypermit/.env` and restart `proxypermit.service`, but a choice made
in the console goes first. Only new sign-ins change. With `LOG_IP_MODE=masked`, the general logs keep showing
shortened addresses, also for sign-ins. The full address is then visible only in
the sign-in list and in the protected audit file on the host. A full address is
personal data: record the security purpose in your privacy policy. `/privacy`
mentions it automatically.

## Configure and verify

You change how addresses and rules are recorded, and how long logs stay,
[in the console](administration.md#sign-in-protection-logs-and-privacy). An hourly cleanup applies the periods.

Logs also have a size limit, so on a busy proxy older lines can disappear before the period ends: 100 MB for
the management logs, 32 MB for the proxy traffic, and about 12 MB for the audit log. To keep a longer audit log,
raise its limits in `/etc/proxypermit/.env` and restart the console with
`sudo systemctl restart proxypermit`, or [send it to a log server](#send-the-audit-log-to-a-log-server):

```dotenv
AUDIT_LOG_MAX_BYTES=2097152
AUDIT_LOG_BACKUP_COUNT=5
```

A shorter period deletes older logs for good; restoring a backup does not bring them back. **Settings** shows the
active periods. Check the cleanup and the space in use with:

```bash
systemctl list-timers 'proxypermit-*-retention.timer'
systemctl show proxypermit-audit-retention.service -p Result -p ExecMainStatus
systemctl show proxypermit-journal-retention.service -p Result -p ExecMainStatus
sudo journalctl --namespace=proxypermit --disk-usage
sudo journalctl --namespace=proxypermit-traffic --disk-usage
```

**Not cleaned up by ProxyPermit:** logs from before the installation, log files you set up yourself, backups,
downloads, and the logs of a reverse proxy in front of the console. Arrange a period for those yourself. If you
let another program rotate the audit log, avoid `copytruncate`, because
[lines can then be lost](https://man7.org/linux/man-pages/man5/logrotate.conf.5.html).

After you remove the console, the cleanup of the remaining logs continues. It uses the last installed release in
`/opt/proxypermit/releases`, so leave that folder in place.

## Local health checks and connection noise

With two servers, each node checks every few seconds whether its own Tinyproxy answers. After two failed checks,
the node gives up the shared address; after two successful ones it can take it again. The check asks for the
internal status page of Tinyproxy and sends no password. An answer such as 403 or 407 also counts as working.

The check says nothing about the internet connection or your filter rules. Test those from a device.

These requests are hidden in the log window and are kept for 7 days like other traffic. If you replaced the check or
the Keepalived configuration with your own, an upgrade leaves it as it is. See the documentation of
[Keepalived](https://keepalived.org/documentation/keepalived-conf/) and [Tinyproxy](https://tinyproxy.github.io/).
