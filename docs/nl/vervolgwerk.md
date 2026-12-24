# Roadmap

[English](../en/planned-work.md) · [Documentatie](README.md)

Welke verbeteringen komen eraan en wat heb je daar als beheerder aan? De
belangrijkste ontwikkelprioriteit is HA met bescherming tegen onveilige overname.
Ook gebruiksgemak, HTTPS en logging krijgen aandacht.

Bijgewerkt op 24 december 2026, met **v1.4.4** als uitgangspunt voor uitgebrachte
functies. Er zijn geen toegezegde opleverdatums; de volgorde kan veranderen.

**Zo lees je deze pagina:** een vinkje betekent dat een ontwikkelstap is afgerond
of experimenteel gecontroleerd. Dat onderdeel kan dus nog onuitgebracht zijn.
Open vakjes beschrijven resterend werk. De
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) vermelden wat
is uitgebracht; het [verificatierapport](verification.md) bevat technische
proefresultaten en beperkingen.

## Wat je nu kunt gebruiken

De volgende mogelijkheden zitten in v1.4.4:

| Mogelijkheid | Wat betekent dit voor jou? |
| --- | --- |
| HA met twee nodes | Keepalived kan het gedeelde virtuele IP-adres (VIP) laten overnemen door de andere node. Node A publiceert filterregels en gedeelde proxyinstellingen; node B ontvangt die automatisch. Accounts en hostinstellingen blijven lokaal. |
| Peersleutel vernieuwen | Je kunt de sleutel voor de verbinding tussen de nodes via A vernieuwen, met wachtwoordbevestiging en een authenticatorcode als 2FA aanstaat. Beide nodes moeten de functie ondersteunen. |
| Intern HA-certificaat vernieuwen | Een OS-beheerder kan het certificaat voor de synchronisatieverbinding gecontroleerd vernieuwen. Dit staat los van HTTPS voor de beheerwebsite. |
| Filters herladen met behoud van verbindingen | Staat aan bij nieuwe installaties met Tinyproxy 1.11.1 en 1.11.3 en werkt zodra `LogLevel` op `Notice` of uitgebreider staat. Andere instellingen vereisen nog een herstart. |

Er is ook een **experimentele integratie met een vooraf op OS-niveau ingericht
cluster**, inclusief beschermingsstatus en onderhoud per node. De gewone
HA-wizard richt dit cluster nog niet voor je in.

!!! warning "Gewone HA sluit split-brain nog niet uit"
    Bij een netwerkonderbreking kunnen twee nodes allebei denken dat ze actief
    moeten zijn. Dit heet split-brain. Keepalived met twee nodes alleen kan dat
    niet uitsluiten. Een upgrade schakelt aanvullende bescherming niet automatisch
    in. Lees [HA instellen en de beperkingen](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname)
    voordat je een productieopstelling kiest.

## Nieuw in v1.4.4

