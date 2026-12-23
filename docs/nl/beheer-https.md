# HTTPS voor de beheerinterface

[English](../en/management-https.md) · [Beheerdershandleiding](beheer.md)

Vanaf **v1.4.0** stelt de installatiewizard bij een nieuwe installatie HTTPS
met een lokale CA voor. Je kunt ook HTTP kiezen of een eigen certificaat en
sleutel opgeven. Een upgrade behoudt de bestaande instellingen voor de
beheerverbinding.

Gunicorn en Granian kunnen de beheerinterface rechtstreeks via HTTPS aanbieden.
Een reverse proxy is optioneel. De beheercertificaten staan los van de interne
HA-certificaten. Vernieuwen verandert de HA-vingerafdrukken niet en herstart
Tinyproxy en Keepalived niet.

## Via de webinterface

Open **Instellingen → HTTPS voor beheer** met een account met de rol
**Systeembeheerder**. Proxybeheerders en monitors kunnen geen HTTPS-taken
starten of de CA via de beheer-API downloaden. Een bestaande installatie heeft
eerst één ondersteunde applicatie-update nodig om de beperkte systeemhelper
te installeren.

- Kies op een HTTP-node **HTTPS voorbereiden** en bevestig je huidige wachtwoord
  en, als 2FA aanstaat, een verse authenticatorcode. Voorbereiden herstart de
  interface niet. De eerste inrichting via HTTP mag alleen door een lokale
  SSH-tunnel; een externe HTTP-verbinding kan deze acties niet uitvoeren.
- Download de openbare node-CA, controleer de getoonde vingerafdruk en vertrouw
  de CA volgens het beleid van je organisatie. Vink **Ik heb deze node-CA
  gecontroleerd en vertrouwd** aan, kies **HTTPS activeren** en bevestig opnieuw
  je identiteit. Hetzelfde adres en dezelfde poort schakelen over naar HTTPS.
  Tijdens de herstart toont de pagina een link naar het beveiligde beheeradres.
  Ontvang je geen antwoord op de activering, controleer dan eerst dat beveiligde
  adres voordat je opnieuw indient. De interface herhaalt de aanvraag niet automatisch.
- Kies op een beheerde HTTPS-node **Certificaat vernieuwen** en bevestig je
  identiteit. De bestaande CA blijft behouden. De dagelijkse automatische
  vernieuwing blijft ingeschakeld.

Het paneel toont de doelnode en de door het OS goedgekeurde beheernamen. De
browser kan geen bestandspaden kiezen, rootcommando’s uitvoeren of certificaten
voor willekeurige domeinen laten uitgeven. Extra DNS-namen vereisen goedkeuring
door de OS-beheerder. Een verlopen plan, gewijzigde configuratie of ingetrokken
beheerdersrol wordt geweigerd. Wachtwoorden en authenticatorcodes komen nooit
in de taakbestanden terecht.

Controleer via het VIP eerst de doelnode. HTTPS-beheer blijft lokaal op die
node; certificaten worden niet naar de peer gekopieerd. Na een overname kan
opnieuw inloggen nodig zijn. Certificaten van een externe uitgever blijven de
vernieuwingsprocedure van die uitgever gebruiken.

## OS-herstelroute: HTTPS inschakelen

Houd een SSH-sessie open voor herstel en controleer de nodeklok. Kies de echte
DNS-naam en het beheeradres van deze node:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_tls enable \
  --dns proxy.example.internal --ip 192.0.2.11
```

Zonder `--apply` verschijnt alleen een plan. Controleer de namen en het
luisteradres en herhaal de opdracht met `--apply`. Gebruik bij een afwijkende
installatiemap ook `--install-dir`. Herhaal dit op iedere node met de eigen
adressen. Het bestaande luisteradres, de poort en de firewall blijven behouden.
Een bestaande TLS-configuratie met een zelf aangeleverd certificaat wordt niet
overschreven.

De opdracht maakt een unieke lokale certificaatautoriteit (CA), met een sleutel
die alleen root kan lezen, en een servercertificaat dat 90 dagen geldig is.
Bij activering en vernieuwing herstart de beheerinterface kort. Instellingen
toont de vervaldatum en vingerafdruk en waarschuwt in de laatste 30 dagen.

## De node-CA vertrouwen

Haal het **openbare** `/etc/proxypermit/management-tls/ca.pem` op via vertrouwde
SSH. Vergelijk de SHA-256-vingerafdruk via dat vertrouwde kanaal met de uitvoer
van de opdracht. Vertrouw de CA vervolgens in je browser of beheerclient volgens
het beleid van je organisatie. Kopieer `ca-key.pem` en bestanden met de naam
`key.pem` nooit naar clients. Iedere node heeft een eigen CA.

Open `https://` met het bestaande adres en de poort. SSH-tunnels blijven werken;
op de lokale tunnelpoort gebruik je nu HTTPS. `localhost`, `127.0.0.1` en `::1`
zijn opgenomen voor lokale controles. Een browserwaarschuwing voordat je de CA
bewust vertrouwt, is te verwachten: dit is geen publiek vertrouwde CA.

