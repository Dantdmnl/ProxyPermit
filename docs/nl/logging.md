# Logging, privacy en bewaartermijnen

[English](../en/logging.md) · [Documentatie](README.md)

## Wat wordt bewaard?

Beheerde installaties gebruiken onderstaande standaardwaarden. De termijn is
een maximale bewaarperiode, geen garantie dat elke regel zo lang beschikbaar
blijft. Een schijflimiet kan oudere gegevens eerder verwijderen.

| Bron | Termijn | Opslagbegrenzing |
| --- | --- | --- |
| Audit van beheer en aanmeldingen | 30 dagen | Actief bestand van 2 MiB en vijf genummerde archieven: maximaal 12 MiB aan loginhoud |
| Diagnostiek van ProxyPermit en beheerde Keepalived | 30 dagen | Eigen journalnamespace `proxypermit`, budget van 100 MiB |
| Tinyproxy-diagnostiek en optionele verkeerslogs | 7 dagen | Eigen journalnamespace `proxypermit-traffic`, budget van 32 MiB |

Auditopruiming controleert de tijdstempels van records in het actieve bestand
en alle genummerde archieven. Dit gebeurt ieder uur en bij schrijven wanneer
opruiming nodig is. Ook een stil actief bestand blijft dus niet onbeperkt
persoonsgegevens bewaren. Beschadigde records zonder betrouwbare tijdstempel
worden bij onderhoud verwijderd; alleen het aantal wordt gemeld. Rotatie,
opruiming en het lezen van archieven gebruiken dezelfde procesveilige lock.
Te grote bestanden en overtollige archieven worden teruggebracht tot de
opslaglimieten, met behoud van de nieuwste volledige records.

