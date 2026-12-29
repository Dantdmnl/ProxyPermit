# Manage rules with a script

[Nederlands](../nl/scripts.md) · [Documentation](README.md)

Another system can read and change the filter rules for you. A ticket system opens a website for a day after approval, or Ansible makes
sure that every server your software needs is allowed. Each change appears in the audit log with the name of the system.

This is off until a system administrator creates a token.

## Create a token

1. Open **Settings → Users and sign-in → Access for scripts** and choose **Set up**.
2. Give the token the **name** of the system that uses it, such as `ansible`. The audit log shows that name.
3. Choose what it may do. **Only read** is enough for a report or a dashboard.
4. Choose how long it is valid. If you use [notifications](administration.md#receive-notifications), you get a message two weeks before the end.
5. Enter the address of that system under **Only from these addresses**, if it has a fixed one. A stolen token then does not work elsewhere.
6. Choose **Create token**, confirm with your password and copy the token. ProxyPermit shows it only once.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Access for scripts with one token and the form for a new one](../assets/en/script-access.png){ loading=lazy width="851" height="451" }
<figcaption>Every system has its own token, so you can remove one without affecting the others.</figcaption>
</figure>

!!! important "Treat a token like a password"

    Keep it in the secret store of your system, such as Ansible Vault, and not in the script itself. Anyone with a token that may change
    rules decides which websites your devices reach.

## Try it

Put the address and the token in variables first:

```bash
PROXYPERMIT=https://proxy.example.com:8444
read -rs TOKEN   # Paste the token and press Enter. It does not appear on the screen.
```

Show the rules:

```bash
curl -H "Authorization: Bearer $TOKEN" "$PROXYPERMIT/api/v1/rules"
```

Add a rule. An existing rule stays, so you can repeat the request safely:

```bash
curl -H "Authorization: Bearer $TOKEN" --json '{"address": "updates.example.com", "description": "Ticket 1042"}' "$PROXYPERMIT/api/v1/rules"
```

Add a rule that ends after 8 hours (28,800 seconds):

```bash
curl -H "Authorization: Bearer $TOKEN" --json '{"address": "updates.example.com", "expires_in": 28800}' "$PROXYPERMIT/api/v1/rules"
```

Remove a rule:

```bash
curl -X DELETE -H "Authorization: Bearer $TOKEN" "$PROXYPERMIT/api/v1/rules?address=updates.example.com"
```

The option `--json` needs curl 7.82 or newer. With an older version, use `-H 'Content-Type: application/json' -d '…'`.

Does curl report an unknown certificate? Then the console uses a certificate from your own CA. Give curl
[that CA certificate](management-https.md#trust-the-node-ca) with `--cacert ca.crt`. Do not turn the check off: the token would then be readable for others.

## Use it in Ansible

This task allows two addresses. It reports a change only when something really changed.

```yaml
- name: Allow the addresses that this application needs
  ansible.builtin.uri:
    url: https://proxy.example.com:8444/api/v1/rules
    method: POST
    headers:
      Authorization: "Bearer {{ proxypermit_token }}"
    body_format: json
    body:
      rules:
        - address: api.example.com
          description: Order system
        - address: "*.cdn.example.com"
          description: Order system
  delegate_to: localhost
  run_once: true
  register: rules
  changed_when: rules.json.changed > 0
```

## Use it in PowerShell

```powershell
$headers = @{ Authorization = "Bearer $env:PROXYPERMIT_TOKEN" }
$rule = @{ address = 'updates.example.com'; description = 'Ticket 1042'; expires_in = 28800 } | ConvertTo-Json
Invoke-RestMethod -Uri https://proxy.example.com:8444/api/v1/rules -Method Post -Headers $headers -ContentType application/json -Body $rule
```

## All requests

| Request | What it does |
| --- | --- |
| `GET /api/v1/rules` | Shows your own rules. Domains from [filter lists](filter-lists.md) are not included |
| `POST /api/v1/rules` | Adds one rule, or up to 1,000 with `{"rules": […]}`. Changes the description or end time of a rule that exists |
| `DELETE /api/v1/rules?address=…` | Removes one rule |
| `GET /api/v1/check?address=…` | Tells whether the filter allows an address, and which rules or lists decide that |
| `GET /api/v1/status` | Shows whether the proxy runs, what the filter does, and whether rules can change now |

A rule has these fields:

| Field | Meaning |
| --- | --- |
| `address` | A domain such as `example.com`, one with all subdomains such as `*.example.com`, or an IPv4 address |
| `pattern` | A regular expression, instead of `address`. When you remove one, encode special characters in the address of the request |
| `description` | Optional, at most 500 characters |
| `expires_in` | Optional: the number of seconds until the rule ends, from 60 to one year |
| `expires` | Optional: the end time in the form `2027-01-31T18:00:00Z`, or `null` for a rule without an end |
| `hours` | Optional: when the rule works, such as `{"days": ["Mon", "Tue"], "start": "08:00", "end": "17:00", "zone": "Europe/Amsterdam"}`, or `null` for always |
| `enabled` | Optional: `false` switches the rule off, `true` switches it on |

If you leave out a field, an existing rule keeps what it has. A rule that someone switched off therefore stays off.

The answer to `GET` also has `active`: whether the proxy uses the rule at this moment.

Whether a rule allows or blocks an address depends on [the filter mode](user-guide.md#switch-between-allowlist-and-blocklist) of the proxy. `status` shows that mode as
`allowlist` or `blocklist`, or as `disabled` when the filter is off.

!!! tip "Send many rules in one request"

    One request is one change: Tinyproxy loads the rules once, and you can undo everything in one step. If one rule is wrong, nothing
    changes.

## Answers

| Status | Meaning | What to do |
| --- | --- | --- |
| 200 | Done. `changed` tells how many rules changed, and `result` what happened to each rule | Nothing |
| 400 | Something in the request is wrong | Read `error` |
| 401 | The token is missing, unknown or expired, or does not work from this address | Check the token in **Settings** |
| 403 | The token can only read, or the request did not use `https://` | Create a token that may change rules |
| 404 | There are no tokens, or this address does not exist | Create a token |
| 409 | Rules cannot change now, for example because a draft is waiting in the console | Read `error` and try again later |

After a change, Tinyproxy loads the rules within a few seconds. `lastChange` in `status` shows how that went.

## With two servers

- Make the token on node A and use the address of node A. It manages the rules, and node B copies them.
- Tokens stay on the node where you made them. On node B, a token can read. It can change rules only while
  [node B manages them](protected-ha.md#manage-filter-rules-on-b-while-a-is-off).

## When something changes

- **A system stops, or a token may have leaked:** remove that token. It stops working at once.
- **A token expires:** create a new one with another name, use it in the system, and remove the old one.
- **An administrator leaves:** the tokens that they made keep working. The list shows who made each token.
- **You move to another server:** an [encrypted backup](administration.md#backup-and-restore) can contain the tokens, so scripts keep working.

You find all changes in the [audit log](logging.md) under names such as `token:ansible`. You can undo them in the history of the rules.