## Vernieuwen en herstellen

De dagelijkse timer vernieuwt wanneer er nog 30 dagen of minder over zijn.
Ook een al verlopen servercertificaat kan worden vervangen. De serversleutel
verandert; de vertrouwde CA blijft gelijk.

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls status
sudo systemctl list-timers proxypermit-management-tls-renew.timer
sudo systemctl start proxypermit-management-tls-renew.service
```

Gebruik `renew --force --apply` om eerder te vernieuwen voor een test. De CA is
tien jaar geldig. Kan deze de looptijd van een nieuw servercertificaat niet meer
dekken, dan is een bewuste vertrouwensovergang nodig. De vertrouwde CA wordt
nooit stilzwijgend vervangen.

Activering controleert het certificaat met de sleutel en de echte HTTPS-interface,
met CA-validatie en de verwachte vingerafdruk. Bij een mislukte controle wordt de
vorige beheerconfiguratie teruggezet. Een blijvende herstelregistratie en een
controle bij opstarten herstellen een onderbroken activering. Een al bevestigde
activering wordt afgemaakt. Zijn ondertussen buiten deze procedure wijzigingen
aan het omgevingsbestand gedaan, dan worden die niet overschreven en is
controle door de OS-beheerder nodig.

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls recover --apply
sudo journalctl --namespace=proxypermit \
  -u proxypermit-management-tls-renew.service --since today
```

Applicatie-updates behouden TLS. Terugdraaien behoudt de huidige certificaatkoppeling
en weigert releases van vóór deze werkwijze. Verwijderen ruimt overeenkomende
eigen vernieuwings- en herstelunits op en bewaart certificaten in `/etc/proxypermit`.

## TLS 1.3 en post-quantum-sleuteluitwisseling

De console accepteert alleen TLS 1.3. Met OpenSSL 3.5 of nieuwer gebruikt
Gunicorn dan standaard de hybride post-quantum-sleuteluitwisseling
X25519MLKEM768, zodat opgeslagen verkeer later niet met een quantumcomputer kan
worden ontsleuteld. Certificaten blijven klassiek.

| Besturingssysteem | OpenSSL | Hybride sleuteluitwisseling |
| --- | --- | --- |
| Debian 13 | 3.5 | Ja |
| Ubuntu 26.04 LTS | 3.5 | Ja |
| Debian 12, Ubuntu 22.04, Ubuntu 24.04 | 3.0 | Nee; TLS 1.3 met X25519 |

Granian gebruikt een eigen TLS-bibliotheek en biedt nu alleen klassieke
sleuteluitwisseling. Kies Gunicorn, of een reverse proxy met OpenSSL 3.5, als je
hybride sleuteluitwisseling voor de console nodig hebt.

Controleer de gekozen groep vanaf een client met OpenSSL 3.5:

```bash
openssl s_client -connect proxy.example.local:8444 -tls1_3 -groups X25519MLKEM768 </dev/null | grep 'Negotiated TLS1.3 group'
```

Kan een oudere reverse proxy of monitoring geen TLS 1.3 gebruiken, zet dan
`MANAGER_TLS_MIN_VERSION=1.2` in `/etc/proxypermit/.env` en herstart de console.
Alleen `1.3` en `1.2` worden geaccepteerd; met een andere waarde start de console
niet. Moderne clients blijven TLS 1.3 gebruiken. Het interne HA-endpoint vereist
altijd TLS 1.3.

## Achter een reverse proxy

Laat de console op loopback via HTTP luisteren, laat de proxy HTTPS afhandelen en
zet deze waarden in `/etc/proxypermit/.env`. Herstart daarna de console.

```ini
MANAGER_SCHEME=http
PROXY_FIX_ENABLED=true
SESSION_COOKIE_SECURE=true
```

Met `PROXY_FIX_ENABLED=true` vertrouwt de console de doorgestuurde headers. Zorg
daarom dat alleen de proxy de listener van de applicatie kan bereiken. De proxy
moet deze headers zelf instellen of verwijderen, en niet doorgeven wat een browser
meestuurt:

| Header | Waarvoor de console hem nodig heeft |
| --- | --- |
| `X-Forwarded-Proto` | Moet `https` zijn. Anders stuurt de console geen HSTS en weigert hij wijzigingen, omdat de herkomst niet klopt. |
| `X-Forwarded-Host`, of de oorspronkelijke `Host` | Moet het adres in de browser zijn, met de poort als die niet 443 is. Bij een verschil krijg je een melding dat de herkomst van het verzoek niet is toegestaan. |
| `X-Forwarded-Port` | Stel de openbare poort in of verwijder de header. |
| `X-Forwarded-For` | Het clientadres in het auditlogboek. Zet bij meerdere proxy's `PROXY_FIX_X_FOR` op het aantal vertrouwde proxy's. |

