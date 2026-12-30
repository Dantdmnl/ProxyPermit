# Using the management console

[Nederlands](../nl/werkinstructie.md) · [Documentation](README.md)

For everyone who works with the web interface: signing in, managing rules, publishing settings and
reading logs. The screenshots come from an example installation.

| What do you want to do? | Go to |
| --- | --- |
| Find out why a website does not work | [Check an address](#check-an-address) |
| Allow or block a destination | [Add a destination rule](#add-a-destination-rule) |
| Allow or block something only at certain times | [Let a rule work only at certain times](#let-a-rule-work-only-at-certain-times) |
| Stop using a rule for a while | [Switch a rule off](#switch-a-rule-off-for-a-while) |
| Undo a change | [Review and undo rule changes](#review-and-undo-rule-changes) |
| Add many rules at once | [Import or export rules](#import-or-export-rules) |
| Change what a match means | [Switch between allowlist and blocklist](#switch-between-allowlist-and-blocklist) |
| See what happened | [Read the logs](#inspect-logs-and-troubleshoot) |
| Change your password or use 2FA | [Your account](#accounts-passwords-and-optional-2fa) |

New here? Start with [First steps](getting-started.md). [Terms explained](glossary.md) describes
unfamiliar words, and the [administrator guide](administration.md) covers the server itself.

Select a screenshot to enlarge it. Use the arrows to browse and **×** or **Escape** to close it.

## Before you start

Ask your administrator for the address of the console and an account of your own. The console is
something else than the proxy that devices use, usually on port 3128. If your browser warns about
the certificate, do not continue, but ask your administrator.

Your account has a [role](roles.md): monitor, proxy manager or system administrator. The role
decides which actions you can use. With two servers, your account can be different on each node; ask your administrator.

## Sign in and find your way

1. Open the management URL. Choose **EN** or **NL**; the theme button switches
   between light and dark mode.
2. Enter your username and password. The eye button reveals the password locally.
3. If your account uses 2FA, enter the current six-digit authenticator code.
   Pasting a complete code also works.
4. Open **Overview** for service status and destination rules, **Proxy
   configuration** for drafts and activation, or **Settings** for HA and accounts.
   **Live logs** opens over the current page.
5. Press **Ctrl+K** (**Cmd+K** on a Mac) or choose **Search** in the sidebar to
   find a page, setting or action, or to search the filter rules from any page.

On **Overview**, the counters above the rules filter the list: choose
**Comments** to see only comments, and choose it again to see everything.
**Recent activity** shows the latest rule, configuration and account changes and
sign-ins from the audit log. Choose a rule change to see
[what changed and undo it](#review-and-undo-rule-changes).

A window closes with **Escape** or with a click next to it. If you had already filled something in,
the console first asks whether you want to discard it.

Functions marked **Planned** do not exist yet. Choose one to read what it will
do, what you can use now and where it stands on the [roadmap](planned-work.md).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Overview of the console](../assets/en/overview.png){ loading=lazy width="1360" height="1178" }
<figcaption>The overview brings node status, service actions, destination rules and recent activity together.</figcaption>
</figure>

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Searching pages, actions and filter rules](../assets/en/search.png){ loading=lazy width="580" height="189" }
<figcaption>One search box finds pages, settings, actions and filter rules.</figcaption>
</figure>

## Understand the two HA roles

| What you need to know | Node A | Paired node B |
| --- | --- | --- |
| Edit, delete or reorder shared rules | Yes | Read only |
| Publish shared Tinyproxy settings | Yes | Applied automatically from A |
| Serve clients through the VIP | When it owns the VIP | After failover, when it owns the VIP |
| Manage accounts and 2FA | Local accounts | Its own accounts, and [those of A if that is on](high-availability.md#use-the-same-accounts-on-both-nodes) |

The shared address (VIP) can move to B when A fails. B then handles the traffic with the rules it
last received, but you still change rules on A. The notice on B reminds you of this.

Is A unavailable for longer? Repair it first. On a cluster with
[protected HA](protected-ha.md#manage-filter-rules-on-b-while-a-is-off), a system administrator can
manage the rules on B in the meantime. Do not remove the pairing just to be able to edit.

## How filter rules work

A filter rule describes a **destination**: the host name or IP address a client
asks the proxy for. The active [mode](#switch-between-allowlist-and-blocklist)
decides what a match means. On an allowlist a match is permitted and everything
else is blocked. On a blocklist it is the other way round.

| You enter | It matches | It does not match |
| --- | --- | --- |
| `example.com` | `example.com` | `www.example.com` |
| `*.example.com` | `example.com`, `www.example.com`, `a.b.example.com` | `badexample.com` |
| `192.0.2.10` | requests for that exact IP address | names that resolve to that address |
| Regex `^mirror[0-9]+\.example\.net$` | `mirror1.example.net`, `mirror25.example.net` | `mirror.example.net` |
| Comment `Office` | nothing; it is a heading in the list | |

- **One rule is enough.** The order of the rules does not matter, and a rule
  cannot make an exception to another rule.
- **Only the host counts.** If you paste `https://example.com/page`, the console
  keeps `example.com`. A rule cannot allow or block one page of a website.
- **Check the subdomains.** Many websites load parts from other names. If a site
  only half works, look at [what was blocked](#see-what-was-blocked).
- **Names with special characters** need their `xn--` form, for example
  `xn--mnchen-3ya.de`, because that is what browsers ask for.
- **Prefer a domain name over regex.** Regex uses POSIX ERE: write `[0-9]`
  instead of `\d`, put a backslash before a dot, and use `^` and `$` to match
  the whole name. Without them, `example\.com` also matches
  `example.com.attacker.test`. A pattern cannot contain a space, and `#` only as `\#`.

The console refuses a pattern that matches every destination. If such a rule is
already in the file, for example because it was edited by hand, the list shows a
warning below it. On an allowlist that rule opens the proxy to every destination,
so edit or remove it. A rule from an earlier version can also have the warning that Tinyproxy uses
only a part of it: write a pattern without a space or a loose `#` instead.

## Check an address

Someone reports that a website does not work? Choose **Check an address** on the
Overview page and enter the host name, an IP address or the complete URL. The console
shows whether the saved rules allow or block it, and which rules match.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Checking an address against the filter rules](../assets/en/check-address.png){ loading=lazy width="560" height="266" }
<figcaption>Each matching rule is shown with its description.</figcaption>
</figure>

- If no rule matches, **New rule for this address** opens the rule window with the name
  filled in.
- A website often loads parts from other names. [Blocked destinations](#see-what-was-blocked) shows them.
- The check covers the filter rules only. The proxy configuration
  can still refuse a client address or port, and a saved change works only after
  Tinyproxy has applied it.

## See what was blocked

Choose **Blocked** above the filter rules to see which destinations the filter refused in the last hour, day or
week. The list shows how often each address was asked for and when that last happened.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Destinations that the filter refused in the last 24 hours](../assets/en/blocked.png){ loading=lazy width="720" height="464" }
<figcaption>Make a rule for an address directly from the list.</figcaption>
</figure>

- On an allowlist, **Allow…** opens a new rule for the address. Choose **Valid for** if it is only needed for a
  while. After saving, you return to the list and can continue with the next address.
- On a blocklist, **Why?** shows which rule or filter list blocks the address.
- **Allowed now** means that the saved rules let the address through by now.

Do not allow everything in the list. Much of it is advertising, tracking or software that looks for updates. Start
with the names that belong to the website that does not work.

**The list stays empty until Tinyproxy records refusals.** A new installation uses `LogLevel Warning` and does not
keep the names of visited websites. If your organization allows it, choose **Prepare this change** in the
window: `LogLevel Notice` is then ready in your draft under **Proxy configuration**, and you publish it. The log then contains the refused destination and not the client that asked for it, for 7 days unless you
[chose another period](logging.md). On HA, look on the node that has the virtual IP: each node only knows its own traffic.

## Add a destination rule

1. On the standalone node or node A, choose **New rule**.
2. Keep **Domain name** for ordinary destinations. `example.com` matches that
   domain; `*.example.com` includes the domain and its subdomains.
3. Add a description if you like, so that others understand the reason.
   Use **Comment** for a heading in the list. Use regex only if you know how it works.
4. Wait for the validation result next to the input. Correct errors before saving.
5. Leave **Apply changes after saving** selected to apply the change. Choose
   **Save rule** and wait for the save and service result.
6. On HA, check **Settings → High availability → Policy synchronization** on
   both nodes. After a moment, both show the same revision. A rule list that is open
   on B refreshes by itself.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![New destination rule](../assets/en/new-rule.png){ loading=lazy width="520" height="720" }
<figcaption>Add a domain, a description if you like, and how long the rule stays.</figcaption>
</figure>

If you clear this option, the rule is saved but not yet active, and B does not receive it.
Restart Tinyproxy in the console when you are ready.

### Let a rule end by itself

Does someone need a website for one day, or a supplier for one project? Choose under **Valid for** how long
the rule stays: from one hour to 30 days, or until a date and time. The list shows the end time, and ProxyPermit
removes the rule within a minute after it.

- **Edit** keeps the end time until you choose another one. **No end time** makes the rule permanent.
- **History** shows when a rule ended, and the audit log records it. If you restore a rule whose time is over,
  it is removed again.
- The end time also applies on a blocklist: after it, the destination is open again.
- An open connection is not cut off. The proxy refuses the next request.
- Do changes wait in **Proxy configuration**, or was a publication interrupted? Then the rule stays active
  until that is solved. The list shows this, and [notifications](administration.md#receive-notifications) report it.
- On HA, the node that manages the rules removes it, and the other node follows. While that node is off, the
  rule stays active on the other one.

In the filter file, an export or an import, the end time is the first part of the description, in UTC:
`example.com # [until 2026-12-29 10:00 UTC] Installation of the printer`. Older versions of ProxyPermit
read this as an ordinary description and do not remove the rule.

### Let a rule work only at certain times

Should a website be open only during office hours, or blocked during lessons? Choose **On certain days and hours…** under
**Active**, mark the days and enter both times.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![The days and hours of a rule](../assets/en/rule-hours.png){ loading=lazy width="474" height="176" }
<figcaption>The time zone is that of your browser. It stays with the rule, also in summer and winter.</figcaption>
</figure>

- **On an allowlist**, the destination is open during these hours. **On a blocklist**, it is blocked during these hours.
- An end that is earlier than the start is on the next day: Friday 22:00 to 06:00 ends on Saturday morning.
- Twice the same time, such as 00:00 and 00:00, means a whole day.
- The list shows the hours. Outside them, the rule has the label **Outside its hours**.
- The rule opens and closes within a minute. A connection that is open at that moment stays open until the browser or the
  website closes it, so a video or a chat can continue for a while.
- **History** shows only what people change, not each opening and closing. The audit log records both.
- Do changes wait in **Proxy configuration**? Then the hours wait too. [Notifications](administration.md#receive-notifications)
  report it. On HA, the node that manages the rules opens and closes them, and the other node follows. While that node
  is off, nothing changes on the other one.

You can combine this with an end time, for example for a course of four weeks.

## Edit, delete and arrange rules

Use the search box to find a domain, pattern or description. **Edit** updates
the selected rule. **Remove** first shows which rule it is about. A change can have
an immediate effect on the people who use the proxy.

### Switch a rule off for a while

Do you want to test whether a rule is still needed, or allow a website again next month? Choose **Switch off**. The rule stays in
the list with its description, hours and end time, but the proxy no longer uses it. **Switch on** brings it back.

<figure class="docs-figure" markdown="span">
![Rules that are off or outside their hours](../assets/en/rules-off.png){ loading=lazy width="796" height="320" }
<figcaption>A rule that is off is crossed out. The counter "Not active" above the list shows only these rules.</figcaption>
</figure>

A rule that you switch off stays off, also when it has hours. **Check an address** tells you when a rule exists but does not work now.

### Change several rules at once

To remove several rules, or switch them off or on:

1. Choose **Select** above the list and mark the rules. Hold Shift to mark everything
   between two rules. Search first and choose **Select all shown** to take every rule
   that was found; earlier choices stay when you search again.
2. Choose **Switch off**, **Switch on** or **Remove**. When you remove rules, check the number in the question.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Selecting several rules](../assets/en/select-rules.png){ loading=lazy width="770" height="967" }
<figcaption>The bar above the list shows how many rules are selected.</figcaption>
</figure>

Tinyproxy applies this as one change. **History** brings all rules back in one step.

### Find rules that nobody uses

An allowlist only grows. To clean it up, choose **Select** and then **Find unused rules**. Choose how long a rule must
have been unused. **Select these … rules** marks them in the list; look at them there and choose **Remove**.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Rules that nothing used on 30 days with traffic](../assets/en/unused-rules.png){ loading=lazy width="720" height="358" }
<figcaption>The window shows when each rule was last used.</figcaption>
</figure>

- **Only days with traffic count.** A weekend, a server that was off or a standby node never makes a rule look unused.
  Counting starts when you install this version, so the first rules appear after 7 days with traffic.
- **Check before you remove.** Some rules are needed once a year, for example for a tax return. The description helps.
  On a very busy proxy, the log can also miss a request.
- **Temporary rules, rules with hours, rules that are off, and filter lists** are not shown.
- **On HA**, each node only knows its own traffic. Look on the node that normally has the virtual IP.

ProxyPermit can only count what Tinyproxy records. A blocklist needs `LogLevel Notice`. An allowlist needs `Connect` or
`Info`, and [the log then also shows who visited what](logging.md#what-is-retained), for as long as you keep it.
Do not raise the level only for this without asking who is responsible for privacy. ProxyPermit itself keeps only the
last day on which each rule was used: no websites, devices or numbers of requests.

### Change the order

Drag the handle in front of a rule to change the order. This works with a mouse and with a finger.
On a keyboard, go to the handle with **Tab** and press the arrow keys, **Home** or **End**. The order
makes the list easier to read, but does not change which destinations match.

Did someone else change the list while you were working? Your action is then refused, so that nothing
is overwritten. Your text stays in the window: copy what you need, refresh the list and open the rule
again.

## Review and undo rule changes

1. Choose **History** above the rules, or a rule change under **Recent activity**.
2. Select a change to see the added and removed rules, who made the change and when.
3. To go back, choose **Restore these rules**. This returns the whole list to how
   it was before the selected change, so newer changes are undone too. The window
   first shows exactly which rules will change.

Tinyproxy applies the restored rules immediately. Restoring is a new change in
the history, so you can undo it as well. If someone changes the rules while the
window is open, nothing is restored: check the refreshed comparison and try again.

- The last 50 versions of the rule list are kept on the node, next to the filter file.
- The user name comes from the audit log and disappears when that record expires.
- Everyone who can view the rules can view the history. Restoring needs the proxy
  manager or system administrator role. On a paired backup, restore on node A.
- A publication of the filter file from **Proxy configuration** is included.
  Other settings are not. If the file was changed outside the console, the
  history says that other changes may be included.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Change history with the difference and the restore preview](../assets/en/history.png){ loading=lazy width="980" height="700" }
<figcaption>Select a change to see what it did. Below it, the console shows what restoring would change.</figcaption>
</figure>

## Import or export rules

1. Export the current list before a large change and store the download securely.
2. Choose **Import** and paste rules or open a text file. Put one rule on each
   line; comments begin with `#`.
3. Choose whether to add to the list or replace it. Replacing removes all existing rules, so
   choose it only for a complete list. **Expected changes** shows which rules are added and
   removed, and which lines cannot be used.
4. Choose whether Tinyproxy restarts and confirm. Then check the result. With HA, check on B
   that the same revision is active.

For example:

```text
# Business applications
github.com # Source control
*.office.com # Email and documents
^mirror[0-9]+\.example\.net$ # Package mirrors
```

Lines that are not valid are skipped and listed with their line number; the rest
is imported. Rules that already exist are skipped too.

You can also use lines from another program. ProxyPermit converts them to rules with the same meaning:

| Line | Used by | Becomes |
| --- | --- | --- |
| `.example.com` | Squid, a text file with domains | `*.example.com` |
| `acl office dstdomain .example.com www.example.org` | Squid | `*.example.com` and `www.example.org` |
| `0.0.0.0 ads.example.com` | Hosts file, Pi-hole | `ads.example.com` |
| <code>&#124;&#124;ads.example.com^</code> | AdGuard, uBlock Origin | `*.ads.example.com` |
| `address=/ads.example.com/0.0.0.0` | dnsmasq | `*.ads.example.com` |

The last three block an address. An allowlist refuses them, because the same rule would open that
address there. Rules about a path, a file or a device cannot be converted.

!!! tip "Does someone else maintain the list?"
    Add its address under [Filter lists](filter-lists.md) instead. ProxyPermit then keeps it up to date.

A pattern is shown and exported as a domain name only when it means exactly that
domain or `*.domain`. Every other regular expression, such as
`^mirror[0-9]+\.example\.net$`, stays as it is in the list, in a readable export
and during an import.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Import rules from text or a file](../assets/en/import.png){ loading=lazy width="638" height="576" }
<figcaption>Choose a text file or paste one rule per line, then review the import mode.</figcaption>
</figure>

An exported file shows which destinations you allow or block. Store it with care and delete it
when you no longer need it.

## Switch between allowlist and blocklist

**Allowlist** permits matching destinations and blocks the rest. **Blocklist**
blocks matching destinations and permits the rest. In both modes, the proxy still checks who may
use it and which ports are allowed.

1. Open **Proxy configuration → Allowlist or blocklist**.
2. Select the desired mode and choose **Review change**.
3. Read what it means. Your rules stay, but their meaning is reversed.
   An empty allowlist blocks all destinations; an empty blocklist blocks none.
4. Confirm that you understand this and choose **Apply to draft**. Nothing is active yet.
5. Go through all rules. Save the draft if someone else must check it first.
6. Choose **Publish and activate** and confirm the restart. If this fails, the previous
   configuration returns and the console shows the error.
7. Test from a device that uses the proxy: one destination that must work and one that must be
   blocked. With HA, also check on B that the same revision is active.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Reviewing a filter mode change](../assets/en/filter-mode.png){ loading=lazy width="760" height="384" }
<figcaption>Review the effect before applying a different filter mode to your draft.</figcaption>
</figure>

Is filtering turned off? Then set the filter file first; switching the mode does not create one.

For HTTPS, the proxy sees only the name of the website, not the page. It can therefore allow or block
a website as a whole.

## See exactly what is in your draft

**Your draft** on the page **Proxy configuration** shows whether your work is unsaved, saved but not
active, or equal to the active configuration. Red lines with a minus disappear; green lines with a
plus are added. Passwords are hidden.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Reviewing the working draft](../assets/en/draft.png){ loading=lazy width="1078" height="365" }
<figcaption>The draft comparison shows exactly which settings would be added or removed.</figcaption>
</figure>

Use the buttons in the panel to save, publish or discard the draft. A saved draft is still there when
you open the page again; text that you did not save is not. Drafts of the settings and of the filter
file are separate. For very large files, use the editor to see everything.

## Check the status

The status on **Overview** is about the node whose console you have open. **Status unconfirmed** means
that the console could not check the current state; an older green status then proves nothing.

Each node regularly checks whether its own proxy answers. That does not tell you whether a particular
website works: test that from a device that uses the proxy, or [check the address](#check-an-address).

With two servers, the administrator can practise a failover in the [test lab](vm-lab.md). See
[failover protection](high-availability.md#understand-failover-protection) for what HA does and does
not prevent.

## Inspect logs and troubleshoot

Open **Live logs** on any page. Choose a source and severity, search for text, or use **Date range** for a
start and end date in your own time zone. Pause the view while you read and choose the live button to
return to the newest lines.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Live logs in dark mode with example events](../assets/en/logs-dark.png){ loading=lazy width="1118" height="624" }
<figcaption>Filter by source or severity and inspect individual events. The log entries shown here are examples.</figcaption>
</figure>

On a wide screen, use the dock button to place the log window below the page. It
stays open with the same filters and position when you go to another page.

<figure class="docs-figure docs-figure--wide" markdown="span">
![The log window docked below the filter rules](../assets/en/logs-docked.png){ loading=lazy width="1360" height="1160" }
<figcaption>With the logs docked, you can add a rule and see its effect on the same screen.</figcaption>
</figure>

- Checks by the server itself are hidden. **Show health checks** shows them.
- A download contains the page you see, not everything that is stored.
- Audit and management logs are kept for 30 days and proxy traffic for 7 days, unless the storage
  limit is reached earlier. If a result is incomplete, the console says so.

Finding nothing does not prove that something did not happen: it may be older than the logs. The
[logging guide](logging.md) explains more.

## Accounts, passwords and optional 2FA

**Change your password** under **Settings → My account → Change password**. You need your current password and, if
you use 2FA, your current code. You are then signed out everywhere else.

**Turn on 2FA** with **Set up 2FA**. Scan the QR code with your authenticator app and confirm with a
new code. 2FA is optional, but recommended. Never share the QR code or the key. If you lose your
authenticator, your administrator can restore your access.

**Check your sign-ins** under **Settings → My account → Sign-ins**: the times, IP addresses and browsers used with
your account. System administrators find the sign-ins of everyone under **Users and sign-in**. If you do not recognize one, change your password and tell your administrator. See
[sign-ins and IP addresses](logging.md#sign-ins-and-ip-addresses).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Recent sign-ins with time, address and browser](../assets/en/sign-ins.png){ loading=lazy width="850" height="319" }
<figcaption>Failed attempts and a first sign-in from another address stand out.</figcaption>
</figure>

System administrators can [receive a message](administration.md#receive-notifications)
when the proxy, the cluster or a certificate needs attention.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Notification settings for e-mail and webhook](../assets/en/notifications.png){ loading=lazy width="850" height="1172" }
<figcaption>Choose where messages go and what they are about, then send a test message.</figcaption>
</figure>

System administrators can also [download a backup of the node and restore it](administration.md#back-up-and-restore-from-the-console).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Restoring a backup with the differences per part](../assets/en/backup.png){ loading=lazy width="672" height="846" }
<figcaption>See what a backup would change before you restore it, and choose the parts.</figcaption>
</figure>

Give everyone an account of their own and remove it when someone leaves. If the proxy itself asks for
a user name, that is a separate list: removing a console account does not change it.

## Connection lost during a change

Keep the tab open: what you filled in stays on the page. The console keeps trying to connect and
repeats nothing by itself. Check whether your change was made before you try it again.

## Anti-lockout protection

**Settings → Console → Anti-lockout** shows the networks from which the server can always be managed, and the
ports that stay open for this. No change in the console can close them, so you cannot lock yourself
out. With two servers, each node has its own list.

This does not give those networks free access to websites: the filter rules still apply. If your
browser uses the proxy, make an exception for the address of the console.

Does the panel say **Not configured**? Ask the administrator to
[set up the profile](administration.md#anti-lockout-profile).

## On a phone or smaller screen

The console works in the browser of a phone or tablet, such as Safari on iPhone and iPad and
Chrome on Android. You do not need an app. The same pages and permissions apply.

- Tap the navigation button beside the logo to open the menu. It closes after your choice.
- Tap next to a window to close it.
- Drag the handle in front of a rule to move it. The rest of the rule scrolls the page.

On this documentation site, select a
screenshot to enlarge it; zoom in for detail and press **Escape** to close it.

??? example "Show the mobile console in dark mode"

    <figure class="docs-figure docs-figure--mobile" markdown="span">
    ![Mobile overview in dark mode](../assets/en/overview-mobile.png){ loading=lazy width="390" height="844" }
    <figcaption>The mobile overview keeps status and service actions within reach.</figcaption>
    </figure>