Journalopslag is persistent. Segmenten roteren minimaal ieder uur. Een timer
roteert en verwijdert ieder uur uitsluitend gegevens in de twee eigen
namespaces. Verwijdering gebeurt per bestand, waardoor fysieke verwijdering
kan achterlopen tot de volgende rotatie/opruiming. De webinterface past de termijn per
record toe. Na uitgeschakeld te zijn geweest haalt de host de opruiming bij
via de persistente timer. Zie de [journalinstellingen](https://manpages.ubuntu.com/manpages/noble/man5/journald%40.conf.5.html).

Nieuwe installaties gebruiken Tinyproxy `LogLevel Warning`: verzoeken en
verbindingen worden standaard niet gelogd. De bestaande Tinyproxy-configuratie blijft
bij een upgrade behouden. `Notice` voegt de namen van geblokkeerde bestemmingen toe
en is nodig om [filters te herladen](beheer.md#optioneel-filters-herladen). `Connect`, `Info` en `Debug` kunnen client-IP's,
bestemmingen en andere persoonsgegevens vastleggen. Maskering in de interface
verwijdert deze oorspronkelijke records niet.

## Logs in beeld houden

Op brede schermen kan het logvenster zweven of onderaan de pagina vastgezet
worden. Een zwevend venster verplaats je aan de titelbalk of met
Alt+Shift+pijltjestoetsen (Alt+Shift+Home zet het terug in het midden) en vergroot of
verklein je met de rechterbenedenhoek. De knop naast de dockknop maximaliseert
het venster en herstelt de grootte. Heeft die knop de focus, dan wijzig je de
grootte met de pijltjestoetsen; Shift geeft grotere stappen en Home zet de
standaardgrootte terug. De browser onthoudt de
grootte. Kies de
dockknop naast de sluitknop om de logs onderaan vast te zetten, zoals een
hypervisorconsole zijn takenlog toont. De pagina erboven blijft bruikbaar. Ga
je in hetzelfde tabblad naar een andere pagina, dan gaat het paneel verder zoals
je het achterliet, met dezelfde filters, pauze en leespositie. Je wijzigt de
hoogte door de bovenrand te verslepen of met de pijltjestoetsen.
Op smalle schermen openen logs altijd als venster over de volle breedte.

## Zoeken, datums en archieven

Livelogs openen met 100 regels per pagina en lezen maximaal 1.000 recente
records per bron. Kies **Bewaarde logs bekijken** voor een grotere zoekomvang
zonder automatisch verversen. **Zoek op server** en **Periode** doorzoeken
eveneens de bewaarde logs. Bij een zoekopdracht tellen alleen passende records
mee voor de scanlimiet per bron. Een oudere treffer in een archief wordt dus
nog gevonden als veel nieuwere regels niet passen. Dat geldt ook voor het
niveaufilter: auditregels worden tijdens het lezen gefilterd en de journal kiest
records op prioriteit. Waarschuwingen en fouten van de console met een gewone
prioriteit worden gevonden op het niveau in het bericht, zodat ze niet wegvallen.
Waar systemd het ondersteunt, zoekt de journal
zelf op tekst; zoekopdrachten die gemaskeerde adressen, verwijderde waarden of
de kolommen datum, niveau of bron kunnen raken, gebruiken een gewone scan.

Onderaan staat wanneer je browser de resultaten voor het laatst heeft opgehaald.
Valt de verbinding weg of mislukt het verversen? Dan blijven de regels zichtbaar
met de melding dat ze mogelijk verouderd zijn. Zodra de server weer bereikbaar
is, worden livelogs automatisch bijgewerkt als automatisch verversen aanstaat.
Gebruik **Nu verversen** als je automatisch verversen hebt gepauzeerd.
Automatisch verversen wacht ook als je terugscrolt of een logregel openklapt.
Ga terug naar boven en sluit uitgeklapte regels om de nieuwste logs weer te volgen.
Tussen volledige scans haalt live verversen alleen een korte, overlappende
periode op, zodat de teller bij herhaalde meldingen blijft kloppen. **Nu
verversen** leest de volledige recente pagina. Automatisch verversen doet dat
ook ongeveer eens per minuut, of eerder als een update onvolledig is. Bij
aparte Tinyproxy-bestandslogs blijft de volledige scan actief voor rotatie en
gzip-archieven.
Bij een andere node of ingelogde gebruiker leest de browser de volledige
pagina, zodat regels uit verschillende weergaven niet door elkaar komen.

Open **Logs → Periode**, vul begin en einde in je lokale tijdzone in en pas de
periode toe. De browser verstuurt UTC-tijdstempels. Historisch zoeken pauzeert
automatisch vernieuwen; **Terug naar live** wist de periode. Bron-, niveau- en
tekstfilters worden gecombineerd met de datumfilter. Genummerde auditarchieven
en gearchiveerde journalsegmenten worden samen met actieve logs doorzocht.
Na het lezen van een auditarchief onthoudt de server het datumbereik in het
geheugen. Bij volgende zoekopdrachten kan hij ongewijzigde archieven buiten
de gevraagde periode overslaan.
Kies je één bron, dan vraagt de server alleen de bijbehorende systemd-units op
voordat de scanlimiet wordt toegepast.

Paginering gebruikt een vast boventijdstip, zodat nieuwe records oudere
pagina's niet verschuiven. Auditrotatie en lezen worden geserialiseerd.
Retentie kan tijdens het bladeren wel records verwijderen; dit is geen
blijvende momentopname. Zoekopdrachten hebben limieten voor records, bytes en
duur. Een melding over onvolledige resultaten betekent dat een bron onleesbaar
was, een regel beschadigd was of een scanlimiet is bereikt. Kies een kortere
periode en controleer de rechten op de bronnen. Het begrensde aantal resultaten
is niet het totale aantal records in alle bewaarde geschiedenis.

De logweergave bundelt herhaalde meldingen van clients die het certificaat niet
vertrouwen per minuut. Je ziet het aantal en een korte uitleg over het vertrouwen
van de node-CA op de client. Succesvolle start- en stopmeldingen
van de periodieke clusterstatuscontrole zijn standaard verborgen. Herkende
TLS-fouten rond geldigheid, certificaatweigering of onderhandeling krijgen per
regel een label. De afgeschermde brontekst en het oorspronkelijke niveau blijven
zichtbaar, net als mislukte statuscontroles. Kies **Weergave en export →
Routineberichten en herhalingen tonen**, of zoek op tekst, om de afzonderlijke
records te zien. Dit verandert alleen de weergave: journalrecords worden niet
verwijderd en certificaatcontrole blijft ingeschakeld. Een paginadownload volgt
de huidige weergave; schakel zo nodig eerst de afzonderlijke records in.

De lezer ondersteunt ook het standaardbestand
`/var/log/tinyproxy/tinyproxy.log` met genummerde en gzip-archieven. Bestandslogs
hebben hun eigen logrotatebeleid van de beheerder of het pakket; de
namespacepolicy verwijdert deze bestanden niet. Logs op andere locaties zijn niet via de webinterface beschikbaar. Regel
hiervoor zelf hoe ze worden gelezen en hoelang ze worden bewaard.
Laat niet meerdere rotatietaken hetzelfde bestand beheren. Vermijd
`copytruncate` voor auditlogs: [logrotate beschrijft het mogelijke gegevensverlies](https://man7.org/linux/man-pages/man5/logrotate.conf.5.html).

## Beheeracties op de achtergrond

Beheer-HTTPS, lokale clustervoorbereiding en HA-inrichting draaien in een
rootservice nadat een systeembeheerder ze in de wachtrij zet. Het auditlog legt
het verzoek direct vast (`management_https_queued`,
`cluster_web_preparation_queued`, `ha_setup_requested`). Zodra de service een
eindfase meldt, volgt precies één keer een tweede record
`admin_operation_finished`. Daarin staan gebruikersnaam en rol van de aanvrager,
de actie, het onderdeel, dezelfde `request_id` en een `outcome`:

- `completed`: de actie is afgerond; een voorbereid HTTPS-certificaat telt als
  afgerond.
- `requires-recovery`: de actie is mislukt of meldt zich niet meer. Het record is
  een waarschuwing; volg de herstelstappen voor die actie, zoals
  [vernieuwen en herstellen van HTTPS](beheer-https.md#vernieuwen-en-herstellen).

De uitkomst wordt vastgelegd zodra een beheerder een statuspagina opent, of
binnen 30 seconden na het volgende consoleverzoek, ook nadat de console voor
HTTPS-activering is herstart. Een actie zonder eindfase na een dag wordt als
`requires-recovery` vastgelegd. De velden voor pad en IP zijn `-`, omdat het
record niet uit het verzoek komt dat de actie startte.

Tijdelijk regelbeheer op node B gebruikt dezelfde records voor de roottaak.
Daarnaast legt B `policy_takeover_queued` en `policy_takeover_finished` vast, en A
`policy_handback_accepted`, `policy_handback_conflict` en
`policy_handback_resolved`, alle met de `request_id` van de overname.

## Persoonsgegevens en de melding

Auditrecords bewaren de beheerdersnaam, gebeurtenis, tijd en noodzakelijke
wijzigingsgegevens voor verantwoording. Standaard worden IPv4-adressen vóór
auditopslag gemaskeerd naar /24 en IPv6-adressen naar /64, behalve bij
[aanmeldpogingen op nieuwe installaties](#aanmeldingen-en-ip-adressen). Regelinhoud krijgt
een digest met geheime sleutel; beschrijvingen worden niet overgenomen in
standaard auditrecords. Wachtwoorden, OTP's, tokens, cookies en
Authorization-velden worden uitgesloten. Auditrecords worden niet nog eens
naar het operationele journal gekopieerd. Het ongebruikte, onbeperkte log van
volledige regeltoevoegingen wordt niet meer geschreven. Beheerd onderhoud
verwijdert oude records in het standaard statepad volgens de auditretentie.

Historische logreacties en exports krijgen extra afscherming van credentials
en URL-querystrings. Dat verwijdert bronrecords niet. Downloads vallen buiten
de beheerde retentie: bewaar ze veilig en verwijder ze volgens het beleid van
je organisatie. Alleen ingelogde beheerders kunnen logs opvragen; er is geen
publiek logendpoint.

Bij het inloggen en in het logvenster staat een korte melding. `/privacy` is
publiek en beschrijft categorieën, doelen en ingestelde termijnen, zonder
accounts of netwerktopologie te tonen. Stel het echte contact en beleid in onder
**Instellingen → Inlogbeveiliging en privacy**, of in `.env`:

```dotenv
PRIVACY_CONTACT=privacy@example.com
PRIVACY_POLICY_URL=https://example.com/privacy
```

De organisatie achter de installatie bepaalt wie verwerkingsverantwoordelijke
is, de rechtsgrond, ontvangers, rechtenprocedure en overige informatie die bij
de daadwerkelijke verwerking hoort. Maak de organisatiemelding compleet vóór
productie. Dit is geen toestemmingsvraag en geen verklaring dat de installatie
automatisch AVG-conform is. De AVG vereist doelgerichte gegevensminimalisatie
en opslagbeperking, maar schrijft geen universele logtermijn voor. Zie
[AVG-artikelen 5 en 13](https://eur-lex.europa.eu/eli/reg/2016/679/oj/nld/)
en de [uitleg van de Data Protection Commission](https://www.dataprotection.ie/en/faqs/responsibilities-data-controllers/how-long-should-personal-data-be-held-meet-obligations-imposed-gdpr).

Het loggen van webverkeer van medewerkers is personeelsmonitoring. Ga vóór
productie na of een gegevensbeschermingseffectbeoordeling (DPIA) nodig is
volgens [AVG-artikel 35](https://eur-lex.europa.eu/eli/reg/2016/679/oj/nld/):
toezichthouders, waaronder de Autoriteit Persoonsgegevens, noemen stelselmatige
monitoring van werknemers als verwerking waarvoor dat verplicht is. Een
ondernemingsraad heeft bovendien instemmingsrecht bij een systeem waarmee
gedrag van medewerkers kan worden gecontroleerd en bij regels over hun
persoonsgegevens ([artikel 27 lid 1 sub k en l WOR](https://wetten.overheid.nl/BWBR0002747)).
De bewaartermijnen en de modi `masked` en `hash` hierboven helpen bij
minimalisatie, maar vervangen geen van beide stappen.

## Aanmeldingen en IP-adressen

**Instellingen → Aanmeldingen** toont geslaagde en mislukte aanmeldingen op deze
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

Wijzigen doe je onder **Instellingen → Inlogbeveiliging en privacy**; dat werkt direct.
Het kan ook in `/etc/proxypermit/.env`, gevolgd door een herstart van
`proxypermit.service`, maar een keuze in de console gaat voor.
Alleen nieuwe aanmeldingen veranderen. Met `LOG_IP_MODE=masked` blijven de gewone
logs ingekorte adressen tonen, ook bij aanmeldingen. Het volledige adres staat dan
alleen in de lijst met aanmeldingen en in het beveiligde auditbestand op de host.
Een volledig adres is een persoonsgegeven: leg het beveiligingsdoel vast in je
privacybeleid. `/privacy` vermeldt het automatisch.

## Instellen en controleren

Instellingen toont de geconfigureerde termijnen. Pas `/etc/proxypermit/.env`
aan en voer een installerupgrade uit om journalpolicy en timers bij te werken:

```dotenv
AUDIT_LOG_RETENTION_DAYS=30
LOG_RETENTION_DAYS=30
PROXY_TRAFFIC_RETENTION_DAYS=7
AUDIT_LOG_MAX_BYTES=2097152
AUDIT_LOG_BACKUP_COUNT=5
LOG_IP_MODE=masked
SIGNIN_IP_MODE=
AUDIT_ENTRY_MODE=hash
HTTP_ACCESS_LOGS=false
```

`LOG_IP_MODE`, `SIGNIN_IP_MODE` en `AUDIT_ENTRY_MODE` kun je ook
[in de console](beheer.md#inlogbeveiliging-en-privacy) wijzigen, zonder installerupgrade.

`LOG_IP_MODE=full` en `AUDIT_ENTRY_MODE=full` zijn expliciete keuzes die meer
persoonsgegevens vastleggen. `hash` is pseudonimisering, geen anonimisering.
Gunicorn-toegangslogging staat standaard uit; ingeschakeld laat deze client-IP's
en requestquerystrings weg. Externe reverse proxies hebben eigen instellingen
voor toegangslogs en retentie nodig.

```bash
sudo bash install.sh --upgrade --plan
sudo bash install.sh --upgrade --apply
systemctl list-timers 'proxypermit-*-retention.timer'
systemctl show proxypermit-audit-retention.service -p Result -p ExecMainStatus
systemctl show proxypermit-journal-retention.service -p Result -p ExecMainStatus
sudo journalctl --namespace=proxypermit --disk-usage
sudo journalctl --namespace=proxypermit-traffic --disk-usage
```

De upgrade herstart lokaal Tinyproxy en beheerde Keepalived om hun logging aan
de namespace te koppelen. Werk HA-nodes één voor één bij. Een kortere policy
kan logs definitief verwijderen; applicatieherstel haalt verlopen logs niet
terug. Retentietaken verwijzen naar een bewaarde release en blijven na een
normale deïnstallatie werken, die logs, configuratie en releases behoudt.
Verwijder die release niet zolang de audit-retentieservice ernaar verwijst.

**Grens bij upgrades:** eerdere hostjournal-/syslogrecords, eigen logbestanden,
configuratie-/herstelback-ups en downloads worden niet stilzwijgend gewist of
onder deze timers gebracht. Controleer hun bestaande retentie afzonderlijk.
De installer verwijdert niets uit het algemene hostjournal en behoudt zo de
records van andere diensten. Handmatige en legacy-installaties vereisen eigen
opslagretentie; de publieke melding geeft die onbeheerde toestand aan.

## Lokale gezondheidscontroles en verbindingsruis

Beheerde HA gebruikt nu een HTTP-verzoek met een tijdslimiet aan de ingestelde
interne statistiekhost van Tinyproxy. De root-eigen helper draait onder het
bestaande account `proxypermit` om de beschermde configuratie te kunnen lezen.
Hij verstuurt geen proxywachtwoorden. Een proxy met een luisterpoort die niet
antwoordt, wordt afgekeurd. HTTP 401/403/407 bewijst nog steeds dat de proxy
antwoordt wanneer authenticatie of lokale toegangsregels toegang beperken.
Dit bewijst geen bereikbaarheid van upstreamservers of correcte volledige filtering.

Succesvol herkenbaar lokaal controleverkeer is standaard verborgen in de
logquery. Met **Gezondheidscontroles tonen** of expliciet zoeken neem je dit mee.
De records blijven onder de bestaande verkeersretentie van 7 dagen vallen.
Waarschuwingen, fouten, externe clients en niet-herkende historische socketfouten
worden nooit op deze manier verborgen. Herkenning vereist het ongemaskeerde
loopbackadres, proces en bestandsdescriptor; een gemaskeerd netwerkprefix is
onvoldoende bewijs dat het een gezondheidscontrole was.

De installer migreert herkenbare oude helpers samen met de exacte beheerde
Keepalived-configuratie, met behoud van eigenaar, rechten en rollback-back-ups.
Eigen helpers en configuraties blijven behouden en vragen beoordeling door de
beheerder. De oude luistercontrole blijft beschikbaar voor compatibiliteitstests.
Keepalived gebruikt twee mislukte controles voor FAULT en twee geslaagde voor
herstel. De werkelijke overnametijd hangt ook van VRRP en de hostplanning af.
Zie de [Keepalived-referentie](https://keepalived.org/documentation/keepalived-conf/)
en de [statistiekhostdocumentatie van Tinyproxy](https://tinyproxy.github.io/).
