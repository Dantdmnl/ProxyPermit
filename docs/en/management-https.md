# HTTPS for the management interface

[Nederlands](../nl/beheer-https.md) · [Administration](administration.md)

With HTTPS, nobody on the network can read your password or change what you see. The installer suggests it for a new installation. This
page explains how to turn it on later, and how to renew certificates.

| Situation | Go to |
| --- | --- |
| The console still uses HTTP | [Use the web interface](#use-the-web-interface) |
| Your browser warns about the certificate | [Trust the node CA](#trust-the-node-ca) |
| You have a certificate of your own | [Replace and renew it](#replace-and-renew-your-own-certificate) |
| There is a reverse proxy in front of the console | [Behind a reverse proxy](#behind-a-reverse-proxy) |
| Visitors forget to type `https://` | [Send http:// to https://](#send-http-to-https) |
| A renewal failed | [Renewal and recovery](#renewal-and-recovery) |

This is about the website you manage ProxyPermit with. The proxy itself and the connection between two nodes have nothing to do with it and
keep running when you change something here.

## Use the web interface

You need the role system administrator. For the first time, open the console through an [SSH tunnel](installation.md#open-the-console): over an
ordinary HTTP connection someone could read along, so the console refuses it.

1. Open **Settings → Console → Management HTTPS** and choose **Prepare HTTPS**. Confirm with your password and, if you use 2FA, your code. Nothing restarts
   yet.
2. Download the CA and compare its fingerprint with the one shown. [Trust it](#trust-the-node-ca) on your computer.
3. Tick **I have verified and trusted this node CA** and choose **Activate HTTPS**.
4. Open the secure address that the page shows. Address and port stay the same, only `http` becomes `https`.

If you get no answer after step 3, try the secure address before you start again.

**Renew earlier than needed:** choose **Renew certificate**. Your computer keeps trusting it, because the CA stays the same. This normally happens by
itself.

With two servers, do this on each node, using its own address: every node has its own certificate. To add a name to the certificate, use the
command line below.

## Send http:// to https://

Someone who types only the name of the console, without `https://`, gets no answer. If you want, the node can send those
visitors to the secure address. This is off by default, because it opens an extra port.

1. Open **Settings → Console → From http:// to https://**, choose **Turn on** and confirm with your password. The card shows which address leads where.
2. If the server has a firewall, allow TCP port 80 for the same networks as the console, for example:

   ```bash
   sudo ufw allow from 192.0.2.0/24 to any port 80 proto tcp comment 'ProxyPermit redirect'
   ```

A small separate service listens on port 80. It has no access to rules or accounts and only answers with the secure address. It refuses forms,
so a password that was sent without encryption is not accepted. Turning it off closes the port within a few seconds; remove the firewall
rule yourself.

| Message | What to do |
| --- | --- |
| Another program on this server already uses port 80 | Stop that program, or set the redirect there. ProxyPermit tries again every 30 seconds. |
| First let the console use HTTPS | [Turn on HTTPS](#use-the-web-interface). Behind a reverse proxy, that proxy handles the redirect. |
| The console can only be reached from the server itself | A redirect has no use with an SSH tunnel. |

With two servers, set this on each node. **A redirect does not replace typing `https://`:** someone on the network can change the first,
unencrypted answer. A bookmark to the secure address is safer.

## OS fallback: enable HTTPS

On the server, you can do the same with a command. Use the name and address of this node:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_tls enable \
  --dns proxy.example.internal --ip 192.0.2.11
```

This shows a plan. Check it and repeat the command with `--apply`. Add `--install-dir` if you use another folder. Keep an SSH session open and
check that the clock is right.

The command creates a CA for this node and a certificate that is valid for 90 days, and restarts the console briefly. The address, port and
firewall stay the same. A certificate of your own is not replaced.

## Trust the node CA

Your browser does not know this CA yet, so it warns you. That is normal until you have trusted it:

1. Get `/etc/proxypermit/management-tls/ca.pem` over SSH, or download it in the console.
2. Compare the SHA-256 fingerprint with the one the server shows.
3. Add the file as a trusted CA to your computer or browser, or let your IT department distribute it.

Never copy `ca-key.pem` or another file with `key` in its name. With two servers, trust the CA of both.

An SSH tunnel keeps working; use `https://` with the local port. `localhost` and `127.0.0.1` are in the certificate.

## Renewal and recovery

A certificate from the node CA is renewed automatically when it is valid for 30 days or less. The CA itself lasts ten years and stays the same,
so you do not have to trust it again. **Settings** shows the expiry date and warns when renewal did not happen.

Look at the status, or start the renewal yourself:

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls status
sudo systemctl list-timers proxypermit-management-tls-renew.timer
sudo systemctl start proxypermit-management-tls-renew.service
```

To test a renewal, use `renew --force --apply`. In the last months of the CA, renewal stops and asks for a new CA, which you then trust on every
computer.

When a new certificate is put into use, the console checks that it really works. If not, the previous one returns. If this is interrupted, the
server finishes it at the next start. You can also do that yourself, and look at the messages:

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls recover --apply
sudo journalctl --namespace=proxypermit \
  -u proxypermit-management-tls-renew.service --since today
```

If you edited `/etc/proxypermit/.env` in the meantime, the command stops and does not overwrite your change.

An upgrade or rollback keeps the certificate. Returning to a version that does not know this setup is refused. After removing the
console, the certificates stay in `/etc/proxypermit`.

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

HSTS tells a browser to open this address only over HTTPS from now on. With the node CA it is off at first, because a browser that does not trust
the CA would then no longer let you in.

**Turn it on** when everyone trusts the CA and HTTPS works well: set `ENABLE_HSTS=true` and a period in seconds in `HSTS_MAX_AGE` in
`/etc/proxypermit/.env`, and restart the console. Start with a short period. Use `HSTS_INCLUDE_SUBDOMAINS=true` only if every subdomain supports
HTTPS.

**Turn it off again:** set `HSTS_MAX_AGE=0` and leave `ENABLE_HSTS=true`. Open the console once over HTTPS with every browser before you return to
HTTP. See the [HSTS specification](https://www.rfc-editor.org/rfc/rfc6797.html).
