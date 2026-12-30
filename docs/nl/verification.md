# Verificatierapport

[English](../en/verification.md) · [Documentatie](README.md)

Deze pagina laat zien wat er voor de huidige versie is getest, op welke systemen en met welk resultaat. Bij elke wijziging draaien ook de
automatische tests op Linux en Windows. Resultaten tot en met versie 1.4.3 staan bij [Eerdere resultaten](verification-history.md).

| Onderdeel | Getest op | Resultaat |
| --- | --- | --- |
| Installeren, bijwerken, teruggaan en verwijderen | Een schone server met Ubuntu 24.04 | [Geslaagd](#25-december-2026-het-releasearchief-van-144-op-een-zelfstandige-server) |
| Dezelfde stappen van 1.4.4 naar 1.5 op andere systemen | Debian 12 en 13, Ubuntu 22.04, 24.04 en 26.04 in containers | [Geslaagd na correcties](#27-december-2026-versies-van-debian-en-ubuntu) |
| Vanuit de console bijwerken naar de gepubliceerde 1.4.4, en oude versies opruimen | Ubuntu-server | [Geslaagd](#25-december-2026-de-gepubliceerde-144-en-oude-versies) |
| Instellingen, updateserver en adrescontrole | Ubuntu-server met twee webworkers | [Geslaagd](#24-december-2026-instellingen-en-adrescontrole-op-een-zelfstandige-server) |
| Back-up en terugzetten | Ubuntu-server | [Geslaagd](#23-december-2026-een-node-back-uppen-en-terugzetten) |
| Van 1.4.4 naar 1.5: vanuit de console, met de installer, en een HA-paar dat in gebruik is | Debian 12 en 13, Ubuntu 24.04 in containers | [Geslaagd](#30-december-2026-oefening-van-de-upgrade-vanaf-144) |
| Console met een schermlezer | NVDA met Chrome op Windows, bediend door een script | [Geslaagd na verbeteringen](#29-december-2026-de-console-met-een-schermlezer) |
| Console op telefoons en tablets | Nagebootste iPhones, iPad en Android-toestellen | [Geslaagd](#24-december-2026-de-console-op-telefoons-en-tablets) |
| Beveiligde HA: regelwijzigingen terwijl de proxy in gebruik is | Twee nodes en een witness op Proxmox | [Geslaagd na een correctie](#25-december-2026-regelwijzigingen-op-een-beveiligd-ha-paar) |
| Filterlijsten, automatische back-ups en andere functies van 1.5 | Ubuntu-server, OpenSSH en Nextcloud | [Geslaagd na correcties](#25-december-2026-filterlijsten-back-ups-en-andere-functies-van-15-op-een-server) |
| Elke functie die met een andere server verbindt, met UFW dicht in beide richtingen, en grote filterlijsten | Debian 13 en Ubuntu 26.04 in containers | [Geslaagd na correcties](#28-december-2026-elke-functie-met-een-gesloten-firewall) |
| Update naar 1.5.0-dev.3, een lijst met 130.000 malwaredomeinen, tijdelijke regels en geblokkeerde bestemmingen | Debian 12 en 13, Ubuntu 24.04 en 26.04 in containers, en twee nodes en een witness op Proxmox | [Geslaagd na verbeteringen](#28-december-2026-update-naar-150-dev3-en-nieuwe-functies) |
| Beveiligde HA op een overbelaste hypervisor | Twee nodes en een witness op Proxmox | [Geslaagd na verbeteringen](#29-december-2026-een-overbelast-cluster-en-nieuwe-functies) |
| Beveiligde HA op een dag met haperingen | Twee nodes en een witness op Proxmox | [Steeds één eigenaar](#30-december-2026-een-dag-met-haperingen-op-beveiligde-ha) |
| Bijwerken terwijl regels veranderen, apparaten instellen, toegang voor scripts, regels met tijden, weekoverzicht en import | Debian 13 en Ubuntu 26.04 in containers | [Geslaagd na verbeteringen](#29-december-2026-een-overbelast-cluster-en-nieuwe-functies) |
| Bijwerken van 1.5.0-dev.1 naar 1.5.0-dev.2, ook vanuit de console | Ubuntu-server, en twee nodes en een witness op Proxmox | [Geslaagd](#27-december-2026-bijwerken-naar-150-dev2) |
| Gedeelde accounts, filterlijsten en overname met 1.5 | Twee nodes en een witness op Proxmox | [Geslaagd](#25-december-2026-15-op-een-beveiligd-ha-paar) |
| Beveiligde HA: volledige installatie met één commando, met 1.5 | Twee nodes en een nieuwe witness op Proxmox | [Geslaagd na een correctie](#25-december-2026-beveiligde-ha-instellen-met-cluster_guide) |
| Beveiligde HA: volledige installatie, stroomuitval en netwerkuitval op andere systemen | Debian 12 en 13, Ubuntu 24.04 en 26.04 in containers | [Geslaagd na correcties](#28-december-2026-beveiligde-ha-op-debian-en-ubuntu) |
| Beveiligde HA: fencing met de agents voor VMware en fysieke servers, tegen een nagebootste vCenter en BMC | Debian 12 en 13, Ubuntu 24.04 en 26.04 in containers | [Geslaagd na correcties](#28-december-2026-fencing-voor-vmware-en-fysieke-servers) |
| Beveiligde HA: uitval van Pacemaker | Twee nodes en een witness op Proxmox | [Geslaagd na een correctie](#24-december-2026-pacemaker-stopt-terwijl-een-node-het-vip-heeft) |
| Beveiligde HA: overname, stroomuitval, verlopen certificaat | Hetzelfde Proxmox-lab | [Geslaagd](#23-december-2026) |

**Niet getest:** fencing op een echte vCenter en op echte fysieke servers, nodes op aparte hypervisors, de console op een echte telefoon of tablet, en de console door iemand die elke dag een schermlezer gebruikt. Bij de
[vereisten](vereisten.md) staan alle geteste systemen.

## 30 december 2026: oefening van de upgrade vanaf 1.4.4

Voordat 1.5.0 werd gepubliceerd, is de code ondertekend met een tijdelijke sleutel en aangeboden door een eigen releaseserver.
Eerst werd de gepubliceerde 1.4.4 geïnstalleerd, in containers.

**Vanuit de console van 1.4.4**, met UFW dicht in beide richtingen:

| Systeem | Nieuwe versie actief na | Mislukte proxyverzoeken |
| --- | --- | --- |
| Debian 12 | 2 min 38 s | 0 van 234 |
| Debian 13 | 2 min 3 s | 0 van 185 |
| Ubuntu 24.04 | 2 min 40 s | 0 van 244 |

De regels, de proxyconfiguratie, de bestandsrechten en de firewall bleven gelijk. Een regel met een spatie, `^intern portal$`, bleef in de lijst staan met een waarschuwing.
Er werden meerdere systemen tegelijk op één computer getest, dus de tijden zeggen weinig over een server.

**Met de installer** op dezelfde systemen, met de code van vóór de laatste verbeteringen: 1.4.4 installeren, bijwerken, terug naar 1.4.4, opnieuw bijwerken, verwijderen met behoud van gegevens, over die gegevens heen installeren, en alles verwijderen.
Elke stap slaagde en de regels waren steeds gelijk. Ubuntu 22.04 en 26.04 slaagden met dezelfde stappen vanaf 1.5.0-dev.5, omdat 1.4.4 daar niet geïnstalleerd kan worden.

**Een HA-paar zonder fencing** ging van 1.4.4 naar deze versie, eerst B en dan A, terwijl een client steeds verzoeken stuurde via het virtuele IP:

| Systeem | Mislukte verzoeken tijdens beide upgrades |
| --- | --- |
| Debian 13 | 0 van 512 |
| Ubuntu 24.04 | 0 van 673 |

De nodes hadden een paar minuten verschillende versies en de proxy bleef werken. Toen A daarna zijn stroom verloor, bediende B de clients na 3 seconden.

**Beveiligde HA** is met deze code vanaf het begin ingericht op Debian 12 en Ubuntu 26.04. Toen A zijn stroom verloor, bediende B de clients na 9 seconden.
Toen B daarna zijn netwerk verloor, deed A dat na 15 seconden. Beide keren was het cluster binnen 40 seconden weer volledig beschermd.

**Veel wijzigingen tegelijk:** drie beheerders en twee scripts wijzigden regels op een nieuwe installatie, terwijl een client de proxy gebruikte. Eerst startte
Tinyproxy voor elke wachtende wijziging opnieuw, tot systemd weigerde om hem te starten: 480 van de 982 verzoeken kregen geen antwoord. Nu geldt één herstart voor
alle wijzigingen die wachten. Bij dezelfde belasting kregen 24 van de 989 verzoeken geen antwoord, en ging er geen regel verloren.

## 30 december 2026: een dag met haperingen op beveiligde HA

De machine onder Proxmox liep minstens acht keer vast, soms minutenlang. Niemand zat aan het cluster, dat een build van 1.5.0-dev.5 draaide.
De logs laten zien wat het deed:

| Tijd (UTC) | Wat er gebeurde |
| --- | --- |
| 02:24 | Het virtuele IP verhuisde van A naar B |
| 03:43 | Terug naar A. De verhuizing duurde 3 seconden |
| 04:32 tot 04:41 | A liep vast en Pacemaker startte daar opnieuw. A hield het virtuele IP |
| 06:21 | Van A naar B |
| 10:24 tot 10:33 | A liep weer vast. B hield het virtuele IP |
| 12:36 | Van B naar A, nadat de controles op B mislukten |
| 14:57 | B antwoordde niet meer. A zette hem uit en had het virtuele IP na 21 seconden weer |

Uit de logs van beide nodes blijkt dat de ene node steeds stopte voordat de andere startte, 1 of 2 seconden later. Na de laatste storing draaide A alleen met de
witness, en was nog steeds beschermd. Toen B drie uur later weer werd gestart, was het cluster binnen een minuut compleet. Niemand heeft gemeten hoelang clients geen proxy hadden.

Drie uur later zijn beide nodes bijgewerkt naar de code van 1.5.0, zonder de verbetering van de sessiecookie. Dat duurde 7 minuten op A en 6 minuten op B. Tijdens de upgrade van B zaten clients 2 seconden zonder proxy.
Tijdens die van A liep alles op de hypervisor opnieuw vast, en duurde de onderbreking 25 seconden.

Die avond zijn beide nodes bijgewerkt naar de definitieve code van 1.5.0, weer in ongeveer 7 minuten per node. Eén van de 3128 verzoeken via het virtuele IP kreeg geen antwoord.

Om 04:41 waarschuwde de console op A 22 seconden lang dat beide nodes misschien het virtuele IP hadden. Dat was niet zo: Pacemaker was net opnieuw gestart en
wist nog niet dat A het had. De waarschuwing blijft, omdat de console het verschil op dat moment niet kan zien. De handleiding
[legt nu uit wat je doet](beveiligde-ha.md#mogelijk-hebben-beide-nodes-het-virtuele-ip).

## 29 december 2026: de console met een schermlezer

Een script bediende de console met het toetsenbord op Windows en legde alles vast wat de schermlezer NVDA 2026.3 uitsprak. Het logde in, voegde regels toe,
controleerde ze, zette ze uit, wijzigde en verwijderde ze, en liep door de instellingen, de proxyconfiguratie en de filterlijsten.

| Wat er misging in 1.5.0-dev.5 | Nu |
| --- | --- |
| "Regel opgeslagen" en andere meldingen werden niet voorgelezen | Voorgelezen zodra het venster dicht is |
| Tijdens het typen van een nieuwe regel klonken de uitleg en de uitslag na elke letter opnieuw | De uitslag klinkt één keer, na het typen |
| Enter bij een regel die niet klopt gaf geen reactie | Zegt wat er mis is |
| De uitslag van **Adres controleren** klonk drie keer | Eén keer |
| De knoppen bij elke regel heetten alleen "Bewerk" of "Verwijder" | Ze noemen de regel |
| Na het uitzetten of verwijderen van een regel begon het toetsenbord weer bovenaan de pagina | Het blijft bij dezelfde regel, of gaat naar de volgende |

Een browsertest controleert dit nu bij elke wijziging. De proef gebruikte de Engelse console en vervangt niet de ervaring van iemand die elke dag een
schermlezer gebruikt.

## 29 december 2026: een overbelast cluster en nieuwe functies

**De hypervisor reageerde niet meer**, meerdere keren op 28 en 29 december. Elke virtuele machine stond op 100% processorgebruik zonder iets te
doen, omdat de machine onder Proxmox overbelast was. Zo bleek zonder geplande test hoe beveiligde HA zich gedraagt:

| Moment | Wat er gebeurde | Clients zonder proxy |
| --- | --- | --- |
| 28 december | Node A antwoordde niet meer. Het cluster zette hem uit en node B bediende de clients 13 uur lang. Na een start met de hand had A binnen 7 seconden de regels van B, en ging het virtuele IP terug naar A | Niet gemeten |
| 29 december, ochtend | Het virtuele IP verhuisde van A naar B | Niet gemeten |
| 29 december, middag | A werd uitgezet. Daarna stond ook B even stil, en hield het cluster het virtuele IP 10 minuten bij B weg | 9,5 minuut |

**Verbeterd:** de laatste overgebleven node krijgt het virtuele IP nu na 1 minuut terug. Met A uit en Tinyproxy op B 14 seconden bevroren zaten
clients 65 seconden zonder proxy.

**Een upgrade in die toestand** stopte na een half uur, omdat 4 van de 1.037 controles van de installer te lang duurden. De vorige versie bleef
draaien, en [het beschreven herstel](beveiligde-ha.md#na-een-onderbroken-upgrade) duurde 2 seconden. **Verbeterd:** de installer probeert
mislukte controles nog één keer, en bouwt en controleert een release voordat hij onderhoud reserveert.

**De tweede poging** werkte beide nodes bij naar een build van 1.5.0-dev.5, terwijl de hypervisor tijdens de upgrade van A opnieuw vastliep:

| Onderdeel | Resultaat |
| --- | --- |
| Node A, tijdens het vastlopen | Klaar in 21 minuten. Een client die steeds verzoeken via het virtuele IP stuurde, had drie keer ongeveer een minuut geen proxy, en vaker 2 tot 10 seconden |
| Node B, op een rustige hypervisor | Klaar in 6 minuten. Er mislukte hooguit één verzoek, ook toen het virtuele IP terugging naar A |
| Daarna | Beide nodes draaiden de nieuwe versie, het cluster was beschermd en er was geen service mislukt |

**Een derde upgrade**, met de verbeteringen en op een rustige hypervisor, duurde 6 minuten per node. Een node was ongeveer 20 seconden buiten
dienst in plaats van al die tijd, en 2 van de 3.008 verzoeken mislukten: één bij elke overname.

| Ook gecontroleerd op dit paar | Resultaat |
| --- | --- |
| Met een script een regel toevoegen, uitzetten en tijden geven | Binnen 3 seconden in gebruik via het virtuele IP. De regel opende 4 seconden na de minuut en sloot 2 seconden erna. Node B volgde binnen 20 seconden |
| Tinyproxy laten crashen op de actieve node, drie keer | Hij startte vanzelf weer. Clients misten de proxy 2 tot 3 seconden, en het virtuele IP bleef waar het was |

**Bijwerken terwijl de regels veranderen**, op Debian 13 en Ubuntu 26.04 in containers. Een script voegde elke 2 seconden een regel toe:

| Gecontroleerd | Debian 13 | Ubuntu 26.04 |
| --- | --- | --- |
| Duur van de upgrade | 131 s | 128 s |
| Bewaarde wijzigingen | 37 van 39 | 35 van 37 |
| Bewaarde regels die er daarna nog stonden | Alle | Alle |

De geweigerde wijzigingen vielen in de laatste 20 seconden, waarin de installer bestandsrechten zet en de console zelf herstart. Een upgrade zonder
wijzigingen onderbrak de proxy voor hooguit één verzoek; de andere geweigerde verzoeken vielen precies samen met een regelwijziging.

**Tinyproxy kan crashen als hij de regels herlaadt.** Een script wijzigde de regels en liet de echte Tinyproxy ze herladen terwijl clients
verzoeken stuurden:

| Regels | Clients tegelijk | Crashes op Debian 13 (1.11.2) | Crashes op Ubuntu 26.04 (1.11.3) |
| --- | --- | --- | --- |
| 20 | 4 | 0 van 283 keer herladen | 0 van 283 keer herladen |
| 500 | 4 | 4 van 237 | 2 van 248 |
| 5.000 | 4 | 1 van 98 | 0 van 99 |
| 20 | 60 | 2 van 53 | 1 van 54 |
| 5.000 | 60 | 26 van 33 | 25 van 33 |

**Verbeterd:** ProxyPermit herlaadt niet meer; [bij een regelwijziging herstart de proxy](beheer.md#open-verbindingen-bij-een-regelwijziging).
Tinyproxy start na een crash ook vanzelf weer: hij werkte binnen 1,5 seconde. Een herstart weigert nieuwe verbindingen nu ongeveer
0,08 seconde in plaats van 0,15.

**Eén verkeerde regel kon de proxy stoppen.** Willekeurige wijzigingen, en daarna elke regel op een geïnstalleerde server, lieten zien dat ProxyPermit
regels accepteerde die Tinyproxy anders leest:

| Regel | Wat Tinyproxy deed | Nu |
| --- | --- | --- |
| `(?i)abc[.]example`, `[[:foo:]]` of `zz\ y` | Hij startte niet, dus clients hadden geen proxy tot de regel weg was | Geweigerd, met de reden |
| `^intern portal$` | Hij gebruikte alleen `^intern`, en paste dus op elke naam die zo begint | Geweigerd, met de reden |
| Een regel met beschrijving van meer dan 510 bytes | Hij las het einde van de regel als een andere regel | Geweigerd, met de reden |

**Van 1.4.4 met zo'n regel** in de lijst, op Debian 13. In 1.4.4 opende `^intern portal$` ook `internet.example`. De upgrade duurde
125 seconden en liet elke regel zoals hij was. Daarna konden er andere regels bij, en na het verwijderen van deze regel was `internet.example`
weer dicht. De lijst toont nu een waarschuwing bij zo'n regel.

**Verkeerde invoer op elk adres van de console**, op Debian 13 en Ubuntu 26.04: duizenden verzoeken met een verkeerd type, heel lange tekst of
beschadigde tekens, ook met het juiste wachtwoord. Twee adressen gaven een algemene fout, zonder iets op te slaan. **Verbeterd:** elk adres
weigert zulke invoer nu met een reden.

**Toegankelijkheid:** axe-core 4.14 controleerde elke pagina en elk venster op WCAG 2.2 niveau AA, in beide thema's, op een groot scherm en op het formaat
van een telefoon. Grijze tekst in het lichte thema had een contrast van 3,4 tot 4,3 in plaats van 4,5, en het overzicht had geen hoofdgebied.
**Verbeterd**, en onderdeel van de automatische tests. Zo'n controle vindt niet alles, dus daarna volgde [een schermlezer](#29-december-2026-de-console-met-een-schermlezer).

**Schrijfwijze van de proxyconfiguratie:** 2.609 regels gingen naar de echte Tinyproxy 1.11.2 en 1.11.3 en naar de controle van ProxyPermit. De
eerdere controle accepteerde 223 regels waarmee Tinyproxy niet start; de nieuwe geen enkele. Op beide servers werden zes van zulke wijzigingen
geweigerd terwijl de proxy bleef draaien.

**Nieuwe functies** op geïnstalleerde servers met Debian 13 en Ubuntu 26.04 in containers:

| Functie | Resultaat |
| --- | --- |
| Apparaten instellen met een PAC-bestand | Windows (WinHTTP), Chromium en Firefox gebruiken de proxy en de uitzonderingen. 3.000 verzoeken om het bestand duurden 1,9 s |
| Toegang voor scripts | curl 8.18 en Ansible 2.22 voegen regels toe, herhalen dat en verwijderen ze. 1.000 regels duurden 0,3 s, en 30 gelijktijdige wijzigingen werden allemaal bewaard |
| Een regel uit- en aanzetten | Na 0,7 s in gebruik door de proxy |
| Regels met tijden | Gingen 2 tot 5 seconden na de minuut open en dicht, in een andere tijdzone dan de server |
| Weekoverzicht | Eén e-mail, via de timer en op verzoek. 6.000 geweigerde verzoeken werden in 0,9 s geteld |
| Een lijst van 5.000 Squid-regels importeren | In 0,6 s gecontroleerd en in 1 s geïmporteerd. Regels die een adres blokkeren, werden op een allowlist geweigerd |

**Bijwerken vanuit de console** naar de gepubliceerde en ondertekende 1.5.0-dev.4 op een Ubuntu-server: klaar in 585 seconden op de overbelaste hypervisor.

**Bijwerken vanuit de console** van 1.5.0-dev.4 naar de gepubliceerde 1.5.0-dev.5, op Debian 13 en Ubuntu 26.04 in containers, met UFW dicht
behalve voor DNS, HTTP en HTTPS. Zolang de release nog geen handtekening had, weigerde de console hem. Na het ondertekenen duurde het bijwerken
ongeveer twee minuten. Geen van de 419 verzoeken van een client mislukte, en regels, instellingen, bestandsrechten en firewall bleven gelijk.

## 28 december 2026: update naar 1.5.0-dev.3 en nieuwe functies

**Update vanuit de console** van 1.5.0-dev.2 naar de gepubliceerde en ondertekende 1.5.0-dev.3, met UFW dicht behalve voor DNS,
HTTP en HTTPS. Een client bleef de proxy gebruiken:

| Systeem | Duur | Mislukte verzoeken |
| --- | --- | --- |
| Debian 12 | 145 s | 0 van 246 |
| Debian 13 | 114 s | 0 van 200 |
| Ubuntu 24.04 | 149 s | 1 van 253 |

De console toonde de juiste ondertekenaar en weigerde een verkeerd wachtwoord. Beleid, instellingen en firewall bleven gelijk.

**Beveiligd paar op Proxmox:** beide nodes gingen na elkaar naar 1.5.0-dev.3, elk in 5 minuten. Met elke 0,2 seconde een
verzoek mislukten er 2 van 3.886: één per verplaatsing van het virtuele IP, elk ongeveer 2,3 seconden.

**Een lijst met malware en phishing** (HaGeZi Threat Intelligence Feeds Mini, 130.537 domeinen) als blocklist op nieuwe
installaties van Debian 13 en Ubuntu 26.04, met UFW in beide richtingen dicht:

| Gecontroleerd | Resultaat |
| --- | --- |
| Downloaden en activeren | 1 s en 4 s |
| 25 domeinen uit de lijst en 10 subdomeinen ervan, voor elk van drie formaten | Allemaal geweigerd met 403 |
| Toegestane website | 7 ms per verzoek; Tinyproxy gebruikt 440 MB |
| Een lijst met 259.918 domeinen | Geweigerd, de actieve regels bleven staan |

**Dezelfde lijst op het beveiligde paar** (2 GB geheugen en één processor per node, build van 1.5.0-dev.4): na 10 seconden
actief op node A en 13 seconden later op node B. Tinyproxy gebruikte 440 MB; er bleef 700 MB beschikbaar. Via het virtuele IP
werden alle 25 geteste domeinen geweigerd. Daarna verhuisde het adres naar B en terug, terwijl twee sites om de beurt werden
opgevraagd: 3 van de 490 verzoeken mislukten en de geblokkeerde site kwam er nooit door. Een tijdelijke regel eindigde op beide
nodes 13 seconden na de eindtijd.

**Te weinig geheugen op één node:** met 430 tot 480 MB vrij hield node B zijn vorige regels en gaf geheugen als reden, terwijl
node A de lijst gebruikte. Zodra er weer genoeg geheugen was, volgde B binnen 18 seconden.

**Ongebruikte regels** op Debian 13 en Ubuntu 26.04: bij 12.000 bestemmingen en 2.000 regels telden precies de 1.900 regels die
nodig waren als gebruikt. Dat duurde op de achtergrond 15 seconden, en de volgende keer 0,4 seconde. In het bestand stonden geen
namen, en met `LogLevel Warning` werd niets bewaard.

**Tijdelijke regels** op Debian 13 en Ubuntu 26.04: een regel van één minuut opende de website, en 1 tot 4 seconden na de eindtijd
weigerde de proxy die weer. De geschiedenis en het auditlog tonen de verwijdering. Stond er een concept klaar, dan bleef de regel
staan en meldde de console dat; na het verwijderen van het concept was hij binnen een minuut weg.

**Geblokkeerde bestemmingen:** 10.010 geweigerde verzoeken naar 10.004 namen werden in 0,5 seconde uit het journal gelezen.

**Verbeterd:** een mailserver of webhook die verkeerd antwoordt veroorzaakt geen herhaalde e-mails meer, `*.example.com` in een
blocklist blokkeert ook `example.com`, de omschrijving van een regel mag elke tekst bevatten, en node B controleert zelf het
vrije geheugen.

## 28 december 2026: elke functie met een gesloten firewall

Op Debian 13 en Ubuntu 26.04 blokkeerde UFW al vóór de installatie standaard inkomend en uitgaand verkeer. Elke andere server
was echt: een mailserver, een webserver, Keycloak, FreeRADIUS, syslog-ng, OpenSSH, WebDAV en Prometheus. De resultaten waren op
beide systemen gelijk.

| Functie | Met [de beschreven regels](vereisten.md#uitgaande-verbindingen) |
| --- | --- |
| Website via de proxy | Een toegestane site werkt, een andere krijgt 403 |
| E-mail via STARTTLS, en een ondertekende webhook | Aangekomen. Een gestopte proxy werd na 111 s gemeld, het herstel na 124 s |
| Inloggen met een bedrijfsaccount via Keycloak | Systeembeheerder en monitor kregen hun rol; een account zonder rol werd geweigerd |
| RADIUS | Rollen werkten; een verkeerd wachtwoord werd geweigerd |
| Auditlog via TLS | Een mislukte aanmelding kwam na ongeveer 20 s aan, zonder wachtwoorden of sleutels |
| Geplande back-up | Opgeslagen via SFTP en via WebDAV |
| Prometheus | Las de metingen |
| Controle op updates | Vond de nieuwste release |

- **Zonder uitgaande regels** stopte elke functie binnen 20 seconden met een melding, en de proxy en de console bleven draaien.
- **Bijwerken:** zonder uitgaande regels stopte de installer voordat er iets veranderde, en noemde hij de verbindingen die hij nodig
  heeft. Met alleen DNS, HTTP en HTTPS open was de upgrade in 2 minuten klaar.
- **Beveiligde HA:** een volledige installatie op Debian 13 met UFW dicht in beide richtingen slaagde ook. Na stroomuitval bediende B
  de clients na 9,4 s, en na netwerkuitval deed A dat na 14,5 s.

**Grote filterlijsten,** als blokkeerlijst, gemeten met een toegestane website die elke regel doorloopt:

| Lijst | Domeinen die actief werden | Tijd om te activeren | Mediaan per verzoek | Geheugen van Tinyproxy |
| --- | --- | --- | --- | --- |
| Geen | 0 | - | 2 ms | 4 MB |
| 5.000 domeinen | 5.000 | 0,7 s | 2 ms | 23 MB |
| 20.000 domeinen | 20.000 | 2,0 s | 3 tot 4 ms | 82 MB |
| 30.000 domeinen | 30.000 | 2,9 s | 4 tot 5 ms | 122 MB |
| StevenBlack, 86.047 domeinen | 46.942 | 4,1 s | 4 ms | 156 MB |
| 60.000 domeinen, of HaGeZi Light met 101.095 | Geen: boven de grens | - | Ongewijzigd | Ongewijzigd |

**Verbeterd:**

- Een gesloten firewall, een verkeerde naam en een gesloten poort gaven allemaal dezelfde melding. Elk heeft nu een eigen melding.
- Na een mislukte controle op updates herhaalde de console de oude fout nog een minuut.
- De installer toonde alleen de uitvoer van pip als hij de Python-pakketten niet kon downloaden.

## 28 december 2026: beveiligde HA op Debian en Ubuntu

Per systeem kregen twee nodes en een witness in containers bescherming met `cluster_guide`, vanaf een nieuw HA-paar.
Een testserver antwoordde zoals de Proxmox-API en stopte de container van een node echt. Fencing gebruikte dus dezelfde agent, certificaatcontrole en token als bij Proxmox.

| Controle | Debian 12 | Debian 13 | Ubuntu 24.04 | Ubuntu 26.04 |
| --- | --- | --- | --- | --- |
| Pacemaker | 2.1.5 | 3.0.0 | 2.1.6 | 3.0.1 |
| Certificaten, sleutels en een fencingtest in beide richtingen | Geslaagd | Geslaagd | Geslaagd | Geslaagd |
| Activeren, op beide nodes samen | 52 s | 49 s | 52 s | 55 s |
| Stroomuitval van A: B bediende clients na | 9,4 s | 10,9 s | 8,5 s | 9,4 s |
| Netwerkuitval van B: A schakelde B uit en bediende clients na | 14,5 s | 13,5 s | 13,3 s | 14,5 s |
| Weer beveiligd nadat de node terug was | Geslaagd | Geslaagd | Geslaagd | Geslaagd |

**Dagelijks gebruik**, met ongeveer elke 0,4 seconde een verzoek aan het gedeelde adres:

| Controle | Debian 13 | Ubuntu 26.04 |
| --- | --- | --- |
| B en daarna A bijwerken: mislukte verzoeken | 0 van 677 | 0 van 670 |
| Het gedeelde adres terug naar A | Geen mislukte verzoeken | Geen mislukte verzoeken |
| Op A teruggaan naar de vorige versie | 0 van 330 | 0 van 320 |
| A uitschakelen, de regels op B beheren en A weer starten | A nam de regels over in 14 s | A nam de regels over in 17 s |

Eén keer mislukte het bijwerken van B op Debian 13, omdat de testcomputer een systeemlimiet had bereikt. B ging vanzelf terug naar de vorige
versie, terwijl A clients bleef bedienen. Met [de herstelstap](beveiligde-ha.md#na-een-onderbroken-upgrade) was het onderhoud daarna klaar.

**Verbeterd:**

- Op Debian 13 en Ubuntu 26.04 weigerde de witness de aanvraag van node A, omdat OpenSSL 3.5 ook de uitslag van zijn eigen controle toont.
- Op dezelfde systemen kon het activeren stoppen met `Activation reply uncertain`. Een fencing-controle van Pacemaker 3 was dan net klaar tussen het lezen en opslaan van de configuratie. ProxyPermit verstuurt de wijziging nu opnieuw, maar alleen als het cluster die zeker heeft geweigerd.
- Met uitgaand verkeer dicht in UFW kon de fencingtest Proxmox niet bereiken, omdat de firewallregel pas bij het activeren kwam. De regel komt er nu vóór de test.
- De installatie vroeg eerst de gegevens van Proxmox en meldde pas daarna dat er een pakket ontbrak. De [handleiding](beveiligde-ha.md#de-installatie-afronden) noemt nu het pakket per systeem.

Alle nodes draaiden op één computer. Dit vervangt geen test op je eigen hypervisor.

## 28 december 2026: fencing voor VMware en fysieke servers

De clusters van de vorige test kregen andere fencing, met de opdrachten uit de handleiding voor
[VMware](beveiligde-ha.md#fencing-op-vmware-vsphere) en [fysieke servers](beveiligde-ha.md#fencing-op-fysieke-servers). De agents
kwamen uit de pakketten van elk systeem. Een klein testprogramma antwoordde als een BMC (IPMI 2.0 met ciphersuite 17) of als vCenter,
en stopte de container van een node echt.

| Controle | BMC: Debian 12 | BMC: Debian 13 | BMC: Ubuntu 24.04 | BMC: Ubuntu 26.04 | vCenter: Debian 13 | vCenter: Ubuntu 24.04 |
| --- | --- | --- | --- | --- | --- | --- |
| De console toont volledige bescherming | Ja | Ja | Ja | Ja | Ja | Ja |
| Plotselinge stop: andere node bediende clients na | 9,5 s | 8,4 s | 8,4 s | 9,5 s | 8,4 s | 9,4 s |
| Netwerkuitval: andere node bediende clients na | 16,6 s | 15,6 s | 15,6 s | 15,6 s | 15,6 s | 15,6 s |

- **Node en fencingapparaat tegelijk weg:** de andere node nam het adres niet over, zoals bedoeld. Hij deed dat binnen 5 seconden nadat de
  BMC terug was. Na [een handmatige bevestiging](beveiligde-ha.md#de-node-met-het-vip-is-uitgevallen-en-geen-node-neemt-over) dat de
  node uit was, duurde het ongeveer een minuut.
- **Fencingapparaat langer weg:** na tien mislukte pogingen wachtte Pacemaker op zijn volgende periodieke controle. Met de nieuwe controle
  om de 2 minuten nam B 114 seconden na de terugkeer van de nagebootste Proxmox-server over. Handmatig opnieuw proberen duurde 10 seconden.
- **Bijwerken met BMC-fencing:** eerst B, dan A, met 0 van 799 mislukte verzoeken op Debian 12 en 0 van 638 op Ubuntu 26.04.

**Verbeterd:**

- Waren een node en zijn fencingapparaat allebei weg, dan toonde de console nog steeds volledige bescherming en ging er geen melding uit.
  Nu staat er dat clients mogelijk geen proxy hebben, en waarom.
- Na een langere storing van het fencingapparaat kon een overname tot 15 minuten wachten. Nieuwe clusters wachten nu hooguit ongeveer 2 minuten.
- ProxyPermit herkende een BMC zonder `pcmk_host_map` niet, terwijl die opzet dat niet nodig heeft.
- Met een gebruikelijke locatieregel voor fencing was een upgrade niet af te ronden. De handleiding raadt die regel nu af.
- Fencing mislukte zonder `ipmitool`, dat de meeste systemen niet met de agent meeleveren. De handleiding noemt het nu.

Dit bewijst niet dat de BMC van jouw server of jouw vCenter zich hetzelfde gedraagt. Test beide richtingen voordat je erop vertrouwt.

## 27 december 2026: versies van Debian en Ubuntu

In een schone container met systemd per systeem draaide de installer van een ontwikkelversie na 1.5.0-dev.2. Elke stap eindigde
met een toegestaan en een geblokkeerd verzoek via Tinyproxy en, als de console was geïnstalleerd, inloggen met het juiste en een verkeerd wachtwoord.

| Systeem | Tinyproxy | Begonnen met | Resultaat |
| --- | --- | --- | --- |
| Debian 12 | 1.11.1 | De gepubliceerde 1.4.4 | Geslaagd |
| Debian 13 | 1.11.2 | De gepubliceerde 1.4.4 | Geslaagd |
| Ubuntu 24.04 | 1.11.1 | De gepubliceerde 1.4.4 | Geslaagd |
| Ubuntu 22.04 | 1.11.0 | 1.5 | Geslaagd na een correctie |
| Ubuntu 26.04 | 1.11.3 | 1.5 | Geslaagd na een correctie |

De stappen waren: installeren, een regel toevoegen, bijwerken, nog een regel toevoegen, teruggaan, opnieuw bijwerken,
verwijderen met behoud van de gegevens, daar overheen installeren, alles verwijderen en opnieuw schoon installeren. De
proxy-instellingen bleven bij het bijwerken gelijk, en teruggaan zette de eerdere regels terug. Ubuntu 22.04 en 26.04 gingen terug naar dezelfde versie, omdat 1.4.4 daar niet te installeren is.

**Verbeterd:** een nieuwe installatie stopte op twee systemen, ook met 1.4.4.

- Tinyproxy 1.11.0 op Ubuntu 22.04 kent de optie `FilterType` niet. De service wacht ook op een PID-bestand. De installer schrijft daar nu `FilterExtended` en `PidFile`.
- Het commando `test` van Ubuntu 26.04 kijkt niet naar toegangslijsten (ACL's). Een controle zag een leesbaar bestand daardoor als onleesbaar. De installer opent het bestand nu.

Op Debian 13 met Tinyproxy 1.11.2 en filter-reload ingeschakeld bleef een open verbinding bij drie regelwijzigingen bestaan, en elke regel werkte direct.

### HA op elk systeem

Per systeem zette de installer een nieuw paar nodes op in containers, met UFW aan. Daarna koppelde de console B aan A.

| Controle | Debian 12 | Debian 13 | Ubuntu 24.04 | Ubuntu 26.04 |
| --- | --- | --- | --- | --- |
| B koppelen met een code; een regel van A werkt op beide nodes | Geslaagd | Geslaagd | Geslaagd | Geslaagd |
| Andere netwerken bereiken de proxy en de synchronisatiepoort niet; B weigert eigen wijzigingen | Geslaagd | Geslaagd | Geslaagd | Geslaagd |
| Mislukte verzoeken aan het gedeelde adres tijdens het bijwerken van B en daarna A, ongeveer twee per seconde | 1 van 700 | 0 van 593 | 1 van 719 | 0 van 577 |
| Tijd tot B clients bediende nadat A was uitgevallen | 3,2 s | 3,2 s | 3,2 s | 3,2 s |
| A komt terug en neemt het adres weer over | Geslaagd | Geslaagd | Geslaagd | Geslaagd |

**Verbeterd:**

- Op Debian 12 stopte de installer: Keepalived 2.2.7 beëindigt zijn eigen configuratiecontrole met een signaal, ook als de configuratie klopt.
- De installer opende poort 8443 op A niet voor B. Met UFW aan mislukte het koppelen daardoor.
- UFW 0.36.1 op Ubuntu 22.04 kan VRRP niet toestaan. De installer meldt dat nu voordat hij de configuratie wijzigt. Op dit systeem werkt alleen een zelfstandige server.

### Ubuntu 26.04 met AppArmor

Containers op een computer zonder AppArmor laten niet zien wat deze beveiliging tegenhoudt. Een virtuele machine met de officiële
image van Ubuntu 26.04 wel: AppArmor weigerde Tinyproxy toegang tot het filter, waardoor de proxy direct na de start stopte. De
installer staat de bestanden in `/etc/tinyproxy` nu toe. Ook controleert hij of Tinyproxy antwoord geeft, en zet hij anders
de vorige toestand terug. Na deze correctie slaagden installeren, bijwerken, teruggaan, verwijderen en herstellen op de virtuele machine.

Herstellen vanuit de back-up van een verwijdering stopte eerst, omdat een map niet meer bestond. Ook dat is verbeterd; 1.4.4 heeft deze fout ook.
Op Debian 13 en Ubuntu 26.04 weigerde systemd daarna de console te starten na een aantal korte taken (`start-limit-hit`). De installer haalt die limiet nu weg
voor de twee journals van ProxyPermit; drie keer achter elkaar verwijderen en herstellen slaagde.

De containers delen de Linux-kernel van één computer, en beide nodes van een paar draaiden op die computer. Beveiligde HA is
[apart getest](#28-december-2026-beveiligde-ha-op-debian-en-ubuntu).

## 27 december 2026: bijwerken naar 1.5.0-dev.2

Deze versie heeft de nieuwe instellingen met aanbevolen stappen. Zij is vóór de publicatie met de
installer over 1.5.0-dev.1 heen gezet.

| Controle | Resultaat |
| --- | --- |
| Een zelfstandige Ubuntu 24.04-server bijwerken | Instellingen, regels en accounts ongewijzigd; geen fouten of herstarts in de twee dagen erna |
| De SSH-verbinding verliezen tijdens dat bijwerken | Het bijwerken liep vanzelf door tot het einde |
| A en daarna B van het beveiligde Proxmox-paar bijwerken | Ongeveer 5 minuten per node; beide nodes gezond, met dezelfde regels |
| Tijdens het bijwerken twee keer per seconde verbinden met het gedeelde adres | 2 van de 1.184 pogingen mislukten, in de 3 seconden waarin het adres van B naar A verhuisde |
| De instellingen in de browser, met een vijf keer vertraagde processor | Geslaagd, nadat was opgelost dat bij het laden even alle groepen zichtbaar waren |

De nieuwe instellingen zijn met automatische browsertests gecontroleerd op een testinstallatie, niet op deze servers.

Na de publicatie ging de zelfstandige server terug naar 1.5.0-dev.1 en is hij vanuit de console bijgewerkt:

| Controle | Resultaat |
| --- | --- |
| Het archief op GitHub vergelijken met de tag `v1.5.0-dev.2` | Alle 453 bestanden zijn identiek |
| Bijwerken voordat de release was ondertekend | Aangeboden als nieuwe versie, maar geweigerd omdat de handtekening ontbrak |
| Het bijwerken bevestigen met een verkeerd wachtwoord | Geweigerd; er is niets gewijzigd |
| Bijwerken na het ondertekenen | Handtekening gecontroleerd en in iets minder dan 5 minuten geïnstalleerd; de console was enkele seconden weg |
| Proxyconfiguratie, filterregels en serverinstellingen erna | Ongewijzigd; geen fouten in de logs |

## 25 december 2026: de gepubliceerde 1.4.4 en oude versies

Getest op een server met Ubuntu 24.04 en HTTPS die al 24 keer was bijgewerkt.

| Controle | Resultaat |
| --- | --- |
| Het archief op GitHub vergelijken met de tag `v1.4.4` | Alle 367 bestanden zijn gelijk |
| In de console bijwerken van de gepubliceerde 1.4.4-dev.1 naar 1.4.4 | Gevonden op GitHub, handtekening gecontroleerd en in 3 minuten geïnstalleerd; de console was enkele seconden weg |
| Die update bevestigen met een verkeerd wachtwoord | Geweigerd; er veranderde niets |
| Bijwerken naar een ontwikkelversie van 1.5 die oude versies opruimt | 5 van de 26 versies over, van 1,9 GB naar 441 MB; alle back-ups staan er nog |
| Teruggaan naar een versie die is opgeruimd | Geweigerd met uitleg; er veranderde niets |
| Instellingen, regels en accounts na elke stap | Ongewijzigd |

Dezelfde versie is geïnstalleerd op beide nodes van het beveiligde Proxmox-paar:

| Controle | Resultaat |
| --- | --- |
| Oude versies opruimen op beide nodes | Op elk 5 versies over; teruggaan naar de vorige versie blijft mogelijk |
| Verzoeken via het gedeelde adres terwijl A, die het adres had, werd bijgewerkt | 2 van de 1.707 mislukten; 3 seconden onderbreking toen het adres naar B verhuisde |
| Synchronisatie op B terwijl de regels voor een upgrade vergrendeld zijn | Meldde eerst elke halve minuut een fout; na de correctie wacht de synchronisatie zonder foutmelding |

## 25 december 2026: filterlijsten, back-ups en andere functies van 1.5 op een server

Getest met ontwikkelversies van 1.5 op een wegwerpserver met Ubuntu 24.04, HTTPS en
Tinyproxy 1.11.3. De timers van de installatie deden het werk.

| Controle | Resultaat |
| --- | --- |
| Een openbare lijst met 6.538 domeinen (AdAway) | Wachtte op beoordeling; in 1,3 seconde geaccepteerd en opgeslagen als 4.265 regels |
| Een domein van die lijst uitsluiten | Het domein en een naam eronder waren toegestaan; de andere regels bleven |
| Auditlog naar een logserver die een tijd stilstond | Alle wachtende regels kwamen daarna aan; geen enkele ging verloren of kwam dubbel |
| Bezoekers van `http://` | Doorgestuurd naar het beveiligde adres, ook na een herstart; een bezette poort werd gemeld |
| Auditlog 60 of 90 dagen en verkeerslog 3 dagen bewaren | Alleen toegepast op de logs van ProxyPermit; een regel van 45 dagen oud bleef |
| Beschadigd instellingenbestand | Het opruimen stopt, zodat er niets te vroeg verdwijnt |
| Terugdraaien naar 1.4.4 en opnieuw bijwerken | Geen achtergebleven diensten van 1.5; de instellingen kwamen terug na het bijwerken |

| Automatische back-up naar | Resultaat |
| --- | --- |
| OpenSSH op Ubuntu 24.04, met een sleutel die alleen bestanden mag overzetten | Volledig bestand, privérechten, te openen met de wachtwoordzin |
| Nextcloud 35.0.4 via HTTPS, met een app-wachtwoord | Volledig bestand, te openen met de wachtwoordzin |
| Ontbrekende of verkeerde sleutel, andere serversleutel, verkeerd wachtwoord, geen map, geen schrijfrechten, gesloten poort, onbekend certificaat | Elk geweigerd met een eigen uitleg |

Deze rondes vonden fouten die in de versies erna zijn opgelost: het auditlog negeerde een
langere bewaartermijn, en een mislukte SFTP-verbinding toonde niet de echte reden.

## 25 december 2026: 1.5 op een beveiligd HA-paar

Getest met ontwikkelversies van 1.5 op het Proxmox-lab: twee nodes met fencing en een
witness. Beide nodes draaiden aan het begin 1.4.4.

| Controle | Resultaat |
| --- | --- |
| A bijwerken, daarna B | Ongeveer 5 minuten per node; regels bleven synchroniseren terwijl A 1.5 had en B nog 1.4.4 |
| Accounts synchroniseren, alleen op B aangezet | B meldde dat A zijn accounts nog niet deelt |
| Accounts synchroniseren, op beide nodes aangezet | Accounts van A stonden binnen een minuut op B; een account van B met dezelfde naam bleef zoals het was |
| Een rol wijzigen of een account verwijderen op A | B volgde; het verwijderde account kon daar niet meer inloggen |
| Op B inloggen met een account van A terwijl A uit stond | Geslaagd |
| Een filterlijst met 4.265 regels accepteren op A | Hetzelfde filterbestand op B; lijsten beheer je alleen op A |
| Meetwaarden en het auditlog naar een logserver, op beide nodes | Geslaagd; zonder het token antwoordt `/metrics` met 404 |
| A uitschakelen terwijl die het VIP heeft | A werd afgesloten met fencing, en B bediende clients na 11,6 seconden |

## 25 december 2026: beveiligde HA instellen met cluster_guide

Een ontwikkelversie van 1.5 richtte de beveiliging in op twee Proxmox-nodes met gewone HA en een server zonder
witnessdienst. Elke stap gebruikte `cluster_guide`; de tekstblokken zijn van de ene server naar de volgende geplakt.

| Controle | Resultaat |
| --- | --- |
| Certificaten en sleutels via de witness, A en B | Geslaagd; de witnessdienst werd onderweg geïnstalleerd |
| Token van Proxmox, en een fencingtest in beide richtingen | Geslaagd; zonder de getypte naam van de node werd niets uitgeschakeld |
| Activeren beginnen op de node met het gedeelde adres | Vroeg om het blok van de andere node; er veranderde niets |
| Activeren | De proxy was 59 seconden onbereikbaar |
| A daarna uitschakelen | A werd afgesloten met fencing, en B bediende clients na 10,6 seconden |

De eerste poging liet zien dat een node vlak na een herstart weigert verder te gaan, omdat de klok dan nog
niet gelijkloopt. Het commando wacht daar nu op.

## 25 december 2026: het auditlog op een centrale logserver

Getest met een ontwikkelversie van 1.5. Python op Ubuntu stuurde telkens 1.000 regels naar servers in containers.

| Server en verbinding | Resultaat |
| --- | --- |
| rsyslog 8.2312, TLS met lengte en met nieuwe regels | Alle regels kwamen aan, met gebeurtenis, ernst, gebruikersnaam en `id` |
| syslog-ng 4.13, TLS met lengte (`syslog`) en met nieuwe regels (`network`) | Alle regels kwamen aan |
| syslog-ng 4.13 via TCP, en beide servers via UDP (3 regels) | Alle regels kwamen aan |
| TCP naar een poort die TLS verwacht | Geweigerd met een duidelijke melding; niets telt als verstuurd |
| Server gestopt | Gemeld als niet bereikbaar |

Bij syslog-ng toont `HOST` het adres van de afzender, tenzij `keep-hostname(yes)` aan staat; het veld `node` in de regel bevat
de naam. Splunk en Microsoft Sentinel zijn niet getest.

Op 27 december 2026 is een ontwikkelversie na 1.5.0-dev.2 getest met Graylog 7.2.3 in een container:

| Verbinding | Resultaat |
| --- | --- |
| TLS en TCP, allebei met lengte en met nieuwe regels (telkens 1.000 regels), en UDP (50 regels) | Alle regels kwamen aan met dezelfde inhoud, ook met bijzondere tekens in de gebruikersnaam |
| Zoeken op veld met de [pipeline rule](logging.md#zoeken-op-veld-in-graylog) | Elk veld had de waarde die was verstuurd |
| TCP naar de TLS-poort, en een certificaat dat niet wordt vertrouwd | Geweigerd met een duidelijke melding |
| TLS naar een poort zonder TLS | Stopte na 10 seconden. De melding was dat de server niet bereikbaar was; nu staat er dat je de poort en het protocol moet controleren |

## 25 december 2026: het releasearchief van 1.4.4 op een zelfstandige server

Een wegwerpserver met Ubuntu 24.04 draaide het gepubliceerde archief van 1.4.3 en een lokaal
gebouwd archief van 1.4.4, met HTTPS en een allowlist. Elke stap eindigde met een aanmelding
in de console en een toegestaan en een geblokkeerd verzoek via Tinyproxy.

| Stap | Resultaat |
| --- | --- |
| Schone installatie van 1.4.3 met drie regels | Geslaagd |
| Bijwerken naar 1.4.4 | Regels en Tinyproxy-configuratie ongewijzigd; adrescontrole, twee regels tegelijk verwijderen en dat ongedaan maken werkten |
| Terugdraaien naar 1.4.3 | Geslaagd; dezelfde configuratie en regels |
| Verwijderen met `--purge` na het terugdraaien | Geen mislukte of achtergebleven diensten; SSH en de firewallregel daarvoor bleven |
| Schone installatie van 1.4.4 | Geslaagd, met de nieuwe functies |
| Verwijderen en direct opnieuw installeren | Geslaagd |
| Een instelling in de console wijzigen en daarna dezelfde versie opnieuw installeren | Geslaagd; de instelling blijft in gebruik |
| Verwijderen zonder `--purge` en daarna installeren over de bewaarde gegevens | Dezelfde accounts, regels, instellingen en hetzelfde certificaat; het certificaat wordt weer vernieuwd |
| Acht regelwijzigingen binnen een seconde | Eén herstart; de proxy bleef draaien |
| Acht regelwijzigingen, elke 0,8 seconde één | Acht herstarts; de proxy bleef draaien |

Deze rondes vonden zes fouten die deze release oplost. Na snelle regelwijzigingen
weigerde systemd om Tinyproxy opnieuw te starten (`start-limit-hit`), waardoor de proxy
gestopt bleef; 1.4.3 heeft deze fout ook. Een nieuwe installatie direct na het verwijderen
meldde dat de consolepoort in gebruik was. Verwijderen na het terugdraaien liet twee
dienstbestanden achter. De dagelijkse certificaatcontrole mislukte als die tijdens een
installatie startte. Installeren over bewaarde gegevens stopte en zette de vernieuwing van
het certificaat niet terug. De controles tijdens het bijwerken lazen de instellingen van de
server, zodat ze na een wijziging in de console het bijwerken tegenhielden.

Het geteste archief heeft de SHA-256-controlesom hieronder. Daarna is
alleen dit verslag gewijzigd.

```text
fe978af864d7c5d9cad5f1ea434ae0fefea1bad90b9a3ba6a7688df773654849
```

## 25 december 2026: regelwijzigingen op een beveiligd HA-paar

Elke regelwijziging herstart Tinyproxy, wat minder dan een halve seconde duurt. Op het Proxmox-labpaar is Tinyproxy op
de node met het gedeelde adres telkens 1,3 seconden na de vorige herstart opnieuw herstart. Echte
wijzigingen volgen elkaar veel langzamer op.

| Controle | Resultaat |
| --- | --- |
| Vóór de correctie | Het adres verhuisde vóór de 10e herstart naar de andere node, en deze node kon 10 minuten niet overnemen |
| Na de correctie in deze release | Het adres bleef staan bij alle 150 herstarts |
| Tinyproxy stopt en komt niet terug | De node gaf het adres na 3,8 seconden vrij; clients konden na 8,6 seconden verder op de andere node |
| Een beveiligde node bijwerken die de eerdere gezondheidscontroles nog heeft | Beide controles vervangen |

## 24 december 2026: de console op telefoons en tablets

Een automatische test opent de console op vijf nagebootste toestellen: iPhone SE, iPhone 13 en iPad met
WebKit, de techniek achter Safari, en een Pixel 5 rechtop en gekanteld met Chromium. De test gebruikt
Engels en Nederlands, en het lichte en donkere thema.

| Controle | Resultaat |
| --- | --- |
| Pagina's en vensters passen op het scherm, ook met brede letters | Geslaagd |
| Knoppen en links zijn minstens 24 pixels hoog en breed | Geslaagd |
| Safari zoomt niet in als je een veld kiest | Geslaagd: de tekst is minstens 16 pixels |
| Menu, regelvensters, geschiedenis en live logs openen met een tik | Geslaagd |
| Een regel verplaatsen met een vinger en met de pijltjestoetsen | Geslaagd |

De eerste ronde vond dat de knop **Sluiten** in Safari buiten het logvenster viel, en dat je regels niet
met het toetsenbord kon verplaatsen. Deze release lost beide op. Echt slepen is alleen op Android
nagebootst: WebKit biedt daar in een test geen manier voor, dus daar stuurt de test de signalen die een
vinger veroorzaakt.

## 24 december 2026: meetwaarden met Prometheus

Getest met een ontwikkelversie van 1.5, Tinyproxy 1.11.3 en Prometheus 3.17.0 via HTTPS met
een eigen certificaat.

| Controle | Resultaat |
| --- | --- |
| `promtool check metrics` | Geen opmerkingen |
| Drie toegestane en drie geblokkeerde verzoeken | Drie geblokkeerde verzoeken geteld; het aantal verzoeken nam toe |
| Tinyproxy gestopt | `proxypermit_check_ok{check="proxy"}` werd 0; de andere meetwaarden liepen door |
| Een ander token op de monitoringserver | Geweigerd; `up` werd 0 |

De [proef op een HA-paar](#25-december-2026-15-op-een-beveiligd-ha-paar) omvatte ook deze meetwaarden.

## 24 december 2026: bedrijfslogin met Keycloak en RADIUS met FreeRADIUS

Getest met ontwikkelversies van 1.5 en echte servers in containers: Keycloak 26.8.4 en
twee FreeRADIUS 3.2.11-servers.

| Controle met Keycloak | Resultaat |
| --- | --- |
| Onbekende realm of verkeerd clientgeheim | Geweigerd met uitleg |
| Gebruikers met de beheerdersrol, de monitorrol en zonder rol | Juiste rol; geen toegang zonder rol |
| Een gevoelige wijziging bevestigen | Keycloak vroeg om opnieuw in te loggen, daarna is de wijziging opgeslagen |
| Provider stapt over op een andere sleutel (ES256) | Aanmelden bleef werken |
| Rol verwijderd in Keycloak | Geen toegang bij de volgende aanmelding |

| Controle met FreeRADIUS | Resultaat |
| --- | --- |
| Test in de console met een goed en een fout wachtwoord | Geaccepteerd met de rol; geweigerd |
| Gedeeld geheim van de andere server | Geen antwoord, met uitleg; de reserveserver accepteerde |
| Rol in `Filter-Id` en in `Class` | Bij beide de juiste rol |
| Gebruiker zonder passende waarde of zonder het attribuut | Geen toegang |
| Wachtwoord met accenten en spaties, en een naam met een domein | Geaccepteerd |
| Eerste server gestopt | De reserveserver nam het binnen dezelfde aanmelding over |
| Beide servers gestopt | RADIUS-gebruikers kregen uitleg; de lokale beheerder logde in |
| Een wijziging bevestigen met een fout en een goed RADIUS-wachtwoord | Geweigerd; opgeslagen |

Geen wachtwoord, clientgeheim of gedeeld geheim verscheen in het auditlog. Microsoft Entra
ID, Microsoft NPS en goedkeuring op een telefoon zijn niet getest. Een automatische test
dekt een antwoord dat pas na enkele seconden komt.

## 24 december 2026: instellingen en adrescontrole op een zelfstandige server

Getest via de console van een zelfstandige Ubuntu-server met twee webworkers en een
tijdelijke beheerder, op niet-uitgebrachte builds van 1.4.4-dev.2.

| Controle | Resultaat |
| --- | --- |
| Updateserver: een repository die niet bestaat | Geweigerd; niets opgeslagen |
| Updateserver: een openbare Forgejo-repository | Opgeslagen in een bestand dat alleen het serviceaccount kan lezen; de installatietaak leest hetzelfde adres |
| Back-up zonder filterregels | De bestandsnaam eindigt op `-partial`; de instellingen terugzetten laat de regels ongemoeid |
| Een verkeerd wachtwoord of een waarde buiten het bereik | Geweigerd; niets opgeslagen |
| Drie mislukte pogingen en een blokkering van 10 seconden | De derde poging werd meteen geblokkeerd; na 11 seconden kon het opnieuw |
| Nieuw privacycontact | Zichtbaar in 12 van de 12 verzoeken, verdeeld over de workers |
| **Adres controleren** voor drie toegestane en twee geblokkeerde namen | Vijf van de vijf keer hetzelfde antwoord als een verzoek via Tinyproxy |

Ook echte releasebronnen op GitHub, Gitea en Forgejo zijn gelezen. GitLab heeft een andere
interface en wordt geweigerd.

## 24 december 2026: Pacemaker stopt terwijl een node het VIP heeft

Op 23 december pauzeerde de hypervisor van het lab node B (8107) bijna een minuut.
Pacemaker stopte met een fatale fout en bleef uit, terwijl Keepalived het VIP vasthield op
een node zonder quorum. Toen A startte, nam die niet over. Het VIP stond dus nooit op twee
nodes, maar het cluster moest met de hand worden hersteld.

Na de [correctie](beveiligde-ha.md#pacemaker-is-gestopt-na-een-storing) is dezelfde
fout expres veroorzaakt: A stond uit, B had het VIP, en de Pacemaker-controller op B
stopte met dezelfde fatale foutcode.

| Moment | Waarneming op B |
| --- | --- |
| 1 seconde | Pacemaker is gestopt; de vrijgaveservice start |
| 2 seconden | Keepalived is gestopt en het VIP is weg |
| 32 seconden | Pacemaker is weer actief. Zonder quorum start het VIP niet |
| A weer aangezet | Beide nodes online, VIP op A, zonder handmatige stappen |

Dezelfde fout op A terwijl B draaide: B kreeg na 4 seconden van de hypervisor bevestigd dat
A uit stond en had na 6 seconden het VIP.

Crashte alleen een onderdeel van Pacemaker, dan startte Pacemaker dat zelf opnieuw en deed
de vrijgaveservice niets. In één variant, met een attribuutdaemon die bleef falen, bleef
Pacemaker proberen te stoppen en bleef het VIP op die node, die nog quorum had; een
herstart van de node loste dat op.

## 23 december 2026: meldingen

Getest met een ontwikkelversie op een losse Ubuntu 24.04-server. De geïnstalleerde
timer voerde de controles uit en een SMTP-server op dezelfde host ontving de berichten.

| Tijd | Gebeurtenis |
| --- | --- |
| 17:27:17 | Tinyproxy en de console gestopt |
| 17:29:14 | Twee e-mails: de proxy en de console draaien niet |
| 17:29:15 | Beide diensten gestart |
| 17:31:19 | Twee e-mails: beide problemen zijn voorbij |

De controles staan los van de console, dus ook uitval van de console zelf wordt gemeld.
Webhookberichten, versleutelde SMTP, aanmelden bij een mailserver en de andere
voorwaarden zijn gedekt door automatische tests. Aflevering in een echt kanaal van
Microsoft Teams, Slack, Mattermost of Discord is niet getest.

## 23 december 2026: een node back-uppen en terugzetten

Getest met een ontwikkelversie van 1.4.4-dev.1 op een losse Ubuntu-server en op een
gekoppeld, beveiligd cluster. Beide clusternodes zijn eerst met rollend onderhoud
bijgewerkt. De proef gebruikte de API van de console met een tijdelijke beheerder.

| Controle | Resultaat |
| --- | --- |
| Volledige back-up vergeleken met dezelfde node | Geen verschillen in alle onderdelen |
| Filterregels terugzetten na een handmatig toegevoegde regel | Het bestand is gelijk aan het origineel; Tinyproxy actief |
| Proxyconfiguratie terugzetten na een gewijzigde `Timeout` | De oorspronkelijke instellingen staan terug; Tinyproxy actief |
| Regels terugzetten op node A | Toegepast op A; node B had ze binnen 30 seconden, zowel bij een toegevoegde als bij een verwijderde regel |
| Gedeeld beleid terugzetten op node B | Geweigerd met een verwijzing naar de primaire node |

De losse server herstartte Tinyproxy om de regels toe te passen, omdat herladen met
behoud van verbindingen daar uitstond. Accounts en huisstijl terugzetten, een verkeerde
wachtwoordzin, een gewijzigd bestand, een verouderde controle en de terugkeer naar de
vorige toestand na een mislukte activering zijn gedekt door automatische tests, niet door
deze proef.

## 23 december 2026

### Upgrade, verwijdering en schone installatie op Ubuntu 24.04

Een zelfstandige Proxmox-VM (8100) met nog 1.4.0-dev.2 is bijgewerkt naar een
bronbuild van 1.4.4-dev.1. Daarna is ProxyPermit verwijderd met
`--uninstall --purge` en opnieuw geïnstalleerd zonder bestaande configuratie, met
rechtstreekse HTTPS en een lokale CA.

| Proef | Resultaat |
| --- | --- |
| Upgrade vanaf 1.4.0-dev.2 | Services actief, geen mislukte units. Accounts, 121 filterregels en de Tinyproxy-configuratie bleven gelijk |
| Installatie tijdens automatische Ubuntu-updates | De eerste poging stopte na twee minuten omdat apt bezet was, zonder iets te installeren. De installer wacht nu en meldt dat; op een vergrendeling van 8 seconden is gewacht |
| Schone installatie | Klaar in 2 minuten en 12 seconden met alle 651 releasecontroles. HTTPS gecontroleerd met de lokale CA, herladen van filters ingeschakeld |
| Lege allowlist, daarna één regel | Elke bestemming werd geweigerd (403). Na het toevoegen van `example.com` was die naam bereikbaar en `www.example.com` nog steeds niet |
| Herladen met `LogLevel Notice` | Er is een regel toegevoegd terwijl een HTTPS-tunnel openstond. Tinyproxy hield hetzelfde proces en de tunnel bleef werken |
| Verwijdering van de schone installatie | Er bleef geen mislukte service, unitbestand of drop-inmap van ProxyPermit achter. De eerste verwijdering liet een mislukte certificaatvernieuwing en zes lege mappen achter; dat is hersteld. Opnieuw installeren lukte |

Tinyproxy zelf bleef geïnstalleerd; de oude configuratie is opzijgezet. De
installatie van dat pakket is hiermee dus niet getest.

### Het cluster beheren via alleen het VIP

Hetzelfde Proxmox-paar is beheerd vanaf een client waarvan de firewall beide
nodeadressen weigerde en alleen het VIP toestond. De client gebruikte een
SSH-tunnel naar het VIP, met de gecontroleerde hostsleutels van beide nodes en de
certificaatcontrole van de console ingeschakeld. Elke node had eigen lokale
accounts voor een beheerder, manager en monitor. `VIP_AUTO_RETURN_DELAY` stond op
5 minuten.

| Proef | Resultaat |
| --- | --- |
| Rollen op beide nodes | De manager kon regels toevoegen. De monitor werd geweigerd (403) en de manager kon het regelbeheer niet overnemen (403) |
| Stroomuitval van A | De client bereikte B via het VIP. Na de overname door een beheerder konden daar regels worden toegevoegd |
| A is terug, het VIP staat nog op B | B weigerde wijzigingen (409) en toonde de actuele regels |
| VIP terug op A | De manager kon weer regels toevoegen. Een regel van B nogmaals toevoegen werd geweigerd, en beide nodes hadden dezelfde regels, elk één keer |
| Beide nodes gewijzigd | Het VIP bleef op B. Na `return-to-a` door de OS-beheerder is het conflict via het VIP vergeleken en opgelost |
| Twee overnames op hetzelfde moment | Eén werd gestart en de andere geweigerd (409) |
| Stroomuitval 2 seconden na een wijziging op A | De regel en het auditrecord met de gebruikersnaam bleven allebei bewaard |
| Automatische terugkeer na een herstart van A | Het VIP stond 7 minuten na het inschakelen weer op A: één stabiele periode van 5 minuten plus opstarten. Vóór de correctie duurde dit 11 minuten |
| Upgrade van A na een automatische terugkeer | De automatische terugkeer bleef actief |

De laatste vier rijen zijn uitgevoerd met correcties voor fouten uit de eerste
proef. Twee gelijktijdige overnames werden allebei als gestart gemeld, hoewel maar
één node kon schrijven. Een auditrecord van 25 seconden vóór de stroomuitval was
verdwenen terwijl de regel bleef staan. De terugkeer duurde twee keer de
ingestelde tijd. Een upgrade van A schortte de automatische terugkeer op.

### Filterregels op B beheren terwijl A uit staat

Het beveiligde Proxmox-paar (A 8104, B 8107, witness 8106) is met rollend onderhoud
bijgewerkt naar een bronbuild van 1.4.4-dev.1. Regels zijn gelezen en gewijzigd via
de API van de eigen console van elke node, met een lokaal beheerdersaccount.

| Proef | Resultaat |
| --- | --- |
| Stroomuitval van A | B weigerde regelwijzigingen tot de overname. De overname was 8 seconden na het verlies van contact beschikbaar, en B beheerde de regels binnen 7 seconden na de bevestiging |
| A komt terug | A weigerde wijzigingen vanaf het eerste verzoek na het opstarten. A publiceerde de regels van B en beheerde ze weer ongeveer 40 seconden nadat A bereikbaar was |
| A valt tijdens de teruggave opnieuw uit | B pauzeerde het bewerken meteen en ging pas verder na nieuwe fencing, 9 seconden later. Er ging geen regel verloren |
| A had een regel gepubliceerd die B nooit ontving | Er werd niets vervangen. A toonde één regel die alleen op A stond en twee alleen op B, en weigerde wijzigingen. Na de keuze voor B hadden beide nodes binnen 40 seconden dezelfde regels |
| A normaal afgesloten | B weigerde met "de hypervisor heeft niet bevestigd dat die uit staat". Na `stonith_admin --fence` op B was de overname binnen 4 seconden beschikbaar |
| Kiezen voor de regels van A | A behield de eigen regels en B verving de zijne daardoor |

De proef vond twee fouten, die daarna zijn verholpen en opnieuw beproefd. De
releasecontroles van de installer lazen de echte clusterreservering van de node en
stopten de eerste upgrade vóór de omschakeling. Na een snelle terugkeer wachtte B
tot drie minuten voordat het weer beleid ophaalde.

Niet getest: andere fencingplatformen dan Proxmox.

### Regelgeschiedenis en herstel op een echte proxy

De lab-VM met Ubuntu 24.04 (zelfstandig, HTTPS, allowlist) is van 1.4.3 bijgewerkt
naar een testversie met de wijzigingsgeschiedenis. Een verzoek naar `example.com`
via Tinyproxy liet zien of elke wijziging werkte.

| Stap | Filterbestand | Verzoek via de proxy |
| --- | --- | --- |
| Begin | origineel | 403 |
| Regel voor `example.com` toegevoegd | gewijzigd | 200 |
| Herstellen met een verouderde revisie | ongewijzigd; geweigerd (409) | niet herhaald |
| Regels van vóór de wijziging hersteld | gelijk aan het origineel | 403 |

De vier versies die 1.4.3 had bewaard, stonden in de lijst, zonder gebruikersnaam.
De oudste is hersteld. Het auditlogboek legde elke wijziging met de bijbehorende
versie vast. Daarna is de VM teruggezet naar de oorspronkelijke release. Herstellen
op een gekoppelde HA-node is alleen met unittests getest.

### Bijwerken vanuit de console met een ondertekende release

Op de lab-VM met Ubuntu 24.04 (zelfstandig, HTTPS) installeerde de console een
testrelease 1.4.4 over een testversie van 1.4.3. Een lokale HTTPS-server leverde
de release, ondertekend met een tijdelijke sleutel. De verzoeken gebruikten de
eigen API van de console.

| Poging | Resultaat |
| --- | --- |
| Release zonder handtekening | geweigerd door de console |
| Handtekening van een andere sleutel | geweigerd door de rootdienst |
| Juiste handtekening | in 2 seconden gecontroleerd; het plan werd getoond |
| Installeren met een fout wachtwoord | geweigerd (401) |
| Installeren met het juiste wachtwoord | 1.4.4 actief na 2 min 12 s, inclusief 576 releasetests |

De console reageerde ongeveer 15 seconden niet. Het auditlogboek legde de
pogingen en de afloop vast. Daarna herstelden twee rollbacks van de installer de
oorspronkelijke release; instellingen, accounts, proxyconfiguratie en regels
waren gelijk aan het begin. Een mislukkende installer is in deze ronde niet
uitgelokt, en er bestond nog geen ondertekende GitHub-release.

Op 23 december installeerde dezelfde VM de eerste ondertekende GitHub-release. Die ging in
3 minuten en 19 seconden van een niet-uitgebrachte bouw van 1.4.4 naar 1.4.4-dev.1. Daarna
waren alle diensten actief, stond het filter dezelfde namen toe en weigerde het dezelfde
namen, en stonden de stappen met de gebruikersnaam in het auditlogboek.

Ook is het gepubliceerde archief van 1.4.3 vergeleken met de lokale tag: alle 282
bestanden en rechten kwamen overeen.

### Kortere start van het VIP op het beveiligde Proxmox-paar

Het paar (A 8104, B 8107, witness 8106; Keepalived 2.2.8) kreeg de
[kortere beveiligde start](beveiligde-ha.md#kortere-start-van-het-vip-op-een-beveiligd-cluster)
via een upgrade per node. Daarna gebruikten beide nodes de nieuwe configuratie,
was het cluster `protected` en stond er een stand-by klaar. Elke meting is één
keer gedaan.

| Meting | Interval van 1 s | Interval van 0,2 s |
| --- | --- | --- |
| Start van Keepalived tot het master werd, tijdens de upgrade per node | 3,8 s (B) | 0,8 s (A) |
| Start van Keepalived tot het master werd, na stroomuitval van B | niet gemeten | 0,8 s (A) |
| Tijd zonder proxy na stroomuitval van A | 15,6 s | 13,5 s |
| Tijd zonder proxy na stroomuitval van B | 19,1 s | 10,5 s |

De kortere start scheelt ongeveer 3 seconden. De rest van het verschil in de
laatste twee rijen komt door het wachten op de stem van de witness. Hoe lang dat
duurt, hangt af van het moment van de laatste heartbeat. De waarden voor
1 seconde komen uit de
[eerdere meting](#duur-van-een-failover-na-stroomuitval-en-een-node-die-alleen-draait).
Na elke test sloot de gestopte node weer aan en was het cluster weer beveiligd,
met één node die het VIP had.

### Beheerconsole achter vier reverse proxy's

Een afgezonderde console (ontwikkelserver van Flask, `MANAGER_SCHEME=http`,
`PROXY_FIX_ENABLED=true`, `SESSION_COOKIE_SECURE` niet ingesteld) draaide op
loopback op een lab-VM met Ubuntu 24.04. nginx 1.24, Caddy 2.6, HAProxy 2.8 en
Apache 2.4 handelden daarvoor HTTPS af op afwijkende poorten, met de headers uit
[Achter een reverse proxy](beheer-https.md#achter-een-reverse-proxy). De client
en de proxy's draaiden op dezelfde host.

| Controle | nginx, Caddy, HAProxy en Apache |
| --- | --- |
| Inloggen vanaf het eigen adres van de console | geaccepteerd |
| Inloggen vanaf een andere herkomst | geweigerd (403) |
| Wijzigingsverzoek van een andere herkomst met een vervalste `X-Forwarded-Host` | geweigerd (403) |
| Vervalste `X-Forwarded-Host` en `X-Forwarded-Port` vanaf het eigen adres | genegeerd |
| Vervalste `X-Forwarded-For` | genegeerd; het auditlogboek bevatte het adres dat de proxy zag |
| HSTS en de taalcookie | verstuurd; cookie gemarkeerd als `Secure` |
| Doorverwijzing van een monitor van `/proxy` naar `/settings` | bleef op het openbare adres en de openbare poort |

In de eerste ronde was de sessiecookie bij geen van de proxy's gemarkeerd als
`Secure`. De console doet dat nu altijd als het verzoek via HTTPS binnenkwam; de
tweede ronde bevestigde dat. Caddy gaf in de eerste ronde ook een vervalste
`X-Forwarded-Port` door. De console weigerde dat verzoek toen. De beschreven
configuratie verwijdert de header.

### Een eigen beheercertificaat vervangen

Op de standby-node van het beschermde labpaar is het certificaat van de lokale CA
tijdelijk vervangen door een eigen certificaat, met koppelingen zoals Certbot die
in `/etc/letsencrypt/live` maakt. Daarna is de nieuwe opdracht vanuit de
feature-branch uitgevoerd. Er is geen echte ACME-server gebruikt; de hook is
handmatig gestart met `RENEWED_LINEAGE`.

| Situatie | Resultaat |
| --- | --- |
| Node gebruikt nog de lokale CA | geweigerd |
| Certificaat dat al actief is | geaccepteerd zonder herstart |
| Certificaat voor een andere naam | geweigerd, met de ontbrekende namen |
| Zonder `--apply` | alleen gecontroleerd; de console hield het oude certificaat |
| Service kan niet starten met het nieuwe paar | vorig certificaat en configuratie hersteld; console actief |
| Certbot-hook voor een ander certificaat | overgeslagen |
| Certbot-hook voor het consolecertificaat, 45 dagen | actief na 3,4 seconden; de gegevens voor Instellingen toonden de nieuwe vervaldatum |
| Opdracht afgebroken (`SIGKILL`) terwijl de console herstartte | de console startte met het nieuwe certificaat; bij herhaling meldde de opdracht dat het al actief was |

Daarna zijn de oorspronkelijke configuratie en certificaten hersteld en
vergeleken. Het VIP bleef de hele tijd op A.

## 22 december 2026

### Verlopen intern HA-certificaat en onderbroken beleidsoverdrachten

Tijdens deze tests verliep het interne HA-certificaat van het labpaar, dat voor 30
dagen was gemaakt. B weigerde daarna elke synchronisatie en hield het laatste
beleid, maar de console had niet gewaarschuwd en B meldde alleen `request-failed`.
Het paar is met het verlopen certificaat bijgewerkt naar de feature-branch:

| Stap | Resultaat |
| --- | --- |
| Volgende synchronisatie van B | geweigerd, nu met de reden `certificate-expired` |
| `replace-expired` op B | geweigerd: werkt alleen op A |
| `replace-expired` op A | nieuw certificaat actief, een jaar geldig |
| `trust` op B met een verkeerde of onvolledige pin | geweigerd; eerdere vertrouwde pin behouden |
| `trust` op B met de pin van A | geaccepteerd na een gecontroleerd beleidsantwoord; B gesynchroniseerd |
| `activate` op A | vervanging bevestigd door B |
| Nogmaals `replace-expired` op A | geweigerd: het certificaat is nog geldig |

Daarna bood A een gewijzigd beleid van ongeveer 184 KB met 4.000 extra regels aan,
zonder A's eigen actieve bestanden te wijzigen. Op B liet een firewallregel de
pakketten van A na een ingesteld aantal bytes vallen.

| Onderbreking | Resultaat op B |
| --- | --- |
| Na 500, 3.500, 9.000, 30.000, 100.000 en 170.000 bytes | elke poging mislukte na ongeveer 6 s; configuratie, filter, koppeling en toegepaste revisie ongewijzigd; geen restbestanden; Tinyproxy bleef draaien |
| Pakketten ongeveer 3 s geblokkeerd, daarna hersteld | dezelfde overdracht liep door en het beleid werd geactiveerd |
| VM hard gestopt terwijl een overdracht op 100.000 bytes stilstond | na de herstart haalde B het volledige nieuwe beleid op en activeerde het |

Daarna is het oorspronkelijke beleid opnieuw aangeboden. Beide nodes hadden
hetzelfde filter, de status `protected` en het VIP op A.

### Automatisch quorumherstel op een node die alleen draait

Beide nodes van het beveiligde paar zijn bijgewerkt naar de feature-branch, A
eerst, en kregen `VIP_SURVIVOR_RECOVERY=true`. Eén node is hard gestopt, waarna
de verbinding tussen de overgebleven node en de witness 12 seconden is
geblokkeerd. Een probe op de witness volgde het VIP.

| Situatie | Resultaat |
| --- | --- |
| A alleen, witness 12 s geblokkeerd | quorum ongeveer 7 s nadat de witness weer bereikbaar was vrijgegeven; VIP in totaal 20,6 s weg |
| B alleen, witness 12 s geblokkeerd | quorum ongeveer 17 s nadat de witness weer bereikbaar was vrijgegeven; VIP in totaal 27,6 s weg |
| B herstart terwijl A uit stond | de timer liep zeven keer zonder iets vrij te geven; B bleef met 2 van de 3 stemmen geblokkeerd totdat A terugkwam |

Beide keren staan aanvraag en resultaat in het auditlog, op naam van
`automatic`. Dat de node weigert als de andere node draait, Proxmox onbereikbaar
is of er onderhoud loopt, is gedekt door unittests en niet door deze labtest.
Daarna is de optie weer uitgezet, met beide nodes online, 3 stemmen en het VIP
op A.

### Duur van een failover na stroomuitval, en een node die alleen draait

Gemeten op het beveiligde Proxmox-paar (A 8104, B 8107, witness 8106) met
release 1.4.3. Een probe op de witness maakte ongeveer elke 0,1 seconde
verbinding via het VIP, terwijl de node met het VIP via de Proxmox-API hard werd
gestopt.

Als een node wegvalt, heeft Corosync 6,6 seconden nodig om dat te bevestigen.
Daarna wacht het op de stem van de quorum device. De witness geeft die stem pas
als hij de dode node als verloren beschouwt: 1,5 keer de heartbeat van 8
seconden, dus 12 seconden na het laatste bericht van die node. Pas daarna vraagt
Pacemaker om fencing. Ter vergelijking is `quorum.device.timeout` in de test ook
op 6 seconden gezet in plaats van de standaard 10. De heartbeat is dan 4,8
seconden.

| Timeout quorum device | Gestopte node | Wachten op de stem van de witness | Tijd zonder proxy |
| --- | --- | --- | --- |
| 10 s (standaard) | A | 3,4 s | 15,6 s |
| 10 s (standaard) | B | 5,6 s | 19,1 s |
| 6 s (alleen test) | A | 0,6 s | 13,5 s |
| 6 s (alleen test) | B | 0,6 s | 13,5 s |

De kortere timeout is **niet** overgenomen, vanwege wat er gebeurt als één node
alleen draait. Terwijl B uit stond, is alleen de verbinding tussen A en de
witness enkele seconden geblokkeerd:

| Timeout quorum device | Verbinding geblokkeerd | Resultaat op A |
| --- | --- | --- |
| 6 s (alleen test) | 3 s | quorum kwijt na 3,7 s |
| 10 s (standaard) | 7 s | quorum kwijt na 8,5 s |
| 10 s (standaard), Corosync net gestart | 12 s | quorum kwijt na 12,9 s |

In alle drie de gevallen kreeg A geen quorum terug toen de witness weer
bereikbaar was. `wait_for_all` geldt opnieuw zodra het quorum verloren is. A had
dus 2 van de 3 stemmen, maar bleef geblokkeerd en het VIP bleef weg.
`cluster_replace recover-quorum` bevestigde via Proxmox dat B uit stond en bracht
het VIP in 14 seconden terug op A. B sloot daarna gewoon weer aan en het VIP
bleef op A. Elke onderbreking is één keer gemeten; de tijden geven dus een orde
van grootte aan, geen grens.

Tijdens de test is `corosync.conf` op A door de testprocedure zelf geleegd: de
reservekopie stond nog niet op schijf toen de node hard werd gestopt. Het bestand
is opnieuw opgebouwd en kwam overeen met de hash die bij de installatie is
vastgelegd. Beide nodes eindigden de test met de oorspronkelijke configuratie, 3
stemmen en het VIP op A.

## De controles herhalen

```bash
python scripts/dev/test.py
python scripts/dev/check_server.py --backend gunicorn
python scripts/dev/check_server.py --backend granian
```

Voor het HA-lab heb je een Linux-testhost nodig met Tinyproxy, Keepalived, iproute2 en de pakketten uit `requirements/granian.txt`. Start het
vanuit de hoofdmap van de broncode, met de virtuele omgeving in `.venv`:

```bash
sudo unshare --mount --propagation private .venv/bin/python scripts/dev/ha_lab.py --hold
```

Twee gescheiden netwerkomgevingen delen een eigen bridge. De consoles luisteren op de loopbackpoorten 8101 en 8102 en de proxy op poort 8130. De
starttest controleert inloggen met 2FA, het weigeren van een hergebruikte code en nieuw HTTP-verkeer na een overname. Het lab toont waar de
inloggegevens staan; alleen root kan ze lezen. Tinyproxy en Keepalived draaien echt. De consoles draaien in demomodus, zodat ze geen diensten op
de host herstarten. Het lab test de automatische synchronisatie van regels niet.
