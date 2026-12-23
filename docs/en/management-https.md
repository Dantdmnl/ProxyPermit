# HTTPS for the management interface

[Nederlands](../nl/beheer-https.md) · [Administration](administration.md)

With **v1.4.0**, the guided installer suggests HTTPS with a local CA for new
installations. You can also choose HTTP or supply your own certificate and key.
An upgrade preserves your existing management transport settings.

Gunicorn and Granian can serve management HTTPS directly. A reverse proxy is
optional. Management certificates are separate from the internal HA certificates;
renewal does not change replication pins or restart Tinyproxy and Keepalived.

## Use the web interface

Open **Settings → Management HTTPS** using a **System administrator** account.
Proxy managers and monitors cannot start HTTPS jobs or download the CA through
the management API. Existing installations need one supported app upgrade to
install the restricted system helper.

- For an HTTP node, choose **Prepare HTTPS** and confirm your current password
  and a fresh authenticator code if 2FA is enabled. Preparation does not restart
  the interface. Initial HTTP setup is permitted only through a local SSH tunnel;
  a remote HTTP connection cannot perform these actions.
- Download the public node CA, verify its displayed fingerprint and trust it
  according to your organisation's policy. Confirm **I have verified and trusted
  this node CA**, choose **Activate HTTPS** and reauthenticate. The same address
  and port switch to HTTPS. The page offers the secure URL while the manager restarts.
  If the activation response is lost, open that secure URL before trying again;
  the interface does not automatically repeat the maintenance request.
- For a managed HTTPS node, choose **Renew certificate** and reauthenticate.
  The existing CA is retained. Daily automatic renewal remains enabled.

The panel identifies the target node and lists OS-approved management names.
The browser cannot select file paths, run root commands or issue certificates
for arbitrary domains. Additional DNS identities require OS approval. A stale
plan, changed configuration or revoked administrator role is refused. Passwords
and authenticator codes are never stored in maintenance job files.

Through the VIP, check the target node first. HTTPS management remains local to
that node; its certificates are not copied to the peer. A takeover can require
signing in again. Certificate replacement supplied by an external issuer still
uses that issuer's renewal process.

## OS fallback: enable HTTPS

Keep an SSH session open for recovery and check the node clock. Choose that
node's actual management DNS name and IP address:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_tls enable \
  --dns proxy.example.internal --ip 192.0.2.11
```

Without `--apply`, this prints a plan. Check the names and listener, then repeat
with `--apply`. For custom installations, also pass `--install-dir`. Repeat on
each node with its own addresses. The existing bind address, port and firewall
are preserved. Existing administrator-provided TLS is not overwritten.

The tool creates a unique node CA, whose key is root-only, and a 90-day server
certificate. The management service briefly restarts during activation and renewal.
Settings shows the expiry and fingerprint and warns in the final 30 days.

## Trust the node CA

Retrieve the **public** `/etc/proxypermit/management-tls/ca.pem` over trusted SSH.
Compare its SHA-256 fingerprint with the tool's output through that trusted
channel, then trust it in your browser/client according to organisational policy.
Never copy `ca-key.pem` or any `key.pem` to client devices. Each node has its own CA.

Use `https://` with the existing address and port. SSH tunnels still work; their
local port now carries HTTPS. `localhost`, `127.0.0.1` and `::1` are included for
local verification. A browser warning before explicitly trusting the CA is
expected: this CA is not publicly trusted.

## Renewal and recovery

The daily timer renews when 30 days or less remain, including an already expired
server certificate. The server key changes; the trusted CA stays the same.

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls status
sudo systemctl list-timers proxypermit-management-tls-renew.timer
sudo systemctl start proxypermit-management-tls-renew.service
```

Use `renew --force --apply` for an early renewal test. The CA lasts ten years.
If it cannot cover a new server certificate's lifetime, renewal requires explicit
CA trust migration; it never silently replaces the trusted CA.

Activation validates the pair and the live HTTPS listener using CA validation
and the expected certificate fingerprint. Failed readiness restores the previous
management configuration. A durable checkpoint and boot guard recover interrupted
activation; a verified activation is completed forward. External environment
edits during a pending operation require OS review instead of being overwritten.

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls recover --apply
sudo journalctl --namespace=proxypermit \
  -u proxypermit-management-tls-renew.service --since today
```

