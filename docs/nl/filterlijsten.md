# Filterlijsten

[English](../en/filter-lists.md) · [Werken met de console](werkinstructie.md)

**Voor:** beheerders die domeinlijsten van anderen willen gebruiken, zoals in AdGuard Home of Pi-hole.

Je geeft ProxyPermit het adres van een lijst. ProxyPermit downloadt de lijst regelmatig, controleert die en voegt de
domeinen toe aan het filter. Je eigen regels blijven apart: een lijst wijzigt ze nooit, en ze staan niet door elkaar in de
console, in een export of onder **Geschiedenis**.

| Ik wil | Ga naar |
| --- | --- |
| Een lijst volgen | [Een lijst toevoegen](#een-lijst-toevoegen) |
| Een website bereikbaar houden die een lijst blokkeert | [Een domein uitzonderen](#een-domein-uitzonderen) |
| Weten waarom een wijziging niet actief is | [Wat je beschermt](#wat-je-beschermt) |
| Een slechte versie van een lijst ongedaan maken | [Terug naar een eerdere versie](#terug-naar-een-eerdere-versie) |
| Malware en phishing blokkeren | [Welke lijsten kan ik gebruiken?](#malware-en-phishing-blokkeren) |
| Een heel grote lijst gebruiken | [Hoe groot mag een lijst zijn?](#hoe-groot-mag-een-lijst-zijn) |

![Filterlijsten met hun status, en de uitzonderingen](../assets/nl/filter-lists.png){ loading=lazy width="1360" height="1078" }

## Voordat je begint

- **De filtermodus moet passen.** Tinyproxy gebruikt een blocklist of een allowlist. Een lijst die blokkeert, werkt alleen
  met een blocklist, en een lijst die toestaat alleen met een allowlist. ProxyPermit toont een lijst van het andere soort
  wel, maar gebruikt die niet.
- **Gebruik het filtertype ERE zonder URL-filtering**, de standaard van ProxyPermit. Je ziet dit onder **Proxyconfiguratie**.
- **De node moet bij de lijst kunnen** via HTTPS op poort 443, en via DNS.
- **Kies een bron die je vertrouwt.** De beheerder van de lijst bepaalt wat er wordt geblokkeerd of, bij een allowlist, wat
  er open staat. Lees ook de gebruiksvoorwaarden van de lijst.

## Een lijst toevoegen

Hiervoor heb je de rol systeembeheerder nodig.

1. Open **Filterlijsten** en kies **Lijst toevoegen**.
2. Vul een naam en het adres van de lijst in. Gebruik het adres van het tekstbestand zelf, niet van de webpagina erover.
3. Kies of de lijst blokkeert of toestaat, en hoe vaak die wordt ververst.
4. Kies **Opslaan**. ProxyPermit downloadt de lijst en toont wat erin staat.
5. Bekijk de domeinen en kies **Deze versie gebruiken**. Tot dat moment is er niets actief.

ProxyPermit leest drie soorten lijsten. Elke regel die niet bruikbaar is, wordt overgeslagen en geteld.

- **Domeinen:** `ads.example.com`, of `*.ads.example.com`. Bij blokkeren geldt het sterretje ook voor `ads.example.com` zelf.
- **Hostsbestand:** `0.0.0.0 ads.example.com`
- **Adblock:** `||ads.example.com^`, en `@@||good.example.com^` als uitzondering

Alleen domeinnamen worden gebruikt, nooit expressies, paden of andere opdrachten uit de lijst.

## Wat je beschermt

| Wat er gebeurt | Wat ProxyPermit doet |
| --- | --- |
| De download mislukt, is leeg, is een webpagina of is groter dan 16 MB | De laatste goede versie blijft actief, en ProxyPermit probeert het opnieuw |
| Meer dan 25 procent van een lijst verandert (en meer dan 10 domeinen) | De nieuwe versie wacht tot je die hebt bekeken |
| Een lijst die toestaat, krijgt nieuwe domeinen | De nieuwe versie wacht, tenzij je **Kleine wijzigingen gebruiken zonder te vragen** hebt gekozen |
| Alle lijsten samen hebben meer domeinen dan de limiet, of hebben meer geheugen nodig dan de server vrij heeft | Er verandert niets |
| Tinyproxy start niet met de nieuwe regels | De vorige regels komen automatisch terug |
| Je hebt een opgeslagen concept van de configuratie of regels | De lijsten wachten tot je het concept publiceert of verwerpt |
| Iemand wil de filtermodus wijzigen terwijl er lijsten actief zijn | De wijziging wordt geweigerd, want elke regel zou het omgekeerde gaan betekenen |

Met [meldingen](beheer.md#meldingen-ontvangen) krijg je bericht als een versie op je wacht, als een lijst een dag lang niet
kon worden ververst of als de lijsten niet konden worden toegepast.

Nieuwe regels kunnen Tinyproxy herstarten, en dat verbreekt open verbindingen. Daarom worden lijsten **tussen 1:00 en 5:00**
ververst, in de tijdzone van de server. Je wijzigt dit bij **Opties → Automatisch verversen**. Een versie die je zelf
accepteert, wordt direct gebruikt. Met [filterherlading](beheer.md#optioneel-filters-herladen) blijven verbindingen open.

## Een domein uitzonderen

Een uitzondering houdt een domein en zijn subdomeinen uit elke lijst. Vul het domein in onder **Uitzonderingen** en kies
**Uitzonderen**. Je eigen regels blijven ervoor gelden.

Een lijst kan een breder domein bevatten dan het domein dat je uitzondert. Stel dat een lijst `example.com` blokkeert en je
`cdn.example.com` uitzondert. Tinyproxy kan binnen een regel geen uitzondering maken, dus je kiest:

- **`example.com` helemaal weglaten:** de uitzondering werkt, en de rest van `example.com` is ook bereikbaar.
- **`example.com` houden:** de uitzondering doet niets.

Zolang je niet kiest, geldt de uitkomst met de minste toegang.

**In welke lijst staat een domein?** Kies **Adres controleren** op de pagina Overzicht. Daar zie je de naam van de lijst of
je eigen regel.

## Terug naar een eerdere versie

Kies **Terug naar vorige versie** bij de lijst. Nieuwe versies wachten dan tot je er een accepteert, want daar zit
waarschijnlijk dezelfde fout in. Wil je een lijst niet meer gebruiken? Kies **Bewerken** en zet **Deze lijst gebruiken** uit,
of kies **Verwijderen**. De domeinen verdwijnen direct uit het filter.

Het auditlog legt elke nieuwe versie, beslissing en wijziging van de instellingen vast.

## Met twee servers

Beheer de lijsten op node A. Node B krijgt dezelfde regels via het gedeelde beleid en downloadt zelf niets. Beheert B de
regels omdat A uit staat, dan blijven de lijsten zoals ze zijn.

## Malware en phishing blokkeren

Een lijst met kwaadaardige domeinen voorkomt dat een besmette computer zijn eigen server bereikt, en houdt mensen tegen die
op een phishinglink klikken. Zo'n lijst verandert elke dag, dus laat ProxyPermit hem elke dag of vaker verversen.

Deze lijsten zijn op 28 december 2026 geprobeerd:

| Lijst | Domeinen | Past |
| --- | ---: | --- |
| [URLhaus-filter](https://gitlab.com/malware-filter/urlhaus-filter), websites die nu malware verspreiden | 700 | Ja |
| [HaGeZi Fake](https://github.com/hagezi/dns-blocklists#fake), nepwinkels en oplichting | 9.700 | Ja |
| [HaGeZi Threat Intelligence Feeds Mini](https://github.com/hagezi/dns-blocklists#tifmini), malware, phishing en oplichting | 130.500 | Met de limiet op 150.000 en 700 MB vrij geheugen |
| HaGeZi Threat Intelligence Feeds Medium of Full | 260.000 tot 870.000 | Nee. Gebruik een DNS-filter vóór de proxy |

- **Kies de vorm "Wildcard Domains" of "Adblock"** op de pagina van HaGeZi. "Wildcard Asterisk" werkt ook.
- **Adressen veranderen.** HaGeZi heeft zijn mappen opnieuw ingedeeld, en abuse.ch geeft URLhaus en ThreatFox sinds oktober
  2026 alleen nog met een persoonlijke sleutel. De laatste goede versie van een lijst blijft dan actief, en een
  [melding](beheer.md#meldingen-ontvangen) laat je weten dat hij een dag lang niet kon worden ververst.
- **Een lijst weet nooit alles.** Houd je andere beveiliging, en gebruik een allowlist waar je weet welke websites nodig zijn.

## Hoe groot mag een lijst zijn?

Elk domein kost geheugen in Tinyproxy en maakt elk verzoek iets trager. De standaardlimiet is 20.000 domeinen voor alle
lijsten samen. Bij **Opties** kun je 1.000 tot 150.000 instellen.

| Lijst | Regels | Tijd per verzoek | Geheugen van Tinyproxy | Starttijd |
| --- | ---: | ---: | ---: | ---: |
| HaGeZi Fake | 9.675 | 1 ms | 46 MB | 0,1 s |
| StevenBlack, 86.047 domeinen | 46.942 | 4 ms | 156 MB | 0,4 s |
| HaGeZi Light | 101.095 | 5 ms | 390 MB | 0,5 s |
| HaGeZi Threat Intelligence Feeds Mini | 130.537 | 7 ms | 480 MB | 0,8 s |

Dit is gemeten met Tinyproxy 1.11.1 tot en met 1.11.3 op een computer met 16 cores, met een website die door geen regel wordt
geblokkeerd. Na verzoeken aan 12.000 verschillende websites gebruikte de grootste lijst 494 MB. Een tragere server heeft meer
tijd per verzoek nodig.

- **Genoeg geheugen?** ProxyPermit past geen lijsten toe die meer geheugen nodig hebben dan de server vrij heeft. De huidige
  regels blijven dan actief. Bij een HA-paar controleert elke node dit zelf. Heeft maar één node genoeg geheugen, dan houdt
  de andere de vorige regels en meldt die dat op het overzicht en onder **Instellingen → Hoge beschikbaarheid**. Geef dus
  beide nodes evenveel geheugen.
- **Minder regels dan domeinen:** ProxyPermit laat subdomeinen weg die al onder een andere regel vallen.
- **Het filterbestand** mag hooguit 3 MB zijn; met lange namen bereik je die grens eerder.
- **Werk bij een HA-paar eerst beide nodes bij** voordat je meer dan 50.000 domeinen gebruikt. Een oudere versie op node B
  weigert ze.

## Squid als optionele engine

Squid 7.7 is op dezelfde machine gemeten met een domeinlijst
(`acl … dstdomain "/pad/lijst"`), die Squid opslaat als zoekboom.

| Domeinen | Extra tijd per verzoek | Geheugen (RSS) | Starttijd | Herconfiguratie |
| ---: | ---: | ---: | ---: | ---: |
| 1.000 | niet meetbaar | 26 MB | 0,08 s | 0,08 s |
| 10.000 | niet meetbaar | 27 MB | 0,1 s | 0,2 s |
| 100.000 | niet meetbaar | 35 MB | 0,9 s | 1,6 s |
| 300.000 | niet meetbaar | 54 MB | 2,9 s | 5,5 s |

De kolom Herconfiguratie is de tijd tot een nieuw verzoek weer werd
beantwoord na `squid -k reconfigure`.

Squid beoordeelt allow- en denyregels ook in een vaste volgorde. Een
uitsluiting kan daardoor vóór een blocklijst staan (`http_access allow
uitgesloten`, daarna `http_access deny lijst`), en het uitsluiten van
`cdn.example.com` blijft werken terwijl `example.com` geblokkeerd blijft. De
keuze die Tinyproxy vereist, is dan niet nodig.

Squid is veel groter dan Tinyproxy. Een audit uit 2023 meldde 55
kwetsbaarheden, waarvan er toen veel open stonden. Volgens het project waren
de ernstigste in 6.8 opgelost. In 2026 volgden nog adviezen voor 7.x,
opgelost in 7.5 tot en met 7.7, vooral in functies die een filterende proxy
niet nodig heeft, zoals ICP en cache digests. Ook Tinyproxy had ernstige
fouten, zoals CVE-2023-49606 in 1.11.1. Als ProxyPermit een Squid-engine
toevoegt, schakelt het caching, ICP, HTCP en cache digests uit, en is het
afhankelijk van de beveiligingsupdates van de distributie.

- [ ] **Besluiten over een keuze van engine:** Tinyproxy blijft de standaard,
  en Squid wordt onderzocht als optionele engine voor nodes die grote lijsten
  nodig hebben. Dit raakt de configuratie, de omzetting van bestaande
  regex-regels (Squid heeft `dstdom_regex`, dat net als Tinyproxy elke regel
  na elkaar controleert), logging, installatie, terugdraaien,
  HA-beleidssynchronisatie en de verificatie op het Proxmox-lab. Bestaande
  installaties worden niet automatisch omgezet.

## Bronnen

- [Filters in AdGuard Home](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules)
- [Adblock-syntaxis](https://adguard-dns.io/kb/general/dns-filtering-syntax/)
- [Lijsten en voorrang in Pi-hole](https://docs.pi-hole.net/database/domain-database/)
- [Allowlist en denylist in Pi-hole](https://docs.pi-hole.net/guides/misc/allowlist-denylist/)
- [Tinyproxy en grote configuraties](https://sabotage-linux.neocities.org/blog/7)
- [Squid-audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits)
- [Squid-adviezen 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)
