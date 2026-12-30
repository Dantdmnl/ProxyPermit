# Architectuur

[English](../en/architecture.md) · [Documentatie](README.md)

**Voor:** ontwikkelaars, en beheerders die willen weten hoe de onderdelen samenwerken.

## De onderdelen

| Onderdeel | Taak |
| --- | --- |
| Tinyproxy | Handelt het verkeer van je apparaten af en past de filterregels toe |
| ProxyPermit-console | Een webapplicatie (Flask) voor accounts, regels, instellingen en logs. Er loopt nooit proxyverkeer doorheen. |
| systemd | Start beide, herstart ze na een storing en voert geplande taken uit |
| Hulpprogramma's met rootrechten | Doen de paar dingen die de console zelf niet mag, zoals Tinyproxy herstarten of een update installeren. Ze accepteren alleen vaste acties. |

De console en de proxy hebben elk een eigen adres, poort en toegangsregels. Stopt de console, dan werkt de proxy door met de
laatste regels.

## Van concept naar actief

1. Een **concept** staat apart van de bestanden die Tinyproxy gebruikt.
2. **Publiceren** controleert het concept, maakt een herstelpunt en vervangt de configuratie en de filterregels samen.
3. [Tinyproxy herstart](beheer.md#open-verbindingen-bij-een-regelwijziging). Mislukt dat, dan komen de vorige
   bestanden terug.
4. Valt halverwege de stroom uit, dan wordt de laatst bevestigde versie hersteld voordat Tinyproxy start.

Wijzigen twee mensen hetzelfde, dan krijgt de tweede een melding in plaats van het werk van de eerste te overschrijven.

Tinyproxy ziet van een HTTPS-website alleen de naam en poort. De pagina en de inhoud zijn versleuteld. Welke instellingen
beschikbaar zijn, hangt af van de geïnstalleerde versie van Tinyproxy.

## Contact met andere systemen

Deze taken starten pas nadat een beheerder ze aanzet. Elke taak draait als aparte dienst met het beperkte account van de
console. Een trage of afwezige server houdt de console en de proxy dus nooit op.

| Taak | Hoe vaak | Als de andere server niet antwoordt |
| --- | --- | --- |
| [Filterlijsten](filterlijsten.md) | Kijkt elke 10 minuten of een lijst aan de beurt is | De laatst goedgekeurde regels blijven actief |
| [Meldingen](beheer.md#meldingen-ontvangen) | Elke minuut | Probeert het opnieuw |
| [Auditlog naar een logserver](logging.md#het-auditlog-naar-een-logserver-sturen) | Elke minuut | Regels wachten op deze server en worden later verstuurd |
| [Automatische back-ups](beheer.md#automatisch-back-ups-maken) | Kijkt elke 5 minuten of er een back-up gepland is | Het bestand blijft op deze server en wordt elk uur opnieuw verstuurd |

Prometheus werkt andersom: dat [haalt de meetwaarden op](beheer.md#bewaken-met-prometheus) bij de console.

## Twee servers

Twee taken blijven gescheiden: **wie de regels wijzigt** en **wie het verkeer afhandelt**.

- Alleen node A wijzigt gedeelde regels. B haalt ze op via een versleutelde verbinding en past ze zelf toe.
  B accepteert alleen het certificaat waarmee het is gekoppeld, en nooit een oudere versie van de regels. Een extra
  handtekening zou van dezelfde server A komen en dus niets toevoegen.
- Keepalived bepaalt welke node het gedeelde adres heeft. Dat kan B zijn, zonder dat B regels mag wijzigen.

Met maar twee nodes kan geen van beide zien of de ander is uitgevallen of alleen de verbinding ertussen. Daarom zijn er twee
vormen:

| | Gewone HA | Beveiligde HA (experimenteel) |
| --- | --- | --- |
| Verplaatst het adres na een storing | Keepalived | Keepalived, aangestuurd door Pacemaker |
| Twee actieve nodes tegelijk | Mogelijk als het netwerk ertussen uitvalt | Voorkomen door een derde server en fencing |
| Regels als A uit staat | Alleen-lezen op B | Een beheerder kan het op B overnemen |

Zie [Hoge beschikbaarheid](hoge-beschikbaarheid.md) en [Beveiligde HA](beveiligde-ha.md).

**Andere oplossingen waar mensen naar vragen:** Proxmox HA kan een virtuele machine op een andere host starten, maar controleert
niet of de proxy werkt. Een load balancer zoals HAProxy is alleen nuttig als één server het verkeer niet aankan. Oudere installaties
kunnen nog de eerdere synchronisatie gebruiken, waarbij beide nodes regels konden wijzigen; nieuwe doen dat niet.

## Waarom Tinyproxy

Tinyproxy is klein en doet één ding. De grens ligt bij grote lijsten: het vergelijkt elk verzoek met elke regel, en elke regel kost geheugen.
Squid bewaart een domeinlijst als zoekboom. We hebben Squid 7.7 gemeten op dezelfde computer als de
[cijfers voor Tinyproxy](filterlijsten.md#hoe-groot-mag-een-lijst-zijn):

| Domeinen | Extra tijd per verzoek | Geheugen | Starttijd | Tijd om een nieuwe lijst te laden |
| ---: | ---: | ---: | ---: | ---: |
| 10.000 | niet meetbaar | 27 MB | 0,1 s | 0,2 s |
| 100.000 | niet meetbaar | 35 MB | 0,9 s | 1,6 s |
| 300.000 | niet meetbaar | 54 MB | 2,9 s | 5,5 s |

Squid kan ook een uitzondering maken binnen een lijst. Daar staat tegenover dat het veel groter is: een
[onderzoek uit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits) vond 55 kwetsbaarheden, en
[in 2026 volgden nieuwe](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html), vooral in functies die een
filterende proxy niet nodig heeft.

**Nog niet besloten:** Squid als optionele tweede engine voor heel grote lijsten. Tinyproxy blijft dan de standaard. Zo'n engine moet
caching, ICP, HTCP en cache digests uitschakelen. Het raakt de configuratie, reguliere expressies, logs, installatie, terugdraaien en de
synchronisatie tussen twee nodes, dus dat moet allemaal getest worden.

## Webserver

De console draait op Gunicorn. Granian, geschreven in Rust, is een optioneel alternatief voor dezelfde applicatie. Beide
ondersteunen HTTPS en een reverse proxy; zie [Webserver kiezen](installatie.md#webserver-kiezen). We hebben hun snelheid
niet vergeleken.

Wil je de console tijdens ontwikkeling draaien, installeer dan `requirements/granian.txt` en gebruik:

```bash
python -m app.runtime.server --backend granian
```

`APP_BIND` en `APP_WORKERS` bepalen het adres en het aantal processen, en `--check` toont alleen de opdracht. Luistert Granian op
een Unix-socket, geef de reverse proxy dan toegang via de groep, met rechten `0660`.

## De code

| Map | Inhoud |
| --- | --- |
| `app/core` | Regels, configuratie, accounts en bestandsvergrendeling, los van het webframework |
| `app/web` | De webapplicatie: pagina's, inloggen, auditlog en de koppeling met systemd |
| `app/runtime` | Kiest de webserver |
| `scripts/deploy` | Installatie, upgrades en de hulpprogramma's met rootrechten |
| `tests` | Tests voor Python, JavaScript en de browser |

In [Projectstructuur](layout.md) staat de volledige lijst, en in [Het project onderhouden](onderhoud.md) hoe je de tests uitvoert.