App upgrades retain TLS. App rollback preserves its current certificate binding
and rejects releases predating this workflow. Uninstallation removes matching
owned renewal/recovery units and retains certificates in `/etc/proxypermit`.

## TLS 1.3 and post-quantum key exchange

The console accepts only TLS 1.3. With OpenSSL 3.5 or later, Gunicorn then
negotiates the hybrid post-quantum key exchange X25519MLKEM768 by default, so
recorded traffic cannot be decrypted later with a quantum computer. Certificates
stay classic.

| Operating system | OpenSSL | Hybrid key exchange |
| --- | --- | --- |
| Debian 13 | 3.5 | Yes |
| Ubuntu 26.04 LTS | 3.5 | Yes |
| Debian 12, Ubuntu 22.04, Ubuntu 24.04 | 3.0 | No; TLS 1.3 with X25519 |

Granian uses its own TLS library and currently offers only classic key exchange.
Choose Gunicorn, or a reverse proxy with OpenSSL 3.5, if you need hybrid key
exchange on the console.

Check the negotiated group from a client with OpenSSL 3.5:

```bash
openssl s_client -connect proxy.example.local:8444 -tls1_3 -groups X25519MLKEM768 </dev/null | grep 'Negotiated TLS1.3 group'
```

If an older reverse proxy or monitoring system cannot use TLS 1.3, set
`MANAGER_TLS_MIN_VERSION=1.2` in `/etc/proxypermit/.env` and restart the console.
Only `1.3` and `1.2` are accepted; any other value stops the console from
starting. Modern clients still use TLS 1.3. The internal HA endpoint always
requires TLS 1.3.

## Behind a reverse proxy

Keep the console on loopback with HTTP, let the proxy handle HTTPS, and set these
values in `/etc/proxypermit/.env`. Then restart the console.

```ini
MANAGER_SCHEME=http
PROXY_FIX_ENABLED=true
SESSION_COOKIE_SECURE=true
```

`PROXY_FIX_ENABLED=true` makes the console trust the forwarded headers, so only
the proxy may be able to reach the application listener. The proxy must overwrite
or remove these headers instead of passing on what a browser sends:

| Header | Why the console needs it |
| --- | --- |
| `X-Forwarded-Proto` | Must be `https`. Otherwise the console sends no HSTS and refuses changes because the origin does not match. |
| `X-Forwarded-Host`, or the original `Host` | Must be the address in the browser, with the port if it is not 443. A mismatch gives **The request origin is not allowed**. |
| `X-Forwarded-Port` | Set it to the public port or remove it. |
| `X-Forwarded-For` | The client address in the audit log. With more than one proxy, set `PROXY_FIX_X_FOR` to the number of trusted proxies. |

The nginx examples in `deploy/nginx/` already set all of them. For other proxies:

**Caddy**

```caddyfile
console.example.com {
    reverse_proxy 127.0.0.1:8080 {
        header_up -X-Forwarded-Port
    }
}
```

**HAProxy**

```haproxy
frontend console
    mode http
    bind :443 ssl crt /etc/haproxy/console.pem ssl-min-ver TLSv1.3
    http-request set-header X-Forwarded-For %[src]
    http-request set-header X-Forwarded-Proto https
    http-request set-header X-Forwarded-Host %[req.hdr(host)]
    http-request del-header X-Forwarded-Port
    default_backend console
backend console
    mode http
    server local 127.0.0.1:8080
```

**Apache**

