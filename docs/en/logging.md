# Logging, privacy and retention

[Nederlands](../nl/logging.md) · [Documentation](README.md)

## What is retained

Managed installations use these defaults. Age limits are maximum retention
windows, not a promise that every record remains available for that duration.
A storage limit can remove older records sooner.

| Source | Age | Storage control |
| --- | --- | --- |
| Administrative and authentication audit | 30 days | 2 MiB active file and five numbered backups: up to 12 MiB of record content |
| ProxyPermit and managed Keepalived diagnostics | 30 days | Dedicated `proxypermit` journal namespace, 100 MiB budget |
| Tinyproxy diagnostics and optional traffic logs | 7 days | Dedicated `proxypermit-traffic` journal namespace, 32 MiB budget |

Audit cleanup checks record timestamps, including the active file and every
numbered archive. It runs hourly and before writes when cleanup is due, so a
quiet active file does not retain old personal data indefinitely. Malformed
records without a reliable timestamp are removed during maintenance; only a
count is reported. Rotation, cleanup and archive reads share a process-safe
lock. Oversized audit files and excess backups are reduced to the configured
storage limits, keeping the newest complete records.

Journal storage is persistent. Journal segments rotate at least hourly;
an hourly timer rotates and vacuums only the two owned namespaces. Deletion is
at file granularity, so physical deletion can lag the configured age until the
next rotation/cleanup. The GUI applies the age cutoff to individual records.
A powered-off host catches up when its persistent timer runs after startup.
See [journal retention settings](https://manpages.ubuntu.com/manpages/noble/man5/journald%40.conf.5.html).

New installations use Tinyproxy `LogLevel Warning`: request/connection logging
is not enabled by default. Existing native configuration survives upgrades.
`Notice` adds the names of blocked destinations, and is needed for a
[filter reload](administration.md#optional-filter-reload).
Enabling `Connect`, `Info`, or `Debug` can record client IPs, destinations and
other personal information in Tinyproxy's native logs. Interface masking is
not erasure of those original records.

## Keep logs in view

On wide screens, the log window can float or dock below the page. A floating
window can be moved by its title bar or with Alt+Shift+arrow keys (Alt+Shift+Home
recenters it) and resized from its lower-right corner. The button next to the
dock button maximizes the window and restores its size. With that button
focused, the arrow keys resize the window; Shift takes larger steps and Home
restores the default size. The browser
remembers the size. Choose the dock button next to the close
button to pin the logs below the page, as a hypervisor console shows its task
log. The page above stays usable, and the panel continues as you left it when
you move to another page in the same tab, including filters, pause and reading
position. You can drag its upper edge or use the arrow
keys on it to change its height. On narrow screens, logs always open as a
full-width window.

## Search, dates and archives

Live logs open with 100 records per page and a recent scan of up to 1,000
records per source. Choose **Browse retained logs** for a larger scan without
automatic refresh. **Search server** and **Date range** also search retained logs.
A search counts only matching records toward each source's scan limit, so an
older match in an archive is still found when many newer records do not match.
The same applies to the level filter: audit records are filtered while reading,
and the journal selects records by priority. Console warnings and errors written
at an ordinary priority are found by their level in the message, so they are
not missed. Where systemd supports
it, the journal performs the text match itself; searches that could match
masked addresses, redacted values or the date, level or source columns use a
regular scan instead.

The footer shows when your browser last fetched the results. If the connection
drops or a refresh fails, the displayed records stay visible and are marked as
potentially out of date. When the server is reachable again, live logs resume
if automatic refresh is enabled. With refresh paused, use **Refresh now**.
Automatic refresh also waits while you scroll back or open a log entry.
Return to the top and close any expanded entry to follow the newest logs again.
Between full reads, live refresh requests a short overlapping time window so
repeated warnings still have the correct count. **Refresh now** reads the full
recent page. Automatic refresh also uses a full read about once a minute, or
sooner when an update is incomplete. Separate Tinyproxy file logs use full
reads so rotation and gzip archives stay visible.
On a node or signed-in user change, the browser reads the full page to avoid
mixing records from different views.

Open **Live logs → Date range**, enter local start/end times and apply.
The browser sends UTC timestamps. History pauses automatic refresh; **Back to
live** clears the date range. Source, severity and text filters combine with
the date range. Numbered audit backups and archived journal segments are
searched alongside active logs.
After reading an audit archive, the server remembers its timestamp range in
memory. Later queries can skip unchanged archives outside the requested period.
When you select one source, the journal query also narrows to its systemd
units before applying the scan limit.

Pagination uses a fixed upper timestamp so newly arriving records do not push
older pages around. Rotation is serialized with audit reads. Retention can
still remove records while browsing; this is not a permanent snapshot.
Queries have record, byte and time limits. An incomplete-result notice means
that a source was unreadable, a record was malformed, or a scan limit was
reached. Narrow the date range and check source permissions. A bounded result
count is not the total size of all retained history.

The viewer groups repeated client certificate-trust warnings within each minute
and shows the count with a short explanation of client CA trust. Successful periodic cluster-status start/finish messages
are hidden by default. Recognized TLS failures involving certificate validity,
certificate rejection or negotiation are labeled individually. Their original
redacted messages and severities stay visible, as do failed status jobs.
Choose **Display and export → Show routine and repeated messages**, or search
for text, to see individual records. This only changes the view: it does not
delete journal entries or weaken certificate validation. Page downloads follow
the current view; enable individual records before downloading them if needed.

The reader also supports the standard Tinyproxy file
`/var/log/tinyproxy/tinyproxy.log` and numbered/gzip backups. File logging has
its own operator/package logrotate policy; the namespace policy does not
expire those files. Other custom file paths are not exposed through the GUI.
They require an operator-managed reader and retention policy. Do not configure
multiple rotation jobs for one file, and avoid `copytruncate` for audit logs:
[logrotate documents the possible loss window](https://man7.org/linux/man-pages/man5/logrotate.conf.5.html).

## Administrative background operations

Management HTTPS jobs, local cluster preparation and HA setup run in a root
service after a system administrator queues them. The audit log records the
request at once (`management_https_queued`, `cluster_web_preparation_queued`,
`ha_setup_requested`). When the service reports a final phase, a second record
`admin_operation_finished` follows exactly once. It carries the requester's
username and role, the operation, its action, the same `request_id` and an
`outcome`:

- `completed`: the operation finished; a prepared HTTPS certificate counts as
  completed.
- `requires-recovery`: the operation failed or stopped reporting. The record is
  a warning; follow the recovery steps for that operation, such as
  [HTTPS renewal and recovery](management-https.md#renewal-and-recovery).

The outcome is recorded when an administrator next opens a status page, or
within 30 seconds of the next console request, also after the console restarts
for HTTPS activation. An operation without a final phase after one day is
recorded as `requires-recovery`. Its path and IP fields are `-`, because the
record does not come from the request that queued it.

Temporary rule management on node B uses the same records for its root job. It
adds `policy_takeover_queued` and `policy_takeover_finished` on B, and
`policy_handback_accepted`, `policy_handback_conflict` and
`policy_handback_resolved` on A, all with the `request_id` of the takeover.

## Personal data and the notice

Audit records retain the administrator username, event, time and necessary
change metadata for accountability. Defaults mask IPv4 to /24 and IPv6 to /64
before audit storage, except for
[sign-in attempts on new installations](#sign-ins-and-ip-addresses). Rule payloads use a keyed digest; descriptions are not
copied into default audit records. Passwords, OTPs, tokens, cookies and
Authorization fields are excluded. Audit records are not also copied to the
operational journal. The unused, unbounded full-rule addition log is no longer
written; managed maintenance expires old records in its standard state path.

Historical log responses and exports have defense-in-depth redaction for
credentials and URL query strings. This does not delete the source records.
Downloads leave the managed retention boundary: store them securely and erase
them under your organization's policy. Log access requires an authenticated
administrator. The application has no public log endpoint.

A short notice appears at sign-in and in the log viewer. `/privacy` is public
and describes categories, purposes and configured periods without disclosing
accounts or network topology. Set the organization's actual contact and policy
under **Settings → Sign-in protection and privacy**, or in `.env`:

```dotenv
PRIVACY_CONTACT=privacy@example.com
PRIVACY_POLICY_URL=https://example.com/privacy
```

The deployment organization determines the controller, lawful basis,
recipients, rights procedure and any other information required by its actual
processing. Complete the organization notice before production. This is not a
consent prompt or a claim of automatic GDPR compliance. The GDPR requires
purpose-based minimization and storage limitation; it does not prescribe a
universal log retention period. See [GDPR Articles 5 and 13](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/)
and the [Data Protection Commission explanation](https://www.dataprotection.ie/en/faqs/responsibilities-data-controllers/how-long-should-personal-data-be-held-meet-obligations-imposed-gdpr).

Logging the web traffic of employees is monitoring of staff. Before
production, check whether a data protection impact assessment (DPIA) is
required under [GDPR Article 35](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/):
supervisory authorities, including the Dutch Autoriteit Persoonsgegevens, list
systematic monitoring of employees among the processing that needs one. In the
Netherlands, a works council must also consent to a system that can monitor
staff behaviour and to rules on employee personal data
([Article 27(1)(k) and (l) of the Works Councils Act](https://wetten.overheid.nl/BWBR0002747)).
The retention periods and the `masked` and `hash` modes above help with
minimization; they do not replace either step.

## Sign-ins and IP addresses

**Settings → Sign-ins** lists successful and failed sign-ins on this node: the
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

Change it under **Settings → Sign-in protection and privacy**; it works at once. You can
also edit `/etc/proxypermit/.env` and restart `proxypermit.service`, but a choice made
in the console goes first. Only new sign-ins change. With `LOG_IP_MODE=masked`, the general logs keep showing
shortened addresses, also for sign-ins. The full address is then visible only in
the sign-in list and in the protected audit file on the host. A full address is
personal data: record the security purpose in your privacy policy. `/privacy`
mentions it automatically.

## Configure and verify

Settings shows the configured periods. Change `/etc/proxypermit/.env` and run
an installer upgrade to regenerate the journal policy and timers:

```dotenv
AUDIT_LOG_RETENTION_DAYS=30
LOG_RETENTION_DAYS=30
PROXY_TRAFFIC_RETENTION_DAYS=7
AUDIT_LOG_MAX_BYTES=2097152
AUDIT_LOG_BACKUP_COUNT=5
LOG_IP_MODE=masked
SIGNIN_IP_MODE=
AUDIT_ENTRY_MODE=hash
HTTP_ACCESS_LOGS=false
```

`LOG_IP_MODE`, `SIGNIN_IP_MODE` and `AUDIT_ENTRY_MODE` can also be changed
[in the console](administration.md#sign-in-protection-and-privacy), without an installer
upgrade.

`LOG_IP_MODE=full` and `AUDIT_ENTRY_MODE=full` are explicit choices that increase
personal data collection. `hash` is pseudonymization, not anonymization.
Gunicorn access logging is disabled by default; if explicitly enabled, it
omits client addresses and request query strings. External reverse proxies
need their own access-log and retention settings.

```bash
sudo bash install.sh --upgrade --plan
sudo bash install.sh --upgrade --apply
systemctl list-timers 'proxypermit-*-retention.timer'
systemctl show proxypermit-audit-retention.service -p Result -p ExecMainStatus
systemctl show proxypermit-journal-retention.service -p Result -p ExecMainStatus
sudo journalctl --namespace=proxypermit --disk-usage
sudo journalctl --namespace=proxypermit-traffic --disk-usage
```

The upgrade restarts local Tinyproxy and managed Keepalived to attach their
logging namespace. Upgrade HA peers one at a time. A policy reduction can
permanently remove logs; application rollback does not recover expired logs.
Retention jobs reference a retained release and continue after a normal
uninstall, which preserves logs, configuration and releases. Do not remove
that release while the audit-retention service still references it.

**Upgrade boundary:** previous host journal/syslog records, custom log files,
configuration/recovery backups and exported downloads are not silently erased
or brought under these timers. Review their existing retention separately.
The installer never vacuums the default host journal. This preserves other
services' records. Manually deployed/legacy installations must configure their
own storage retention; the public notice identifies that unmanaged state.

## Local health checks and connection noise

Managed HA now uses a bounded HTTP request to Tinyproxy's configured internal
statistics host. The root-owned helper runs as the existing `proxypermit` account
so it can read the protected native configuration; it sends no proxy passwords.
A listening but non-responsive proxy fails the check. HTTP 401/403/407 responses
still prove responsiveness when authentication or local ACLs restrict access.
This does not prove upstream connectivity or correct end-to-end filtering.

Successful, identifiable local probe traffic is hidden from the standard log
query. Enable **Show health checks** or search explicitly to include it. Records
remain retained under the existing 7-day traffic policy. Warnings, errors, remote
clients and unmatched historical socket failures are never hidden by this rule.
Correlation requires the unredacted loopback address, process and descriptor;
redacted network prefixes alone cannot establish that a request was a probe.

The installer migrates recognized old helpers and the exact managed Keepalived
configuration together, preserving ownership, permissions and rollback snapshots.
Custom helpers/configurations require operator review and are left unchanged.
The source-only listener helper remains available for compatibility testing.
Keepalived uses two failed checks before FAULT and two successful checks before
recovery; actual timing also depends on VRRP and host scheduling. See the
[Keepalived reference](https://keepalived.org/documentation/keepalived-conf/) and
[Tinyproxy statistics-host documentation](https://tinyproxy.github.io/).
