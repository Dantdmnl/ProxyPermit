# HTTPS voor de beheerinterface

[English](../en/management-https.md) · [Beheerdershandleiding](beheer.md)

Met HTTPS kan niemand op het netwerk je wachtwoord lezen of wijzigen wat je ziet. De installer stelt het voor bij een nieuwe installatie. Deze
pagina legt uit hoe je het later aanzet en hoe je certificaten vernieuwt.

| Situatie | Ga naar |
| --- | --- |
| De console gebruikt nog HTTP | [Via de webinterface](#via-de-webinterface) |
| Je browser waarschuwt voor het certificaat | [De node-CA vertrouwen](#de-node-ca-vertrouwen) |
| Je hebt een eigen certificaat | [Vervangen en vernieuwen](#je-eigen-certificaat-vervangen-en-vernieuwen) |
| Er staat een reverse proxy vóór de console | [Achter een reverse proxy](#achter-een-reverse-proxy) |
| Bezoekers vergeten `https://` te typen | [Van http:// naar https://](#van-http-naar-https) |
| Vernieuwen is mislukt | [Vernieuwen en herstellen](#vernieuwen-en-herstellen) |

Dit gaat over de website waarmee je ProxyPermit beheert. De proxy zelf en de verbinding tussen twee nodes staan hier los van en blijven draaien als
je hier iets wijzigt.

## Via de webinterface

Je hebt de rol systeembeheerder nodig. Open de console de eerste keer via een [SSH-tunnel](installatie.md#beheerconsole-openen): op een gewone
HTTP-verbinding kan iemand meelezen, dus dan weigert de console dit.

1. Open **Instellingen → Console → HTTPS voor beheer** en kies **HTTPS voorbereiden**. Bevestig met je wachtwoord en, als je 2FA gebruikt, je code. Er herstart
   nog niets.
2. Download de CA en vergelijk de vingerafdruk met de getoonde. [Vertrouw de CA](#de-node-ca-vertrouwen) op je computer.
3. Vink **Ik heb deze node-CA gecontroleerd en vertrouwd** aan en kies **HTTPS activeren**.
4. Open het beveiligde adres dat de pagina toont. Adres en poort blijven gelijk, alleen `http` wordt `https`.

Krijg je na stap 3 geen antwoord, probeer dan het beveiligde adres voordat je opnieuw begint.

**Eerder vernieuwen dan nodig:** kies **Certificaat vernieuwen**. Je computer blijft het vertrouwen, omdat de CA gelijk blijft. Normaal gebeurt dit
vanzelf.

Doe dit bij twee servers op elke node, via het eigen adres: elke node heeft een eigen certificaat. Wil je een naam aan het certificaat toevoegen, gebruik
dan de opdrachtregel hieronder.

## Van http:// naar https://

Wie alleen de naam van de console intypt, zonder `https://`, krijgt geen antwoord. Als je wilt, stuurt de node die bezoekers
door naar het beveiligde adres. Dit staat standaard uit, omdat er een extra poort voor opengaat.

1. Open **Instellingen → Console → Van http:// naar https://**, kies **Aanzetten** en bevestig met je wachtwoord. De kaart toont welk adres waarheen leidt.
2. Heeft de server een firewall, sta dan TCP-poort 80 toe voor dezelfde netwerken als de console, bijvoorbeeld:

   ```bash
   sudo ufw allow from 192.0.2.0/24 to any port 80 proto tcp comment 'ProxyPermit redirect'
   ```

Een kleine aparte dienst luistert op poort 80. Die heeft niets met regels of accounts te maken en antwoordt alleen met het beveiligde adres.
Formulieren weigert hij, zodat een wachtwoord dat zonder versleuteling is verstuurd niet wordt geaccepteerd. Na uitzetten sluit de poort binnen
een paar seconden; verwijder de firewallregel zelf.

| Melding | Wat doe je? |
| --- | --- |
| Een ander programma op deze server gebruikt poort 80 al | Stop dat programma of stel het doorsturen daar in. ProxyPermit probeert het elke 30 seconden opnieuw. |
| Laat de console eerst HTTPS gebruiken | [Zet HTTPS aan](#via-de-webinterface). Achter een reverse proxy regelt die proxy het doorsturen. |
| De console is alleen vanaf de server zelf bereikbaar | Doorsturen heeft geen nut bij een SSH-tunnel. |

Stel dit bij twee servers op elke node in. **Doorsturen vervangt `https://` intypen niet:** iemand op het netwerk kan het eerste,
onversleutelde antwoord wijzigen. Een bladwijzer naar het beveiligde adres is veiliger.

## OS-herstelroute: HTTPS inschakelen

Op de server doe je hetzelfde met een opdracht. Gebruik de naam en het adres van deze node:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.management_tls enable \
  --dns proxy.example.internal --ip 192.0.2.11
```

Je ziet een plan. Controleer het en herhaal de opdracht met `--apply`. Voeg `--install-dir` toe als je een andere map gebruikt. Houd een SSH-sessie open en
controleer of de klok goed staat.

De opdracht maakt een CA voor deze node en een certificaat dat 90 dagen geldig is, en herstart de console kort. Het adres, de poort en de firewall blijven
gelijk. Een eigen certificaat wordt niet vervangen.

## De node-CA vertrouwen

Je browser kent deze CA nog niet en waarschuwt daarom. Dat is normaal totdat je haar hebt vertrouwd:

1. Haal `/etc/proxypermit/management-tls/ca.pem` op via SSH, of download het bestand in de console.
2. Vergelijk de SHA-256-vingerafdruk met die op de server.
3. Voeg het bestand als vertrouwde CA toe aan je computer of browser, of laat je IT-afdeling het verspreiden.

Kopieer nooit `ca-key.pem` of een ander bestand met `key` in de naam. Vertrouw bij twee servers de CA van allebei.

Een SSH-tunnel blijft werken; gebruik `https://` met de lokale poort. `localhost` en `127.0.0.1` staan in het certificaat.

## Vernieuwen en herstellen

Een certificaat van de node-CA wordt automatisch vernieuwd als het nog 30 dagen of korter geldig is. De CA zelf is tien jaar geldig en blijft gelijk, dus je
hoeft haar niet opnieuw te vertrouwen. **Instellingen** toont de vervaldatum en waarschuwt als het vernieuwen niet is gebeurd.

Bekijk de status of start het vernieuwen zelf:

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls status
sudo systemctl list-timers proxypermit-management-tls-renew.timer
sudo systemctl start proxypermit-management-tls-renew.service
```

Met `renew --force --apply` test je het vernieuwen. In de laatste maanden van de CA stopt het vernieuwen en vraagt het om een nieuwe CA, die je dan op elke
computer vertrouwt.

Bij het in gebruik nemen van een nieuw certificaat controleert de console of het echt werkt. Zo niet, dan komt het vorige terug. Wordt dit onderbroken, dan maakt
de server het bij de volgende start af. Dat kun je ook zelf doen, en je kunt de meldingen bekijken:

```bash
sudo .venv/bin/python -m scripts.deploy.management_tls recover --apply
sudo journalctl --namespace=proxypermit \
  -u proxypermit-management-tls-renew.service --since today
```

Heb je `/etc/proxypermit/.env` intussen gewijzigd, dan stopt de opdracht en overschrijft ze je wijziging niet.

Een upgrade of het terugdraaien daarvan behoudt het certificaat. Teruggaan naar een versie die deze inrichting niet kent, wordt geweigerd. Na het verwijderen van de
console blijven de certificaten in `/etc/proxypermit` staan.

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

HSTS vertelt een browser dit adres voortaan alleen via HTTPS te openen. Met de node-CA staat het eerst uit, omdat een browser die de CA niet vertrouwt je dan niet
meer binnenlaat.

**Aanzetten** doe je als iedereen de CA vertrouwt en HTTPS goed werkt: zet `ENABLE_HSTS=true` en een termijn in seconden in `HSTS_MAX_AGE` in
`/etc/proxypermit/.env`, en herstart de console. Begin met een korte termijn. Gebruik `HSTS_INCLUDE_SUBDOMAINS=true` alleen als elk subdomein HTTPS ondersteunt.

**Weer uitzetten:** zet `HSTS_MAX_AGE=0` en laat `ENABLE_HSTS=true` staan. Open de console met elke browser één keer via HTTPS voordat je teruggaat naar HTTP. Zie de
[HSTS-specificatie](https://www.rfc-editor.org/rfc/rfc6797.html).
