# Using the management console

[Nederlands](../nl/werkinstructie.md) · [Documentation](README.md)

This guide follows the controls in the web interface. Screenshots use an isolated
example installation; addresses, accounts and rules are not production data.
For installation and recovery commands, use the [administrator guide](administration.md).

New to the console? Start with [First steps](getting-started.md). Unfamiliar
words are explained in [Terms explained](glossary.md).

Select a screenshot to enlarge it. Use the arrows to browse and **×** or **Escape** to close it.

## Before you start

Get the management URL and your individual account from your administrator. The
management console is separate from the proxy listener, usually on port 3128.
Keep the management console on the trusted management network and use your
organization's HTTPS address. Do not ignore certificate warnings.

Your account has a [role](roles.md): monitor, proxy manager or system administrator.
Some actions in this guide require proxy or system management rights. Accounts,
passwords, 2FA and roles remain local to each node.

## Sign in and find your way

1. Open the management URL. Choose **EN** or **NL**; the theme button switches
   between light and dark mode.
2. Enter your username and password. The eye button reveals the password locally.
3. If your account uses 2FA, enter the current six-digit authenticator code.
   Pasting a complete code also works.
4. Open **Overview** for service status and destination rules, **Proxy
   configuration** for drafts and activation, or **Settings** for HA and accounts.
   **Live logs** opens over the current page without changing your location.
5. Press **Ctrl+K** (**Cmd+K** on a Mac) or choose **Search** in the sidebar to
   find a page, setting or action, or to search the filter rules from any page.

On **Overview**, the counters above the rules filter the list: choose
**Comments** to see only comments, and choose it again to see everything.
**Recent activity** shows the latest rule, configuration and account changes and
sign-ins from the audit log. Choose a rule change to see
[what changed and undo it](#review-and-undo-rule-changes).

Functions marked **Planned** do not exist yet. Choose one to read what it will
do, what you can use now and where it stands on the [roadmap](planned-work.md).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Overview of the console](../assets/en/overview.png){ loading=lazy width="1360" height="1179" }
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
| Manage accounts and 2FA | Local accounts | Separate local accounts |

The active VIP node can change. This does not transfer policy editing authority
from A to B. The backup's persistent notice explains this restriction; attempts
to change rules are blocked in both the interface and server.

If A is unavailable, B continues using its last successfully applied policy.
Repair A before changing shared policy, or let a system administrator
[take over filter rules on B](high-availability.md#manage-filter-rules-on-b-while-a-is-off)
on a protected cluster. Do not revoke pairing just to bypass the read-only
restriction.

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
  only half works, look up the blocked names in **Live logs**.
- **Names with special characters** need their `xn--` form, for example
  `xn--mnchen-3ya.de`, because that is what browsers ask for.
- **Prefer a domain name over regex.** Regex uses POSIX ERE: write `[0-9]`
  instead of `\d`, put a backslash before a dot, and use `^` and `$` to match
  the whole name. Without them, `example\.com` also matches
  `example.com.attacker.test`.

The console refuses a pattern that matches every destination. If such a rule is
already in the file, for example because it was edited by hand, the list shows a
warning below it. On an allowlist that rule opens the proxy to every destination,
so edit or remove it.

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
- A website often loads parts from other names. Look those up in **Live logs** and
  check them as well.
- The check covers the filter rules only. The proxy configuration
  can still refuse a client address or port, and a saved change works only after
  Tinyproxy has applied it.

## Add a destination rule

1. On the standalone node or node A, choose **New rule**.
2. Keep **Domain name** for ordinary destinations. `example.com` matches that
   domain; `*.example.com` includes the domain and its subdomains.
3. Optionally add a description so another administrator understands the reason.
   Use **Comment** for a section heading. Use regex only if you understand the
   configured POSIX pattern type.
4. Wait for the validation result next to the input. Correct errors before saving.
5. Leave **Restart Tinyproxy after saving** selected to apply the change. Choose
   **Save rule** and wait for the save and service result.
6. On HA, check **Settings → High availability → Policy synchronization** on
   both nodes. The published and applied revisions should converge. The backup
   receives changes asynchronously; its open rule list refreshes automatically.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![New destination rule](../assets/en/new-rule.png){ loading=lazy width="520" height="534" }
<figcaption>Add a domain and an optional description. Validation appears beside the input.</figcaption>
</figure>

If automatic restart is unchecked, saving the file does not by itself activate
the new filtering behavior or publish a changed active policy. Restart through
the console after reviewing the changes. Never assume a save alone reached B.

## Edit, delete and arrange rules

Use the search box to find a domain, pattern or description. **Edit** updates
the selected rule. **Remove** asks for confirmation; confirm the actual rule
you intend to remove. Changes can immediately affect client access.

To remove several rules at once:

1. Choose **Select** above the list and mark the rules. Hold Shift to mark everything
   between two rules. Search first and choose **Select all shown** to take every rule
   that was found; earlier choices stay when you search again.
2. Choose **Remove** and check the number in the question.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Selecting several rules](../assets/en/select-rules.png){ loading=lazy width="770" height="925" }
<figcaption>The bar above the list shows how many rules are selected.</figcaption>
</figure>

