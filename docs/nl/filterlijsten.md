# Filterlijsten: onderzoek en ontwerp

[English](../en/filter-lists.md) · [Roadmap](vervolgwerk.md#geabonneerde-filterlijsten)

Het idee: net als bij AdGuard Home of Pi-hole abonneer je je via een URL op allow- of
blocklijsten, die op vaste tijden worden ververst. Deze pagina legt het onderzoek en het
voorgestelde ontwerp vast. **Er is nog niets gebouwd.**

## Wat Tinyproxy toelaat

- Tinyproxy heeft per node één filtermodus. Met `FilterDefaultDeny Yes` vormen
  de regels een allowlist, anders een blocklist. Een abonnement volgt daarom de
  modus van de node: allowbronnen in allowlistmodus, blockbronnen in
  blocklistmodus. Een bron van het andere soort wordt getoond maar niet
  toegepast.
- Voor elk verzoek vergelijkt Tinyproxy de host één voor één met de
  gecompileerde regels, en de eerste overeenkomst beslist. Er is geen index,
  geen negatie en geen uitzonderingssyntaxis, dus het uitsluiten van een domein
  moet gebeuren terwijl ProxyPermit de regels genereert. Tinyproxy kan dat zelf
  niet. [filter.c](https://github.com/tinyproxy/tinyproxy/blob/master/src/filter.c)
- Het filterbestand wordt gelezen in regels van hooguit 512 bytes. Een langere
  regel wordt opgesplitst, wat kapotte regels oplevert. Als Tinyproxy bij
  herladen een ongeldige lijst vindt, houdt het de vorige.

## Metingen

Tinyproxy 1.11.3 in WSL (Ubuntu, 16 cores) is gemeten in allowlistmodus met
een host die op geen enkele regel past, zodat elke regel wordt gecontroleerd.
Elk getal komt uit één run van 200 opeenvolgende verzoeken en is alleen
indicatief.

| Domeinen | Indeling van de regels | Extra tijd per verzoek | Geheugen (RSS) | Starttijd |
| ---: | --- | ---: | ---: | ---: |
| 1.000 | één per regel | ≈ 0,5 ms | 13 MB | 0,05 s |
| 10.000 | één per regel | ≈ 6 ms | 105 MB | 0,2 s |
| 50.000 | één per regel | ≈ 32 ms | 516 MB | 0,9 s |
| 100.000 | één per regel | ≈ 56 ms | 1.029 MB | 1,4 s |
| 10.000 | gegroepeerd, ≤ 500 bytes per regel | < 1 ms | 63 MB | 0,1 s |
| 50.000 | gegroepeerd, ≤ 500 bytes per regel | ≈ 1 ms | 304 MB | 0,4 s |
| 100.000 | gegroepeerd, ≤ 500 bytes per regel | ≈ 3 ms | 603 MB | 0,6 s |

Domeinen groeperen in alternaties zoals `(^|\.)(a\.com|b\.net)$` maakt het
vergelijken snel, maar het geheugen groeit nog steeds met ongeveer 6 KB per
domein. Populaire blocklijsten bevatten tienduizenden tot enkele
honderdduizenden domeinen. Zo heeft het unified hosts-bestand van StevenBlack
ongeveer 140.000 tot 170.000 vermeldingen, en lopen HaGeZi Light tot Pro van
ongeveer 40.000 tot meer dan 300.000. Met Tinyproxy moet ProxyPermit daarom
een limiet afdwingen en duidelijk zeggen dat een DNS-filter vóór de proxy, of
de hieronder beschreven Squid-engine, beter past bij heel grote lijsten.

## Voorgesteld ontwerp

- [ ] **Bronnen:** elke bron heeft een naam, een HTTPS-URL, een soort (allow of
  block), een verversingsinterval en een aan/uit-schakelaar. Het standaard
  interval is 24 uur en het minimum is 1 uur; AdGuard Home controleert standaard
  elk uur. Verzoeken gebruiken conditionele HTTP (`ETag`,
  `If-Modified-Since`), een tijdslimiet, een groottelimiet en een beperkt
  aantal HTTPS-omleidingen. Per bron worden bijgehouden: wanneer hij voor het
  laatst is gecontroleerd en gewijzigd, de status, fout en SHA-256, en het
  aantal geaccepteerde en overgeslagen regels.
- [ ] **Formaten:** gewone domeinlijsten, hosts-bestanden (`0.0.0.0 domein`,
  `127.0.0.1 domein`) en het domeindeel van de Adblock-syntaxis (`||domein^`),
  met `@@||domein^` als uitzondering binnen dezelfde lijst. Al het andere wordt
  overgeslagen en geteld: cosmetische regels, paden, modifiers en reguliere
  expressies. Geïmporteerde tekst wordt nooit een reguliere expressie. Elk
  domein wordt gevalideerd, omgezet naar kleine letters en punycode,
  ge-escaped, ontdubbeld en weggelaten als een bovenliggend domein het al
  dekt.
- [ ] **Eigen regels blijven gescheiden:** handmatige regels en geïmporteerde
  vermeldingen worden in aparte delen van het filterbestand gegenereerd. Een
  lijst wijzigt of verwijdert nooit handmatige regels, en het verwijderen van
  een bron verwijdert alleen de eigen vermeldingen van die bron.
- [ ] **Uitsluitingen winnen altijd:** een uitsluiting geldt voor het domein en
  zijn subdomeinen en verwijdert ze uit elke bron voordat de regels worden
  gegenereerd. Tinyproxy heeft geen uitzonderingssyntaxis. Als een lijst
  `example.com` bevat en je `cdn.example.com` uitsluit, kiest de beheerder dus
  tussen `example.com` behouden, waardoor de uitsluiting niet werkt, en het
  bovenliggende domein weglaten. ProxyPermit toont die keuze in plaats van haar
  stilzwijgend te maken. Net als bij Pi-hole wint een uitsluiting van elke
  geïmporteerde vermelding.
- [ ] **Wijzigingsbewaking en controle:** een verversing levert eerst een
  kandidaat op, met de verschillen ten opzichte van de actieve lijst. Een
  mislukte download, een leeg resultaat, een resultaat boven de limiet of een
  ongewoon grote wijziging, zoals meer dan 25%, houdt de laatste goede versie
  aan en geeft een waarschuwing. Allowbronnen vereisen standaard controle,
  omdat een gecompromitteerde allowlist toegang opent. Blockbronnen mogen
  binnen de wijzigingsbewaking automatisch worden toegepast. Activeren gebruikt
  de bestaande stappen voor validatie, concept, activering en terugdraaien.
- [ ] **Limieten met Tinyproxy:** de standaardlimiet is ongeveer 20.000 geïmporteerde domeinen
  per node. Een instelbare harde limiet ligt rond 50.000, samen met een
  geheugenschatting in de console. Boven de limiet wordt niets toegepast.
- [ ] **Duidelijkheid:** de console toont de status van elke bron, een
  voorbeeld van de wijzigingen, en een domeinopzoeking die laat zien welke bron
  of regel een domein toestaat of blokkeert. Elke verversing, controle en
  uitsluiting wordt in het auditlog vastgelegd met de beheerder, aantallen en
  hash.
- [ ] **HA:** in een gekoppeld cluster haalt alleen A de lijsten op. Het
  gegenereerde resultaat gaat mee met het gedeelde beleid, en B haalt zelf
  niets op, zodat beide nodes dezelfde inhoud afdwingen. Een losse node haalt
  zijn eigen lijsten op. Een node zonder directe internettoegang kan een
  ingestelde uitgaande proxy gebruiken.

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

## Open vragen

Open vragen vóór de uitvoering: welke rol bronnen beheert en welke
uitsluitingen, of URL-filtering (`FilterURLs`) wordt ondersteund, en of een
abonnement de modus van de node mag wijzigen.

## Bronnen

- [Filters in AdGuard Home](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules)
- [Adblock-syntaxis](https://adguard-dns.io/kb/general/dns-filtering-syntax/)
- [Lijsten en voorrang in Pi-hole](https://docs.pi-hole.net/database/domain-database/)
- [Allowlist en denylist in Pi-hole](https://docs.pi-hole.net/guides/misc/allowlist-denylist/)
- [Tinyproxy en grote configuraties](https://sabotage-linux.neocities.org/blog/7)
- [Squid-audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits)
- [Squid-adviezen 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)
