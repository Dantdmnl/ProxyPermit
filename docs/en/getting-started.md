# First steps

[Nederlands](../nl/eerste-stappen.md) · [Documentation](README.md)

Sign in for the first time and add your first rule. You need the address of the console
and an account; your system administrator gives you both.

Is ProxyPermit not installed yet? Start with the [installation guide](installation.md).

## 1. Get the right address

Ask your administrator for the **management console URL**, your username and your
initial password. Open that URL in your browser. The proxy address, often ending
in `:3128`, is for client traffic; it is not the management console.

Use the HTTPS address supplied by your organization, or the local SSH tunnel
provided by your administrator. Do not continue past unexpected certificate warnings.

## 2. Sign in

Choose **EN** or **NL** and enter your credentials. The eye button lets you check
your password. If two-factor authentication (2FA) is enabled for your account,
enter the current six-digit code from your authenticator app.

2FA is optional. Set it up later under **Settings → My account** if you want it.
Never send passwords, setup QR codes or pairing codes in a support ticket.

<figure class="docs-figure docs-figure--signin" markdown="span">
![Sign in with your personal account. Language and theme controls stay at the top.](../assets/en/sign-in.png){ loading=lazy width="420" height="450" }
<figcaption>Sign in with your personal account. Language and theme controls stay at the top.</figcaption>
</figure>

## 3. Check where you are

**Overview** shows whether the proxy is running. With one server, you can go straight on to
step 4.

With two servers, the page also shows whether you are on **node A** or **node B**. You
change rules on A. B receives them automatically and shows that its rules are read only,
even while B handles the traffic. See [High availability](high-availability.md).

## 4. Add one rule

You need the role **Proxy manager** or **System administrator** for this. A **Monitor** can
only view the rules. See [Users and roles](roles.md).

What a rule does depends on the mode, shown under **Proxy configuration → Allowlist or
blocklist**:

- **Allowlist:** only the destinations in the list are allowed.
- **Blocklist:** the destinations in the list are blocked, everything else is allowed.

1. Choose **New rule** on the Overview page.
2. Keep **Domain name** and enter a website, for example `www.example.com`.
3. Add a description, so that others know why the rule exists.
4. Leave **Apply changes after saving** selected and choose **Save rule**. Wait for the
   message that the rule is active. Tinyproxy restarts for this, which can briefly interrupt connections.
5. Test it on a device that uses the proxy: open one website that should work and one that
   should not.

`example.com` matches only that name and not `www.example.com`. Use `*.example.com` to
include every subdomain. See [How filter rules work](user-guide.md#how-filter-rules-work).

With two servers, open **Settings → High availability → Policy synchronization** to
check that B received the change. This can take a little time.

Made a mistake? Choose **History** above the rules to see each change and
[undo it](user-guide.md#review-and-undo-rule-changes).

## 5. Know what saving means

| Action | What happens |
| --- | --- |
| Edit text in a form | Only your current browser view changes |
| Save a configuration draft | The server stores it, but Tinyproxy keeps using the active version |
| Publish and activate | The reviewed configuration is applied and Tinyproxy restarts |

A rule that you save without **Apply changes after saving** is stored, but not active yet.

Does your browser not use the proxy yet? See [Set up devices](device-setup.md).

Next: [Using the console](user-guide.md) for imports, changing filter modes,
logs and account settings. If a result is unexpected, start with
[Troubleshooting](troubleshooting.md) rather than repeating the change.