Tinyproxy applies this as one change. **History** brings all rules back in one step.

Drag the handle to change the order on the standalone node or A. Ordering is
published to B automatically. If someone changed the list in the meantime,
refresh it before trying again; a stale reorder must not overwrite newer work.
Comments and order help readability; destination matching is governed by the
filter mode and pattern type, not by visual grouping alone.

If another administrator changes the list while you edit a rule or confirm a
deletion, the action is refused. Your editor input stays available. Copy any
text you want to keep, close the editor, refresh the list and reopen the intended
rule. Check its current contents before trying again.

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
3. Review validation and choose whether to append or replace. Replacement removes
   the existing list: do not select it unless the file is the complete desired list.
4. Review the restart choice and confirm import. Check the result, service state
   and, on HA, the applied revision on B.

For example:

```text
# Business applications
github.com # Source control
*.office.com # Email and documents
^mirror[0-9]+\.example\.net$ # Package mirrors
```

Lines that are not valid are skipped and listed with their line number; the rest
is imported. Rules that already exist are skipped too.

!!! warning "Lists for ad blockers and DNS filters"
    A line such as `||ads.example.com^` or `0.0.0.0 ads.example.com` is not a
    filter rule and is skipped. Convert such a list to one domain per line
    first, and import it only into a blocklist. Following a list by URL is
    [planned](planned-work.md#subscribed-filter-lists).

A pattern is shown and exported as a domain name only when it means exactly that
domain or `*.domain`. Every other regular expression, such as
`^mirror[0-9]+\.example\.net$`, stays as it is in the list, in a readable export
and during an import.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Import rules from text or a file](../assets/en/import.png){ loading=lazy width="638" height="576" }
<figcaption>Choose a text file or paste one rule per line, then review the import mode.</figcaption>
</figure>

An exported list contains destination information. Follow your organization's
storage and deletion policy; downloaded files have no automatic retention timer.

## Switch between allowlist and blocklist

**Allowlist** permits matching destinations and blocks the rest. **Blocklist**
blocks matching destinations and permits the rest. Client access, proxy
authentication and CONNECT port restrictions still apply in both modes.

1. Open **Proxy configuration → Allowlist or blocklist**.
2. Select the desired mode and choose **Review change**.
3. Read the impact statement. Existing rules are preserved and reverse meaning.
   An empty allowlist blocks all destinations; an empty blocklist blocks none.
4. Acknowledge the effect and choose **Apply to draft**. Nothing is active yet.
5. Review every existing rule. Save any changed filter draft before publishing.
   Check the draft and save it if another administrator must review it first.
6. Choose **Publish and activate** and confirm the service restart. Failed
   activation restores the previous configuration; investigate the reported error.
7. Test both an expected allowed destination and an expected blocked destination
   from an actual proxy client. On HA, also verify the applied revision on B.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Reviewing a filter mode change](../assets/en/filter-mode.png){ loading=lazy width="760" height="384" }
<figcaption>Review the effect before applying a different filter mode to your draft.</figcaption>
</figure>

If filtering is disabled, first configure the intended filter file. This shortcut
does not silently create a new file, erase rules, change their pattern type, or
disable the client network restrictions. For HTTPS, Tinyproxy can filter the
CONNECT destination; it cannot see URL paths inside an encrypted tunnel.

## Read status without mistaking stale information for health

The VIP indicator reports ownership on the node whose console you opened, not a
cluster-wide promise. **Status unconfirmed** means the latest state could not be
verified. Do not interpret an old green indicator as proof that a node is alive.

Keepalived monitors bounded local Tinyproxy HTTP responses as well as exchanging
VRRP messages. This can detect a stopped or non-responsive proxy even when its
TCP port still exists. It does not test external DNS, upstream servers, every
client ACL, or complete real-world forwarding. Test those separately.