```apache
<VirtualHost *:443>
    ServerName console.example.com
    SSLEngine on
    SSLCertificateFile /etc/ssl/certs/console.pem
    SSLCertificateKeyFile /etc/ssl/private/console.key
    ProxyPreserveHost On
    RequestHeader unset X-Forwarded-Port
    RequestHeader set X-Forwarded-Proto https
    ProxyPass / http://127.0.0.1:8080/
    ProxyPassReverse / http://127.0.0.1:8080/
</VirtualHost>
```

Caddy sets the other headers itself. Apache needs `mod_ssl`, `mod_headers` and
`mod_proxy_http`, and sets `X-Forwarded-For` and `X-Forwarded-Host` itself.
Sign-in, cookies, redirects and origin checks were tested with these
four proxies; see the [verification report](verification.md).

## Replace and renew your own certificate

A certificate from a public or internal CA stays the responsibility of its
issuer. ProxyPermit has no ACME client of its own; let Certbot, acme.sh or your
PKI tooling renew the certificate, and hand the result to the console with one
command:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_certificate \
  --cert /etc/letsencrypt/live/console.example.com/fullchain.pem \
  --key /etc/letsencrypt/live/console.example.com/privkey.pem
```

Without `--apply`, this only checks the files. With `--apply`, the command:

1. checks that the certificate and key match, are valid now and belong to root;
2. refuses a certificate that does not cover every current name and address.
   Pass `--allow-name-change` if you change the names on purpose;
3. copies both files, restarts only the console and checks that it presents the
   new certificate. If not, the previous certificate becomes active again.

If the certificate is already active, nothing restarts. To run this after every
Certbot renewal, create `/etc/letsencrypt/renewal-hooks/deploy/proxypermit` as
root with mode `0755`. Certbot runs it for each renewed certificate, so the first
line skips the others:

```sh
#!/bin/sh
[ "$RENEWED_LINEAGE" = /etc/letsencrypt/live/console.example.com ] || exit 0
cd /opt/proxypermit/current || exit 1
exec .venv/bin/python -m scripts.deploy.management_certificate --apply \
  --cert "$RENEWED_LINEAGE/fullchain.pem" --key "$RENEWED_LINEAGE/privkey.pem"
```

An internal console usually cannot answer an HTTP challenge from the internet.
Use a DNS challenge in that case. Repeat the setup on both nodes of an HA pair;
each node has its own certificate.

Settings shows the expiry date. The warning appears when a fifth of the lifetime
is left, with a maximum of 30 days, so a certificate that renews on time gives no
warning. Automate the renewal: Let's Encrypt shortens its default lifetime from 90
to 64 days in February 2027 and to 45 days in February 2028.
[Let's Encrypt schedule](https://letsencrypt.org/2025/12/02/from-90-to-45)

This command is for direct HTTPS with your own certificate. The local CA renews by
itself, and behind a reverse proxy you renew the certificate there. Granian needs a
PKCS#8 key; the command converts the key when needed.

## HSTS

This private-CA workflow initially disables HSTS. After clients trust the CA and
HTTPS recovery is verified, the OS administrator can explicitly set
`ENABLE_HSTS=true` and a suitable `HSTS_MAX_AGE`, then restart the manager. HSTS
is emitted only over HTTPS and may prevent browser recovery to HTTP on that
hostname. Subdomain and preload options are not enabled by this workflow.

To clear a browser's active policy for the management hostname, keep trusted
HTTPS working and serve `ENABLE_HSTS=true` with `HSTS_MAX_AGE=0` on that hostname.
Have the affected browser visit it over HTTPS before switching listeners.
An independently preloaded hostname may require removal from the browser's
preload list. Invalid ages are reported in the manager log. The optional
legacy Nginx renderer uses a single HSTS header and defaults to the current
hostname. [HSTS specification](https://www.rfc-editor.org/rfc/rfc6797.html)