De nginx-voorbeelden in `deploy/nginx/` stellen ze allemaal al in. Voor andere
proxy's:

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

Caddy stelt de overige headers zelf in. Apache heeft `mod_ssl`, `mod_headers` en
`mod_proxy_http` nodig en stelt `X-Forwarded-For` en `X-Forwarded-Host` zelf in.
Inloggen, cookies, doorverwijzingen en de herkomstcontrole zijn met deze vier
proxy's getest; zie het [verificatierapport](verification.md).

## Je eigen certificaat vervangen en vernieuwen

Voor een certificaat van een openbare of interne CA blijft de uitgever
verantwoordelijk. ProxyPermit heeft geen eigen ACME-client. Laat Certbot, acme.sh
of je PKI-software het certificaat vernieuwen en geef het resultaat met één
opdracht door aan de console:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_certificate \
  --cert /etc/letsencrypt/live/console.example.com/fullchain.pem \
  --key /etc/letsencrypt/live/console.example.com/privkey.pem
```

Zonder `--apply` controleert dit alleen de bestanden. Met `--apply` doet de
opdracht het volgende:

1. controleren of certificaat en sleutel bij elkaar horen, nu geldig zijn en
   eigendom van root zijn;
2. een certificaat weigeren dat niet alle huidige namen en adressen dekt. Gebruik
   `--allow-name-change` als je de namen bewust wijzigt;
3. beide bestanden kopiëren, alleen de console herstarten en controleren of die
   het nieuwe certificaat toont. Zo niet, dan wordt het vorige certificaat weer
   actief.

Is het certificaat al actief, dan herstart er niets. Wil je de opdracht na
elke vernieuwing door Certbot uitvoeren, maak dan als root
`/etc/letsencrypt/renewal-hooks/deploy/proxypermit` met modus `0755`. Certbot start
dit script voor elk vernieuwd certificaat; de eerste regel slaat de andere over:

```sh
#!/bin/sh
[ "$RENEWED_LINEAGE" = /etc/letsencrypt/live/console.example.com ] || exit 0
cd /opt/proxypermit/current || exit 1
exec .venv/bin/python -m scripts.deploy.management_certificate --apply \
  --cert "$RENEWED_LINEAGE/fullchain.pem" --key "$RENEWED_LINEAGE/privkey.pem"
```

Een interne console kan meestal geen HTTP-controle vanaf internet beantwoorden.
Gebruik dan een DNS-controle. Herhaal de inrichting op beide nodes van een
HA-paar; elke node heeft een eigen certificaat.

Instellingen toont de vervaldatum. De waarschuwing verschijnt als nog een vijfde
van de looptijd over is, met een maximum van 30 dagen. Een certificaat dat op tijd
wordt vernieuwd, geeft dus geen waarschuwing. Automatiseer de vernieuwing: Let's
Encrypt verkort de standaardlooptijd van 90 naar 64 dagen in februari 2027 en
naar 45 dagen in februari 2028.
[Planning van Let's Encrypt](https://letsencrypt.org/2025/12/02/from-90-to-45)

Deze opdracht is bedoeld voor rechtstreekse HTTPS met een eigen certificaat. De
lokale CA vernieuwt vanzelf, en achter een reverse proxy vernieuw je het
certificaat daar. Granian vereist een PKCS#8-sleutel; de opdracht zet de sleutel
zo nodig om.

## HSTS

Deze werkwijze met een lokale CA zet HSTS aanvankelijk uit. Zodra clients de CA
vertrouwen en herstel via HTTPS is gecontroleerd, kan de OS-beheerder bewust
`ENABLE_HSTS=true` en een passende `HSTS_MAX_AGE` instellen en de beheerinterface
herstarten. HSTS wordt alleen via HTTPS meegestuurd en kan browserherstel naar
HTTP op dezelfde hostnaam blokkeren. Subdomein- en preloadopties worden niet aangezet.

Wil je het opgeslagen beleid voor de beheerhostnaam wissen, houd dan vertrouwde
HTTPS actief en stuur op die hostnaam `ENABLE_HSTS=true` met `HSTS_MAX_AGE=0`.
Open die HTTPS-pagina met de getroffen browser vóór je de listener omzet.
Voor een vooraf opgenomen hostnaam kan verwijdering uit de preloadlijst nodig
zijn. Een ongeldige duur wordt gemeld in het beheerlog. De optionele oude
Nginx-configuratie stuurt één HSTS-header en geldt standaard alleen voor de
huidige hostnaam. [HSTS-specificatie](https://www.rfc-editor.org/rfc/rfc6797.html)