For a planned failover test, use the [VM lab](vm-lab.md) and record the VIP owner,
client result and policy revisions before and after. Two-node VRRP does not
eliminate split-brain risk during a network partition; redundant networking and
an appropriate fencing design are separate operational decisions.

## Inspect logs and troubleshoot

Open **Live logs** from any page. Select source and severity, search for text, or
use **Period** for local start/end dates. The dates refer to your browser's local
timezone. Pause the view while reading and use the live button to return to now.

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

Recognized local health-check traffic is hidden by default. **Show health checks**
or an explicit server search includes it. Warnings, errors, remote requests and
unidentified historical closed-socket errors remain visible. Downloads contain
the selected page, not every retained record.

The default managed retention is 30 days for audit/management and 7 days for
Tinyproxy traffic. Storage limits can shorten history. Review incomplete-result
notices and the [logging guide](logging.md) before drawing conclusions from an
empty result. A missing log entry does not prove an action never happened.

## Accounts, passwords and optional 2FA

In **Settings**, use **Change password** for your account. Follow the labels for
the new password and current-password confirmation; sensitive changes can also
require your current authenticator code. A password change revokes old sessions.

To enable 2FA, choose **Set up 2FA**, confirm your identity, scan the QR code with
your authenticator, then confirm using a fresh code. It is optional. Do not
photograph or share the QR code or setup key. Follow the administrator's recovery
procedure if access to the authenticator is lost.

Check **Settings → Sign-ins** for the times, IP addresses and browsers used with your
account. If you do not recognize one, change your password and tell your
administrator. See [sign-ins and IP addresses](logging.md#sign-ins-and-ip-addresses).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Recent sign-ins with time, address and browser](../assets/en/sign-ins.png){ loading=lazy width="851" height="319" }
<figcaption>Failed attempts and a first sign-in from another address stand out.</figcaption>
</figure>

System administrators can [download a backup of the node and restore it](administration.md#back-up-and-restore-from-the-console).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Restoring a backup with the differences per part](../assets/en/backup.png){ loading=lazy width="672" height="814" }
<figcaption>See what a backup would change before you restore it, and choose the parts.</figcaption>
</figure>

Use individual accounts rather than sharing an administrator login. Add and
remove administrators only after checking their intended access. Removing a
console account does not remove any proxy authentication configured in Tinyproxy.

## Connection lost during a change

Keep the tab open: your input and dialogs remain on the page. The console checks
again automatically. It does not replay write requests or reload the page after
recovery. If a response was lost, verify the actual result before repeating the
action. Reloading or opening a page still requires a reachable server.

For planned improvements, see [Follow-up work](planned-work.md).

## See exactly what is in your draft

The **Your draft** panel shows whether work is unsaved, saved but inactive, or
already identical to the active configuration. Red minus lines will be removed;
green plus lines will be added. This also shows changes to rule order in the
native configuration. Password-bearing directives are masked in this comparison.
For very large files, review the complete native editor instead.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Reviewing the working draft](../assets/en/draft.png){ loading=lazy width="1078" height="365" }
<figcaption>The draft comparison shows exactly which settings would be added or removed.</figcaption>
</figure>

Use the panel's save, publish or discard action for the indicated draft. A saved
configuration draft survives reloading; unsaved editor text does not. A pending
filter draft is identified separately and can be discarded separately. The
backup stays read only even when it currently owns the VIP.

## Anti-lockout protection

**Settings → Anti-lockout** shows the trusted management networks and protected
SSH, web and proxy ports. An OS administrator pins this profile during installation
or upgrade. The GUI cannot delete the protected client Allow block or narrow the
protected proxy port/listener. These are local exceptions and do not get replaced
by policy synchronization. HA retirement keeps the dedicated UFW safety rules.

Destination filtering is still enforced. This does not grant unrestricted web
access: configure direct management access or a browser proxy-bypass entry for
the console. The profile cannot fix routing, upstream firewalls or incorrect
certificates. If the panel says **Not configured**, ask the OS administrator to
commission it using the [administrator instructions](administration.md#anti-lockout-profile).

## On a phone or smaller screen

Use the navigation button beside the logo to open the menu. The same pages and
permissions apply on smaller screens. On this documentation site, select a
screenshot to enlarge it; zoom in for detail and press **Escape** to close it.

??? example "Show the mobile console in dark mode"

    <figure class="docs-figure docs-figure--mobile" markdown="span">
    ![Mobile overview in dark mode](../assets/en/overview-mobile.png){ loading=lazy width="390" height="844" }
    <figcaption>The mobile overview keeps status and service actions within reach.</figcaption>
    </figure>
