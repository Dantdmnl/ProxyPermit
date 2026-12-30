# Changelog

Historical deployments are not assigned retrospective release tags.

## [Unreleased]

- Try the console on your own computer with the new demo, `scripts/dev/demo.py`. The Windows demo now shows every function: you sign in as a
  system administrator, and all data stays in the folder of the demo.
- The guides explain how to check a download with its signature, and how to maintain the project.
- An encrypted backup with damaged content now gives a clear message instead of a general error.

## [1.5.0] - 2026-12-30

This release connects ProxyPermit to the systems your organization already uses, gives you more control over filter rules, and keeps
the proxy running better. Everything new is off until you turn it on.

**How to upgrade:** a console with 1.4.4 offers this version under **Settings → Updates**. On an HA pair, upgrade both nodes, one at a time.
The installer makes a backup first, and you can return to 1.4.4 with it.

**Check after the upgrade:**

- **Your rules.** Look in the list for warnings: Tinyproxy reads some rules differently than they look, for example `^intern portal$` with a space. Also check
  rules that you once added as `.example.com`. They are in the list as `example.com`, and need to be `*.example.com` to include the subdomains.
- **Open connections.** Every rule change now restarts Tinyproxy, which
  [ends open connections](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/administration.md#open-connections-during-a-rule-change).
  Reloading without a restart could make Tinyproxy crash and stay off.
- **A protected cluster** that you set up before 1.5: run the commands under
  [Try fencing again sooner](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/protected-ha.md#try-fencing-again-sooner) and
  [Failure timeout](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/protected-ha.md#failure-timeout-and-automatic-updates) once, after both nodes
  have this version.

**Not tested:** Microsoft Entra ID and NPS, messages in Teams, Slack and Discord, Splunk and Microsoft Sentinel, a physical phone or
tablet, and fencing on a real vCenter or on real physical servers. Protected HA remains experimental. The
[verification report](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/verification.md) shows what was tested.

**New for filter rules:**

- Subscribe to lists of domains that others keep up to date, for example against advertising, malware or phishing, up to 150,000 domains. Your own rules stay separate, and a new list or a large change waits for your approval.
- Let a rule end by itself, work only on certain days and hours, or switch it off without losing it.
- See which destinations the filter blocked, and find rules that nobody uses. The proxy must record its traffic for this, which is off by default.
- Import rules from Squid, a hosts file, Pi-hole, AdGuard or dnsmasq.
- Let Ansible, a ticket system or your own script read and change rules with a token.
- Let browsers and devices fetch the proxy settings themselves. The new guide [Set up devices](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/device-setup.md) also covers setting them up by hand.

**New for your organization:**

- Sign in with a company account through OpenID Connect, or through a RADIUS server. Local accounts keep working.
- Receive a message by email or chat when something needs attention, and a weekly summary if you want.
- Read measurements with Prometheus, and send the audit log to a central log server.
- Make encrypted backups automatically, and keep a copy on another system.
- Use the same accounts on both nodes of an HA pair.
- Set up protected HA with one guided command.

**Improved:**

- Find settings more easily. They are divided into groups, recommended steps show what to do first, and you enter your password only when you save.
- See and change the proxy settings in plain words instead of the text of the configuration file.
- Keep working during an upgrade. The installer checks the new version before it locks anything.
- Install on Ubuntu 22.04 and 26.04 too, next to Debian 12 and 13 and Ubuntu 24.04. Ubuntu 22.04 supports a standalone server only.

**Fixed, also in 1.4.4:**

- Keep the proxy running after a rule change with `LogLevel Notice` or `Connect`. Tinyproxy could crash while it reloaded its rules. It now also starts again by itself after a crash.
- Refuse rules and proxy settings that Tinyproxy cannot read, before they are published.
- Show the present role when you change someone's role. The window always started with Monitor, so saving it could take away access.
- Start HA setup again after it could not be started. The console kept saying that it was already running.
- Refuse a proxy configuration in which an `Allow` rule only seems to exist. After an invisible line break in a comment, for example from a word processor, the console read the rest as a setting. Tinyproxy does not, and lets everyone in when there is no other `Allow` rule.
- Restart the proxy once when many changes arrive together, for example from scripts. It could restart for every waiting change, and after 30 restarts in 10 seconds the server refused to start it again.
- Bring ProxyPermit back from the backup of a removal. This stopped with `No such file or directory`.
- Never offer a test version to a stable installation.

All changes are listed under 1.5.0-dev.1 to 1.5.0-dev.5 in the [changelog](https://github.com/Dantdmnl/ProxyPermit/blob/main/CHANGELOG.md). New since 1.5.0-dev.5:

**Improved:**

- Use the console with a screen reader more easily. Messages such as "Rule saved" are now read aloud, the buttons at a rule say which rule they are for, and a result is read once instead of two or three times. While you type a new rule, you hear the result when you stop typing, not after every letter.
- Close a message with the keyboard. It stays while you read it: as long as the mouse moves over it or a button in it has the focus. Messages about something that failed stay for 10 seconds instead of 5.
- Keep your place in the list of rules. After you edit, switch off or remove a rule with the keyboard, you stay at that rule or go to the next one, instead of starting at the top of the page.
- Press Enter in a new rule that is not correct yet, and the console says what is wrong. Before, nothing happened.
- On protected HA, the warning about conflicting ownership now says what it means: "Both nodes may have the virtual IP". The guide explains when it is harmless and what to do when it stays.

**Fixed:**

- Stay signed out after you sign out. If another tab asked for the status at that very moment, its answer could open the session again, also in 1.4.4. In the same way, a sign-in with a company account could end as "expired", and you could be signed out after changing your own password.
- Leave nothing behind when a temporary rule ends. If its description held an invisible line break, for example pasted from a word processor, the text after it stayed in the filter as a rule of its own. On an allowlist, that rule could permit other addresses. If you used temporary rules in a test version, look in the list for rules that you do not recognize.
- Import a hosts file, Squid list or ad blocker list with a tab before its comments. Addresses in such a comment became rules too.
- Switch off every copy of a rule when a script asks for it. If an earlier version had saved the same rule twice, the second copy kept working. Editing a rule can no longer make a copy of another one either.
- Save a change to a filter list while another list is being refreshed. The console showed an error, although it had saved the change.
- Switch off only the rules you selected. If someone else changed the list while the question "Switch off the selected rules?" was open, other rules could be switched off. The console now refuses this and shows the new list. It also reads the list again if it changes while an older answer is still on its way.
- Make one automatic backup in the night that the clock goes back, instead of two.
- Keep at least one local system administrator when someone with a company or RADIUS account restores the accounts of a backup.
- On an HA pair, a screen reader could read the unchanged state of the cluster again every ten seconds.

## [1.5.0-dev.5] - 2026-12-29

This fifth test version of 1.5 keeps the proxy running better, and gives you more control over rules: with hours, switched off for a
while, from a script, or imported from another program. Devices can now fetch their proxy settings themselves.

**Recommended if you record destinations.** With `LogLevel Notice` or `Connect`, Tinyproxy could crash during a rule change and stay off.
This version fixes that. 1.4.4 has the same problem: until you use 1.5, set `TINYPROXY_RELOAD_ENABLED=false` in
`/etc/proxypermit/.env` and restart the console with `sudo systemctl restart proxypermit`.

**To try it:** a console with 1.5.0-dev.2 or later offers this version under **Settings → Updates**. From
1.4.4, use the installer on a test server. On an HA pair, upgrade both nodes, one at a time. On a protected cluster, then run the
command under [Failure timeout](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/protected-ha.md#failure-timeout-and-automatic-updates)
once.

**After the upgrade:** look in the list of rules for the warning that Tinyproxy uses only a part of a rule, and check rules that you once added
as `.example.com`. They mean something else than you may expect. The details are under **Fixed**.

**Not tested:** Microsoft Entra ID and NPS, Teams, Slack and Discord, Splunk and Microsoft Sentinel, a physical phone or
tablet, and fencing on a real vCenter or on real physical servers.

**Added:**

- Import rules from Squid, a hosts file, Pi-hole, AdGuard or dnsmasq. ProxyPermit converts each line to a rule with the same meaning, and shows before the import what is added, what goes and which lines cannot be used. An allowlist refuses lines that block an address, because importing them would open it.
- Receive a weekly summary by email or in Teams, Slack or Discord: open problems, how many requests the filter refused and for which destinations most, changes to the rules, rules that end soon or that nobody uses, and failed sign-ins. Choose the day under **Settings → Notifications and logs → Notifications**. It is off by default and never names devices or accounts.
- Let a rule work only on certain days and hours, such as weekdays from 08:00 to 17:00. On an allowlist the website is open then, and on a blocklist it is blocked. The hours follow the clock of your time zone, also in summer.
- Switch a rule off without losing it, and on again later, for one rule or many at once. **Check an address** now also tells when a rule exists but is off or outside its hours.
- Let browsers and devices set up the proxy themselves. Turn on **Settings → Console → Automatic device setup** and enter one address on your devices (a PAC file). You choose what they reach without the proxy. On an HA pair, both nodes offer the same file. It is off by default, because it opens port 80.
- Let another system manage filter rules, such as Ansible or your ticket system. Create a token under **Settings → Users and sign-in → Access for scripts**; you choose whether it only reads or also changes rules, how long it is valid, and from which addresses it works. The audit log shows the name of the token with every change. The guide [Manage rules with a script](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/scripts.md) has examples for curl, Ansible and PowerShell.
- Read how to set up Windows, macOS, phones, Linux servers and Docker, by hand or centrally, in the new guide [Set up devices](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/device-setup.md).

**Improved:**

- Interrupt clients for less time when you change a rule. A restart of the proxy refused new connections for about 0.15 seconds, mostly because of a check that is rarely needed; it is now skipped when nothing was left behind.
- See and change the proxy settings without the text of the configuration file. **Proxy configuration → Current settings** shows in plain words who may use the proxy, which ports are open, and which other proxy is used. Remove a client network or port there, or change the order. Passwords stay hidden, and everything goes through your draft as before.
- Keep working during an upgrade. The installer now builds and checks the new version before it locks anything, so rules can still be changed and temporary rules end on time. A node of a protected cluster stays in service meanwhile, instead of being in maintenance for several minutes. If the checks fail, nothing has changed and there is nothing to recover.
- Turn on the recording of blocked destinations with fewer steps. Where ProxyPermit says that the proxy does not record them, **Prepare this change** puts the setting in your draft, and you publish it. **Proxy configuration → Choose what is recorded** explains each level in plain words. New installations still record no destinations.
- Read the console more easily. Grey text had too little contrast in the light theme, screen readers could not find the main part of the overview, and the keyboard left the windows for editing, removing and exporting rules. Every page now passes an automated check against WCAG 2.2 AA.
- Keep the log readable while node A is off. Node B repeated the same warning three times a minute and marked its synchronization job as failed. It now reports the problem when it starts, then every hour, and once when it is over.

**Fixed:**

- Refuse a rule that Tinyproxy reads differently than ProxyPermit shows it. Tinyproxy stops at a space or `#`, so a pattern such as `^intern portal$` opened every name that starts with "intern". It reads the end of a line of more than 510 bytes as another rule, and it does not start with some expressions, such as `a{1`. ProxyPermit now uses the same check as Tinyproxy itself. A rule that is already in your list stays, with a warning.
- Answer damaged text, such as half of a character pair, with a clear refusal instead of a general error.
- Translate the texts that stayed Dutch in the English console, such as the first lines of a downloaded log file.
- Import the other lines when one of them is a damaged web address. It stopped the whole import with a general error.
- Keep the proxy running after a rule change. With `LogLevel Notice` or `Connect`, ProxyPermit let Tinyproxy 1.11.1 to 1.11.3 reload its rules without a restart. Under traffic, Tinyproxy [can crash](https://github.com/tinyproxy/tinyproxy/issues/659) while it does so, and it then stayed off until somebody started it. ProxyPermit now always restarts it, which [ends open connections](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/administration.md#open-connections-during-a-rule-change), and Tinyproxy starts again by itself after a crash. You get a message about it if you use notifications.
- Refuse a proxy configuration that Tinyproxy cannot read, before it is published. The check accepted settings with missing or superfluous quotes, a comment after a value, or a network such as `10.0.0.0/255.0.0.0`. Tinyproxy then did not start, and clients had no proxy until the previous configuration was back. The message now says what to change, and the form for settings adds the right quotes itself.
- Finish an upgrade on a busy server. Some of the checks that the installer runs before it changes anything measure time, and on an overloaded server they failed and stopped the upgrade. The installer now tries failed checks once more on their own, and says so. A check that fails twice still stops the upgrade.
- Read `.example.com` as the domain and everything below it, as Squid and many lists mean it. ProxyPermit made a rule for `example.com` only, so on a blocklist the subdomains stayed open. Check rules that you added or imported in this way: they are now in the list as `example.com`, and need to be `*.example.com`.
- Give the virtual IP back to the last remaining node after 1 minute instead of 10. When node A was off and the server of node B stalled for a moment, clients had no proxy for 10 minutes although B worked again. On an existing protected cluster, run the command under [Failure timeout](https://github.com/Dantdmnl/ProxyPermit/blob/main/docs/en/protected-ha.md#failure-timeout-and-automatic-updates) once, after both nodes have this version.
- Recognize a rule that is already in the list when an earlier version wrote it in another notation. It could be added twice.
- Keep the description of a rule on one line. A description with a line break, sent directly to the API of the console by a signed-in user, became an extra rule that nobody had checked.
- Keep the console working during an update on a busy server. Every page could give a general error when the system took longer than three seconds to report the state of the update.

## [1.5.0-dev.4] - 2026-12-28

This fourth test version of 1.5 helps with daily work: see what the filter blocks, allow a website for a limited time, find rules
that nobody uses, and use much larger lists against malware and phishing.

**To try it:** a console with 1.5.0-dev.2 or dev.3 offers this version under **Settings → Updates**. From
1.4.4, use the installer on a test server. On an HA pair, upgrade both nodes, one at a time. If you upgrade a
protected cluster from 1.5.0-dev.2 or older, also run the command under
[Try fencing again sooner](https://github.com/Dantdmnl/ProxyPermit/blob/v1.5.0-dev.4/docs/en/protected-ha.md#try-fencing-again-sooner) once.

**Not tested:** Microsoft Entra ID and NPS, Teams, Slack and Discord, Splunk and Microsoft Sentinel, a physical phone or
tablet, and fencing on a real vCenter or on real physical servers.

**Added:**

- Find rules that nobody uses. ProxyPermit remembers the last day on which each rule was used, and shows the rules that were not needed on 7 to 180 days with traffic. It keeps no websites or devices for this. The proxy must record its traffic: `LogLevel Notice` for a blocklist, `Connect` for an allowlist.
- See which destinations the filter blocked in the last hour, day or week, and how often. From there you make a rule for an address, also a temporary one, or see which rule or list blocks it.
- Let a filter rule end by itself. Choose an hour, a day, a week or an exact date when you add or edit a rule. ProxyPermit removes the rule after that time, records it in the audit log and the history, and warns you when it could not do so.

**Improved:**

- Use larger filter lists, such as a list of malware and phishing with 130,000 domains. The limit can now be 150,000 instead of 50,000. ProxyPermit first checks that the server has enough free memory, on an HA pair on each node.
- Check an address much faster when a large filter list is active.

**Fixed:**

- Block the domain itself when a filter list writes it as `*.example.com`, as the "Wildcard Asterisk" lists of HaGeZi do. ProxyPermit blocked only its subdomains, so malicious domains stayed open. After the update, the new version of such a list waits for your approval.
- Synchronize accounts, and return a large filter to node A, when your own nginx is in front of the HA port. The example configuration did not allow this.
- Accept any text as the description of a rule. A description with, for example, a single bracket was refused with a message about the pattern.
- Send each email once. When a webhook gave an answer that is not HTTP, or the check took longer than two minutes, the same email could arrive every minute.
- Keep sending to the other recipients when the mail server refuses one address. They got the same email several times, and newer messages waited for hours.
- Keep refreshing the other filter lists when the server of one list gives a broken answer. That list stopped every refresh after it.
- Stop a download from a server that keeps sending very slowly. The limit of 30 seconds for a filter list started again with every byte.
- Explain an answer that is not HTTP when you set up company sign-in, a webhook or a WebDAV backup. The console showed a general error.

## [1.5.0-dev.3] - 2026-12-28

This third test version of 1.5 installs on every supported system: Debian 12 and 13, and Ubuntu 22.04, 24.04 and 26.04.
Protected HA also works on Debian 13 and Ubuntu 26.04. Every function was tested on servers with a firewall that is closed in
both directions.

**To try it:** a console with 1.5.0-dev.2 offers this version under **Settings → Updates**. From
1.4.4, use the installer on a test server. On an HA pair, upgrade both nodes, one at a time. For an
existing protected cluster, also run the command under
[Try fencing again sooner](https://github.com/Dantdmnl/ProxyPermit/blob/v1.5.0-dev.3/docs/en/protected-ha.md#try-fencing-again-sooner) once.

**Not tested:** Microsoft Entra ID and NPS, Teams, Slack and Discord, Splunk and Microsoft Sentinel, a physical phone or
tablet, and fencing on a real vCenter or on real physical servers.

**Improved:**

- Search the audit log by field in Graylog. The documentation has a tested pipeline rule for this.
- See what to check when a log server accepts the connection but does not answer, for example with TLS on a port without TLS.
- See why another server cannot be reached. Notifications, company sign-in, RADIUS, the log server, filter lists and scheduled backups now tell an unknown name, a refused connection, no answer and a blocked outgoing connection apart.
- Read which outgoing connections a server needs when its firewall also closes outgoing traffic. The documentation lists them for each function, with the UFW rules.
- Read what to open when the installer cannot download the Python packages. It showed only the output of pip.
- Keep open connections during a filter change on Debian 13 too. The optional filter reload now also works with Tinyproxy 1.11.2.

**Fixed:**

- Install on Ubuntu 22.04 and 26.04. A new installation stopped there: Tinyproxy 1.11.0 of Ubuntu 22.04 did not accept the new configuration, and a permission check on Ubuntu 26.04 gave the wrong answer.
- Start the proxy on Ubuntu 26.04. AppArmor on that system lets Tinyproxy read only its main configuration file, not the filter. The installer now allows the filter as well, also before an upgrade from Ubuntu 24.04 to 26.04.
- Bring ProxyPermit back from the backup of a removal. This stopped with `No such file or directory`, also in 1.4.4.
- Start the console again on Debian 13 and Ubuntu 26.04 when it had been stopped for a short time. systemd could refuse this with `start-limit-hit` on `systemd-journald-sync@proxypermit.service`.
- Set up protected HA with a witness on Debian 13 or Ubuntu 26.04. The witness refused the request of node A as one of another cluster, because OpenSSL 3.5 reports more.
- Start the shared address of a protected HA cluster on Debian 13 and Ubuntu 26.04. The setup could stop with `Activation reply uncertain`, because the cluster recorded a fencing check at the same moment.
- Test fencing on a node where UFW also closes outgoing traffic. The rule for Proxmox was added only at activation, so the setup, and the replacement of node B, stopped before that.
- Show that clients may have no proxy when the node with the virtual IP fails and fencing cannot confirm that it is off. The console then still reported complete protection with an available standby, and sent no notification.
- Take over sooner when Proxmox or another fencing device was unreachable for a while. Pacemaker stopped trying after ten attempts and then waited up to 15 minutes; new protected clusters check every 2 minutes. The guide has the command for existing clusters.
- Recognize fencing on physical servers without `pcmk_host_map`. One BMC controls one server, so this option adds nothing, but ProxyPermit reported that fencing was not set up.
- Check for updates again right after a failed check. The console repeated the old error for a minute, also when the connection worked again.
- Name the missing package before the setup of protected HA asks for the Proxmox details. On Debian 12 this package is `fence-agents`.
- Stop a new installation when Tinyproxy does not run afterwards. The installer reported success as soon as the service had started, even when Tinyproxy stopped right after that.
- Open port 8443 from node B on node A when the installer sets up the pair and UFW is on. The console already did this; after the installer, pairing failed with a connection error.
- Set up an HA pair on Debian 12. The installer stopped there on the check of the Keepalived configuration.
- Say at the start that high availability needs UFW 0.36.2 or later. On Ubuntu 22.04, the installer stopped halfway with an unclear error, because its UFW cannot allow the traffic between the nodes.
- Show the right pattern type for a configuration that uses the older option `FilterExtended`. The console treated its rules as another type.
- Recognize fencing on VMware and physical servers when the cluster uses the current option name `ip`. ProxyPermit only knew the older name `ipaddr` and then reported that fencing was not set up. For physical servers, `lanplus=true` now counts the same as `lanplus=1`.

## [1.5.0-dev.2] - 2026-12-27

This second test version of 1.5 makes the settings easier to find and to set up. Everything
that was already set up keeps working and needs no changes.

**To try it:** a console with 1.5.0-dev.1 offers this version under **Settings → Updates**. From
1.4.4, use the installer on a test server. On an HA pair, upgrade both nodes, one at a time. The
known limitations of 1.5.0-dev.1 still apply.

**Improved:**

- Find settings more easily. **Settings** is divided into groups, such as **Users and sign-in** and **Backup and updates**, and shows one group at a time. Links, the Back button and Search lead to the right group.
- Start with the steps that matter. **Get started** lists what we recommend for the node, such as HTTPS, 2FA, a second administrator and automatic backups. It shows what is done and opens the right form.
- Set up a function step by step. A function that is off shows only what it does and a **Set up** button. The form opens in numbered steps, and nothing changes until you save.
- Enter your password only when you save. The forms no longer ask for it in advance: a small window asks for the password and, with 2FA, the code; after a wrong password, everything you filled in stays.
- Show sign-in protection and log settings as two parts: **Users and sign-in → Sign-in protection** and **Notifications and logs → Logs and privacy**.

**Fixed:**

- Never offer or install a test version from the console on a stable installation. The console relied on the **Pre-release** mark of the release source; it now also looks at `-dev` in the version, and the update job with root rights checks both again.

## [1.5.0-dev.1] - 2026-12-25

This first test version of 1.5 connects ProxyPermit to the systems your organization already
uses. Every new function is off until you turn it on.

**To try it:** use the installer on a test server. A console with 1.4.4 does not offer test
versions. The installer makes a backup, and you can return to 1.4.4 with it. On an HA pair,
upgrade both nodes, one at a time.

**Known limitations:**

- Company sign-in was tested with Keycloak, and RADIUS with FreeRADIUS. Microsoft Entra ID and Microsoft NPS have not been tested yet.
- Messages to Microsoft Teams, Slack and Discord, and audit records to Splunk, Graylog or Microsoft Sentinel, have not been tested with those products.
- Tinyproxy handles about 20,000 domains from filter lists well. Larger lists make it slower.
- Protected HA remains experimental. Fencing was tested on Proxmox only, not on VMware or physical servers.

**New:**

- Subscribe to lists of domains that others keep up to date, such as blocklists for advertising or malware. Under **Filter lists**, a system administrator adds the address of a list; ProxyPermit refreshes it and keeps your own rules separate. A new list waits for your review, and so does a change of more than 25 percent. After a failed download the last good version stays active, and when Tinyproxy refuses the new rules, the previous ones return. Exclude domains from every list, and see under **Check an address** which list decides.
- Sign in with a company account through OpenID Connect, for example from Microsoft Entra ID or Keycloak. A role in the directory decides what someone may do, and a sensitive change asks for a new sign-in instead of a password. Local accounts keep working. Set it up under **Settings → Company account**.
- Sign in through a RADIUS server, such as Microsoft NPS or FreeRADIUS. Under **Settings → RADIUS**, a local system administrator sets one or two servers, which attribute value gives which role, and tests this before saving. Answers without a valid Message-Authenticator are refused (CVE-2024-3596). Local accounts keep working when the server is down.
- Receive a message by e-mail, Microsoft Teams, Slack, Mattermost, Discord or another webhook when the proxy, console, disk, cluster or a certificate needs attention, when sign-ins are blocked or when a new version is available, and again when a problem is over. Set it up under **Settings → Notifications**. A complete backup includes these settings.
- Make encrypted backups automatically and keep a copy on another system. Under **Settings → Automatic backup**, a system administrator chooses the day and time, how many files stay on the server, and an SFTP server or a WebDAV folder such as Nextcloud. When a copy cannot be sent, ProxyPermit tries again every hour and can send a notification.
- Include the settings of the company account, RADIUS, monitoring and the central log server in an encrypted backup.
- Choose how long logs stay in the console. Under **Settings → Sign-in protection and privacy**, a system administrator sets the number of days for the audit log, the management logs and the proxy traffic. The hourly cleanup applies it; an installer upgrade is no longer needed.
- Send the audit log to a central log server or SIEM as syslog over TLS, TCP or UDP. Under **Settings → Central log server**, a system administrator enters the server and sends a test message first. Records wait on the node while the server is down.
- Read measurements with Prometheus. Under **Settings → Monitoring**, a system administrator creates a token for `/metrics`: health checks, requests and blocked requests, certificate dates, disk space and, on HA nodes, who has the virtual IP address. Without a token, the address does not exist.
- Send visitors who type `http://` to the secure address of the console. Turn this on under **Settings → From http:// to https://**; it is off by default and opens port 80.
- Use the same accounts on both nodes of an HA pair. After you turn on **Settings → Synchronize accounts between nodes** on both nodes, node B receives the accounts of node A with their password, 2FA and role, and looks for changes every minute. Accounts of node B itself are never overwritten, and the received ones keep working while A is off. It is off by default.
- Set up protected HA with one command, `scripts.deploy.cluster_guide`, that you run on A, B and the witness. It does the next step on each server, exchanges certificates and keys as text blocks, asks for the Proxmox token, tests fencing and activates the cluster. It continues after an interruption. The console shows the command and cannot start these steps itself. When the cluster packages cannot be installed, the log now shows the reason that apt gives.

**Improved:**

- Keep the disk from filling up with old versions. Every upgrade left a complete copy of the previous version behind, about 80 MB each. An upgrade now keeps the running version and the four versions you can return to, and removes older copies and remains of failed upgrades. Backups of settings, rules and accounts always stay.
- Do not report the synchronization of node B as failed while that node is being upgraded. The upgrade keeps the filter rules unchanged on purpose, and `proxypermit-ha-policy.service` showed as failed every half minute. Real failures now name the kind of error in the log.

## [1.4.4] - 2026-12-25

This release makes a node easier to manage from the console: install updates, make and
restore backups, see and undo rule changes, and see who signed in. Upgrade to this
version with the installer; later signed releases can be installed from the console.

- Install signed updates from the console, with a review of the installer plan first. Every release is verified against the maintainer's signing key.
- Back up a node to one file, with the parts you choose, and restore it per part under **Settings → Backup and restore**.
- See what changed in the filter rules, who did it, and return to an earlier version with **History**. Check whether an address is allowed, and remove several rules at once.
- Change the update server, sign-in protection and privacy settings in the console instead of in `.env`.
- See who signed in, when and from which address under **Settings → Sign-ins**.
- Use your own name, logo and accent colour under **Settings → Appearance**.
- Find pages, settings and rules with Ctrl+K, and keep the docked log window as it was while you move between pages.
- Refuse filter rules that match every destination, and keep regular expressions unchanged on import, edit and export. **Check your allowlist after upgrading:** a rule that is already in the file and matches everything stays active, but now shows a warning.
- Replace your own management certificate with one command that an ACME client can call.
- On protected clusters, which remain experimental: manage rules on B while A is off, fail over about three seconds sooner, hand over the VIP when Pacemaker stops after a failure, and replace an expired internal HA certificate.

All changes are listed under 1.4.4-dev.1 below. New since that prerelease:

- Release the VIP when Pacemaker stops for good after a failure on a protected cluster. Keepalived kept running without quorum or fencing, and the other node could not take over while Corosync still ran. ProxyPermit now stops Keepalived and starts Pacemaker again after 30 seconds, so the cluster decides who serves the VIP. A planned stop, for example during key rotation, still keeps the VIP, and so does a crash from which Pacemaker recovers.
- Keep the VIP in place on a protected cluster when a rule change restarts Tinyproxy. A health check that fell in that fraction of a second moved the VIP to the other node and excluded this node for ten minutes. The proxy now gets three seconds to return, also from Keepalived's own check, which HA without fencing uses too. An upgrade updates both checks on each node; a health check that you wrote yourself stays as it is.
- Check an address against the filter rules. **Check an address** on the Overview page shows whether a host name, IP address or pasted URL is allowed or blocked, and by which rules. It compares with the same POSIX tools as Tinyproxy, and can start a new rule for an address without one.
- Remove several filter rules at once. Choose **Select** above the list, mark the rules, or everything a search shows, and remove them in one change: Tinyproxy applies it once, and one step under **History** brings the rules back.
- Warn on the Overview page and in the log when sign-in is turned off with `ENABLE_AUTH=false`. Until now, nothing showed that anyone who could reach the console could manage the proxy.
- Translate nine notifications that were still Dutch in the English console, such as those for an export or a failed restart.
- Choose the update server in the console. Under **Settings → Updates → Update server**, a system administrator turns the daily check on or off and pastes the address of a repository on GitHub, Gitea or Forgejo. The address is tested before it is saved, and updates from the console use it as well. `.env` keeps working as the starting value.
- Change sign-in protection and privacy in the console. Under **Settings → Sign-in protection and privacy**, a system administrator sets when someone is locked out, how IP addresses and filter rules appear in the logs, and the contact and policy address of the privacy notice. Changes work at once, without a restart or an edit of `.env`.
- Choose what goes in a backup, for example everything except the filter rules. The file name shows when parts are missing, and a restore names them. Restoring a backup now also restores the update server, sign-in protection and privacy settings.
- Return every part to its previous state when a restore fails, even when one of them cannot be put back.
- Stop starting cluster checks every few seconds on servers without HA, and keep the routine start and finish lines of these checks out of the system journal. A standalone server got about 70,000 of these lines a day. Messages, warnings and failures of the checks are still logged.
- Close every window with a click next to it. **Check an address**, editing a rule, exporting, a backup or restore, changing the filter mode and setting up HA stayed open. When you typed something that is not saved yet, the console still asks first.
- Make the documentation easier to read. Long texts are now steps and tables, each guide starts with an overview of tasks, and protected HA and older test results have pages of their own.
- Use the console comfortably on phones and tablets. The Overview page shows the first filter rules without scrolling, buttons and links are large enough for a finger, Safari on iPhone and iPad no longer zooms in when you select a field, and the menu closes after a choice. The browser tests now also run with the engine of Safari and with touch.
- Change the order of filter rules on a touchscreen and with the keyboard. Drag the handle with a finger, or press the arrow keys on it. A second move within a second is no longer refused.
- Show the **Close** button of the log window in Safari. It fell outside the window on iPad and Mac.
- Keep the console available while logs are searched. A few searches at once, or going through older pages, could stop the whole console for several seconds on a server with a large system journal. Every worker now answers four requests at a time and leaves room for other pages, a search reads the journals for at most four seconds and shows what it found, and a new search stops the previous one on the server. The live view pauses in a hidden tab and slows down on a slow server.
- Record sign-ins and changes without waiting for a search in the audit log.
- Leave the daily certificate check for later when an installation is running. It failed, and the service stayed marked as failed until the next day.
- Install the console again after removing it with its data kept. The installer stopped at a service that no longer existed. Accounts, settings and the certificate are used again, and the daily renewal of that certificate returns as well.
- Remove every service file when ProxyPermit is removed after a rollback. Two files of the older version stayed behind.
- Follow redirects of the update server only over HTTPS.
- Offer prereleases to development builds, as documented. The default release source leaves them out, so a development build was only told about stable releases.

## [1.4.4-dev.1] - 2026-12-23

- Trust the maintainer's release signing key. From the next version on, a system administrator can verify and install signed releases from the console; earlier versions need the installer once more.
- Back up a node to one file under **Settings → Backup and restore**: filter rules, proxy configuration, house style and, encrypted with a passphrase, accounts and proxy passwords. Restoring shows the differences per part first, asks for your password and returns to the previous state when the proxy does not accept the result.
- Show the name of a removed account in the sign-in list instead of **Unknown username**, and explain why sign-ins from before `SIGNIN_IP_MODE=full` show only a network. The first full address no longer counts as a new address when it belongs to a network that was recorded before.
- Accept the first form after signing in. A late answer to the previous page could make Settings report that the form had expired.
- Refuse filter rules that match every destination, such as `||ads.example.com^` from an ad blocker list. Tinyproxy reads the empty part before `|` as "anything", so one such line opened an allowlist completely. A rule like this that is already in the file stays visible with a warning. Network ranges, `\d` and names with special characters, which never did what they seemed to do, now get an explanation instead of being saved.
- Edit a regular expression in the console again. The edit window required a domain name, so not even the description of such a rule could be saved.
- Keep managing the list when it holds an invalid rule that was written by hand. One such rule blocked every other change, including removing it.
- Label ordinary domain rules as **Domain** instead of **Regex**, and count only real expressions as regex patterns. The preview for a pasted URL shows the pattern that is actually saved.
- Wait up to 15 minutes for other package operations during installation, and say so. On a server that was just started, Ubuntu's automatic updates often kept the installer waiting for longer than two minutes, after which it stopped.
- Leave no failed service or empty drop-in folders behind after removing ProxyPermit.
- Keep the proxy running when rules change quickly. Six changes within ten seconds reached a limit of systemd, which then left Tinyproxy stopped. Changes that follow each other within half a second now share one restart, and the limit is higher.
- Accept the console port when ProxyPermit is installed again right after it was removed. The installer reported the port as in use for up to a minute, although nothing listened on it.
- Explain how filter rules work, with examples of what does and does not match, and add pictures of the change history, search, docked logs and sign-ins.
- Add a security policy that explains how to report a vulnerability privately.
- Show your logo larger: choose small, medium or large, and whether the name stays next to it. The console removes empty edges, makes large images smaller and accepts SVG by converting it to PNG. The house style form shows a preview, and you can add a text to the sign-in page. Your name and a square logo also appear in the browser tab.
- Keep the audit record of a change after a power loss. A rule change was written to disk at once, but the record of who made it could still be lost.
- Return the VIP to A after one stable period, as documented, when A was restarted. It waited twice the configured time. Planned maintenance of A shortly after an automatic return no longer suspends the automatic return.
- Refuse a second takeover of rule management while the first is still being recorded. Both were reported as started.
- Explain how to manage a cluster when only the VIP is reachable: accounts on both nodes, both SSH host keys and the return of the VIP.
- Set your own house style under **Settings → Appearance**: a name, an accent colour and a logo for the console and its sign-in page. The colour is adjusted per theme where needed, so that text stays readable.
- Rewrite `.env.example` as a reference in one language: only the two required values are set, every other setting shows its default with a short explanation, and settings for older installations are grouped at the end. Fifteen settings that nothing read are gone, and the example no longer opens the console on every network interface. The installer now copies this example into each release.
- Translate the notifications that still appeared in Dutch in the English console, such as "Service actief" after a service restart. The catalog test now covers notifications as well.
- Keep the release checks of an upgrade independent of the node they run on. On a protected cluster node they could read its real cluster reservation.
- Manage filter rules on node B while node A is off, on protected clusters. A system administrator takes over from the cluster overview, only when B has quorum and the VIP and the hypervisor confirmed that A is off. When A returns it receives the rules and manages them again; if both nodes had changes, an administrator compares them and chooses. After each start, A keeps its rules read only until the cluster confirms that it manages them. Update both nodes before you need this. An own nginx configuration for the internal HA endpoint must also allow `/internal/ha/handback`.
- Give the name in the sidebar more room. The tiny capitals below it nearly touched the collapse button, and on tablet widths the button covered part of the name.
- Show unreleased builds as `1.4.4-dev.1`. They still called themselves 1.4.3, in the console as well as in the documentation screenshots.
- Keep a docked log window as it was when you open another page: source, level, search, period, page, pause and reading position stay, the window and its lines no longer disappear while the page loads, and the focus stays on the page.
- Show who signed in, when, from which IP address and with which browser, under **Settings → Sign-ins**. Administrators see every account, other users only their own. Failed attempts and a user's first sign-in from another address stand out. New installations record the full address of sign-in attempts (`SIGNIN_IP_MODE=full`); upgrades keep following `LOG_IP_MODE`. General logs keep hiding full addresses.
- Give **Refresh status** feedback: the button shows that it is working, and the time of the last check or a failure appears next to it.
- Show what changed in the filter rules and return to an earlier version. **History** on the Overview page, and each rule change under **Recent activity**, shows the added and removed rules and who made the change. Restoring first shows the difference from the current rules, is refused when someone changed them meanwhile, and can itself be undone. Every change now keeps the previous list, up to 50 versions; before, that was at most one per minute and ten in total. Imports are now recorded in the audit log.
- Maximize the floating log window with one click and restore it with the next. The button next to the dock button looked like a maximize button but only responded to the arrow keys; those still resize the window.
- Install updates from the console. A system administrator downloads and verifies a release under Settings, reviews the installer plan and confirms with a password and optional 2FA; the regular installer then upgrades the node and restores the previous version if it fails. Only releases signed with the maintainer's own Ed25519 key are accepted, so a changed download, release page or CI system cannot provide an update. `scripts/release.py sign` compares the published archive with the local tag before signing. Protected clusters keep their rolling maintenance.
- Fix filter rules changing meaning on import, edit and export. A regular expression that contained a domain name or IP address was treated as a rule for that name: importing `^mirror[0-9]+\.example\.net$` stored `example.net`, saving only a new description in the edit dialog did the same, and a readable export reduced `^10\.0\.0\.1[0-9]$` to `10.0.0.1`. Now a pattern gets a name only when it means exactly that domain or address; every other expression stays unchanged and is shown in full. An import also no longer drops a pattern as a duplicate of a different rule for the same name. Compare rules that were imported or edited in earlier releases with your intended policy.
- Shorten failover on protected clusters by about three seconds. Pacemaker starts Keepalived there only after quorum and confirmed fencing, so waiting for another VRRP master serves no purpose. A separate configuration with VRRP version 3 and an advertisement interval of 0.2 seconds is added on activation and by a rolling upgrade; `keepalived.conf` itself and pairs without cluster protection do not change.
- Replace your own management certificate with one checked command, `scripts.deploy.management_certificate`, which an ACME client such as Certbot can call after each renewal. It verifies the pair and the names, restarts only the console, checks the certificate it presents and returns to the previous one if that fails. Settings now shows the expiry of these certificates and warns when renewal is overdue. The installer accepts certificate paths that are links, as in `/etc/letsencrypt/live`.
- Mark the session cookie `Secure` whenever the request arrived over HTTPS, also when only a trusted reverse proxy handles HTTPS and `SESSION_COOKIE_SECURE` is not set. Document and verify the headers for nginx, Caddy, HAProxy and Apache.
- Make the console more of a workspace. Ctrl+K or **Search** finds pages, settings and actions and searches the filter rules from any page. The Overview page shows recent changes from the audit log next to the rules, the counters filter the list by kind, and import and export sit with the rules. Functions on the roadmap that do not exist yet are marked **Planned** and explain what to use in the meantime.
- Enable filter reload for new installations, and plan it only when it can be confirmed. With an untested Tinyproxy version, `Syslog Off` or a log level below `Notice`, the console now announces a restart; before, every filter publication failed in that situation when reload was enabled. New installations keep `LogLevel Warning`, so blocked destinations are not logged by default, and reload takes effect after an administrator chooses `Notice`. Existing installations keep their setting. The installation plan announces the setting and the read permissions it needs.
- Warn before the internal HA certificate expires, and recover when it has. These certificates are valid for one year; after that B refused every policy synchronization, with only a general error and no supported way back, because `ha_certificates stage` needs a valid certificate. The Overview page and Settings now warn on both nodes from 30 days ahead and name an expired certificate as the cause. `ha_certificates replace-expired` on A creates a new certificate, and `ha_certificates trust --pin` on B accepts it after a verified policy reply; the pairing stays in place. Clusters set up a year ago can check the date under Settings after this upgrade.
- Let a protected node that runs alone recover its quorum after briefly losing the witness, as an option. With `VIP_SURVIVOR_RECOVERY=true` in `/etc/proxypermit/.env` on both nodes, a timer lifts Corosync's `wait_for_all` only when the node had quorum earlier in the same Corosync run, the other node is not a member, the witness is connected, no maintenance is in progress and the node's fencing agent confirms through Proxmox that the other VM is off. Otherwise the node stays blocked, as before. The audit log attributes a recovery to `automatic`. On the Proxmox lab pair, a 12-second loss of the witness interrupted the VIP for 21 to 28 seconds.
- Explain how to recover the VIP when a node running alone briefly loses the witness: `wait_for_all` then keeps it blocked until the other node returns, or until `cluster_replace recover-quorum` on A confirms that B is off. Record the failover timing measurements behind this, and why the quorum device timeout stays at its default.
- Record the release tests of 1.4.3 in the verification report, and explain in the installation guide that a later installation keeps the Tinyproxy filter list after a purge and that retained logs keep expiring after an uninstall.

## [1.4.3] - 2026-12-21

- Require TLS 1.3 for the management console and the internal HA endpoint, so OpenSSL 3.5 and later (Debian 13, Ubuntu 26.04 LTS) negotiate hybrid post-quantum key exchange (X25519MLKEM768) by default. The HA endpoint gets TLS 1.3 from a release-level `gunicorn.conf.py`, without rewriting its unit; earlier releases also accept TLS 1.3, so rolling upgrades keep working, and pinning is unchanged. `MANAGER_TLS_MIN_VERSION=1.2` lets the console accept older clients; other values stop it from starting. The nginx examples use TLS 1.3 with an optional post-quantum group order for OpenSSL 3.5. HA setup now creates RSA 3072 certificates, like certificate renewal. Granian still offers only classic key exchange. Add a post-quantum readiness section to the roadmap.
- Show system administrators when a newer release is available: a daily check of the release source adds a sidebar notice and an Updates card under Settings with a manual check, which is audited. `UPDATE_SOURCE` points a fork at its own GitHub, Gitea or Forgejo compatible releases, and `UPDATE_CHECK=false` turns the check off for offline networks. Nothing is installed automatically.
- Return the VIP to node A automatically, as an option for protected clusters. With `VIP_AUTO_RETURN=true` in `/etc/proxypermit/.env` on A, a timer moves the VIP back once every check of `cluster_vip return-to-a` has passed for `VIP_AUTO_RETURN_DELAY` minutes (default 15), Pacemaker on A has run that long and B has confirmed A's current policy. If the VIP leaves A again within an hour, or an automatic move fails, automatic return stops until an administrator runs `return-to-a`. The audit log attributes these moves to `automatic`, and `cluster_vip status` shows the setting and any suspension. On the Proxmox lab pair, the return took about 5 seconds of proxy interruption.
- Show when a protected cluster has no standby. With the witness, one node keeps quorum and the VIP while the other is off, so protection still holds but failover is not possible. Settings now adds "No standby available" with the reason: the other node is offline, in standby or in maintenance mode, or is excluded from the VIP after a failure that has not yet expired. The cluster overview on the Overview page asks for attention in that case.
- Keep a protected cluster able to move its VIP after unattended updates. Settings warns seven days before a local Proxmox fencing credential expires. New clusters let a VIP failure expire after 10 minutes (`failure-timeout=10min`), so one monitor timeout no longer excludes a node until someone cleans up the resource; existing clusters keep matching with or without the timeout. Managed installations add a needrestart drop-in, so automatic package updates no longer restart Pacemaker, Corosync, the quorum device or Keepalived. On the Proxmox lab pair, these three causes together left the proxy without a VIP for about 20 minutes.
- Keep a briefly paused HA node from losing the VIP. The VIP monitor gives a health probe that stalls for 2 seconds one more attempt, ends a timed-out command with its whole process group, and new clusters allow the monitor 20 seconds instead of 10; clusters set up earlier keep matching. On the 1-vCPU Proxmox lab pair, host contention paused the guests for 15 to 38 seconds, which caused every recorded monitor timeout. The documented command for adding `failure-timeout` to an existing cluster created an attribute set that ProxyPermit did not recognize; it now names the set, and the order of the VIP's meta attributes no longer matters. The HA documentation recommends at least 2 vCPUs per protected node.
- Keep policy publication recoverable at every step. A draft left by an interrupted cleanup no longer blocks the next publication as an outside change. When the last step fails after activation, the console now says that the new policy is active but unconfirmed, instead of reporting a failed save, and cleanup failures after that step no longer fail the publication. Start-up recovery removes temporary files and unused rollback copies that interrupted writes left behind. `scripts/dev/check_policy_faults.py` checks crashes at each file operation, full disks, simultaneous writers and, on a disposable VM, power loss.
- Record how queued administrative operations end: management HTTPS jobs, local cluster preparation and HA setup now get an `admin_operation_finished` audit record, once, attributed to the requesting administrator, with the outcome `completed` or `requires-recovery` (a warning). An operation that never reports a final phase is recorded as requiring recovery after a day.
- Guide HTTP consoles towards HTTPS: an unattended installation without `--manager-tls` states in its plan that the console uses HTTP on loopback, and the upgrade plan of a node that still serves HTTP without a trusted TLS reverse proxy points to the HTTPS migration. The unattended default stays HTTP on loopback so existing automation keeps its address and port.
- Stop upgrades from appending settings that `.env` already contains: the installer now adds a migration block only for settings whose effective value changes. Earlier upgrades repeated `DEPLOYMENT_MODE`, `TINYPROXY_CONFIG_PATH`, `APP_SERVER` and the managed defaults every time, and a later duplicate overrode an administrator's edit of the first line. Existing duplicates are left in place.
- Filter journal records by level at the source: a level filter now passes the matching priority range to `journalctl`, so an older warning or error is found behind many newer routine records. Console warnings and errors that carry an ordinary journal priority are read by their embedded level through a second, case-sensitive `--grep` scan of `proxypermit.service`, or by an unfiltered scan where systemd lacks PCRE2.
- Resize the floating log window from the keyboard: focus the new resize button next to the dock button and use the arrow keys, with Shift for larger steps and Home for the default size. The size stays within the browser window and is remembered like a pointer resize.
- Name the reason when `cluster_maintenance --recover` refuses because of a known condition, such as a missing local checkpoint, instead of only a generic message. System errors keep the generic message.
- Translate the remaining Dutch messages in the English console, such as "Geldig" and the domain and regex checks while you edit a rule. A test now checks that every literal browser message has an English translation.
- Fix the unreadable "Back to overview" button on the 404 page in dark mode: the dark link color overrode the button text color. Links styled as buttons now keep their button colors.
- Keep package installation, service enablement and firewall activation output out of a fresh installation unless a step fails. apt now runs without prompts, keeps existing configuration files and skips needrestart's report, and a missing service account is no longer reported as an `id` error.
- Point out in the logging documentation that logging the web traffic of employees may require a DPIA (GDPR Article 35) and, in the Netherlands, the consent of the works council (Article 27(1)(k) and (l) of the Works Councils Act).
- Add a roadmap section on subscribed allow and block lists, with research into how Tinyproxy matches filter rules, measurements of filter size against memory and latency for Tinyproxy and Squid, a proposed design with exclusions, review, change guards and limits, and Squid as a possible optional engine for large lists.
- Record partition, power-loss and long-absence tests on the protected Proxmox pair in the verification report, and add roadmap items for showing a missing standby and shortening failover.
- Record the missing-standby test on the protected Proxmox pair in the verification report.

## [1.4.2] - 2026-12-05

- Record the guided standby replacement on Proxmox with a fresh VM: no failed request during the replacement, a fenced failover of A in about twelve seconds and a checked VIP return to A.
- Fix upgrades of a protected node after a standby replacement: the release checks read the host's real cluster member record and failed, which stopped the upgrade with the node in maintenance. The cluster tests now always use an isolated record.
- Let `cluster_replace join --token node-b.json` build the replacement B's fencing profile from the Proxmox helper's token and the endpoint and CA that A uses, which the bundle now carries. Administrators no longer compose the profile by hand.
- Add `scripts.deploy.cluster_vip` to return the VIP to node A after a failover with one checked action. `return-to-a` requires full protection, both nodes online, no recorded VIP failure on A, a healthy proxy on A and the enrolled configuration. It moves the VIP with a temporary location rule that is always removed afterwards. `status` shows what blocks a return, including the cleanup command for a recorded failure on A.
- Finish the guided standby replacement with `prepare-key`, `rotate-key` and `finish` on node A and `install-key` and `start-cluster` on the new B. A rotates to the new Corosync key only after B reports the same key hash, sets maintenance mode in ProxyPermit's own cluster properties so the VIP keeps running, and waits for B and the witness to form quorum. `finish` clears B's standby flag, leaves maintenance mode and waits for confirmed protection. The retired B can no longer rejoin with the old key. `status` now names duplicate cluster properties, such as a second `maintenance-mode` written by `pcs property set`, which made the cluster appear degraded.
- Add the `bundle` step on node A and the `join` step on the replacement B to `scripts.deploy.cluster_replace`. The bundle holds the plan, member record and witness certificate but never the Corosync key, and expires after an hour. `join` refuses until B runs A's release, has the bundled policy synchronized, has working time and prepared packages, and its own fencing token confirms A is on; it then reserves Keepalived and installs the cluster files with Corosync stopped. `status` now tells retargeting from joining by the standby VM's confirmed power state.
- Add guarded standby replacement steps on node A (`scripts.deploy.cluster_replace`): `status`, `recover-quorum`, which releases WaitForAll only after A's fencing agent confirms the retired VM is off, and `retarget-fencing`, which moves A's profile and the fencing host map to the replacement VM and restores the profile if Proxmox rejects it. The current standby VM is recorded in `cluster-members.json`, so the cluster name and witness certificate stay the same.
- Fix command-line HA installations: node A now gets its pinned policy endpoint and node B its policy pull timer, as with the web HA setup, so a paired command-line cluster synchronizes policy. A rejected pairing code now says when a clock difference is the likely cause.
- Let the lab fencing helper move fencing to a replacement standby with `--replace-b`: it requires the retired VM to be stopped, revokes the retired B token first, moves A's peer-only permission and issues a new token for the replacement. Record the permanent standby replacement trial on Proxmox and the gaps it found.
- Make log searches find older matches: only matching records count toward each source's scan limit, the audit level filter applies while reading, and journal searches use `journalctl --grep` when systemd supports PCRE2 and the query cannot depend on masked, redacted or column text.
- Move console dialogs with Alt+Shift+arrow keys and recenter them with Alt+Shift+Home, as a keyboard alternative to dragging the title bar on wide screens.
- Let administrators dock the log window below the page on wide screens, so the page stays usable while logs update. The docked panel keeps its height, can be resized with the pointer or keyboard and stays open across pages in the same tab. The floating log window can be resized and remembers its size per browser.
- Show a Cluster panel on the Overview page of managed HA nodes: both nodes with their role, proxy service and VIP, the time of the last policy exchange with the peer, failover protection and policy synchronization. The new read-only `/api/cluster/overview` endpoint shares the synchronization status logic with Settings and returns node addresses only to system administrators.
- Let administrators move console dialogs by their title bar on wide screens. Dialogs stay within the window, reopen centered and return to the center on a double-click; narrow screens keep them fixed. Add a roadmap section for a workspace-style console.
- Show numbered installer phases with their duration and live release-check progress: one updating line with the current test on a terminal, one line per test module otherwise. A failed check lists only the failed tests, with the full report kept as `release-checks.log` in the backup directory.
- Keep routine apt, pip, sudoers validation and rollback output out of the installer unless a step fails, and stop repeating the reviewed plan as JSON when the wizard hands over to sudo.

- Treat a new lock file that a competing worker already holds as ordinary contention on Windows, so concurrent audit writes no longer drop a record and concurrent requests no longer fail during first use of a lock.

- Update the Dutch and English roadmap to the v1.4.1 baseline, list the v1.4.1 additions and clarify overlapping or open-ended items.
- Remove the unused, undocumented Let's Encrypt DNS-challenge script `scripts/deploy/setup-letsencrypt.sh`. Administrator-provided certificates remain supported through the installer and Settings.

## [1.4.1] - 2026-11-30

- Offer direct management HTTPS on a selected server IPv4 address during fresh installation. Include the address in local CA certificates and require active UFW with a restrictive incoming policy before starting the listener.
- Keep internal test output out of the installation wizard unless a check fails, so test fixtures no longer appear to ask for a second protocol or certificate choice.
- Let administrators discard a fresh-install or upgrade plan and restart the wizard with settings detected from the host.

## [1.4.0] - 2026-11-30

Standalone and Keepalived deployments follow the supported installation and
upgrade paths. Back up your deployment and review the upgrade plan first.
Protected Corosync/Pacemaker HA remains experimental and requires OS preparation.
Permanent member replacement, recovery after extended absence, and intermittent
VIP monitor timeouts remain open. See the [verification report][verification]
and [HA roadmap][ha-roadmap].

### Installation and recovery

- Guide installation with validated network settings, scoped UFW activation, and a choice of HTTP, HTTPS with a local CA, or HTTPS with an administrator-provided certificate. System administrators can manage certificates in Settings.
- Recover unconfirmed Tinyproxy policy before startup. Preserve the active policy and recovery files when an upgrade, rollback or uninstall encounters an interrupted publication.
- Support one-node-at-a-time application rollback and local retirement after OS-level detachment on experimental protected clusters.

### Console, logs and HA diagnostics

- Add a read-only review for replacing the VM behind node B of a native Proxmox cluster. Check quorum, VIP ownership on A and the active fencing configuration before scheduling the work.
- Show a localized management-console page for missing addresses, with a way back to sign-in or the overview. API responses retain JSON and HTTP 404.
- Identify which local cluster check was unavailable while keeping protection unconfirmed. Preserve a verified quorum wait even when the Pacemaker controller cannot answer.
- Keep management available with an invalid HSTS age, send an explicit zero-age policy without optional directives, and use a single host-only HSTS header by default in the legacy Nginx renderer.
- Pause automatic log refresh while you are reading older live entries, and refresh again when you return to the top.
- Update the recent part of live logs between full reads. Fall back to a full read when the recent update is incomplete.
- Skip unchanged audit archives that cannot contain records in the requested period after validating their timestamp range.
- Limit journal commands to the requested source's units before applying scan limits.
- Label management TLS validity, certificate rejection and negotiation failures without grouping or hiding those entries.

[verification]: https://dantdmnl.github.io/ProxyPermit/en/verification/
[ha-roadmap]: https://dantdmnl.github.io/ProxyPermit/en/planned-work/#ha-with-protection-against-unsafe-takeover

## [1.4.0-dev.5] - 2026-11-27

Use this preview on a disposable or recoverable deployment. v1.3.0 remains
the stable release. Protected Corosync/Pacemaker HA remains experimental.
The live Proxmox replacement and failover trial is still open.

### Changed

- Block managed upgrades and protected release rollbacks while local policy recovery is pending, before taking a backup of the active files.
- Keep an installation backup from overwriting pending policy recovery. If pausing the policy writers exposes an interrupted publication, resume the current services and preserve the recovery files.
- Show when local policy recovery interrupts HA synchronization, including when the last synchronization succeeded.
- Explain in HA status and administrator diagnostics when Corosync is waiting for the two proxy nodes to see each other before forming quorum.
- Verify rollback copies before restoring an interrupted policy. Show that recovery is required in Proxy configuration and preserve saved drafts until recovery completes.
- Keep the Tinyproxy startup recovery hook installed when uninstall encounters an unfinished policy publication.
- Report invalid policy checkpoints and storage or permission failures during Tinyproxy startup recovery. Authorize a managed restart only when file-lock contention confirms an active publisher.

### Verified

- Exercised service startup, upgrade refusal and installation backup restore on a disposable Ubuntu QEMU guest. Verified both policy checksums, management HTTPS and Tinyproxy allow and deny behavior after upgrading again.
- Ran all 408 isolated tests under Linux root, plus the HA and settings browser checks and the strict documentation build.

## [1.4.0-dev.4] - 2026-11-27

This preview includes the changes recorded under the dev.3 tag, which
did not publish a GitHub Release. It is intended for disposable or
recoverable deployments. v1.3.0 remains the stable release, and protected
Corosync/Pacemaker HA remains experimental.

- Include the verified recovery of unconfirmed Tinyproxy policy after a service restart or hard VM power cut, the HTTPS installer defaults, and the system administrator diagnostics from dev.3.
- Correct the documentation browser check to match the interactive installer command. The wizard asks for elevated permissions when the reviewed plan is applied.
- Document the remaining protected HA work, including member replacement, return after extended absence, and intermittent VIP monitor failures.

## [1.4.0-dev.3] - 2026-11-25

### Pre-release status

Use this preview on a disposable or recoverable installation. Stable
deployments should stay on v1.3.0. Protected Corosync/Pacemaker HA remains
experimental. Permanent member replacement, recovery after extended
absence and intermittent VIP monitor failures still require verification.

### Verified

- Tested clean installation, upgrade from the published v1.3.0 archive, rollback and uninstall on Ubuntu QEMU guests.
- Retested interrupted publication before the filter write, after both writes and after a service restart. A hard VM power cut with unconfirmed policy also restored both original files before Tinyproxy started.
- Verified management HTTPS renewal after leaf expiry and recovery after reboot with UFW enabled.
- Tested Keepalived HTTPS upgrade and rollback on VMware and local retirement and uninstall of an already detached protected Proxmox node.

### Changed

- Recover an interrupted configuration and filter publication before managed Tinyproxy starts again.
- Allow slow management workers up to one minute to answer the installer readiness check during installation, upgrade and rollback.
- Reserve space for proxy policy rollback before activation. Restore the previous files without rewriting them if the disk fills, and leave Tinyproxy running if publication fails before activation.
- Make release archives reproducible with the same source and build toolchain. Verify the complete file manifest in CI before exercising the installer.
- Show proxy service health separately from VIP ownership in HA settings, and offer system administrators a diagnostic snapshot containing only status fields.
- Suggest direct HTTPS with a local CA in the interactive wizard for new installations.
- Report protected VIP health failures in Pacemaker's exit-reason field, including which local operation timed out, without logging command output.
- Default to requiring sign-in, protect detailed health diagnostics, and limit cross-origin browser access to legacy session transfer.
- Isolate the management HTTPS installation tests from the active systemd configuration so they can run on existing HTTPS nodes.
- Guide split-brain preparation by platform and show the next local step. Move network requirements and technical checks into expandable sections.
- Keep new install directories traversable by the service account when the administrator uses a private umask. Recovery backups remain private.
- Choose HTTP or direct HTTPS in the installer for either web server. HTTPS supports a local CA with automatic renewal or an administrator-provided PEM certificate and key.
- Keep reviewed installer settings through sudo, offer usable defaults, and validate management and HA fields as they are entered. Allow fresh installations to opt in to scoped UFW activation.
- Add an explicit uninstall purge for local manager data, dedicated logs, releases and recovery backups after checking that HA has been retired.
- Document runtime dependencies, tested platforms and command-line recovery in English and Dutch. Add a read-only command to compare a protected maintenance checkpoint with the live reservation.
- Report an expired local Proxmox fencing credential even when Pacemaker still reports the shared fencing resource as active.
- Preserve separately installed OS fencing agents, SSH settings and management firewall rules when uninstalling the console.
- Guide witness enrollment, fencing permissions and the migration handoff in Settings. Show whether the local OS recorded the witness enrollment and Corosync key for the reviewed plan.
- Use the live Corosync vote tally with Pacemaker status and mutual TLS evidence, so a stale qdevice vote count after a node rejoins cannot incorrectly mark healthy protection as degraded.
- Show the local migration operation ID and plan fingerprint in Settings while the OS report is fresh, and guide the administrator through creating A or joining B.
- Preserve the scoped firewall rule record until detached protected HA retirement is durable, and safely recognize a repeated retirement request.

## [1.4.0-dev.2] - 2026-11-22

### Pre-release status

This development preview is intended for disposable or recoverable test
deployments. The latest stable release is v1.3.0.

### Verified on Proxmox

- Migrated an existing Keepalived pair and resumed after an interrupted reservation.
- Exercised abrupt failover, fencing during a network partition, and loss of quorum. When neither node had quorum, both released the VIP. Recovery restored one VIP owner.
- Verified rolling application rollback and policy synchronization after a standby returned.

### Changed

- Provide a root-only protected HA preflight that checks the witness CA and client certificate, prepares the shared Corosync key and records authenticated peer power observations before migration.
- Let system administrators save a reviewed Proxmox plan and prepare fixed local cluster dependencies from Settings, with reauthentication and an audited job result.
- Explain initial HA setup and joining in Settings. Show the local, expiring migration phase and the next recovery check to system administrators.
- Allow a protected node to roll back the application release recorded by its latest protected upgrade after the peer takes the VIP. Preserve live policy, accounts and OS cluster configuration.
- Support local retirement and uninstallation after an OS administrator detaches a native HA node and persistently masks its cluster services. Keep pinned management firewall rules.
- Check verified VMware TLS and distinct IPMIv2 fencing endpoints when reading protection evidence from OS-managed clusters.
- Require a verified inactive Keepalived unit and an absent virtual IP before the Pacemaker agent acknowledges a successful stop. Report the failed health check in monitor diagnostics.

- Allow a bounded wait for peer protection before releasing a cluster maintenance reservation. Keep the checkpoint when protection cannot be verified.

- Show a healthy Pacemaker-managed node as standby when its peer serves the protected VIP and local Keepalived is intentionally stopped.

- Open live logs with smaller pages and a bounded recent scan. Keep retained history available on demand, request fewer journal fields and cancel superseded browser requests.
- Show when logs were last fetched and flag potentially stale results. Resume automatic live refresh when the management connection recovers.
- Present grouped client certificate-trust alerts as a short explanation with a count. Preserve individual records for search and the detailed view.

- Gate releases on an isolated Linux-root CI job with no skipped tests, measure application and deployment/tooling coverage, and enforce a coverage baseline.
- Quiet expected disconnects in TLS test servers while making unexpected server-thread errors fail their tests.
- Add visible, translated controls to enlarge documentation screenshots and adjust the zoom in the gallery on desktop and mobile.
- Correct garbled text in the README, documentation, web interface, and installer and account tools.
- Let system administrators validate and download a secret-free Proxmox preparation plan for an existing managed HA pair.
- Explain protected HA prerequisites in Settings and let administrators verify the downloaded plan and fingerprint on the other node.
- Verify the node or witness before staging a protected HA plan and preserve the plan during dependency preparation.
- Add read-only status and a guarded retry for interrupted protected HA activation on Proxmox.
- Recognize Pacemaker's resource refresh timestamp without treating it as an administrator policy change.
- Guard interrupted migration as soon as its checkpoint exists. Require fresh standby evidence before stopping the VIP owner and preserve changed reservation files.
- Make spacing between fields and actions consistent in management password prompts.
- Explain degraded HA protection in Settings, including unconfirmed witness or fencing readiness. Require an explicit cluster-member VIP owner before reporting protection.
- Identify managed HA nodes before sign-in and in Settings, with an optional public label. Prompt for a fresh sign-in when a form is submitted after a node change.
- Keep open management forms in place when the VIP moves, block requests from the stale page and offer an explicit way to reopen the console.

### Known limitations

- Protected HA remains experimental. Settings saves the Proxmox plan and prepares local dependencies. The OS administrator coordinates witness enrollment, fencing access and activation. The browser package workflow was tested in isolation.
- Rolling rollback restores the application release. Full installation recovery and removal of a protected cluster still require OS coordination. Live testing of the full removal procedure remains open.
- Live protected-cluster verification used Proxmox. The documented vSphere, libvirt and physical-server adapters still need live qualification. Full host loss and return after certificate or fencing-token expiry remain open.
- Accounts and sessions remain local. Node B continues to serve as a read-only standby for shared policy.

## [1.4.0-dev.1] - 2026-11-17

### Pre-release status

This development release is intended for disposable or recoverable test deployments.
It does not replace v1.3.0 as the stable release. Management HTTPS and stricter HA
administration are available for testing; protected-cluster provisioning remains
experimental and requires OS administration.

### Changed

- Support numbered development releases with dated notes, numeric version ordering and CI-gated GitHub prerelease publication that preserves the latest stable release.
- Rewrite the Dutch and English roadmap around administrator benefits, released versus unreleased capabilities and remaining product work; keep detailed lab procedures in the verification report.
- Expand the repository README with a capability overview, deployment guidance, a guided first-install path, release/development boundaries and third-party licensing information.

### Added

- Add experimental root-coordinated Proxmox cluster preparation: inert package installation, mandatory client-authenticated witness TLS, encrypted Corosync transport and separately verified activation of a stopped Pacemaker VIP. Retain private operation checkpoints and refuse changed plans, credentials, existing resources or administrator configuration.
- Record live-log performance and clearer certificate-trust warnings as explicit Dutch/English roadmap work, including incremental reads, archive/date searches and preservation of raw records and retention limits.
- Add root-exported, expiring cluster-preparation checks for system administrators, secret-free node/witness plans and separate peer-only Proxmox lab credential delegation. Checks do not activate quorum or imply a completed power-off test.
- Add an experimental opt-in, SHA-256-pinned ClusterLabs Proxmox agent backport with node-local root-only tokens, strict CA/hostname verification and peer-target checks. Keep the distribution agent intact and remove only the exact owned executable during supported uninstall.
- Add system-administrator-only HTTPS setup and renewal in Settings: prepare a certificate, download and acknowledge the node CA, activate HTTPS and renew without handing the web app CA keys or arbitrary root commands. Require fresh authentication, optional 2FA, CSRF and revision checks; record the requesting administrator in privileged audit events.
- Add opt-in direct management HTTPS for Gunicorn and Granian, with a unique node CA, 90-day server certificates, daily renewal checks and a read-only expiry/fingerprint card in settings.
- Add root-operated certificate renewal, verified activation rollback, durable boot recovery and OS-UID audit events. Keep management certificates separate from HA replication trust and leave proxy/VIP services untouched during TLS maintenance.
- Document HTTPS trust, renewal, recovery and explicit HSTS activation in Dutch and English. Preserve managed TLS across upgrades and supported app rollbacks; remove only matching owned TLS units on uninstall.

### Fixed

- Exclude cluster credentials, Corosync keys, NSS databases and private certificate bundles from Git, source archives and installer copies.
- Use threaded Gunicorn workers for direct HTTPS so browser preconnections do not occupy the only two request workers. Verify parallel static requests with idle TCP connections for both supported servers.
- Bound management service shutdown below the TLS helper's timeout and refuse a second web job while the previous root service is still exiting.
- Show a localized reload action when the rule renderer fails to download instead of reporting a secondary JavaScript exception as an API error.
- Correct embedded Gunicorn warning/error severity in journal responses. Group repeated client certificate-trust warnings per minute and hide successful cluster-status housekeeping by default; searching or showing routine messages retains access to individual records.
- Require explicit confirmation, the current administrator password and optional fresh 2FA before revoking HA pairing on either node. Preserve typed input on authentication failure and audit the actor without credentials.
- Reject ambiguous fencing coverage across separate devices, mismatched running agent identities and unverified Proxmox TLS when deriving cluster-protection status.
- Keep public systemd logging directories traversable under the HA setup helper's private umask. Repair only the exact affected installer-owned public Keepalived directory.
- Treat unreadable cluster reservations as uncertain and block independent lifecycle actions, while keeping settings and status pages available.
- Isolate installer self-tests from a host's managed management-TLS profile and transport settings.

### Removed

- Remove obsolete historical documentation under `docs/legacy` and its archive links; current Dutch/English guides and legacy HA compatibility tools remain available.

### Known limitations

- The ordinary HA wizard still configures Keepalived and policy synchronization without quorum or fencing. Experimental protected-cluster setup requires trusted OS coordination; guided GUI provisioning and complete protected-cluster rollback, retirement and removal remain open.
- Controlled Proxmox tests cover real peer power-off/recovery, a frozen active VM, witness loss and unavailable fencing. The full interruption/partition matrix and additional platform adapters are not complete. A witness must have a suitable independent failure domain for production.
- Management HTTPS is opt-in. Clients must trust the node CA. HTTPS by default, broader certificate-provider support and remaining web-hardening checks are still planned.
- Repeated certificate-trust warnings are grouped, but further log-loading performance and presentation improvements remain on the roadmap. Raw records and existing retention controls remain available.
- Accounts and sessions remain local to each node. B stays read-only for shared policy after traffic takeover. The lab fencing-token helper uses expiring credentials and is not a production credential-renewal system.

## [1.3.0] - 2026-11-15

### Added

- Rotate the HA peer key from A's interface with password confirmation, optional fresh TOTP, automatic acknowledgement by B and bounded recovery after a lost response.
- Renew internal HA certificates through an OS-operated staged pin handover, durable commit/recovery records and OS-UID audit attribution.
- Protect HA publication order with membership-scoped generations so B rejects stale, conflicting or downgraded policy publications.
- Add opt-in connection-preserving filter reload for Tinyproxy 1.11.1 and 1.11.3, with fresh journal acknowledgements and native HTTP health checks.
- Show expiring, root-verified failover-protection status without giving the web account access to cluster credentials.
- Add an experimental Pacemaker/Corosync Keepalived resource and guarded rolling app upgrades for OS-prepared two-node clusters, including an exclusive maintenance reservation and explicit recovery.

### Fixed

- Preserve ACLs across native filter updates and recovery, granting Tinyproxy read access only to its own configuration and filter files.
- Reject native filter lines that Tinyproxy would split or interpret differently; never silently restart after a rejected reload or a changed activation plan.
- Persist credential/state replacements and removals before acknowledging changes; redact incomplete peer responses and translate HA dialog errors.
- Keep public certificate-transition metadata outside private TLS directories so existing deployments continue synchronizing without exposing keys.
- Prepare fresh-install backup directories before the service-account import check; refuse backup symlinks and unsafe recursive root migration of application-owned draft files.
- Preserve service-account access when installing from private source directories and isolate installer self-tests from the real host's cluster and certificate state.
- Permit the narrowly scoped peer-key commit endpoint in the legacy internal nginx example.

### Changed

- Publish a bilingual public roadmap with available, opt-in, experimental and planned capabilities, verified checklists and explicit HA limitations.
- Improve documentation screenshots, the lightbox gallery, localized controls and keyboard focus; render command blocks with VS Code Light+ / Dark+ colors.
- Publish stable GitHub Releases automatically from successful tag CI using verified archives, checksums and dated release notes.

### Upgrade notes and limitations

- Upgrade both HA nodes before rotating peer keys or internal certificates. Older internal nginx deployments must allow the peer-restricted `/internal/ha/credential-commit` endpoint; see the administrator guide.
- Normal HA setup still configures Keepalived and automatic policy sync. It does not automatically configure quorum, a witness or fencing; VRRP alone does not guarantee exclusive VIP ownership during a network partition.
- Protected-cluster integration remains experimental. Initial OS provisioning, additional fencing platforms and complete cluster-aware rollback/removal are not yet provided by the GUI or normal installer.
- Reload remains disabled by default. Enable it only on verified supported hosts; other changes require restart and existing tunnels are not retroactively closed by new filter rules.
- Default management HTTPS remains planned. This release preserves existing management listeners; internal HA certificate renewal does not enable HTTPS on the website.

## [1.2.1] - 2026-11-13

### Changed

- Expand the bilingual screenshot guides and give the README a branded introduction.
- Add an accessible screenshot viewer with zoom and a localized GitHub star invitation to the documentation site.
- Improve command blocks and inline code styling in the documentation for both themes and small screens.
- Clarify first sign-in and rule changes for each role in both languages.
- Clarify Dutch operator instructions and explain the proxy manager’s configuration limits in both languages.

### Fixed

- Reject stale filter edits and deletions so a changed line ID cannot modify another administrator's rule. Keep an open editor's revision stable across background refreshes.
- Recheck pending drafts, filter compatibility and revision conflicts under the same cross-process lock as filter writes, including imports.
- Count each skipped import line once, including imports where every valid rule already exists.
- Return client errors for malformed rule requests, invalid import modes and non-boolean mutation options.

## [1.2.0] - 2026-11-12

First official public release. Earlier version headings record development milestones.

### Added

- Add system administrator, proxy manager and monitor roles with server-side permissions, session revocation on role changes and last-administrator protection.
- Pin local management and proxy access with root-owned anti-lockout profiles and narrow, additive UFW exceptions that survive HA policy updates and retirement.
- Add illustrated English/Dutch user guides and a searchable Zensical documentation site with GitHub Pages deployment.

### Changed

- Check Tinyproxy HTTP responsiveness for HA failover and filter identifiable local health probes from the default log view while retaining explicit access to them.
- Publish rule ordering with revision conflict checks and refresh an already-open backup rule list automatically.
- Provide a reviewed allowlist/blocklist switch and a visible, redacted comparison between drafts and active configuration.
- Improve privacy, retention and anti-lockout cards for both themes and small screens; explain NAT management source addresses.
- Refresh bilingual release, upgrade and account-migration instructions; require a strict documentation build before CI release packaging.

### Fixed

- Keep paired backup policy read only with persistent translated guidance and preserve stale-order conflict checks.
- Expire stale service/VIP status and distinguish the active traffic node from the shared-policy writer.
- Preserve unsaved input during connection loss without replaying writes when connectivity returns.
- Keep monitor rule text full width when editing controls are hidden and restrict filter exports to proxy and system administrators.

## [1.1.0] - 2026-11-11

### Added

- Add date-filtered log history across active and archived audit/journal records, bounded queries, stable page anchors, and incomplete-result notices.
- Enforce 30-day management/audit and 7-day Tinyproxy journal retention with isolated namespaces, storage budgets, and hourly cleanup.
- Add bilingual privacy notices, organization contact/policy configuration, and an operator guide for retention and exports.

- Offer detected HA interfaces, local addresses, subnet defaults, and cautious VIP suggestions; check for responding VIP owners before creating a cluster.

- Set up managed HA from existing standalone nodes through reviewed GUI plans and one-time join codes.
- Display authenticator codes as six visual cells while preserving a single accessible input.
- Document logging retention and archive-search findings in both languages.

- Show the last fetched policy revision and check time on the HA standby, and the last standby acknowledgement on the primary.

- Pair managed HA nodes once and reconcile published filters and shared Tinyproxy settings over pinned TLS.

- Add a signed, one-time HA policy transfer for filters and shared Tinyproxy settings.

- Add a disposable VM lab for real installation, proxy traffic, standalone recovery, and two-node HA checks.
- Add a light and dark mode toggle to sign-in and the workspace sidebar.

### Fixed

- Keep destructive button text readable during hover, focus, and active states in both themes.
- Minimize audit payloads, mask IPv4/IPv6 by default, remove duplicate audit journaling and the unused full-rule history writer, and disable HTTP access logging by default.

- Align HA setup fields, avoid DHCP-derived VIP defaults, and discard old standby baselines when creating a new membership.

- Keep HA setup requests locked across service-start timeouts and stop internal replication services before recovery.

- Use the same last successful contact label on both HA nodes.

- Refresh overview rule counts after external filter changes and use singular labels for a count of one.

- Apply HSTS only to HTTPS requests and make subdomain coverage opt-in.

- Preserve sign-in fields when changing language and add a password visibility button.

- Isolate default session cookies between managed HA peers sharing a browser hostname.
- Center the sidebar version and improve dark-mode notification contrast.

- Open Live logs in place so unsaved work and the current page are preserved.

## [1.0.1] - 2026-11-10

### Added

- Add explicit upgrade and uninstall plans for installer-managed deployments, with a recovery snapshot for console removal.
- Preview and validate a two-node HA network plan from the settings page.
- Preview direction-labeled UFW rules and configure them during a fresh HA installation.
- Retire a managed standby HA node from Settings or the installer, with recovery and removal of its recorded UFW rules.

### Fixed

- Keep privileged installer locks and HA recovery state on root-owned paths, and stage HA helper source privately before publishing it.
- Supply the RADIUS attribute dictionary needed for PAP sign-in and verify accepted and rejected requests over UDP.

## [1.0.0] - 2026-11-08

### Added

- Standalone Tinyproxy configuration and filter management, optional Granian server, and installer upgrades with rollback.
- An interactive Linux installer for standalone nodes and two-node Keepalived deployments.
- Individual administrator accounts, optional authenticator-based 2FA with QR enrollment, and audit attribution.
- Dutch/English interface, a shared management console, isolated tests and real HTTP checks.
- Responsive import and live log dialogs, dark mode, and Dutch and English operator guides.
- A single version source, local release preparation and versioned source archives.

### Changed

- Separate core logic, web routes, runtime, deployment assets, development tools and legacy HA components.
- Replace the legacy settings modal with effective proxy configuration and direct account actions.
- Split CI into focused quality, test, frontend, HTTP and release checks.

### Removed

- Retire the original deployment script, setup wizard, pre-production checklist, and legacy Make targets. Use the current installer and administrator guide.

### Fixed

- Preserve a manager binding previously stored only in a systemd unit during upgrades.
- Keep rule text, descriptions and actions aligned; preserve button icons across locales.
- Show localized import examples with real line breaks and refresh the preview when switching import mode.