- **Bijwerken vanuit de console:** controleer en installeer een ondertekende release, met eerst een overzicht. Zie [Bijwerken vanuit de console](beheer.md#bijwerken-vanuit-de-console).
- **Back-up en herstel:** bewaar een complete node, of alleen de onderdelen die je kiest, in één bestand en zet die per onderdeel terug. Zie [Back-uppen en terugzetten vanuit de console](beheer.md#back-uppen-en-terugzetten-vanuit-de-console).
- **Wijzigingsgeschiedenis:** zie wat er in de filterregels is gewijzigd en ga terug naar een eerdere versie. Zie [Regelwijzigingen bekijken en terugdraaien](werkinstructie.md#regelwijzigingen-bekijken-en-terugdraaien).
- **Adres controleren en regels kiezen:** zie of een site is toegestaan en door welke regel, en verwijder meerdere regels in één wijziging. Zie [Een adres controleren](werkinstructie.md#een-adres-controleren).
- **Instellen zonder toegang tot de server:** wijzig de updateserver, inlogbeveiliging en privacy in de console. Zie [Inlogbeveiliging en privacy](beheer.md#inlogbeveiliging-en-privacy).
- **Aanmeldingen:** zie wie zich wanneer aanmeldde, vanaf welk adres en met welke browser.
- **Huisstijl:** gebruik je eigen naam, logo en accentkleur. Zie [Je eigen huisstijl gebruiken](beheer.md#je-eigen-huisstijl-gebruiken).
- **Zoeken en werkplek:** vind pagina's, instellingen en regels met Ctrl+K. Een vastgezet logvenster blijft staan zoals het stond als je een andere pagina opent.
- **Veiligere filterregels:** regels die elke bestemming toelaten of blokkeren worden geweigerd, en reguliere expressies veranderen niet meer bij importeren, bewerken of exporteren. Zie [Hoe filterregels werken](werkinstructie.md#hoe-filterregels-werken).
- **Je eigen certificaat:** vervang het beheercertificaat met één gecontroleerde opdracht. Zie [Je eigen certificaat vervangen en vernieuwen](beheer-https.md#je-eigen-certificaat-vervangen-en-vernieuwen).
- **Beveiligde clusters (experimenteel):** beheer regels op B terwijl A uit staat, snellere overname, een VIP dat verhuist als Pacemaker na een fout stopt, en herstel na een verlopen intern certificaat. Zie [Filterregels op B beheren terwijl A uit staat](hoge-beschikbaarheid.md#filterregels-op-b-beheren-terwijl-a-uit-staat).

## Nieuw in v1.4.3

- **TLS 1.3 voor beheer en HA:** de console en het interne HA-eindpunt accepteren alleen TLS 1.3, zodat OpenSSL 3.5 en nieuwer hybride post-quantum-sleuteluitwisseling gebruiken. Zet `MANAGER_TLS_MIN_VERSION=1.2` als een oudere reverse proxy of monitoring nog TLS 1.2 nodig heeft. Zie [TLS 1.3 en post-quantum-sleuteluitwisseling](beheer-https.md#tls-13-en-post-quantum-sleuteluitwisseling).
- **Updatemelding:** systeembeheerders zien wanneer er een nieuwere release is. Er wordt niets automatisch geïnstalleerd. Zie [Updatemelding](beheer.md#updatemelding).
- **Automatische terugkeer van het VIP (optioneel):** op een beveiligd cluster kan A het VIP na een stabiele periode zelf terugnemen, met bescherming tegen heen en weer verhuizen. Zie [automatische terugkeer](hoge-beschikbaarheid.md#het-vip-automatisch-terugzetten).
- **Melding bij geen standby:** Instellingen en het Overzicht tonen wanneer de bescherming staat maar failover niet mogelijk is, bijvoorbeeld terwijl de andere node uit staat.
- **Betrouwbaardere beveiligde clusters en beleidswijzigingen:** een kort gepauzeerde node verliest het VIP niet meer, automatische updates herstarten geen clusterservices meer, en elke stap van een beleidspublicatie is te herstellen na een crash, een volle schijf of stroomuitval.

## Nieuw in v1.4.2

- **Begeleide vervanging van de standby:** een OS-beheerder vervangt node B van een beschermd Proxmox-cluster met gecontroleerde stappen op A en de nieuwe B. Fencing gaat over naar de nieuwe VM, de Corosync-sleutel wordt vervangen en de oude B kan niet meer aansluiten. Geoefend op Proxmox met een verse VM; zie het [verificatierapport](verification.md).
- **VIP terug naar A:** na een overname zet één gecontroleerde opdracht het VIP terug op A zodra het cluster volledig beschermd is en A gezond is.
- **Clusterpaneel:** het Overzicht van beheerde HA-nodes toont beide nodes, het VIP, de laatste beleidsuitwisseling en de bescherming bij overname.
- **Een console die werkt als een werkplek:** verplaats dialogen via de titelbalk of het toetsenbord en zet het logvenster op brede schermen vast onder de pagina.
- **Duidelijkere installer en logzoekopdrachten:** genummerde installatiefases met live voortgang van de releasecontroles, en zoekopdrachten in logs die ook oudere resultaten vinden.

## Nieuw in v1.4.1

- **Direct HTTPS voor beheer op een gekozen adres:** een nieuwe installatie kan de console via HTTPS aanbieden op een gekozen IPv4-adres van de server. Een certificaat van de lokale CA bevat dat adres. De listener start alleen als UFW actief is met een restrictief beleid voor inkomend verkeer.
- **Installatiecontrole opnieuw starten:** verwerp een installatie- of upgradeplan en start de wizard opnieuw met de instellingen die op de host zijn gevonden.

## Nieuw in v1.4.0

- **Veiliger HA-beheer:** de koppeling intrekken vraagt opnieuw om het beheerderswachtwoord en, als 2FA aanstaat, een verse authenticatorcode. De beschermingsstatus controleert strenger of de clustergegevens betrouwbaar zijn.
- **Voorbereiding van beschermde HA:** systeembeheerders kunnen in Instellingen een Proxmox-plan controleren en opslaan en op elke node de pakketten voorbereiden. De OS-beheerder regelt de witness, fencing en activering.
- **Migratie en herstel:** controleer het clusterverkeer vóór de VIP-overdracht en zet een applicatieversie terug terwijl de andere node het verkeer bedient. Bekijk de resultaten van de Proxmox-proeven in het [verificatierapport](verification.md).
- **HTTPS voor beheer:** de wizard stelt bij een nieuwe installatie HTTPS met een lokale CA voor. Systeembeheerders kunnen HTTPS inschakelen en certificaten vernieuwen via Instellingen. Zie [HTTPS voor beheer](beheer-https.md).
- **Beleidsherstel en diagnose:** ProxyPermit controleert de herstelkopieën voordat Tinyproxy start. De console meldt wanneer lokaal herstel de beleidssynchronisatie pauzeert en wanneer Corosync op beide proxynodes wacht voordat quorum kan ontstaan.

Clusterinrichting met Corosync/Pacemaker blijft experimenteel in
[v1.4.4](https://github.com/Dantdmnl/ProxyPermit/releases/tag/v1.4.4). Gebruik
een herstelbare testomgeving voor de inrichting en migratie van een beschermd
cluster.

## HA met bescherming tegen onveilige overname

**Wat je eraan hebt:** de andere node neemt het verkeer pas over wanneer dat
veilig kan. De inrichting helpt je ontbrekende onderdelen en benodigde rechten
te herkennen.

Een onafhankelijke **witness** helpt bepalen welke node mag doorgaan. Samen met
de nodes maakt die een meerderheidsbesluit mogelijk: **quorum**. **Fencing**
kan een onbereikbare of vastgelopen node uitschakelen voordat de andere node het
VIP krijgt. Dit vereist passende infrastructuur en beperkte toegangsrechten op
het gebruikte platform.

- [x] Een experimentele clusterintegratie met quorum, beveiligde witnessverbinding en fencing aanbieden voor inrichting door de OS-beheerder.
- [x] Een beschermingsstatus tonen die bij verouderde gegevens geen gezonde toestand blijft melden.
- [x] Voorwaarden vóór activering controleren en onderhoud per node ondersteunen op een vooraf ingericht cluster.
- [x] In Instellingen een gevalideerd Proxmox-plan zonder geheimen maken en downloaden voor een bestaand beheerd HA-paar.
- [x] In Instellingen de benodigde toegang uitleggen en op de tweede node hetzelfde plan en dezelfde vingerafdruk kunnen controleren.
- [x] Vanuit Instellingen een gecontroleerd Proxmox-plan opslaan en de vaste clusterpakketten op die node voorbereiden, na herauthenticatie.
- [x] De lokale node of witness controleren bij het klaarzetten en het plan behouden zodra de voorbereiding van afhankelijkheden is gestart.
- [x] Onderbroken Proxmox-activering kunnen beoordelen en pas opnieuw proberen als de beoordeelde VIP-resource nog stilstaat.
- [x] Onderbroken migratiereserveringen hervatten met een recente controle van de stand-bynode en afwijkende reserveringsbestanden behouden.
- [x] Witnesscertificaten en bevestigde stroomstatus van de peer controleren, en vóór de VIP-overdracht de vingerafdrukken voor het clusterverkeer vergelijken.
- [x] In een Proxmox-lab een bestaand Keepalived-paar migreren naar beschermde HA en het herstel na een onderbreking en tijdelijke uitval van de witness verifiëren.
- [x] In het beschermde Proxmox-lab controleren dat het VIP één eigenaar houdt en het cluster herstelt nadat de actieve VM abrupt is uitgeschakeld.
- [x] In Instellingen uitleggen hoe je gewone HA opzet en koppelt, en op beschermde nodes de actuele migratiefase tonen.
- [x] Op Proxmox releaserollback en automatische fencing van een geïsoleerde VIP-eigenaar verifiëren.
- [x] Controleren dat bij een netwerkscheiding zonder bereikbare witness geen node het VIP voert en dat daarna één eigenaar terugkeert.
- [x] Een node die al via OS-clusterbeheer is losgekoppeld lokaal uit bedrijf nemen en de-installeren, met behoud van vaste beheerregels.
- [x] Controleren dat B na enkele minuten uitval terugkomt en in een aparte proef een gemiste beleidsrevisie alsnog toepast.
- [x] Uitleggen hoe de inrichting verschilt voor vSphere, libvirt en fysieke servers, en onveilige VMware TLS- en IPMI-configuraties bij de statuscontrole weigeren.
- [x] Per node aanwijzingen geven voor aanmaken en koppelen, en actuele migratiegegevens tonen die je in Instellingen kunt vergelijken.
- [x] Het uit gebruik nemen van een node na een onderbreking hervatten en een herhaalde aanvraag veilig herkennen.
- [x] De inrichting van beschermde HA op Proxmox begeleiden in Instellingen. Toon de witness, netwerktoegang, rechten en lokale controles. De OS-beheerder rondt de inschrijving en activering af.
- [x] Bij de voorbereiding op Proxmox de eerstvolgende stap op de lokale node tonen en voor andere platforms de mogelijkheden uitleggen voordat specifieke velden verschijnen.
- [x] Een bestaand Proxmox HA-paar gecontroleerd laten overstappen en herstel na onderbreking beschrijven. Beide zijn in het migratielab getest.
- [x] Bevestigen dat ProxyPermit een OS-beheerd KVM/libvirt-cluster herkent en dat het cluster een bevroren VM uitschakelt voordat het VIP verhuist.
- [x] Op libvirt controleren dat er één VIP-eigenaar is na vertraagde standbystart, fencing en terugkeer. De koude-startproef herhalen met de ingebouwde quoruminstellingen.
- [x] Op een live stand-bynode geïsoleerd verifiëren dat verlopen Proxmox-fencingtokens en witnessclientcertificaten worden geweigerd.
- [x] Op Proxmox controleren dat een losgekoppelde beschermde node uit bedrijf kan en de console kan worden verwijderd terwijl de andere node het VIP bedient en SSH beschikbaar blijft.
- [x] Gecontroleerd VIP-herstel testen wanneer bewaarde monitorfouten beide nodes uitsluiten. Zie de [Proxmox-proef](verification.md#vip-herstellen-en-een-losgekoppelde-node-verwijderen-op-proxmox).
- [x] Op Proxmox controleren dat een definitief vervangen stand-bynode quorum herstelt, het beleid synchroniseert en het VIP overneemt, terwijl de oude node niet meer aan het cluster kan deelnemen of een van beide nodes kan uitschakelen. Zie de [vervangingsproef](verification.md#definitieve-vervanging-van-de-stand-bynode-op-proxmox).
- [x] De clusteridentiteit behouden als de stand-by-VM verandert, en quorumherstel en het omzetten van fencing op node A bewaken met `cluster_replace`.
- [x] De clusterbestanden met een bundel zonder clustersleutel, een uur geldig, naar de vervangende B overzetten, en B pas laten aansluiten als release, beleid, tijd, pakketten en fencing van A bewezen zijn.
- [x] De clustersleutel wisselen en de vervanging afronden met bewaakte stappen, zodat de oude B nooit meer kan aansluiten.
- [x] De volledige begeleide vervanging op Proxmox oefenen met een verse VM.
- [x] Een definitieve vervanging van de stand-bynode stap voor stap begeleiden en elke stap weigeren totdat de vorige is bewezen: de oude VM staat uit, haar toegang is ingetrokken, de klokken lopen gelijk, fencing bereikt alleen de andere node, en de clusteridentiteit en het witnesscertificaat zijn overgenomen.
- [x] De timer voor het ophalen van beleid aanmaken wanneer node B via de commandoregel wordt geïnstalleerd, en een klokverschil benoemen wanneer een koppelcode wordt geweigerd.
- [x] Het VIP na herstel alleen via een expliciete, gecontroleerde actie naar A terugzetten (`scripts.deploy.cluster_vip`).
- [ ] Aanvullende virtualisatieplatformen en fysieke hosts ondersteunen, met per platform de mogelijkheden en beperkingen.
- [x] Clusterherstel na stroomuitval, netwerkonderbrekingen en een lang offline gebleven node verder controleren. Zie de [labtests](verification.md#partities-stroomuitval-en-een-lange-afwezigheid-op-het-beveiligde-proxmox-paar).
- [x] In de console tonen wanneer de clusterbescherming staat maar er geen standby beschikbaar is, bijvoorbeeld terwijl de andere node uit staat. Zie [failoverbescherming](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname).
- [x] Een node die alleen draait laten herstellen nadat hij de witness kort kwijt was, als optie. Standaard blijft het VIP weg totdat de andere node terugkomt of een beheerder `recover-quorum` op A uitvoert. Zie [automatisch herstel](hoge-beschikbaarheid.md#een-node-die-alleen-draait-automatisch-laten-herstellen).
- [x] Failover na stroomuitval verkorten: een beveiligde node start Keepalived nu zonder de wachttijd van ongeveer 3,4 seconden op een andere master. Een kortere timeout voor de quorum device scheelt nog eens 3 tot 5 seconden, maar is afgewezen omdat een node die alleen draait dan eerder zijn quorum verliest. Zie de [metingen](verification.md#kortere-start-van-het-vip-op-het-beveiligde-proxmox-paar).
- [x] De oorzaak van incidentele time-outs van de VIP-monitor onderzoeken: de labgasten met 1 vCPU pauzeerden 15 tot 38 seconden bij drukte op de host. Een vastgelopen gezondheidscontrole krijgt nu nog één poging, en nieuwe clusters geven de monitor 20 seconden. Zie de [diagnose](verification.md#time-outs-van-de-vip-monitor-herleid-tot-gepauzeerde-gasten).
- [x] Het VIP verplaatsbaar houden na automatische updates: waarschuwen voordat fencingtokens verlopen, een enkele VIP-fout laten verlopen en voorkomen dat needrestart clusterdiensten herstart. Zie het [labincident](verification.md#vip-onbereikbaar-na-automatische-updates-op-een-beveiligd-proxmox-paar).

B blijft na verkeersovername alleen-lezen voor gedeeld proxybeleid, behalve voor
[filterregels zolang A bevestigd uit staat](hoge-beschikbaarheid.md#filterregels-op-b-beheren-terwijl-a-uit-staat). Een witness
moet niet afhankelijk zijn van hetzelfde storingspunt als de proxynodes.
Zie de [HA-handleiding](hoge-beschikbaarheid.md) voor de voorwaarden en de
[acceptatieproeven](verification.md#acceptatieproeven-voor-beschermde-ha-in-v140)
voor wat er nog bewezen moet worden.

## Snellere en duidelijkere logs

**Wat je eraan hebt:** problemen snel onderzoeken, zonder lang te wachten of
steeds dezelfde meldingen door te moeten lezen.

- [x] Het logvenster sneller openen met kleinere pagina’s en een begrensde scan van recente regels.
- [x] Live verversen pauzeren terwijl je oudere regels leest en aan de bovenkant weer hervatten.
- [x] Bij live verversen alleen het recente deel ophalen, met een overlappende periode en een volledige scan als de update onvolledig is.
- [x] Gedeeltelijke updates beperken tot dezelfde node en ingelogde gebruiker, en ongewijzigde auditarchieven buiten de periode overslaan.
- [x] Bij zoeken alleen passende records laten meetellen voor de scanlimiet, ook in audit- en Tinyproxy-archieven, en de journal zelf op berichttekst laten zoeken waar systemd dat ondersteunt.
- [x] Ook journalregels al bij de bron op niveau filteren, zonder het niveau te verliezen van waarschuwingen en fouten die de console in gewone journalberichten opneemt.
- [x] Herhaalde certificaatvertrouwensmeldingen per minuut bundelen met een teller en korte uitleg. De ruwe records blijven beschikbaar voor onderzoek.
- [x] Herkende TLS-fouten rond geldigheid, certificaatweigering en onderhandeling apart benoemen en per record zichtbaar houden.
- [x] Tonen wanneer logs voor het laatst zijn opgehaald, waarschuwen bij mogelijk verouderde regels en live verversen na herstel van de verbinding.

Rolcontroles, afscherming van gegevens en bewaartermijnen blijven behouden:
standaard 30 dagen voor beheer- en auditlogs en 7 dagen voor Tinyproxy- en
verkeerslogs. Certificaatcontrole wordt niet uitgeschakeld om meldingen te
verminderen. Zie [Logging](logging.md) voor de huidige mogelijkheden.

## HTTPS als standaard voor beheer

**Wat je eraan hebt:** een beveiligd beheeradres bij nieuwe installaties en
certificaatbeheer zonder voor elke handeling de terminal te gebruiken.

- [x] HTTPS met een eigen certificaatautoriteit (CA) per node aanbieden, inclusief gecontroleerde activering, vervalwaarschuwingen, vernieuwing en herstel.
- [x] Systeembeheerders deze certificaathandelingen via de webinterface laten uitvoeren, met wachtwoordbevestiging en optionele 2FA.
- [x] Bij nieuwe installaties via de wizard HTTPS met een lokale CA voorstellen.
- [x] De standaard voor installaties zonder wizard beoordelen en bestaande HTTP-installaties begeleiden bij de overstap. Installaties zonder wizard houden HTTP op loopback, wat het plan nu vermeldt, en een upgrade van een HTTP-console verwijst naar de overstap op HTTPS.
- [x] Tijdens installatie een lokale CA of een eigen PEM-certificaat aanbieden en beide opties testen op Ubuntu-VM’s in VMware.
- [x] Tijdens installatie de console direct via HTTPS aanbieden op een gekozen IPv4-adres van de server, alleen met een actief en restrictief UFW-beleid.
- [x] Controleren of een Keepalived-paar zijn HTTPS-instellingen behoudt bij een upgrade en bij het terugzetten van de stand-bynode. Zie de [VMware-proef](verification.md#upgrade-en-rollback-op-een-keepalived-paar-met-https).
- [x] Vernieuwing van extern uitgegeven certificaten automatiseren: een ACME-client of PKI-software vernieuwt, en één gecontroleerde opdracht zet het resultaat in de console. Zie [Je eigen certificaat vervangen en vernieuwen](beheer-https.md#je-eigen-certificaat-vervangen-en-vernieuwen).
- [x] Ingeschakelde HSTS standaard tot de eigen hostnaam beperken, ongeldige waarden afvangen en uitleggen hoe je het beleid via vertrouwde HTTPS wist.
- [x] Cookies en doorverwijzingen met extra reverse proxy's verifiëren: nginx, Caddy, HAProxy en Apache. Zie [Achter een reverse proxy](beheer-https.md#achter-een-reverse-proxy).
- [x] Controleren dat HTTPS voor beheer behouden blijft bij upgrade, rollback en herstel op zelfstandige nodes. Zie de [proef op Proxmox](verification.md#beheer-https-bij-upgrade-vernieuwing-en-rollback-op-een-zelfstandige-node).
- [x] Hetzelfde controleren op beschermde HA-paren, zoals al is gecontroleerd voor Keepalived-paren. Zie de [proef met het beveiligde paar](verification.md#beheer-https-bij-beveiligde-upgrades-en-rollback-op-proxmox).

Een lokaal uitgegeven certificaat moet eerst worden vertrouwd op de computers
waarmee je de beheerinterface gebruikt. Zie [HTTPS voor beheer](beheer-https.md).

## Voorbereid op quantumcomputers

**Wat je eraan hebt:** beheer- en HA-verkeer dat vandaag wordt opgeslagen, kan
later niet met een quantumcomputer worden ontsleuteld, zodra het
besturingssysteem hybride post-quantum-sleuteluitwisseling ondersteunt.

- [x] De onderdelen behouden die een quantumcomputer niet wezenlijk verzwakt: Corosync met aes256 en sha256, beleidssynchronisatie ondertekend met HMAC-SHA256, Werkzeug-wachtwoordhashes en TOTP-codes.
- [x] TLS 1.3 vereisen voor de beheerconsole en HA-replicatie, zodat OpenSSL hybride ML-KEM-sleuteluitwisseling kan gebruiken. Controleren dat HA-peers met verschillende versies blijven werken tijdens een rolling upgrade.
- [x] In de nginx-voorbeelden TLS 1.3 en een expliciete groepsvolgorde (`X25519MLKEM768:X25519:prime256v1`) gebruiken.
- [x] Documenteren welke ondersteunde Debian- en Ubuntu-versies OpenSSL 3.5 of later bieden, en een controle met `openssl s_client -groups X25519MLKEM768` aan het verificatierapport toevoegen.
- [x] HA-certificaten met hetzelfde sleuteltype en dezelfde sleutellengte aanmaken bij de HA-inrichting en bij certificaatvernieuwing.
- [ ] Hybride sleuteluitwisseling voor de console ook met Granian aanbieden, zodra de TLS-bibliotheek daarvan ML-KEM ondersteunt. Gunicorn doet dit al met OpenSSL 3.5.

Alleen de TLS-sleuteluitwisseling is kwetsbaar voor "harvest now, decrypt
later". OpenSSL 3.5 en nieuwer kiezen standaard hybride X25519MLKEM768, maar
alleen via TLS 1.3. Debian 13 en Ubuntu 26.04 LTS leveren OpenSSL 3.5; Debian 12,
Ubuntu 22.04 en Ubuntu 24.04 leveren OpenSSL 3.0, dat ook via TLS 1.3 klassieke
sleuteluitwisseling blijft gebruiken. Certificaten en hun handtekeningen blijven
voorlopig klassiek. Zie
[TLS 1.3 en post-quantum-sleuteluitwisseling](beheer-https.md#tls-13-en-post-quantum-sleuteluitwisseling).

## Betrouwbare beleidswijzigingen en sleutelvernieuwing

**Wat je eraan hebt:** filterregels en gedeelde instellingen komen betrouwbaar
op de andere node aan. Sleutel- en certificaatwijzigingen hebben een duidelijke
uitkomst, ook als de verbinding tussentijds wegvalt.

- [x] Automatische beleidssynchronisatie en optioneel herladen van filters met behoud van bestaande verbindingen ondersteunen.
- [x] Peersleutels en interne HA-certificaten gecontroleerd vernieuwen en daarna het vertrouwen in de oude sleutels of certificaten intrekken.
- [x] Het intrekken en opnieuw koppelen verder beveiligen, inclusief bescherming tegen hergebruik van uitnodigingen.
- [x] Herstel bij het wegschrijven van beleid verder controleren: crashes bij elke bestandsbewerking, volle schijven, gelijktijdige wijzigingen en stroomuitval tijdens het schrijven. Zie de [verificatie](verification.md#beleidspublicatie-bij-crashes-volle-schijven-gelijktijdige-schrijvers-en-stroomuitval).
- [x] Een beleidsoverdracht tussen de beveiligde labnodes onderbreken, ook met stroomuitval van B. Zie de [verificatie](verification.md#verlopen-intern-ha-certificaat-en-onderbroken-beleidsoverdrachten).
- [x] 30 dagen vooraf waarschuwen dat het interne HA-certificaat verloopt en [een verlopen certificaat vervangen](beheer.md#een-verlopen-intern-certificaat-vervangen) zonder opnieuw te koppelen.
- [x] Voor iedere beheerhandeling duidelijk registreren wie die uitvoerde en of ze is voltooid of herstel nodig heeft. HTTPS-onderhoud, clustervoorbereiding en HA-inrichting op de achtergrond krijgen nu een [uitkomstrecord](logging.md#beheeracties-op-de-achtergrond) op naam van de aanvrager.
- [x] Herladen van filters inschakelen voor nieuwe installaties, nu de betrouwbaarheidscontroles zijn afgerond. Het werkt zodra de beheerder `LogLevel Notice` kiest; zie [filters herladen](beheer.md#optioneel-filters-herladen).

Bij herladen blijven bestaande verbindingen open. Nieuwe filterregels sluiten
bestaande tunnels dus niet achteraf. Zie [Filters herladen](beheer.md#optioneel-filters-herladen).

## Duidelijker beheer via het gedeelde adres

**Wat je eraan hebt:** na een HA-overname weten welke node je beheert en waarom
je eventueel opnieuw moet inloggen.

- [x] A of B en een optioneel openbaar label tonen op het inlogscherm van beheerde HA.
- [x] In Instellingen de vaste nodeaanduiding naast de lokale VIP-status tonen.
- [x] Tijdens het inloggen bij een vastgestelde nodewissel om een nieuwe aanmelding vragen.
- [x] Een vastgestelde nodewissel op een geopende beheerpagina uitleggen en onopgeslagen invoer zichtbaar houden totdat de beheerder de console opnieuw opent.
- [x] Lokale accounts, optionele 2FA en een geopend formulier in een mobiele browser testen tijdens een gecontroleerde VIP-overname.

Accounts en sessies zijn nu lokaal. Verkeersovername maakt een account op de
andere node niet automatisch beschikbaar.

### Beleid beheren als alleen het VIP bereikbaar is

Sommige beheernetwerken geven alleen toegang tot het VIP. B kan het verkeer
blijven bedienen nadat A hersteld is, terwijl A de regels weer beheert. Een
beheerder die via het VIP op B uitkomt, kan pas een regel toevoegen als het VIP
terug is op A. Zet automatisch terugzetten aan en bereid beide nodes hierop voor;
zie [het cluster beheren via het VIP](hoge-beschikbaarheid.md#het-cluster-beheren-als-alleen-het-vip-bereikbaar-is).

- [x] A na herstel weer de voorkeursnode voor beheer maken. Ontwerp automatische terugkeer van het VIP naar A nadat de node een tijd stabiel is en quorum, fencing en actueel beleid zijn bevestigd. Test dat het VIP niet heen en weer verhuist als A steeds kort uitvalt. Zie [automatische terugkeer](hoge-beschikbaarheid.md#het-vip-automatisch-terugzetten).
- [x] Node B de filterregels laten beheren zolang A bevestigd uit staat, met één vastgelegde schrijver tegelijk en een gecontroleerde teruggave aan A. Zie [filterregels op B beheren](hoge-beschikbaarheid.md#filterregels-op-b-beheren-terwijl-a-uit-staat).
- [x] Deze overname testen op het beschermde Proxmox-paar: stroomuitval van A, de terugkeer, een conflict en opnieuw uitval tijdens de teruggave. Zie de [proef](verification.md#filterregels-op-b-beheren-terwijl-a-uit-staat).
- [x] Testen vanuit een beheernetwerk dat alleen het VIP toestaat: een regel toevoegen na de overname en na terugkeer van A, met lokale aanmelding, rolcontrole, auditregistratie en bescherming tegen dubbele publicatie. Zie de [proef](verification.md#het-cluster-beheren-via-alleen-het-vip).

Zo werkt het wijzigen van regels op B:

1. **Eén schrijver, vastgelegd door het cluster.** De gerepliceerde configuratie
   van Pacemaker legt vast welke node mag schrijven. Alleen een deel van het cluster
   met quorum kan dat wijzigen, dus beide nodes zien hetzelfde antwoord.
2. **Een beheerder neemt bewust over.** Op B kiest een systeembeheerder om de regels
   daar tijdelijk te beheren. Dit gebeurt nooit automatisch: misschien heeft B de
   laatste wijziging van A niet ontvangen.
3. **B heeft bewijs nodig dat A niet kan schrijven.** B moet quorum en het VIP hebben,
   en de hypervisor moet bevestigen dat A uit staat of door fencing is herstart
   sinds A het cluster verliet. Een onbereikbare A is geen bewijs.
4. **A wacht na elke start.** Op een beveiligd cluster blijft A na het opstarten
   alleen-lezen tot het cluster bevestigt dat A de schrijver is. A kan dus geen
   wijziging aannemen voordat A de wijzigingen op B kent.
5. **Alleen regels.** B kan filterregels wijzigen. Tinyproxy-instellingen, accounts
   en HA-instellingen houden hun huidige eigenaar.
6. **Terug zonder stil verlies.** Is A terug, dan biedt B zijn regels aan, met de versie
   waarop ze zijn gebaseerd. A accepteert ze alleen als A zelf niets nieuwers heeft
   gepubliceerd, en wordt pas dan weer de schrijver. Anders vergelijkt een beheerder
   beide versies en maakt een keuze.

Pacemaker combineert de voorkeur voor een node met de score voor het behouden
van de huidige eigenaar. Met de huidige instellingen weegt behoud op een
gezonde B zwaarder dan de voorkeur voor A. Terugkeer van het VIP en overdracht
van schrijfrechten zijn aparte handelingen. [Plaatsing in Pacemaker](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/constraints.html) · [Fencing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/fencing.html)

## Een console die werkt als een werkplek

**Wat je ermee wint:** nodes, regels en logs naast elkaar beheren, in een
webconsole die aanvoelt als de beheeromgeving van een hypervisor, op grote en
kleine schermen.

- [x] Dialogen verplaatsen aan hun titelbalk op brede schermen. Ze blijven binnen het browservenster, openen opnieuw in het midden en keren met een dubbelklik terug naar het midden. Op smalle schermen staan ze vast.
- [x] Het zwevende logvenster van grootte veranderen en de grootte per browser onthouden.
- [x] Het logvenster onderaan de pagina vastzetten, zodat je logs kunt volgen terwijl je regels of instellingen wijzigt. Het paneel behoudt zijn hoogte en blijft open tussen pagina's in hetzelfde tabblad.
- [x] Eén clusteroverzicht tonen op de pagina Overzicht met beide nodes, de VIP-eigenaar, beschermingsstatus en beleidssynchronisatie, met een koppeling naar de HA-instellingen voor systeembeheerders.
- [x] Vensters verplaatsen met Alt+Shift+pijltjestoetsen, terugzetten naar het midden met Alt+Shift+Home en de hoogte van het vastgezette logpaneel wijzigen met de pijltjestoetsen op de bovenrand.
- [x] Het zwevende logvenster met het toetsenbord vergroten of verkleinen, met een knop voor de venstergrootte naast de dockknop.
- [x] Pagina's, instellingen en acties vinden met Ctrl+K, en vanaf elke pagina de filterregels doorzoeken.
- [x] Recente wijzigingen naast de regels tonen, en de regels op soort filteren met de tellers boven de lijst.
- [x] [Bekijken wat er in de regels is gewijzigd en terugkeren naar een eerdere versie](werkinstructie.md#regelwijzigingen-bekijken-en-terugdraaien).
- [x] [Je eigen naam, accentkleur en logo](beheer.md#je-eigen-huisstijl-gebruiken) instellen voor de console en de aanmeldpagina.
- [x] Functies die nog niet beschikbaar zijn als gepland markeren, met uitleg over wat je intussen kunt gebruiken.

Vensters blijven dialogen met de bestaande bevestiging bij niet-opgeslagen
invoer; verplaatsen verandert niet wat een rol mag doen.

## Een volledige node back-uppen en terugzetten

**Wat heb je eraan?** Je downloadt één bestand met alles wat je hebt ingesteld en
zet dat terug na een fout of op een nieuwe server.

- [x] **Eén bestand:** filterregels, de proxyconfiguratie, overdraagbare serverinstellingen, de huisstijl en accounts met hun rollen, met de versie waarmee het is gemaakt.
- [x] **Geheimen alleen versleuteld:** wachtwoordhashes, 2FA-sleutels en proxywachtwoorden gaan alleen mee in een back-up met een wachtwoordzin.
- [x] **Bekijken vóór terugzetten:** zie wat er verandert, kies de onderdelen en bevestig met je wachtwoord. Mislukt het toepassen, dan keert de node terug naar de vorige toestand.
- [x] **Veilig op een andere server:** het luisteradres, certificaten, het anti-lockoutprofiel en de HA-koppeling horen bij de machine en staan niet in het bestand.
- [x] **Zelf onderdelen kiezen:** laat bijvoorbeeld de filterregels weg om alleen de instellingen te kopiëren.
- [x] **Serverinstellingen in de console:** de updateserver, [inlogbeveiliging en privacy](beheer.md#inlogbeveiliging-en-privacy) wijzigen en terugzetten.
- [ ] **Overige serverinstellingen:** ook bewaartermijnen en de andere instellingen uit `.env` in de console wijzigen. Voorlopig toont de console de regels die je instelt.
- [ ] **Geplande back-ups:** regelmatig een versleutelde back-up maken en buiten de node bewaren.

Zie [back-uppen en terugzetten vanuit de console](beheer.md#back-uppen-en-terugzetten-vanuit-de-console).

## Geabonneerde filterlijsten

**Wat je ermee wint:** net als bij een DNS-filter zoals AdGuard Home of Pi-hole
abonneer je je via een URL op een of meer allow- of blocklijsten, met een
verversingsinterval. ProxyPermit zet ze om in Tinyproxy-regels, houdt je eigen
regels gescheiden en laat je domeinen uitsluiten van elke lijst. Een
geïmporteerde vermelding komt nooit ongecontroleerd in de regels terecht.

Er is nog niets gebouwd. Deze sectie legt het onderzoek en het voorgestelde
ontwerp vast.

### Wat Tinyproxy toelaat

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

### Metingen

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

### Voorgesteld ontwerp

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

### Squid als optionele engine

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

Open vragen vóór de uitvoering: welke rol bronnen beheert en welke
uitsluitingen, of URL-filtering (`FilterURLs`) wordt ondersteund, en of een
abonnement de modus van de node mag wijzigen.
[Filters in AdGuard Home](https://deepwiki.com/AdguardTeam/AdGuardHome/4.2-filter-lists-and-custom-rules) · [Adblock-syntaxis](https://adguard-dns.io/kb/general/dns-filtering-syntax/) · [Lijsten en voorrang in Pi-hole](https://docs.pi-hole.net/database/domain-database/) · [Allowlist en denylist in Pi-hole](https://docs.pi-hole.net/guides/misc/allowlist-denylist/) · [Tinyproxy en grote configuraties](https://sabotage-linux.neocities.org/blog/7) · [Squid-audit 2023](https://joshua.hu/squid-security-audit-35-0days-45-exploits) · [Squid-adviezen 2026](https://ml-archives.squid-cache.org/squid-announce/2026-March/000179.html)

## Later te onderzoeken

Dit zijn ontwerponderwerpen; de uiteindelijke uitvoering staat nog niet vast.

- [ ] **Optionele accountsynchronisatie:** gebruikers op meerdere nodes beheren, met expliciete keuzes bij bestaande gebruikersnamen en behoud van lokale herstelaccounts. Wachtwoorden en 2FA-instellingen mogen niet ongemerkt worden overschreven.
- [x] **Updatemelding:** systeembeheerders zien dat er een nieuwere release is, via een instelbare releasebron, zodat een fork of een opvolgende beheerder installaties naar de eigen releases kan laten kijken. De dagelijkse controle kan uit voor offline netwerken en installeert nooit zelf iets.
- [x] **Begeleide updates:** een door de maker ondertekende release [vanuit de console](beheer.md#bijwerken-vanuit-de-console) installeren, na een expliciete actie van een beheerder. Beschermde clusters houden hun rollende onderhoudsprocedure.
- [ ] **Post-quantumcertificaten (ML-DSA):** beheer- en HA-certificaten omzetten zodra browsers, OpenSSL en de ondersteunde distributies ze breed ondersteunen.
- [ ] **Aanvullende berichtondertekening:** beoordelen of dit de bestaande beveiligde synchronisatie aantoonbaar versterkt en wat dit betekent voor sleutelbeheer en herstel.

## Meedenken of bijdragen

Meld een reproduceerbaar probleem of bespreek een voorstel via
[GitHub-issues](https://github.com/Dantdmnl/ProxyPermit/issues). Beschrijf wat je
probeert te doen, de gebruikte versie en of het om een zelfstandige node of HA
gaat. Deel geen wachtwoorden, koppelcodes, sleutels of onbewerkte privatelogs.
