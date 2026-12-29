# Logging, privacy en bewaartermijnen

[English](../en/logging.md) · [Documentatie](README.md)

Deze pagina legt uit welke logs ProxyPermit bewaart, hoe je ze doorzoekt en wat je voor privacy moet regelen.

| Wat wil je doen? | Ga naar |
| --- | --- |
| Een gebeurtenis opzoeken | [De logs doorzoeken](#zoeken-datums-en-archieven) |
| Zien wie waarvandaan heeft ingelogd | [Aanmeldingen en IP-adressen](#aanmeldingen-en-ip-adressen) |
| Een kopie op een logserver of in een SIEM bewaren | [Het auditlog doorsturen](#het-auditlog-naar-een-logserver-sturen) |
| Weten wat er over mensen wordt vastgelegd | [Persoonsgegevens](#persoonsgegevens-en-de-melding) |
| Wijzigen hoelang logs bewaard blijven | [De instellingen wijzigen](#instellen-en-controleren) |

## Wat wordt bewaard?

| Log | Bewaard | Opslaglimiet |
| --- | --- | --- |
| Auditlog: wie heeft ingelogd of iets gewijzigd | 30 dagen | 12 MiB |
| Meldingen van ProxyPermit en Keepalived | 30 dagen | 100 MiB |
| Meldingen en optioneel verkeer van Tinyproxy | 7 dagen | 32 MiB |

Dit zijn maxima: is een opslaglimiet bereikt, dan verdwijnen de oudste regels het eerst. Elk uur worden verlopen
regels verwijderd, ook uit archieven. Stond de server uit, dan gebeurt dat na de start. Alleen de logs van
ProxyPermit worden opgeruimd, nooit die van andere programma's.

**Welk verkeer wordt vastgelegd?** Dat hangt af van `LogLevel`. Je wijzigt het onder **Proxyconfiguratie → Kiezen wat wordt vastgelegd**:

| Niveau | Legt vast |
| --- | --- |
| `Warning` | Alleen problemen. Standaard bij een nieuwe installatie. |
| `Notice` | Ook de namen van geblokkeerde bestemmingen. Nodig om [filters te herladen](beheer.md#optioneel-filters-herladen). |
| `Connect` of `Info` | Ook de adressen van apparaten en de bestemmingen die ze bezoeken. Dit zijn persoonsgegevens. |

Een upgrade behoudt je eigen niveau.

## Logs in beeld houden

Op een breed scherm kan het logvenster boven de pagina zweven of eronder vaststaan.

- **Verplaatsen:** sleep de titelbalk, of druk op Alt+Shift met een pijltjestoets. Alt+Shift+Home zet het venster
  in het midden.
- **Grootte wijzigen:** sleep de rechterbenedenhoek, of gebruik de knop die het venster maximaliseert. Is die knop
  geselecteerd, dan werken ook de pijltjestoetsen.
- **Vastzetten:** kies de knop naast de sluitknop. Sleep de bovenrand om de hoogte te wijzigen.

Een vastgezet venster blijft open als je naar een andere pagina gaat, met dezelfde filters en positie. De browser
onthoudt de grootte. Op een smal scherm vullen logs altijd de breedte.

## Zoeken, datums en archieven

**Live logs** opent met de nieuwste regels en ververst vanzelf. Zo kijk je verder terug:

- **Zoek op server** doorzoekt alle logs die nog bewaard zijn, ook archieven.
- Een zoekopdracht leest de systeemlogboeken hooguit vier seconden, zodat de console bereikbaar blijft.
  Is dat niet genoeg, dan zie je de nieuwste resultaten en een melding dat ze onvolledig zijn. Kies een
  bron of een kortere periode om verder terug te zoeken.
- **Periode** toont een periode in je eigen tijdzone. **Terug naar live** brengt je terug bij de nieuwste regels.
- **Bewaarde logs bekijken** bladert door oudere regels zonder zoekopdracht.

Je kunt dit combineren met de filters voor bron, niveau en tekst.

**Verversen pauzeert** terwijl je terugscrolt of een regel open hebt. Ga terug naar boven en sluit de regel om verder
te gaan. Onderaan staat wanneer de logs voor het laatst zijn opgehaald. Valt de verbinding weg, dan blijven de regels
zichtbaar met de melding dat ze verouderd kunnen zijn.

**Onvolledig resultaat?** De console meldt dat als een bron niet leesbaar was of als er te veel tegelijk te doorzoeken
was. Kies een kortere periode of één bron. Het getoonde aantal is dus niet altijd het aantal regels dat bestaat.

**Sommige regels zijn samengevoegd of verborgen** om het overzicht te houden:

| Regels | Zo zie je ze |
| --- | --- |
| Controles door de server zelf | **Gezondheidscontroles tonen** |
| Herhaalde waarschuwingen over een certificaat dat een client niet vertrouwt, en gewone start- en stopregels | **Weergave en export → Routineberichten en herhalingen tonen** |

Waarschuwingen, fouten en mislukte controles zie je altijd. Een download bevat wat je op de pagina ziet.

**Logs in een bestand:** de console leest ook `/var/log/tinyproxy/tinyproxy.log` en de archieven daarvan. De logrotatie
van je systeem bepaalt hoelang dat bestand bewaard blijft. Andere locaties toont de console niet.

## Het auditlog naar een logserver sturen

ProxyPermit kan een kopie van het auditlog naar een centrale logserver of SIEM sturen, zoals rsyslog, syslog-ng, Graylog,
Splunk of Microsoft Sentinel met zijn log forwarder. De kopie blijft beschikbaar als de node verloren gaat, en wie de node
overneemt kan die niet wissen. Dit staat standaard uit. Alleen een systeembeheerder kan het wijzigen.

1. Open op de logserver een invoer voor syslog via TLS. De gebruikelijke poort is 6514.
2. Open **Instellingen → Meldingen en logs → Centrale logserver** en kies **Instellen**.
3. Vul de server en poort in. Komt het certificaat van je eigen CA, plak dan het CA-certificaat.
4. Kies **Testbericht versturen** en controleer op de server of `audit_forward_test` is aangekomen.
5. Sla op en bevestig met je wachtwoord.

Nieuwe regels volgen binnen een minuut. Wat eerder is vastgelegd, wordt niet verstuurd. De laatste regel die een server
ontvangt, vertelt wie dit heeft uitgezet of een andere server heeft gekozen.

| Instelling | Wanneer gebruik je die? |
| --- | --- |
| TLS | Altijd, als de server het ondersteunt. ProxyPermit controleert het certificaat en de naam van de server. |
| TCP of UDP | Alleen op een netwerk dat je vertrouwt: anderen kunnen de regels lezen. Bij UDP merkt niemand het als een bericht verloren gaat. |
| Elk bericht afsluiten met een nieuwe regel | Als berichten wegblijven of aan elkaar plakken, bijvoorbeeld in Splunk of Logstash. Zonder deze optie staat de lengte voor elk bericht (RFC 6587). |

**Wat ontvangt de server?** Eén syslogbericht (RFC 5424) per regel, met de programmanaam `proxypermit`, de gebeurtenis als
berichttype en alle velden als JSON, ook gebruikersnamen en [IP-adressen](#persoonsgegevens-en-de-melding). Alleen het
auditlog wordt verstuurd, niet het verkeer van Tinyproxy. Op de server bepaal je zelf hoelang de kopie bewaard blijft; vertel
het je gebruikers als dat langer is dan op de node.

**Is de server niet bereikbaar**, dan wachten de regels op de node en volgen ze later. Na 15 minuten krijg je een
[melding](beheer.md#meldingen-ontvangen), als je die gebruikt. Op de node verlopen regels nog steeds na de gewone
bewaartermijn; de console meldt het als dat gebeurde voordat ze waren verstuurd. Een server bevestigt niet dat een bericht is
opgeslagen. Regels van vlak voor een storing kunnen daardoor ontbreken of dubbel aankomen. Elke regel heeft een eigen `id`.

Stel dit bij een HA-paar op beide nodes in. Een versleutelde [back-up](beheer.md#back-up-en-herstel) bevat de instellingen.

### Zoeken op veld in Graylog

Gebruik een invoer van het type **Syslog TCP** met TLS. Die accepteert berichten met een lengte en met een nieuwe regel.
Graylog zet de gebeurtenis en de JSON in één tekstveld. Wil je zoeken op gebruiker of gebeurtenis, maak dan deze pipeline
rule en koppel de pipeline aan de stream die de berichten ontvangt:

```text
rule "ProxyPermit audit log"
when
  to_string($message.application_name) == "proxypermit"
then
  let json = regex("(\\{.*\\})$", to_string($message.message));
  set_fields(to_map(parse_json(to_string(json["0"]))), "proxypermit_");
end
```

Daarna vindt bijvoorbeeld `proxypermit_event:login_failed` de mislukte aanmeldingen. Ook de andere velden beginnen met
`proxypermit_`.

## Beheeracties op de achtergrond

Sommige acties lopen op de achtergrond door, zoals het instellen van HTTPS of HA. Het auditlog krijgt dan twee regels:

1. de aanvraag, bijvoorbeeld `management_https_queued`, `cluster_web_preparation_queued` of `ha_setup_requested`;
2. het resultaat, `admin_operation_finished`, met wie het heeft aangevraagd en dezelfde `request_id`.

`outcome` in de tweede regel is `completed`, of `requires-recovery` als de actie is mislukt of een dag lang niets heeft
gemeld. Volg in dat laatste geval de herstelstappen van die actie, zoals
[vernieuwen en herstellen van HTTPS](beheer-https.md#vernieuwen-en-herstellen). Het resultaat wordt vastgelegd zodra
iemand de console weer gebruikt. Het pad en IP-adres zijn `-`, omdat geen bezoeker deze regel heeft veroorzaakt.

Beheert B tijdelijk de regels, dan legt B `policy_takeover_queued` en `policy_takeover_finished` vast. A legt
`policy_handback_accepted`, `policy_handback_conflict` en `policy_handback_resolved` vast. Ze hebben allemaal dezelfde
`request_id`.

## Persoonsgegevens en de melding

| Gegeven | In het auditlog |
| --- | --- |
| Gebruikersnaam, tijdstip en actie | Ja, om te laten zien wie iets heeft gewijzigd |
| IP-adres | Standaard ingekort tot het netwerk, behalve bij [aanmeldingen op nieuwe installaties](#aanmeldingen-en-ip-adressen) |
| Inhoud van filterregels | Standaard als code; omschrijvingen worden niet vastgelegd |
| Wachtwoorden, 2FA-codes, tokens en cookies | Nooit |

Alleen mensen met een account kunnen de logs lezen. Een gedownload log wordt niet meer automatisch verwijderd: bewaar
het zorgvuldig en verwijder het op tijd.

**Vertel mensen erover.** Bij het inloggen en in het logvenster staat een korte melding. De pagina `/privacy` legt uit wat
er wordt vastgelegd en hoelang, zonder namen of adressen te tonen. Voeg je eigen contact en beleid toe onder
**Instellingen → Meldingen en logs → Logs en privacy**.

**Regel vóór ingebruikname** wat de wet van je organisatie vraagt. ProxyPermit helpt met beperkte opslag en ingekorte
adressen, maar maakt een installatie niet vanzelf AVG-conform.

- Bepaal wie verantwoordelijk is, met welk doel en op welke grondslag je de logs bewaart, en wie ze mag zien
  ([AVG-artikelen 5 en 13](https://eur-lex.europa.eu/eli/reg/2016/679/oj/nld/)). De wet noemt geen vaste termijn; zie de
  [uitleg van de Ierse toezichthouder](https://www.dataprotection.ie/en/faqs/responsibilities-data-controllers/how-long-should-personal-data-be-held-meet-obligations-imposed-gdpr).
- Leg je webverkeer van medewerkers vast? Ga na of een gegevensbeschermingseffectbeoordeling (DPIA) nodig is
  ([AVG-artikel 35](https://eur-lex.europa.eu/eli/reg/2016/679/oj/nld/)). Toezichthouders, waaronder de Autoriteit
  Persoonsgegevens, noemen het stelselmatig volgen van werknemers als voorbeeld.
- In Nederland moet de ondernemingsraad instemmen met een systeem waarmee je medewerkers kunt volgen
  ([artikel 27 lid 1 sub k en l WOR](https://wetten.overheid.nl/BWBR0002747)).

## Aanmeldingen en IP-adressen

**Instellingen → Gebruikers en inloggen → Aanmeldingen** toont geslaagde en mislukte aanmeldingen op deze
node: de gebruiker, het tijdstip, het IP-adres, het soort browser en
besturingssysteem, en of 2FA of RADIUS is gebruikt. Systeembeheerders zien alle
accounts, andere gebruikers alleen hun eigen account. De lijst komt uit het
auditlogboek en volgt de bewaartermijn daarvan.

- **Nieuw adres** markeert een aanmelding vanaf een adres dat die gebruiker binnen de
  bewaartermijn niet eerder gebruikte. Dat kan onschuldig zijn, bijvoorbeeld door
  DHCP of een VPN.
- Bestaat het account niet, dan staat er **Onbekende gebruikersnaam**: mensen typen
  daar soms per ongeluk een wachtwoord. Het auditlogboek bewaart de ingevoerde tekst.
  Een naam die eerder wel is aangemeld, staat er met **Verwijderd account**.
- Achter een reverse proxy klopt het adres alleen als de vertrouwde proxyheaders zijn
  ingesteld. Anders zie je het adres van de proxy zelf.
- Namen uit `CLIENT_IP_MAP_PATH` of `CLIENT_IP_MAP_JSON` staan naast volledige adressen.

`SIGNIN_IP_MODE` regelt het adres van aanmeldpogingen apart van andere gebeurtenissen:

| Waarde | Vastgelegd bij aanmeldpogingen |
| --- | --- |
| `full` | Het volledige adres. Standaard bij nieuwe installaties. |
| `masked` | Alleen het netwerk: /24 bij IPv4, /64 bij IPv6. |
| `hash` | Een code; hetzelfde adres geeft steeds dezelfde code. |
| leeg | Volgt `LOG_IP_MODE`. Zo blijft het bij bijgewerkte installaties. |

Wijzigen doe je onder **Instellingen → Meldingen en logs → Logs en privacy**; dat werkt direct.
Het kan ook in `/etc/proxypermit/.env`, gevolgd door een herstart van
`proxypermit.service`, maar een keuze in de console gaat voor.
Alleen nieuwe aanmeldingen veranderen. Met `LOG_IP_MODE=masked` blijven de gewone
logs ingekorte adressen tonen, ook bij aanmeldingen. Het volledige adres staat dan
alleen in de lijst met aanmeldingen en in het beveiligde auditbestand op de host.
Een volledig adres is een persoonsgegeven: leg het beveiligingsdoel vast in je
privacybeleid. `/privacy` vermeldt het automatisch.

## Instellen en controleren

Hoe adressen en regels worden vastgelegd en hoelang logs blijven staan, wijzig je
[in de console](beheer.md#inlogbeveiliging-logs-en-privacy). Een opschoning past de termijnen elk uur toe.

Logs hebben ook een maximale grootte. Op een drukke proxy kunnen oudere regels dus verdwijnen voordat de termijn
om is: 100 MB voor de beheerlogs, 32 MB voor het proxyverkeer en ongeveer 12 MB voor het auditlog. Wil je een langer
auditlog, verhoog dan de grenzen in `/etc/proxypermit/.env` en herstart de console met
`sudo systemctl restart proxypermit`, of [stuur het naar een logserver](#het-auditlog-naar-een-logserver-sturen):

```dotenv
AUDIT_LOG_MAX_BYTES=2097152
AUDIT_LOG_BACKUP_COUNT=5
```

Een kortere termijn verwijdert oudere logs definitief; een back-up terugzetten brengt ze niet terug. **Instellingen** toont de
actieve termijnen. Controleer het opruimen en de gebruikte ruimte met:

```bash
systemctl list-timers 'proxypermit-*-retention.timer'
systemctl show proxypermit-audit-retention.service -p Result -p ExecMainStatus
systemctl show proxypermit-journal-retention.service -p Result -p ExecMainStatus
sudo journalctl --namespace=proxypermit --disk-usage
sudo journalctl --namespace=proxypermit-traffic --disk-usage
```

**Niet opgeruimd door ProxyPermit:** logs van vóór de installatie, logbestanden die je zelf hebt ingesteld, back-ups, downloads
en de logs van een reverse proxy vóór de console. Regel daarvoor zelf een termijn. Laat je een ander programma het auditlog
roteren, vermijd dan `copytruncate`, omdat er
[regels verloren kunnen gaan](https://man7.org/linux/man-pages/man5/logrotate.conf.5.html).

Verwijder je de console, dan gaat het opruimen van de overgebleven logs door. Dat gebruikt de laatst geïnstalleerde release in
`/opt/proxypermit/releases`; laat die map dus staan.

## Lokale gezondheidscontroles en verbindingsruis

Bij twee servers controleert elke node om de paar seconden of de eigen Tinyproxy antwoordt. Na twee mislukte controles geeft de
node het gedeelde adres op; na twee geslaagde kan hij het weer overnemen. De controle vraagt de interne statuspagina van
Tinyproxy op en stuurt geen wachtwoord mee. Ook een antwoord als 403 of 407 telt als werkend.

De controle zegt niets over de internetverbinding of je filterregels. Test die vanaf een apparaat.

Deze verzoeken zijn verborgen in het logvenster en blijven 7 dagen bewaard, net als ander verkeer. Heb je de controle of de
Keepalived-configuratie door een eigen versie vervangen, dan laat een upgrade die staan. Zie de documentatie van
[Keepalived](https://keepalived.org/documentation/keepalived-conf/) en [Tinyproxy](https://tinyproxy.github.io/).
