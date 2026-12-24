# Verificatierapport

[English](../en/verification.md) · [Documentatie](README.md)

## 24 december 2026: het releasearchief van 1.4.4 op een zelfstandige server

Een wegwerpserver met Ubuntu 24.04 draaide het gepubliceerde archief van 1.4.3 en een lokaal
gebouwd archief van 1.4.4, met HTTPS en een allowlist. Elke stap eindigde met een aanmelding
in de console en een toegestaan en een geblokkeerd verzoek via Tinyproxy.

| Stap | Resultaat |
| --- | --- |
| Schone installatie van 1.4.3 met drie regels | Geslaagd |
| Bijwerken naar 1.4.4 | Regels en Tinyproxy-configuratie ongewijzigd; adrescontrole, twee regels tegelijk verwijderen en dat ongedaan maken werkten |
| Terugdraaien naar 1.4.3 | Geslaagd; dezelfde configuratie en regels |
| Verwijderen met `--purge` | Geen mislukte of achtergebleven diensten; SSH en de firewallregel daarvoor bleven |
| Schone installatie van 1.4.4 | Geslaagd, met de nieuwe functies |
| Verwijderen en direct opnieuw installeren | Geslaagd |
| Acht regelwijzigingen binnen een seconde | Twee herstarts; de proxy bleef draaien |
| Acht regelwijzigingen, elke 0,8 seconde één | Acht herstarts; de proxy bleef draaien |

De eerste ronde vond twee fouten die deze release oplost. Na snelle regelwijzigingen
weigerde systemd om Tinyproxy opnieuw te starten (`start-limit-hit`), waardoor de proxy
gestopt bleef; 1.4.3 heeft deze fout ook. Een nieuwe installatie direct na het verwijderen
meldde dat de consolepoort in gebruik was.

Het geteste archief heeft deze SHA-256-controlesom. Het gepubliceerde archief verschilt
daarvan alleen in dit verslag:

```text
8f86e9e3c9a2a7587acdacf78e184ba66a5546ad10cf8c914bf503041f9d7eff
```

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

Na de [correctie](hoge-beschikbaarheid.md#pacemaker-is-gestopt-na-een-storing) is dezelfde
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
[kortere beveiligde start](hoge-beschikbaarheid.md#kortere-start-van-het-vip-op-een-beveiligd-cluster)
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

## 21 december 2026

### Release 1.4.3 op wegwerp-VM's in Proxmox

Het kandidaatarchief is gebouwd vanaf de releasecommit en op elke VM met
`sha256sum -c` gecontroleerd. Het gepubliceerde archief
(`908fbe6426634ec3f6af75c67c89d3c920594429d644d769a02b78349eb24a04`) heeft
dezelfde inhoud; het verschilt van de lokale Windows-build alleen in
regeleinden en één uitvoerbit.

| Test | Platform | Resultaat |
| --- | --- | --- |
| Upgrade 1.4.2 → 1.4.3 | Standalone 8105, HTTPS-console met Granian | Aanmelden, filterlijst en Tinyproxy ongewijzigd; `google.com` toegestaan, `example.com` geblokkeerd; TLS 1.2 nu geweigerd, TLS 1.3 geaccepteerd; geen dubbele `.env`-sleutels |
| Rollback naar 1.4.2 | Dezelfde VM | 1.4.2 actief, TLS 1.2 weer geaccepteerd, nieuwe timers verwijderd, aanmelden en beleid intact |
| Rolling upgrade naar 1.4.3 | Beveiligd paar 8104/8107 | Beide nodes op 1.4.3, `protected` met standby `available`, proxy bediend via het VIP |
| Uninstall van 1.4.0-dev.2 met `--purge` | Ubuntu 24.04-VM 8100 | Gegevens verwijderd; SSH en de vaste beheerregels behouden; nieuwe SSH-sessie werkte |
| Schone installatie van 1.4.3 | Dezelfde VM, HTTP op loopback | Fout wachtwoord geweigerd, admin-aanmelding geaccepteerd; een regel uit de console liet `kernel.org` toe (403 → 301) terwijl `example.com` geblokkeerd bleef; auditregels voor aanmelding, regel en activering |
| Uninstall van 1.4.3 | Dezelfde VM | Services en timers verwijderd; SSH en de firewallregel behouden; bewaarde logs houden hun retentietimers |

De purge liet de Tinyproxy-configuratie staan, zoals gedocumenteerd, waardoor
de schone installatie met de eerdere filterlijst begon. De installatiehandleiding
vermeldt dat nu. Daarna is VM 8100 teruggezet naar de snapshot van vóór de test.

### Automatische terugkeer van het VIP op het beveiligde Proxmox-paar

Beide nodes zijn bijgewerkt naar de feature-branch, A eerst. A kreeg
`VIP_AUTO_RETURN=true` met de kortste vertraging van 5 minuten, en een probe op
de witness stuurde elke seconde een proxyverzoek via het VIP.

| Stap | Resultaat |
| --- | --- |
| VIP naar B verplaatst via een tijdelijke standby van A | A begon zijn wachttijd bij de eerste controle na de standby |
| Einde van de wachttijd | A nam het VIP na precies 5 minuten terug; 2 probeverzoeken gemist (ongeveer 5 s); geen tijdelijke regel achtergebleven |
| Gesimuleerde VIP-fout op A binnen het uur (`crm_resource --fail`) | VIP op B; A schortte de automatische terugkeer bij de volgende controle op en legde `cluster_vip_auto_return_suspended` vast |
| Fout op A opgeruimd | het VIP bleef op B zolang de terugkeer was opgeschort |
| `cluster_vip return-to-a` | VIP op A, opschorting opgeheven |

Het auditlog schreef de automatische gebeurtenissen toe aan `automatic`. Daarna
is de instelling weer verwijderd. De gezondheidscontrole die elke minuut draait,
schreef per minuut twee PAM-sessieregels naar het log; de console verbergt die
nu als routine.

### Ontbrekende standby op het beveiligde Proxmox-paar

Het paar (A 8104, B 8107, witness 8106) is met
`--upgrade --cluster-maintenance` bijgewerkt naar de main-branch, A eerst. A
legde elke 2 seconden de waarde `standby` uit zijn statusexport vast. De
statuslezer van de console gaf dezelfde waarde.

| Situatie | Status op A | Proxy via het VIP |
| --- | --- | --- |
| Beide nodes online | `protected`, standby `available` | bediend |
| B in standby tijdens de upgrade | `protected`, standby `standby` | bediend door A |
| B uitgeschakeld via de Proxmox-API | `protected`, standby `offline` | bediend door A |
| B weer gestart | standby `available` na terugkeer in het cluster | bediend door A |
| Gesimuleerde VIP-fout op B (`crm_resource --fail`) | `protected`, standby `excluded` | bediend door A |
| Na `crm_resource --cleanup` | standby `available` | bediend door A |

Vóór deze wijziging meldde A in al deze situaties alleen `protected`. Door de
fout stond de bescherming enkele seconden op `degraded`, tot Pacemaker die had
afgehandeld.

### Partities, stroomuitval en een lange afwezigheid op het beveiligde Proxmox-paar

Het beveiligde paar (A 8104, B 8107, witness 8106) is eerst met
`--upgrade --cluster-maintenance` bijgewerkt naar de main-branch, eerst A.
Beide upgrades vervingen de VIP-agent, omdat die overeenkwam met de vorige
release. De upgrade van B verplaatste het VIP naar A, en de controle miste
2 verzoeken (ongeveer 4 seconden). Daarna kreeg de CIB de VIP-monitor van
20 seconden, en de eigen vergelijking van ProxyPermit herkende het resultaat als
de eigen configuratie. Tijdens alle tests stuurde een controle op de witness
elke seconde een proxyverzoek via het VIP.

Voor een partitie blokkeerde een nftables-tabel op één node alleen Corosync
(UDP 5405) en het quorumapparaat (TCP 5403). SSH bleef bereikbaar, en de tabel
verdween met de herstart van de gefencete node.

| Test | Lidmaatschap verloren | Gefenced | VIP weer bediend | Gemiste proxyverzoeken |
| --- | --- | --- | --- | --- |
| Partitie van B, zonder VIP | na 6,3 s | na 16 s (fence 2,5 s) | bleef op A | geen |
| Partitie van A, de VIP-eigenaar | na 6,4 s | na 15 s (fence 3 s) | op B na 21 s | 2 (ongeveer 5 s) |
| Harde stop van B, de VIP-eigenaar | na ongeveer 5 s | na ongeveer 12 s (fence 0,7 s) | op A na ongeveer 17 s | 6 (ongeveer 16 s) |

Een afgesneden VIP-eigenaar bleef bedienen tot hij werd gefenced, dus de proxy
was alleen onbereikbaar tussen het uitschakelen en de start van het VIP op de
andere node. In elke test zette de andere node de node zonder quorum uit, en
het VIP werd nooit dubbel bediend. Elke gefencete node is via de Proxmox-API
gestart en sloot na 40 tot 52 seconden weer aan, zonder het VIP terug te nemen.

Na de harde stop bleef B 15 minuten uit. A hield quorum met de witness, en de
controle miste geen verzoeken. B sloot 47 seconden na de start weer aan, het VIP
bleef op A, beide nodes meldden `protected` met een geldige fencingsleutel, en
het beleid van B was `synchronized` op de revisie van A.

Twee punten voor vervolgwerk kwamen naar voren:

- In alle drie de tests vroeg Pacemaker ongeveer 6 seconden na het verlies van
  het lid om fencing, en de start van het VIP duurde daarna nog 5 tot
  6 seconden, terwijl Keepalived als back-up wachtte. Samen verklaren deze het
  grootste deel van de 16 seconden zonder proxy na stroomuitval.
- Terwijl B uit stond, meldde A de clusterbescherming als `protected`. Die status
  betekent dat geen onveilige overname mogelijk is, niet dat er een standby
  beschikbaar is. De console toonde de andere node als zonder contact, maar het
  label van de bescherming zei niet dat failover onmogelijk was.

## 19 december 2026

### Time-outs van de VIP-monitor herleid tot gepauzeerde gasten

De Pacemaker-logs van het beveiligde Proxmox-paar (A 8104, B 8107, elk 1 vCPU
en 2 GB) bevatten sinds 22 november zes time-outs van de VIP-monitor van
10 seconden, en op 18 december een gezondheidscontrole die haar grens van
2 seconden overschreed. Die laatste fout verplaatste het VIP naar B. Zonder
fouttime-out in de lab-CIB bleef A tot 19 december uitgesloten.

- Een monitorrun duurt normaal 0,1 tot 0,7 seconden, en de
  gezondheidscontrole ongeveer 0,1 seconde.
- Vóór elke time-out is het journal van de gast 15 tot 38 seconden stil. De
  statustimer van 5 seconden ging niet af en een statusrun duurde 16 seconden
  in plaats van minder dan 1. Om 16:02 op 13 december meldde de kernel van de
  gast workqueue-taken die de CPU langer dan 10 ms vasthielden.
- De maxima per 30 minuten van de host tonen CPU-drukte bij de voorvallen in
  november (84% bezet, CPU-druk 18% tegenover een mediaan van 17% en 1,1) en
  tijdens de upgrades van 13 december (75%). Bij de voorvallen van 6 december
  was in deze grove metingen geen druk op de host te zien. De eigen CPU-druk
  van de gasten is in rust 6 tot 13%.
- Proxmox maakte op die momenten geen back-up of snapshot van deze VM's.

Conclusie: de gasten met 1 vCPU pauzeerden, meestal door drukte op de host, en
één pauze van meer dan 2 seconden was genoeg voor een failover. De agent geeft
een vastgelopen gezondheidscontrole nu nog één poging en beëindigt een
verlopen opdracht met haar hele procesgroep. Eerder kon een kleinkind dat de
uitvoerpipe openhield een run onbeperkt verlengen. Nieuwe clusters geven de
monitor 20 seconden, en de HA-documentatie raadt minstens 2 vCPU's aan.

Op het labpaar is `failure-timeout=10min` toegevoegd aan de eigen attributenset
van ProxyPermit en zijn de fouten van A opgeschoond; het VIP bleef op B en beide
nodes meldden `protected`. Het gedocumenteerde commando voor de time-out maakte
een aparte attributenset aan die ProxyPermit niet herkende; het noemt nu de set
en het attribuut, en de volgorde van attributen maakt niet meer uit. De monitor
van de nieuwe agent draaide 20 keer per node met de verwachte uitkomsten (A niet
actief, B actief) in een mediaan van 0,1 en 0,2 seconden. De lab-CIB houdt de
monitor van 10 seconden tot de nodes de nieuwe release draaien.

### Beleidspublicatie bij crashes, volle schijven, gelijktijdige schrijvers en stroomuitval

`scripts/dev/check_policy_faults.py` publiceert een paar van configuratie en
filter zoals de console dat doet, op geïsoleerde bestanden. In WSL en op de
labnode 8105:

- **Crashes:** de publicatie werd met `os._exit` gestopt vóór elk van haar 45
  bestandsbewerkingen, waarna het herstel bij het starten draaide. Dat liet 38
  keer het volledige vorige paar en 7 keer het volledige nieuwe paar achter,
  nooit een mengvorm. Een volgende publicatie slaagde elke keer. Twee fouten
  zijn gevonden en opgelost. Een concept dat achterbleef na een crash na de
  activering, blokkeerde de volgende publicatie als gewijzigd buiten
  ProxyPermit. Tijdelijke bestanden en ongebruikte rollbackkopieën stapelden
  zich op in `/etc/tinyproxy`.
- **Volle schijf:** een geïnjecteerde ENOSPC bij elk van de 45 bewerkingen hield
  een volledig paar actief. Fouten na de activering meldden eerder een
  algemene opslagfout terwijl het nieuwe beleid al draaide. Fouten bij het
  opruimen laten een publicatie niet meer mislukken. Een fout bij de
  vastleggingsstap meldt nu dat het nieuwe beleid actief maar onbevestigd is.
  Op een echte tmpfs van 256 KiB mislukten 40 publicaties door ruimtegebrek en
  bleef het vorige paar actief.
- **Gelijktijdige schrijvers:** 6, 8 en 10 processen publiceerden vanaf
  dezelfde revisie en probeerden het opnieuw bij conflicten. Elk activeerde
  één volledig paar, in een lineaire volgorde.
- **Stroomuitval:** op 8105 publiceerde de controle doorlopend genummerd
  beleid, en `echo b > /proc/sysrq-trigger` herstartte de VM zonder de
  paginacache weg te schrijven. Dat gebeurde vier keer, na 4 tot 20 seconden en
  21 tot 238 bevestigde publicaties. Elke keer was het actieve paar volledig en
  niet ouder dan de laatst bevestigde publicatie. Twee keer viel de onderbreking
  midden in een publicatie en zette het herstel het vorige paar terug. Tinyproxy
  en ProxyPermit startten normaal. De Proxmox-API is niet gebruikt, omdat 8105
  geen markering als wegwerplab heeft.

## 13 december 2026

### Beheer-HTTPS bij beveiligde upgrades en rollback op Proxmox

Het beveiligde Proxmox-paar (A 8104, B 8107) is met `--upgrade --cluster-maintenance`
bijgewerkt van 1.4.1 naar een bronarchief van de main-branch, eerst B. Een
controle op de witness stuurde ongeveer elke seconde een proxyverzoek via het
VIP. De upgrade van B, zonder VIP, gaf geen mislukte verzoeken; bij de upgrade
van A ging het VIP naar B en was de proxy ongeveer 5 seconden onbereikbaar. De
`.env`-bestanden bleven byte voor byte gelijk; op B stonden al vier eerdere
migratieblokken.

Daarna zette `management_tls enable --dns localhost --ip 127.0.0.1 --apply`
elke loopbackconsole om naar HTTPS met een eigen node-CA, zonder luisteradres
of clusterstatus te wijzigen. Op B, dat het VIP had:

- een tweede beveiligde upgrade verplaatste het VIP naar A met ongeveer
  5 seconden zonder proxy en behield de certificaatvingerafdruk;
- een geforceerde vernieuwing gaf een nieuw certificaat onder dezelfde CA;
- een beveiligde rollback met de back-up van die upgrade behield het vernieuwde
  certificaat, HTTPS en `/connection` (204), zonder onderbreking van de proxy;
- `management_tls recover --apply` zonder openstaande actie veranderde niets.

Daarna meldden beide nodes `protected` met een geldig token en zonder
fouttellers. `cluster_maintenance --recover` zonder lokaal controlepunt weigerde
met alleen een algemene melding; die noemt nu het ontbrekende controlepunt.

### Beheer-HTTPS bij upgrade, vernieuwing en rollback op een zelfstandige node

De zelfstandige node 8105 op Proxmox draaide 1.4.2 met Granian en directe HTTPS
op 10.0.0.240:8444, met een lokale CA en actieve UFW. De node is bijgewerkt
vanuit een bronarchief van de main-branch: de releasecontroles slaagden
(503 tests), luisteradres, schema en certificaatvingerafdruk bleven gelijk,
`/connection` antwoordde 204 met controle tegen de node-CA en TLS 1.2 werd
voortaan geweigerd. De vernieuwingstimer bleef actief en de needrestart-drop-in
werd geplaatst. Een geforceerde vernieuwing (`renew --force --apply`) gaf een
nieuw servercertificaat onder dezelfde CA zonder verdere wijzigingen. Een
rollback met de back-up van de upgrade zette release 1.4.2 terug en verwijderde
de drop-in; het vernieuwde certificaat bleef gekoppeld en HTTPS bleef werken.
`management_tls recover --apply` zonder openstaande actie veranderde niets.

De upgrade voegde de instellingen die al in `.env` stonden nog een keer toe,
onder een tweede migratiekop. De waarden waren gelijk, maar het bestand werd bij
elke upgrade langer, en een latere dubbele regel overschrijft een aanpassing van
de beheerder in de eerste. De installer voegt nu alleen instellingen toe
waarvan de werkelijke waarde verandert. Op het beveiligde Proxmox-paar stonden
drie regels met `APP_SERVER`.

### VIP onbereikbaar na automatische updates op een beveiligd Proxmox-paar

Het beveiligde Proxmox-paar (A 8104, B 8107, beide 1.4.1) draaide sinds
5 december zonder toezicht. De lokale fencingtokens verliepen op 7 december om
20:57 UTC; Instellingen meldde dat vanaf dat moment, maar niemand keek ernaar,
en de fencingresource startte op 9 en 12 december op geen van beide nodes.
Op 10 december om 06:59 UTC werkte unattended-upgrades dbus en libc bij op B,
de eigenaar van het VIP. needrestart herstartte daarna binnen 23 seconden twee
keer `pacemaker.service` en `keepalived.service` op B. B gaf het VIP netjes
vrij, maar A kon het niet overnemen: één VIP-monitortime-out op A van
6 december telde nog mee voor `migration-threshold=1`. Pacemaker probeerde B
daarna tussen 07:00 en 07:15 tien keer uit te schakelen; elke poging liep vast
op het verlopen token. Van 06:59:57 tot B rond 07:20 weer aansloot had geen
enkele node het VIP, ongeveer 20 minuten. Op 13 december stond het VIP op B,
was A nog uitgesloten en was de fencingresource gestopt.

ProxyPermit waarschuwt nu zeven dagen voordat een lokaal fencingtoken verloopt,
nieuwe clusters laten een VIP-fout na 10 minuten verlopen en beheerde
installaties voorkomen dat needrestart Pacemaker, Corosync, het quorumapparaat
en Keepalived herstart. Zie
[Fouttime-out en automatische updates](hoge-beschikbaarheid.md#fouttime-out-en-automatische-updates).
Herstel op dezelfde dag: de OS-beheerder verlengde beide tokens op Proxmox met
30 dagen zonder hun waarde te wijzigen, en alleen het veld `expires` van elk
lokaal root-profiel werd bijgewerkt. De agent meldde elke andere node als `ON`.
Na het vastleggen van de fouttellers zijn eerst de fencingresource en daarna
alleen de VIP-monitorfout van A opgeschoond. Fencing startte op A, er bleven
geen fouttellers over, het VIP bleef op B en beide nodes meldden `protected`
met een geldig token. De tien mislukte fencingacties blijven als bewijs in de
geschiedenis van Pacemaker staan.

Daarna volgde de uitschakeltest. Een controle op A stuurde ongeveer elke seconde
een proxyverzoek via het VIP. Om 14:20:21 UTC liet `stonith_admin --fence` op A
Pacemaker node B uitschakelen, de eigenaar van het VIP. De agent schakelde
VM 8107 in 8 seconden uit en Proxmox meldde de VM als gestopt. Het VIP startte
om 14:20:40 op A. De controle mislukte van 14:20:22 tot 14:20:34 en slaagde
weer vanaf 14:20:36: ongeveer 14 seconden zonder proxy. Daarna is VM 8107 via
de Proxmox-API gestart en sloot B na ongeveer 50 seconden weer aan; het VIP
bleef op A. Er kwamen geen nieuwe fouttellers bij, ProxyPermit, Tinyproxy en de
clusterdiensten op B waren actief en beide nodes meldden `protected` met een
geldig token. De klok van de Proxmox-host liep ongeveer twee minuten achter op
de nodes; houd bij het vergelijken van host- en gastlogs rekening met dat
verschil.

## 6 december 2026

### TLS 1.3 en hybride post-quantum-sleuteluitwisseling

Op Ubuntu 26.04.1 LTS met OpenSSL 3.5.5 (WSL) is elke listener vanuit de
werkmap gestart met een gegenereerd RSA 3072-certificaat en getest met
`openssl s_client`:

| Listener | Client met TLS 1.2 | `-tls1_3 -groups X25519MLKEM768` |
| --- | --- | --- |
| HA-endpoint: Gunicorn in de releasemap zonder `--config` | Geweigerd (protocol-version-alert) | TLS 1.3, X25519MLKEM768 |
| Console: Gunicorn met `deploy/gunicorn.conf.py` | Geweigerd | TLS 1.3, X25519MLKEM768 |
| Console met `MANAGER_TLS_MIN_VERSION=1.2` | Geaccepteerd | TLS 1.3, X25519MLKEM768 |
| Console: Granian 2.8.9 | Geweigerd | Handshake mislukt; een standaardclient kreeg TLS 1.3 met X25519 |

Met `MANAGER_TLS_MIN_VERSION=1.0` stopte Gunicorn bij het starten met
`MANAGER_TLS_MIN_VERSION must be 1.3 or 1.2.`. Op de Ubuntu 24.04-labnode
(OpenSSL 3.0.13) werd de groepslijst `X25519MLKEM768:X25519:prime256v1`
geweigerd, ook met een `?`-prefix. Daarom staat die regel in de nginx-voorbeelden
als commentaar. De nginx-voorbeelden zelf zijn niet gestart.

De geautomatiseerde tests verbinden de nieuwe HA-client met een server die TLS 1.2
en 1.3 accepteert, zoals een eerdere release, en bevestigen TLS 1.3 voor beide
handshakes. Een server die alleen TLS 1.2 kent, wordt geweigerd voordat de pin
wordt gecontroleerd of het bearertoken wordt verstuurd.

## 5 december 2026

### Begeleide vervanging van de standby op Proxmox met een verse VM

Het Proxmox-labcluster (node A, standby B en een witness-VM) verving zijn
standby door een nieuw aangemaakte VM, uitsluitend met de begeleide stappen van
`cluster_replace`. Vooraf zijn A en B bijgewerkt via
`--upgrade --cluster-maintenance`; het VIP bleef bereikbaar en alle
releasecontroles slaagden.

1. De oude B werd uitgezet. `status` op A stelde `retarget` voor; de
   fencinghelper van het lab verplaatste fencing naar de nieuwe VM en
   `retarget-fencing` bevestigde de aan/uit-status met het eigen token van A.
2. Daarna volgden `bundle` op A en een standaardinstallatie en koppeling op de
   nieuwe B. Het gebundelde beleid was gesynchroniseerd voordat `join` het
   accepteerde.
3. `join` weigerde achtereenvolgens, telkens met de volgende concrete stap: de
   firewall stond uit, de pakketvoorbereiding ontbrak, de fencingagent ontbrak
   en de Proxmox-nodenaam was niet op te zoeken. Daarna reserveerde hij
   Keepalived, opende de clusterpoorten en installeerde de clusterbestanden met
   Corosync gestopt.
4. Vervolgens `prepare-key` en `install-key`. `rotate-key` met een verkeerde
   hash werd geweigerd; de echte rotatie duurde zes seconden en liet het cluster
   quoraat met drie stemmen, met het VIP op A.
5. `start-cluster` op B en `finish` op A meldden volledige bescherming.

Een probe op de witness vroeg elke drie seconden de proxy op via het VIP. Alle
2.247 verzoeken tijdens de vervanging slaagden. Na het hard uitzetten van A
fencete B node A met zijn eigen nieuwe token en nam het VIP na ongeveer twaalf
seconden over (vijf mislukte probes). Nadat A weer was gestart, kwamen beide
nodes terug en zette `cluster_vip return-to-a` het VIP terug met ongeveer drie
seconden onderbreking, zonder achtergebleven locatieregel.

De proef leverde deze verbeteringen op: geïsoleerde ledenregistraties in de
clustertests, zodat updates na een vervanging hun releasecontroles niet meer
laten mislukken; acceptatie van de OS-standaardrechten van de
qdevice-certificaatopslag; duidelijke aanwijzingen bij ontbrekende
pakketvoorbereiding of fencingagent; en `join --token` dat met hetzelfde token
herhaald kan worden.

### Definitieve vervanging van de stand-bynode op Proxmox

Het beschermde migratiepaar op Proxmox was zijn oorspronkelijke B (VM 8105)
kwijt. A (VM 8104) had nog twee stemmen en verbinding met de witness, maar
`WaitForAll` blokkeerde quorum en het VIP stond stil. VM 8108 verving B met
dezelfde naam en hetzelfde adres. Alle drie de guests hadden vóór de proef een
snapshot.

| Tijd (UTC) | Stap en resultaat |
| --- | --- |
| 16:34 | De geauthenticeerde fencingagent van A meldde `Status: OFF` voor VM 8105. Alleen op A is `quorum.cancel_wait_for_all` tijdelijk ingesteld. Na 13 seconden had A quorum, schakelde Pacemaker de oude B via de agent uit en startte het VIP op A. |
| 16:39 | VM 8108 kreeg dezelfde release 1.4.0-dev.1 als A en is geïnstalleerd als HA-node B. Keepalived bleef daar BACKUP; A hield het VIP. |
| 16:43 | Op A maakte het intrekken van de koppeling de replicatiesleutel van de oude B ongeldig. Een nieuwe koppelcode werd op 8108 geweigerd totdat de klok gelijk liep: 8108 liep twee minuten achter omdat de standaard-NTP-servers vanuit het labnetwerk onbereikbaar waren. |
| 16:45 | Na het aansluiten paste 8108 de revisie van A toe. Een nieuwe toegestane bestemming die op A is gepubliceerd, stond binnen 9 seconden op 8108. Beide allowlists hadden dezelfde controlesom. Via het VIP gaf de toegestane bestemming 200 en een andere bestemming 403. |
| 16:47 | Als root op de Proxmox-host trok `scripts/dev/proxmox_fencing.py --replace-b 8108` eerst het token van de oude B in. Daarna verplaatste het de peer-only bevoegdheid van A van 8105 naar 8108 en maakte het voor 8108 een nieuw token, beperkt tot VM 8104. Het lokale profiel van A en de hosttoewijzing in Pacemaker zijn bijgewerkt naar 8108. |
| 16:53 | Met Pacemaker in onderhoudsmodus kregen A en 8108 een nieuwe Corosync-sleutel en zijn beide transports gestart. Het cluster had quorum met drie stemmen en een met TLS geauthenticeerde witness. Alle 168 clientverzoeken via het VIP tijdens de herstart gaven 200. |
| 16:55 | Na het beëindigen van de onderhoudsmodus en het wissen van het bewaarde standby-kenmerk van de oude B meldden beide nodes `protected` met één VIP-eigenaar. |
| 16:58 | A is via Proxmox abrupt uitgeschakeld. 8108 schakelde A uit met zijn eigen token en nam het VIP over. Clients hadden ongeveer 17 seconden geen proxyverbinding. Na het herstarten van A waren beide nodes online en bleef het VIP op 8108. |

Proxmox weigerde het token van de oude B met HTTP 401 en accepteerde het
nieuwe token. De oude VM heeft nog het eerdere clientcertificaat voor de
witness; qnetd kan dat niet intrekken. Zonder de nieuwe Corosync-sleutel kan
die VM niet meer aan het cluster deelnemen. Laat haar uitgeschakeld en
vernietig haar schijf zodra de vervanging is geaccepteerd.

De proef bracht deze tekortkomingen aan het licht:

- Een HA-installatie van node B via de commandoregel maakte de timer voor
  het ophalen van beleid niet aan. Koppelen lukte, maar er werd geen beleid
  toegepast totdat de timer was toegevoegd zoals de webinrichting dat doet.
- De foutmelding bij koppelen zei niet dat een klokverschil de oorzaak was.
- `pcs property set` voegde een tweede eigenschap `maintenance-mode` toe.
  ProxyPermit behandelt dubbele clustereigenschappen als onveilig en meldde
  `degraded` totdat de extra eigenschap was verwijderd.
- 8108 had het pakket met de fencingbibliotheek en een hostvermelding voor de
  Proxmox-API-naam nodig voordat de vastgepinde fencingagent kon worden
  geïnstalleerd.
- De clusternaam wordt afgeleid van het plan, inclusief het VM-ID van B.
  Daarom zijn de bestaande naam en het witnesscertificaat van A overgenomen.
  Het opgeslagen plan op A noemt nog VM 8105.

Deze stappen zijn handmatig uitgevoerd. Een begeleide vervangingsworkflow met
deze controles staat nog open.

## 30 november 2026

### Vervangende VM en quorumcontrole op Proxmox

Om 21:55 UTC was VM 8108 via SSH bereikbaar op het adres van de stand-bynode.
De vastgelegde hostsleutel kwam overeen, cloud-init was klaar en de guest
agent draaide. Proxmox bevestigde dat VM's 8105 en 8107 uitstonden voordat
8108 startte.

De alleen-lezen vervangingscontrole op A gaf `waiting-for-quorum`. A had twee
stemmen en verbinding met de witness, maar Corosync blokkeerde quorum door
`WaitForAll`. A voerde het VIP niet. De controle bevestigde ook dat een nieuwe
installatie met het vervangingsplan een andere clusteridentiteit zou krijgen
bij de witness. VM 8108 bleef buiten het cluster. Het intrekken van de oude
toegang, beleidssynchronisatie en VIP-overname door 8108 zijn nog onbeproefd.

### Lokale proef met het releasearchief voor 1.4.0

Een geïsoleerde releasekopie slaagde voor de versiecontrole van `v1.4.0`,
de controle van de archiefinhoud, de zelfstandige HTTP- en HTTPS-plannen,
het HA-plan voor twee nodes en alle 415 geïsoleerde Linux-tests als root.
Het geteste archief had deze SHA-256-controlesom:

```text
2dc290c37e99437168d90c7b981e6c0ffd6e652d52b5eb43476046304b54d3ff
```

- Op de zelfstandige Ubuntu-VM is v1.3.0 hersteld, bijgewerkt naar 1.4.0,
  teruggezet naar v1.3.0 en opnieuw bijgewerkt. Bij elke stap werkten
  aanmelding, een toegestane bestemming en een geblokkeerde bestemming.
  De controlesommen van de actieve configuratie en filterregels kwamen
  overeen. Na uninstall bleven beide bestanden, SSH en de vaste
  UFW-beheerregels beschikbaar en bleef Tinyproxy actief.
- Op een schone Ubuntu QEMU-VM is hetzelfde archief geïnstalleerd met een
  lokale CA en UFW ingeschakeld. Na herstart was SSH bereikbaar, werkte
  HTTPS met de node-CA en was de sessiecookie beveiligd. Tinyproxy gaf HTTP
  200 en 403 voor de toegestane en geblokkeerde testbestemming.
- Echte Tinyproxy en Keepalived draaiden in geïsoleerde Linux-netwerkruimten
  met de kandidaatconfiguratie. Op beide nodes werkte optionele 2FA en werd
  hergebruik van een code geweigerd. Nadat het actieve Tinyproxy-proces was
  gestopt, stuurde de andere node binnen 3,3 seconden een nieuw HTTP-verzoek
  door via hetzelfde proxyadres.

De proef met een vervangende node in het beschermde Proxmox-cluster staat
nog open. Het archief is lokaal voor deze proef gebruikt.

### Gedeeltelijke clusterstatus bij een onbereikbare Proxmox-controller

De kandidaat voor de statuscontrole draaide alleen-lezen op de geïsoleerde
migratienode. Toen Pacemaker niet antwoordde, bleef de bescherming
onbevestigd. De controle gaf aan welk onderdeel onbereikbaar was en behield
de onafhankelijk door Corosync bevestigde opstartwachttijd. De actuele
fencingconfiguratie verwees nog naar VM 8105. VM 8107 was nog niet
toegevoegd en de gedelegeerde labtoegang via de API was verlopen.
De beheerder vroeg daarna op de Proxmox-host om een normale afsluiting. De
QEMU Guest Agent reageerde niet op tijd. Proxmox meldde vervolgens dat 8107
uitstond. A meldde nog steeds twee stemmen, actieve WaitForAll en geen
quorum of VIP.

### Koude start en fencing op een libvirt-paar onder OS-beheer

Tussen 17:46 en 17:48 UTC kregen A en de witness in het afgeschermde
libvirt-lab quorum met twee stemmen terwijl B uitstond. Op dat meetmoment
was het VIP afwezig. Na het opstarten van B hadden beide nodes na 26,8
seconden quorum en was het VIP bereikbaar met één eigenaar. Toen de actieve
VM werd bevroren, schakelde libvirt-fencing die uit voordat de andere node
het VIP overnam. Het VIP was na 13,3 seconden bereikbaar op de overgebleven
node. Na het herstarten van de uitgeschakelde VM waren er weer drie stemmen
en bleef er één VIP-eigenaar.

### Koude start met de ingebouwde quoruminstellingen op libvirt

Om 17:51 UTC kon het bestaande OS-beheerde profiel met alleen de toevoeging
`wait_for_all: 1` nog quorum vormen met A en de witness. Tijdens een tweede
proef, van 17:54 tot 17:56 UTC, bevestigde de draaiende configuratie
`wait_for_all: 1`, expliciet `expected_votes: 3` en één expliciete
witnessstem, zoals in het ingebouwde profiel. Terwijl B nog uitstond,
meldde A twee stemmen, actieve WaitForAll, geen quorum en geen VIP.
Binnen 24,6 seconden na het starten van B bevestigden beide nodes quorum
en was het VIP via TCP bereikbaar met één eigenaar. De oorspronkelijke
Corosync-bestanden zijn vóór het uitschakelen teruggezet en hun
controlesommen kwamen overeen.

### Eerdere VIP-monitorfouten en recente vertraging in Pacemaker

Om 16:54 UTC registreerde Pacemaker op node A van het geïsoleerde Proxmox-lab
vertraagde IPC-antwoorden van de fencing-, uitvoerings- en attribuutprocessen.
Latere meldingen van de scheduler verwezen naar VIP-monitorfouten die op
23 en 24 november waren geregistreerd. Die latere meldingen betroffen geen
nieuwe uitvoeringen van de VIP-monitor. A had nog geen quorum en de
vervangende B weigerde SSH. Het kerneljournal bevatte voor de bekeken periode
geen overeenkomende meldingen over geheugentekort, een watchdog-lockup of een
instabiele klokbron. De oorzaak en de live vervangingsproef staan nog open.

### Live verversen en auditarchieven lezen

Playwright bevestigde dat verversen pauzeert bij terugscrollen en bovenaan
weer begint. Een gedeeltelijke update hield oudere zichtbare regels op hun
plek, werkte de teller van herhaalde certificaatmeldingen bij en viel terug
op een volledige scan bij onvolledige resultaten of een wisseling van node.
Geldigheidsfouten bleven zichtbaar als afzonderlijke regels met afgeschermde
gegevens.

In een lokale WSL-meting met 35.000 synthetische records in vijf auditarchieven
en 50 recente records was de mediaan van vier verzoeken over de afgelopen twee
minuten 117,1 ms vóór het opslaan van de archiefbereiken en 1,4 ms nadat die
ongewijzigde bereiken in het geheugen stonden. De 50 gevonden regels waren
identiek. Deze meting gaat over auditarchieven op de testcomputer. Journal- en
netwerktijden verschillen per host.

## 27 november 2026

### Installatieback-up terugzetten terwijl beleidsherstel openstaat

Op de zelfstandige Ubuntu QEMU-VM weigerde de kandidaatinstaller een
installatieback-up terug te zetten zolang er een tijdelijk herstelbestand
stond. De link naar de actieve release en beide beleidsbestanden bleven
gelijk en beide diensten bleven actief. Na het opruimen van het testbestand
zette de installer de vorige release terug. Beide diensten waren actief en
beide controlesommen klopten. Een aparte regressietest dekt een
herstelbestand dat ontstaat tijdens het stoppen van de console en de
synchronisatiejob op de standby-node.

### Beheerde upgrade terwijl beleidsherstel openstaat

Op de zelfstandige Ubuntu QEMU-VM is tijdelijk een herstelbestand geplaatst.
De installer uit het kandidaatarchief weigerde de upgrade vóór de back-up.
De link naar de actieve release en de controlesommen van beide beleidsbestanden
bleven gelijk. De beheerdienst en Tinyproxy bleven actief. Na het opruimen van
het tijdelijke bestand slaagde de upgrade uit hetzelfde archief met het
bestaande vergrendelingsbestand. Beide controlesommen bleven gelijk en de
installer voerde alle 407 geïsoleerde tests met succes uit.

### Beschermd Proxmox-cluster met één onbereikbare proxynode

Node A meldde twee stemmen en geen quorum. Corosync bevestigde dat het nog
op beide proxynodes wachtte. De witness meldde een actieve TLS-verbinding.
Geen enkele node voerde het VIP. De uit bedrijf genomen node B stond uit.
De vervangende VM kwam na een nette herstart tot de seriële Ubuntu-login.
SSH en de guest agent bleven onbereikbaar. Het toevoegen van de vervanger
en de overname zijn nog niet geverifieerd.

De regressietest gebruikt de waargenomen uitvoer van Corosync. De browsertest
controleert de specifieke quorummelding in beide talen en in de download met
diagnostische gegevens voor de systeembeheerder.

### Beschadigde herstelkopie bij het opstarten

Op het Ubuntu QEMU-lab draaide de controle in een tijdelijke systemd-unit
met aparte beleidsbestanden. Bij een opzettelijk gewijzigde herstelkopie
weigerde de controle de start en bleven beide beleidsbestanden en
herstelbestanden behouden. Met de oorspronkelijke kopie startte de unit
nadat beide beleidsbestanden waren hersteld.

## Acceptatieproeven voor beschermde HA in v1.4.0

Gebruik een testopstelling die je kunt herstellen, met directe toegang tot
beide proxynodes, onafhankelijke toegang tot de witness en een manier om
uitgeschakelde hosts weer op te starten. Noteer per proef de versie, het
platform, de begin- en eindtijd in UTC, de tijd tot clientverkeer herstelt,
het resultaat van fencing en welke node het VIP had volgens beide hosts.

| Scenario | Wanneer slaagt de proef? | Tot nu toe getest |
| --- | --- | --- |
| Uitval van de actieve host of voeding | De andere host houdt quorum, schakelt zo nodig precies de juiste host uit en bedient het VIP. Test vanaf een client zowel een toegestane als een geblokkeerde bestemming. | Abrupte uitval van een VM op Proxmox is getest. Uitval van een onafhankelijke fysieke host of voeding staat nog open. |
| Netwerkscheiding tussen nodes en witness | Hooguit één node voert het VIP. Heeft geen van beide quorum, dan voert geen van beide het VIP. Valt ook het fencingpad weg terwijl fencing nodig is, controleer dan of de andere node wacht. | Netwerkscheiding en verlies van quorum zijn op Proxmox getest. Op libvirt is een bevroren VIP-eigenaar met een onbereikbare fencer getest. |
| Stand-bynode keert terug na lange afwezigheid | Houd directe beheertoegang en controleer tijd, witnesscertificaat en fencingauthenticatie voordat de node mag overnemen. Vergelijk het actieve beleid en controleer of B de nieuwste revisie toepast. Test ook een afwezigheid waarbij de geldigheid van de inloggegevens verloopt. | Terugkeer, het inhalen van beleid en het weigeren van verlopen fencingtokens en witnesscertificaten zijn afzonderlijk getest. Herstel en overname na een afwezigheid waarin die gegevens zijn verlopen staan nog open. |
| Uit gebruik nemen, verwijderen en herstellen | Controleer of de andere node het VIP blijft bedienen en directe SSH-toegang behouden blijft. Vergelijk de firewallregels. Onderbreek de actie, hervat die en controleer of verwijderen pas kan na afronding. | Lokaal loskoppelen, uit bedrijf nemen en de console verwijderen zijn getest op Proxmox. Geïsoleerde regressietests dekken onderbreken en hervatten. Een lid uit de clusterconfiguratie verwijderen en vervangen staat nog open. |

Herhaal de relevante proeven per platform en per gedeeld uitvalpunt. Op één
hypervisor kun je uitval van een VM en netwerkscheiding testen. Voor uitval
van een hele host is onafhankelijke infrastructuur nodig.

## 25 november 2026

### Onderbroken beleidspublicatie gevolgd door een herstart van Tinyproxy

Op de Ubuntu QEMU-VM is het publicatieproces in twee afzonderlijke proeven
afgebroken met `SIGKILL`. Na afbreken tussen het vervangen van de configuratie
en de filter stonden de nieuwe configuratie en de oude filter samen op schijf.
Na afbreken direct na het vervangen van beide bestanden gaf het draaiende
Tinyproxy-proces nog HTTP 200 voor de eerder toegestane bestemming. Na een
herstart las Tinyproxy de onbevestigde filter van schijf en werd dat HTTP 403.
Expliciet terugzetten vanuit de herstelkopieën herstelde in beide gevallen
het oorspronkelijke beleid. Deze eerste proef liet zien dat automatisch
herstel vóór de start van Tinyproxy ontbrak.

### Herstel vóór de start van Tinyproxy

De zelfstandige QEMU-node is met de normale installer bijgewerkt. Het
publicatieproces is afgebroken vóór het vervangen van de filter, erna en
nadat het een herstart van Tinyproxy had uitgevoerd. Bij de volgende
systemd-start kwamen de oorspronkelijke configuratie en filter in alle
drie de gevallen terug voordat Tinyproxy startte. Beide bestanden kwamen
overeen met de beginsituatie. De toegestane bestemming gaf weer HTTP 200
en de geblokkeerde bestemming HTTP 403.

De disposable QEMU-VM is ook hard uitgezet nadat beide onbevestigde
bestanden waren geschreven. Na het opstarten kwamen beide bestanden overeen
met de checksums die vooraf op de host waren vastgelegd. Tinyproxy gaf weer
HTTP 200 en 403 voor dezelfde bestemmingen. Het logboek liet zien dat het
herstel vóór de start van Tinyproxy draaide.

### Status van het beschermde Proxmox-lab

Node A had geen quorum en voerde het VIP niet. De witness was verbonden
en leverde een stem, maar Corosync meldde `WaitForAll` en blokkeerde
clusteractiviteit. De nieuwste geregistreerde VIP-monitortime-out viel
samen met IPC-time-outs in Pacemaker. VM 8107 weigerde nog SSH, zodat
inschrijving en VIP-overname op die vervanger niet konden worden getest.
Het clusterbeleid en de fencinginstellingen bleven behouden.

### Vol bestandssysteem tijdens beleidspublicatie

Een afzonderlijk Tinyproxy-proces op de Ubuntu QEMU-VM gebruikte
beleidsbestanden op een tmpfs van 160 KiB. Na het vervangen van de
configuratie is het bestandssysteem gevuld. Het schrijven van de filter
mislukte met `ENOSPC`. ProxyPermit zette beide oorspronkelijke bestanden terug
uit de vooraf klaargezette kopieën. Hetzelfde Tinyproxy-proces bleef draaien
en gaf HTTP 200 voor de toegestane en HTTP 403 voor de geblokkeerde bestemming.
De API-regressietest bevestigde ook dat het filterconcept beschikbaar bleef
en na het vrijmaken van ruimte alsnog kon worden gepubliceerd.

### Herstel na een verlopen beheercertificaat

De zelfstandige QEMU-kandidaat serveerde tijdelijk een verlopen
servercertificaat dat was uitgegeven door de bestaande node-CA. Een client
die die CA vertrouwde, weigerde het verlopen certificaat. De normale
vernieuwingsopdracht zag dat vernieuwing nodig was, gaf een nieuw
servercertificaat uit en herstelde de HTTPS-bereikbaarheidscontrole.
Dezelfde client accepteerde het nieuwe certificaat met de bestaande CA.

### Herstart met actieve UFW en HTTPS-beheer

Op dezelfde kandidaat is gecontroleerd of de opgeslagen firewallregel het
werkelijke SSH-bronadres toeliet. Daarna is UFW ingeschakeld met een
standaardblokkade voor inkomend verkeer. Na een normale herstart werkte een
nieuwe SSH-sessie terwijl UFW actief was. De beheerinterface antwoordde via
HTTPS met dezelfde CA, de vernieuwingstimer was actief en Tinyproxy gaf nog
steeds HTTP 200 voor de toegestane en HTTP 403 voor de geblokkeerde bestemming.

## 24 november 2026 om 17:39–17:53 UTC

### Releasearchief op een zelfstandige Ubuntu 24.04.5-node

De proef draaide op twee schone QEMU-VM’s. De checksum van het gepubliceerde
v1.3.0-archief klopte. Van het lokaal gebouwde kandidaatarchief voor
`1.4.0-dev.2` klopten zowel de checksum als de hashes van de afzonderlijke
bestanden. SHA-256 van het kandidaatarchief:

```text
e18430bba5ca7d5455ad3be8eff441519944aacabab057c0c23357a1db709cf1
```

- Op beide schone installaties werkte aanmelden. Tinyproxy gaf HTTP 200 voor
  de toegestane bestemming en HTTP 403 voor de geblokkeerde bestemming.
- Na de upgrade vanaf v1.3.0, rollback naar v1.3.0 en een tweede upgrade
  werkten aanmelden en beide proxyverzoeken. De checksum van de filterregels
  bleef gelijk.
- Na het verwijderen van de kandidaat stopte de beheerconsole. Tinyproxy en
  een nieuwe SSH-sessie bleven beschikbaar. De filterregels en geregistreerde
  UFW-beheerregels kwamen overeen met die van vóór de upgrade.
- Op de andere VM is de beheerconsole op dezelfde poort overgezet naar HTTPS.
  Aanmelden werkte met de lokale CA en een beveiligde sessiecookie. Geforceerde
  vernieuwing verving het servercertificaat en behield dezelfde CA.

De kandidaatinstaller draaide alle 394 Python-tests als root, zonder
overgeslagen tests. Herhaal deze controles met het definitieve stabiele archief.

## 24 november 2026 om 17:08–17:16 UTC

### Vervanger uitschakelen en het VIP herstellen op Proxmox

De oude, losgekoppelde B is regulier afgesloten. De schone vervanger startte
op het adres van B en was via SSH bereikbaar met de gecontroleerde
hostsleutel. Hij draaide zonder clusterdiensten of VIP. Het testtoken
schakelde de VM uit via de Proxmox-API. Het aparte labaccount startte hem
weer en Proxmox meldde dat de VM draaide. De VM antwoordde met het
verwachte MAC-adres, maar de SSH-poort weigerde verbindingen en de
netwerkcontrole via de guestagent mislukte. Het herstellen van toegang
tot de VM staat nog open.

A behield quorum met de witness. Tijdens de proef gaf de VIP-monitor een
fout zonder nadere reden en stopte Pacemaker het VIP. De lokale proxytest
slaagde en fencing bevestigde dat de oude peer uit stond. Nadat alleen de
fout van A's vijfsecondenmonitor was gewist, herstelde Pacemaker het VIP.
Een proxyverzoek vanaf de witness gaf daarna de verwachte HTTP 403. De
oorzaak van de monitorfout staat nog open. De aangepaste agent rapporteerde
op A een gesimuleerde fout in het formaat van Pacemaker. De actieve
Pacemaker-configuratie en de geïnstalleerde agent zijn behouden.
Clusterinschrijving en VIP-overname op de vervanger zijn nog niet getest.

## 24 november 2026 om 17:04–17:06 UTC

### Voorcontrole voor vervanging van node B op Proxmox

A en de witness hadden quorum met twee van de drie stemmen. Het VIP stond
nog op A. Er is een schone vervangende VM aangemaakt. Die bleef uit omdat
hij dezelfde netwerkinstellingen heeft als B. De losgekoppelde oude VM is
bewaard voor herstel. Toen in een lokaal proefplan alleen het VM-ID van B
werd aangepast, veranderde de gegenereerde Corosync-clusternaam. Die naam
wordt ook gebruikt voor inschrijving bij de witness. De procedure voor
eerste installatie kan daarom niet worden hergebruikt voor deze wijziging
op een actief beschermd cluster. Elk nieuw fencingtoken kon via de
Proxmox-API de status van de andere VM opvragen. De API weigerde
statusaanvragen voor de eigen VM, de oude B en de witness. Het
clusterlidmaatschap, de inschrijving bij de witness en de actieve fencing
zijn ongemoeid gelaten. Uitschakelen via fencing, vervanging en overname
moeten nog worden getest.

## 24 november 2026 om 16:46–16:51 UTC

### VIP herstellen en een losgekoppelde node verwijderen op Proxmox

Beide nodes waren online met drie stemmen, terwijl bewaarde monitorfouten
het VIP gestopt hielden. De Tinyproxy-controle en de fencingstatus voor de
andere VM slaagden op beide nodes. Nadat alleen de fout van de VIP-monitor met
een interval van vijf seconden op A was gewist, herstelde Pacemaker het VIP
op A. Een proxyverzoek vanaf de witness kreeg de verwachte blokkade. De
oorzaak van de oorspronkelijke time-outs staat nog open.

Rond de VIP-time-out op B meldde Pacemaker dat zijn scheduler, controller,
executor en andere lokale processen niet op IPC reageerden. Op A miste de
scheduler een IPC-controle vóór de VIP-time-out en deed de controller dat
rond de fencingtime-out op 24 november. De time-outs vielen dus samen met
vertraging in meerdere clusterprocessen. De logs geven geen oorzaak voor
die vertraging.

B is in standby gezet en de lokale clusterdiensten zijn gestopt en permanent
gemaskeerd. De installer weigerde verwijdering totdat de lokale uitbedrijfname
was voltooid. Die ruimde zeven geregistreerde HA-regels op en behield de
beheerconsole en de vaste SSH- en beheerregels. Herhalen gaf geen wijzigingen.
De uninstaller liet daarna het beleid, de dienstmaskers en de OS-fencingagent
staan. Bij elke controle hield A quorum met de witness en bediende het VIP.
Na verwijdering werkte een nieuwe SSH-verbinding met B. Het clusterlidmaatschap
is voor herstel behouden.

## 24 november 2026 om 16:28–16:35 UTC

### Upgrade en rollback op een Keepalived-paar met HTTPS

Op twee Ubuntu 24.04-VM’s in VMware is eerst B bijgewerkt, teruggezet vanuit
de back-up van de installer en opnieuw bijgewerkt. Daarna volgde A. A draaide
met Granian en de lokale CA. B draaide met Gunicorn en een eigen PEM-certificaat.
Bij de eerste upgrade las een zelftest de systemd-unit van de actieve host.
De installer hield de vorige release in bedrijf. Na het isoleren van die
test slaagden alle 388 installatietests op de VM’s.

Beide consoles antwoordden na de upgrade via HTTPS. Het certificaat of de
vertrouwde CA en de accountbestanden, filterregels en firewallregels bleven
behouden. B bevestigde de volledige beleidsrevisie van A. A voerde het VIP
voor en na de proef. Deze proef betrof gewone HA met Keepalived.

## 23 november 2026 om 12:38–16:44 UTC

### VIP van B naar A na een monitortime-out

| Tijd (UTC) | Gebeurtenis in Pacemaker |
| --- | --- |
| 12:38:35 | De VIP-monitor op B overschreed zijn time-out van tien seconden. Pacemaker zette de foutteller op `1`, sloot B uit en plande herstel op A. |
| 12:38:42 | Na het stoppen van de resource op B bevestigde Pacemaker dat het VIP op A draaide. |
| 12:53:44–12:53:46 | De monitor op A liep ook tegen zijn time-out aan. B was nog uitgesloten, waarna Pacemaker het VIP op A stopte. |
| 16:44 | Beide hosts waren online. Pacemaker meldde nog steeds dat het VIP gestopt was en beide fouttellers bleven staan. |

In het lab had A een voorkeurswaarde van `100`, kreeg de huidige eigenaar
een behoudscore van `1000` en gold een migratiedrempel van `1`. De wissel
naar A was herstel na de monitorfout op B. De oorzaak waardoor het
monitorproces zijn time-out overschreed, staat nog open.

## 23 november 2026 om 12:15–12:18 UTC

### Herstelcommando’s en een stilgevallen Proxmox-VIP

De nieuwe opdracht `cluster_maintenance --status` werkte op beide toegewezen
Proxmox-nodes en meldde dat er geen reservering actief was. De controles voor
uit gebruik nemen en de-installatie weigerden de nog aangesloten stand-bynode.
Het lab draaide een oudere ontwikkelversie en het proxy-VIP was al gestopt.

Pacemaker toonde eerdere fouten van de VIP-monitor op beide nodes. Beide
lokale Tinyproxy-controles slaagden, quorum en fencing waren bevestigd en er
was geen onderhoudsreservering. Alleen de fouttellers van de VIP-resource
zijn gewist. Pacemaker bracht het VIP terug. Om 12:17:58 UTC bevestigden beide
nodes dat alleen B het VIP voerde en dat de proxypoort bereikbaar was. De
oorzaak van de eerdere monitorfouten is nog open. In deze proef zijn beide
nodes aangesloten gebleven en is er niets gede-installeerd.

## 23 november 2026 om 11:56–12:04 UTC

### Verlopen Proxmox-fencingtoken

De echte fencingagent op de stand-bynode bevestigde met het bestaande token
dat de andere VM draaide. Met een verlopen kopie in een private mount-namespace
weigerde dezelfde uitleesactie. Het actieve profiel bleef byte voor byte gelijk
en de andere node bleef het VIP bedienen. Geautomatiseerde tests controleren
ook dat de beheerinterface een verlopen lokaal token meldt wanneer de gedeelde
fencer nog gereed lijkt. Met actuele gegevens van Corosync en Pacemaker
meldde de nieuwe statuscontrole `protected` bij het echte profiel,
`degraded` bij de verlopen kopie en weer `protected` bij het echte profiel.
Bij alle drie de controles had het VIP één eigenaar.

Op dezelfde stand-bynode accepteerde OpenSSL de publieke witness-clientketen
op de huidige tijd. Met een verificatietijd na afloop van het clientcertificaat
werd de keten geweigerd. De proxy op het VIP bleef bereikbaar. Beide proeven
testen het verlopen van gegevens zonder het actieve token, certificaat of de
klok te wijzigen. De hersteltijd na een echte offlineperiode is hier niet gemeten.

## 23 november 2026 om 11:28–11:35 UTC

### Fencing en terugkeer op KVM/libvirt

In het tijdelijke OS-beheerde libvirt-lab voerde A aanvankelijk het VIP. Nadat
A om 11:29:17 UTC was gepauzeerd, bevestigde de host dat fencing de VM had
uitgeschakeld voordat B het VIP overnam. De TCP-proxypoort was 19,1 seconden
na de pauze weer bereikbaar. A kwam terug zonder het VIP over te nemen.
Beide nodes zagen één VIP-eigenaar en konden de proxypoort bereiken.

Na terugkeer meldde qdevice op A nog twee verwachte stemmen, terwijl votequorum
er drie toonde en TLS met de witness actief was. Met de aangepaste statuscontrole
bevestigden beide live nodes hun bescherming op basis van de actuele stemtelling.
Regressietests dekken ook ontbrekend quorum en ontbrekende TLS-clientauthenticatie.

Om 11:34:36 UTC is de labfencer gestopt en is de nieuwe VIP-eigenaar B
gepauzeerd. Tijdens 24 seconden controle nam A het VIP niet over. Na herstel
van de fencer was B uitgeschakeld en was de proxypoort binnen zeven seconden
via A bereikbaar. Na terugkeer van B meldden beide nodes één eigenaar en een
bereikbare proxy. De witness en de VM’s stonden tijdens deze tests op dezelfde
hypervisor.

## 23 november 2026 om 11:12–11:17 UTC

### Een ontbrekende Proxmox-node terugbrengen

In het bestaande beschermde lab met `v1.4.0-dev.1` draaide B en was de witness
bereikbaar terwijl A uit stond. B meldde geen quorum en geen VIP-eigenaar.
Na het starten van A om 11:12:21 UTC waren quorum en beide Pacemaker-resources
om 11:16:37 weer beschikbaar. Om 11:17 voerde alleen A het VIP. Beide nodes
meldden beschikbare fencing, konden de proxy-TCP-poort op het VIP bereiken en
hadden dezelfde hash van het filterbestand. De meetmomenten geven een
bovengrens voor de hersteltijd. De duur van de eerdere uitval en terugkeer
na het verlopen van certificaten of tokens vielen buiten deze proef.

## 22 november 2026

### Live controle van de HA-voorbereiding

Op het Proxmox-proefpaar controleerde de voorbereidingsopdracht beide
NSS-certificaatopslagen tegen de CA van de witness. Beide nodes gaven
dezelfde vingerafdruk voor het clientcertificaat en weigerden een
afwijkende CA-vingerafdruk. In een aparte proef schakelde de peer-gebonden
fencing-agent de stand-by-VM uit. De nieuwe opdracht legde de geverifieerde
stroomstatus vóór en na de onafhankelijke herstart vast. De actieve node
behield het virtuele IP.

Regressietests dekken ontbrekend of afwijkend bewijs vóór reservering,
gewijzigd of verlopen fencingbewijs en uitsluiting van de bewijsbestanden
uit releasearchieven.

### Netwerkscheiding zonder quorum

In het lab is alleen het verkeer naar de witness en tussen de Corosync-peers
geblokkeerd. SSH bleef bereikbaar. Toen beide nodes hun quorum verloren,
voerde geen van beide het virtuele IP. Na het verwijderen van de tijdelijke
regels meldden beide nodes weer bescherming. Het VIP had één eigenaar en
de configuratie, filterregels en accounts waren ongewijzigd. De proef draaide
op het bestaande beschermde Proxmox-cluster met één gedeelde host.

### Beschermde HA voorbereiden via Instellingen

De browsertests controleren het plan en de firewallvoorvertoning, bevestigen
de lokale opslag, bereiden de pakketten voor en laden de opgeslagen velden
opnieuw. De geïsoleerde Linux-helper slaat een plan op dat alleen root kan
lezen en leest het terug. De tests dekken verlopen of gewijzigde plannen,
de node-identiteit, gebruikersrollen, CSRF, herauthenticatie en dubbele
verzoeken. De systemd-unit en het ene toegestane sudo-commando zijn op Linux
gecontroleerd. Bij deze proef is de installatie van pakketten gesimuleerd.

### Een bestaand HA-paar migreren op Proxmox

Een afzonderlijk lab met twee proxynodes en een witness-VM is gemigreerd van
Keepalived naar beschermde HA met Pacemaker. Het lab begon met een gekoppeld
HA-paar waarop de actieve filterregels al waren gesynchroniseerd. Elke node
heeft zijn peer via Proxmox uitgeschakeld. Na elke proef is de uitgeschakelde
VM via de onafhankelijke labtoegang weer gestart.

De overstap is op B onderbroken vlak vóór Keepalived zou stoppen en daarna
hervat met dezelfde migratie-ID. A behield het VIP zolang B nog niet klaar
was voor de overstap. A weigerde verder te gaan toen zijn klok na een
herstart nog niet gesynchroniseerd was. Na kloksynchronisatie weigerde A
ook een verlopen bevestiging van B. Met een verse bevestiging konden beide
nodes de overstap afronden. Beide meldden quorum, een verbonden witness en
beschikbare fencing. Precies één node voerde het VIP. Vanaf beide nodes
was de proxypoort op het VIP bereikbaar. De filterregels, Tinyproxy-configuratie
en lokale accounts waren op beide nodes ongewijzigd.

Bij het tijdelijk stoppen van de witnessdienst behielden beide nodes quorum
en bleef het VIP op dezelfde node. Na het herstarten van de dienst meldden
beide nodes weer volledige bescherming. Alle drie de VM’s draaiden op één
Proxmox-host. Volledig hostverlies, netwerkpartities en het terugkeren van
een node na langdurige uitval vielen buiten deze proef.

### Uitval van de actieve node na migratie

In het beschermde lab schakelde de fencing-agent op B de actieve Proxmox-VM
A abrupt uit. De onafhankelijke Proxmox-API bevestigde dat A uit stond.
B nam het VIP over met quorum en accepteerde een TCP-verbinding op de
proxypoort. Binnen 17 seconden na het uitschakelcommando was de overname
waargenomen. Na de herstart van A meldden beide nodes weer bescherming en
precies één VIP-eigenaar. De lokale accounts, Tinyproxy-configuratie en
filterregels waren ongewijzigd.

De bijgewerkte resource-agent is op beide draaiende VM’s in alleen-lezen
monitormodus uitgevoerd. Hij herkende het werkende VIP op A en de inactieve
dienst op B. De uitvalproef draaide met de eerder geïnstalleerde clusteragent.

### Netwerkscheiding en releaserollback

In het Proxmox-lab vielen alleen het Corosync-verkeer van de actieve node naar
zijn peer en de TLS-verbinding met de witness weg. Rechtstreekse SSH en de
Proxmox-API bleven bereikbaar. Pacemaker liet de geïsoleerde node uitschakelen.
De onafhankelijke Proxmox-API bevestigde dat die uit stond. De andere node
hield het VIP met quorum en accepteerde een TCP-verbinding op de proxypoort.
Na herstel meldden beide nodes weer bescherming. Configuratie, filterregels
en lokale accounts waren ongewijzigd.

In hetzelfde lab is B via een clusterreservering bijgewerkt en daarna
teruggezet naar de applicatiebron uit het bewijs van die upgrade. A behield
het VIP. Beide nodes meldden bescherming en de hashes van de Tinyproxy-
configuratie, filterregels en lokale accounts waren ongewijzigd.

### Terugkeer van B en beleidssynchronisatie

B keerde terug in het beschermde lab na ruim vijf minuten offline te zijn
geweest. In een aparte proef stond B opnieuw uit, ditmaal langer dan de
geldigheid van de statusgegevens. A behield het VIP en publiceerde een
nieuwe revisie met een tijdelijke opmerking in de filterlijst. Na terugkeer
nam B die revisie over zonder het VIP op te eisen. A publiceerde daarna
het oorspronkelijke beleid opnieuw. De Tinyproxy-configuratie, filterregels
en lokale accounts kwamen op beide nodes weer overeen met de beginsituatie.

De VM’s draaiden op dezelfde Proxmox-host. Langere uitval waarbij een
certificaat of fencingtoken verloopt, verlies van de hele host en live
fencing op andere platformen moeten nog worden getest.

### Beschermde HA voorbereiden en het oorspronkelijke lab herstellen

De huidige ontwikkelversie is lokaal getest. De planner in Instellingen
gebruikte de ingestelde adressen van A en B, leverde een download in het
JSON-formaat van de OS-validator en weigerde een witness op het VIP.
De browsertests dekten beide talen, thema’s en schermgroottes. De
rechtentests bevestigden dat alleen een systeembeheerder met een geldig
CSRF-token een plan kan laten valideren.

In het bestaande Proxmox-lab stond het VIP stil nadat time-outs van de
resource-monitor op beide nodes een foutteller hadden achtergelaten. Beide
nodes meldden quorum, een verbonden witness, beschikbare fencing en geen
VIP-eigenaar. Na een controle van Tinyproxy op beide nodes en van de
onderhoudsreservering zijn de geregistreerde fouten voor de VIP-resource
gewist. Pacemaker herstelde het VIP op A. Beide nodes meldden daarna
bescherming en precies één eigenaar. De zelfstandige lab-VM kon Tinyproxy
op het VIP bereiken. De oorzaak van de oorspronkelijke time-outs is nog
niet bevestigd. Bij een latere controle waren er nieuwe monitorfouten op
beide nodes en stond het oorspronkelijke VIP opnieuw stil. De migratie-
en uitvalproeven draaiden in het aparte lab.

## 18 november 2026 — beheer tijdens een VIP-overname

Tijdens onderhoud in het ontwikkellab verhuisde het gedeelde beheeradres van A
naar B. HTTPS werd bij de geslaagde verzoeken gecontroleerd met de CA-bundel van
het lab. B weigerde verzoeken vanuit een oude pagina van A en accepteerde de
sessiecookie van A niet. Aanmelden met het lokale beheerdersaccount van B gaf
weer toegang via hetzelfde adres. De omgekeerde overname is ook getest in een
Nederlandstalige mobiele browser. Het geopende formulier behield de invoer
totdat de beheerder de console opnieuw opende. Daarna toonde de browser A en
slaagde de aanmelding met een tijdelijk lokaal account en 2FA. Het testaccount
is na de proef verwijderd.

Het ontwikkelwerk hieronder zit in **v1.4.0-dev.1**, een prerelease voor
testgebruik. Historische vermeldingen beschrijven de stand tijdens die proef.
De laatste kandidaatcontroles slaagden met 342 Python-tests op Linux,
Windows-tests met verwachte platformskips, beide browserproeven voor instellingen
en HA, workflowlint, installerplannen en de strikte documentatiebuild. Zie de
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases/tag/v1.4.0-dev.1)
voor de inhoud en de beperkingen die bij die prerelease bekend waren.

## 17 november 2026 — beheerbeveiliging en clustervoorbereiding

### Clustervoorbereiding en Proxmox-fencing

De volgende build voegt verlopende, door root verzamelde OS-controles toe en
een afzonderlijk voorbereid node-/witnessplan zonder geheimen. Browserproeven
controleren NL/EN, beide thema’s, mobiel/desktop, statusverval en toegang alleen
voor systeembeheerders. Dit stelt Pacemaker, een witness of quorum nog niet in.
Een gekopieerd plan telt nooit als bewijs dat fencing werkt. De volledige
Linux-rootproef slaagt met 324 tests.

In het Proxmox-lab maakte de host-roothelper twee tokens met gescheiden rechten.
De effectieve bevoegdheden zijn gecontroleerd: ieder token mag alleen de andere
HA-VM beheren, zonder hostbeheer of toegang tot andere guests. Na expliciete
toestemming zijn de tokens alleen in lokale root-only bestanden geplaatst.
De afzonderlijk benoemde, via de bronhash vastgepinde ClusterLabs-agent
controleerde de Proxmox-CA en certificaathostnaam. Geïsoleerde tests weigeren
andere doelen en uitgeschakelde TLS-controle.
Praktijkproeven weigerden ook een verkeerde CA en een verkeerd doel. De juiste
CA is hersteld; foutuitvoer bevatte geen token.

De echte agent op A schakelde B uit. In een afzonderlijke proef schakelde B
vervolgens A uit. De hypervisor bevestigde beide gestopte VM’s, de overblijvende
node voerde het VIP en herstel via de onafhankelijke lab-API bracht alle
applicatieservices terug. De hashes van filterregels, native configuratie en
accounts bleven gelijk. De webaccount kon geen van beide tokens lezen.
Dit zijn agentproeven, geen afgeronde onderbrekingsmatrix voor een beschermd
cluster. Begeleide quorum-/witnessactivering staat nog open. Deze externe labscripts vinken de
voorwaarde voor de fencing-proef niet automatisch af in de interface.

De experimentele variant behoudt de distributie-agent en bevat de GPL-broncode,
licentie en exacte upstream-revisie. Labtokens verlopen na 14 dagen.
Productievernieuwing van credentials en de volledige clusterlevenscyclus staan
nog open.

### Native quorumactivering in het tijdelijke Proxmox-lab

Alle vier de labguests gebruiken nu een bereikbare NTP-bron via de bestaande
OS-tijdservice. Vóór het instellen is de bron vergeleken met onafhankelijk via
HTTPS gecontroleerde Date-antwoorden. Het guest-OS meldt gesynchroniseerde
netwerktijd. De tijdinstellingen van de Proxmox-host en gateway zijn niet gewijzigd.

Root-only hulpmiddelen bereidden de pakketten voor terwijl de clusterservices
eerst gemaskeerd en uitgeschakeld bleven. De bestaande witness-CA ondertekende
het clientcertificaat voor het cluster. Privésleutelbundels en een verse Corosync-
sleutel van 1024 bytes zijn uitsluitend via vertrouwde SSH-verbindingen naar
root-only opslag overgedragen. Qnetd eist TLS en een clientcertificaat, luistert
op het witnessadres en laat via de firewall alleen de twee nodes toe. Het eigen
beheerjournal van de witness heeft een limiet van 30 dagen/100 MiB. Er is geen
PCSD-beheerservice opengesteld of clusterwachtwoord ingesteld.

Eerst is de standby gestopt, daarna de actieve VIP-eigenaar. Blijvende reserveringen
voorkomen dat Keepalived zelfstandig start zolang de inrichting niet is afgerond.
Beide nodes bevestigden vervolgens versleutelde Corosync-verbindingen, twee leden,
drie verwachte stemmen en een geauthenticeerde witnessverbinding. Pacemaker kreeg
uitsluitend een nieuwe, lege configuratie, met verplichte fencing en een aanvankelijk
gestopt VIP. Activering was een afzonderlijke stap met revisiecontrole, nadat beide
nodes veilig beleid en gereedstaande fencing hadden bevestigd. Daarna meldden
beide bescherming met precies één VIP-eigenaar. Keepalived start bij het opstarten
van de VM niet meer zelfstandig.

De native fencing-agent van de peer schakelde een gepauzeerde actieve VM uit.
Onafhankelijke hypervisorcontroles bevestigden dat die uit stond voordat de peer
het gezonde VIP overnam. Onafhankelijk herstel bracht de VM terug; beide nodes
meldden weer bescherming en de hashes van filterregels, native configuratie en
accounts bleven gelijk. Na het stoppen van de witness behielden de twee verbonden
leden quorum en exclusief VIP-bezit, terwijl de beschermingsstatus verslechterde.
Het opnieuw starten van de witness herstelde de beschermingsstatus.

Een aanvullende proef controleerde onbereikbare fencing. Eerst is bewezen dat
een tijdelijke regel op de guest een nieuwe verbinding naar de fencing-API
blokkeerde. Na het pauzeren van de actieve VM hield de peer de VIP-overname
45 seconden tegen. Na het verwijderen van uitsluitend de testregel kon fencing
voltooien. Ook nu bevestigde de hypervisor het uitschakelen voordat VIP-bezit op
de peer werd waargenomen. Beide nodes herstelden met één eigenaar en ongewijzigd
beleid en accounts. Een eerdere poging waarbij de conflicterende testregel niet
daadwerkelijk werd geïnstalleerd, is afgewezen als ongeldig testbewijs.

Dit zijn experimentele labresultaten met coördinatie door de OS-beheerder. De
GUI-inrichting, alle herstelpaden bij onderbroken inrichting en de Proxmox-
onderbrekingsmatrix zijn hiermee nog niet afgerond. Alle labguests delen één
fysieke host; in productie blijven onafhankelijke storingsdomeinen nodig voor
witness en fencing.

De laatste regressieproef slaagde met 340 Python-tests zonder overgeslagen tests,
lint en installertypecontroles. Frontendcontroles draaiden op Windows omdat de
WSL-image geen Node bevat; de Linux-versie- en shellcontroles slaagden afzonderlijk.
De Playwright-proef voor instellingen en de strikte NL/EN-documentatiebuild
slaagden ook. Daarna zijn A en B achtereenvolgens bijgewerkt via ondersteund
clusteronderhoud; de zelfstandige node kreeg een gewone upgrade. Browserproeven
bevestigden HTTPS met controle van de juiste CA, gesynchroniseerd beleid en een
actuele beschermingsstatus op beide HA-nodes. Er bleven geen testfirewallregels,
onderhoudscontrolepunten of fencing-tokens in de CIB/auditrecords achter.

De laatste tijdcontrole vond na een herstart ook een onbereikbaar adres in de
DNS-tijdpool van het lab. De configuratie op de guests probeert nu eerst een
opnieuw gecontroleerd, bereikbaar adres en bevat terugvalopties. Alle vier de
guests meldden daarna weer gesynchroniseerde tijd. Dit is een labinstelling,
geen vast ingebouwde tijdserver in de installer.

### HTTPS-beheer en browserbetrouwbaarheid

De zelfstandige Proxmox-node doorliep de volledige browserprocedure:
certificaat voorbereiden, de openbare CA downloaden, vertrouwen bevestigen,
HTTPS activeren en het beveiligde adres openen. De sessiecookie kreeg Secure
en HttpOnly. Alle drie de applicatienodes vernieuwden hun certificaat ook via
Instellingen, na wachtwoordbevestiging voor deze handeling. Afzonderlijke CA-controle
slaagde, de CA bleef gelijk en het auditlog vermeldde de uitvoerende beheerder.
Tijdens TLS-onderhoud bleven het proxyproces, de native configuratie, filterregels
en accounts ongewijzigd.

De praktijkproef vond een verschil tussen de stoptermijnen. De beheerde webservice
gebruikt nu gerichte beëindiging via systemd en een begrensde Gunicorn-wachttijd.
Rechtstreekse Gunicorn-TLS gebruikt workers met meerdere threads. Beide ondersteunde
servers beantwoordden gelijktijdige, via de CA gecontroleerde bestandsverzoeken
terwijl zes ongebruikte TCP-verbindingen openstonden. Ook de bestaande HTTP/HTTPS-
proeven voor accounts, optionele 2FA, auditregistratie en configuratie slaagden.

Browserproeven blokkeerden bewust `rules.js`: beide talen toonden een actie om de
pagina opnieuw te laden, zonder `RuleView`-fout. Daarna herstelde de regelweergave.
De HTTPS-dialogen slaagden voor beide talen en thema’s, mobiel en desktop, focus,
bevestiging bij niet-opgeslagen invoer en rolbeperkingen. Bij een verloren antwoord
op activering bleef de HTTPS-link beschikbaar, zonder de aanvraag te herhalen. Logtests controleren
behoud van ruwe geschiedenis en afscherming van gegevens bij het bundelen van
herhaalde vertrouwensmeldingen; andere fouten blijven zichtbaar. Op Linux slagen
324 tests zonder overgeslagen tests, plus lint, installertypes, frontendcontroles
en de strikte documentatiebuild. Deze wijzigingen zijn nog niet uitgebracht.

## 16 november 2026 — nieuw Proxmox-lab

In een aparte Proxmox-pool zijn vier tijdelijke Ubuntu 24.04-VM’s ingericht:
een zelfstandige node, twee HA-nodes en een voorbereide witness-host. De
ondersteunde installer installeerde v1.3.0 op de drie applicatienodes. Bestaande
VM’s, het hostnetwerk en de bovenliggende firewall zijn niet gewijzigd. De
beheerinterfaces luisteren alleen op loopback binnen de VM en zijn bereikbaar
via SSH-tunnels.

Via de browserinterface is A omgezet van zelfstandig naar beheerde HA en
is B met een eenmalige uitnodigingscode gekoppeld. Daarbij zijn het netwerkplan
en het beheerderswachtwoord gecontroleerd. De UFW-regels zijn in de VM’s
toegepast. De afzonderlijke beheerderswachtwoorden bleven werken. Toevoegen en
verwijderen van filterregels en het publiceren van een gedeelde Tinyproxy-instelling
werden automatisch van A naar B gesynchroniseerd. Rechtstreeks wijzigen van
regels op B werd geweigerd. Alle tijdelijke beleidswijzigingen zijn teruggedraaid.

Na het stoppen van Tinyproxy op A nam B het virtuele IP over en beantwoordde B
een echte proxy-aanvraag. Na het starten van Tinyproxy werd A weer de voorkeursnode;
precies één node had het virtuele IP en de services waren op beide nodes gezond.
Dit controleert service-uitval, niet een netwerkscheiding of uitval van de fysieke
host. De witness is alleen voorbereid: quorum en fencing zijn in dit lab
**niet ingesteld**.

De schone HA-omzetting vond een rechtenprobleem in v1.3.0: door de afgeschermde
umask van de root-helper was een openbare systemd-map voor Keepalived niet
toegankelijk voor de applicatie. Daardoor gaf de instellingenpagina HTTP 500.
Een lokale, nog niet uitgebrachte correctie maakt nieuwe openbare configuratiemappen
toegankelijk en herstelt uitsluitend de exact herkende installermap met dit probleem.
Onleesbare clusterreserveringen blokkeren nu zelfstandig servicebeheer zonder de
instellingenpagina te laten vastlopen. De ondersteunde updater heeft deze correctie
op alle drie de applicatienodes toegepast voordat bovenstaande proeven slaagden.
De gepubliceerde tag v1.3.0 is niet gewijzigd.

Op Linux slaagden alle 286 Python-tests, zonder overgeslagen tests, plus de lint-
en installertypecontroles. De Playwright-proeven voor instellingen en HA slaagden
voor beide talen, beide thema’s, toetsenbordbediening en kleine schermen.

### Koppelen, intrekken en beschermingsstatus

De volgende lokale build vraagt bij intrekken op beide nodes om bevestiging en
het beheerderswachtwoord, plus een verse TOTP-code als 2FA aanstaat. Geïsoleerde
tests controleren ontbrekende CSRF/bevestiging, verkeerde wachtwoorden en
hergebruik van TOTP-codes. Playwright controleert beide talen en thema’s,
mobiel/desktop, focus, behoud van invoer na fouten, bevestiging bij verwerpen,
succesvol intrekken en auditregistratie zonder geheimen.

Op het Proxmox-paar werkte de oude peersleutel na intrekken niet meer. Beide
nodes zijn daarna opnieuw gekoppeld. Verlopen, vervangen en hergebruikte
uitnodigingen werden geweigerd; van twee gelijktijdige koppelpogingen slaagde
er precies één. De native filter- en configuratiebestanden en afzonderlijke
inloggegevens bleven behouden. Automatische synchronisatie werd hervat. De
praktijkproef gebruikt een ondubbelzinnig verlopen tijdstip; geïsoleerde tests
zetten ook de klok van de uitgever voorbij de oorspronkelijke geldigheidsduur.

Regressietests voor de beschermingsstatus weigeren dubbele doelen tussen
afzonderlijke fencing-apparaten, afwijkende draaiende agents, uitgeschakelde
of regelgestuurde apparaten en Proxmox-toewijzingen zonder gecontroleerde TLS
of expliciete numerieke VM-ID’s. Dit controleert statusgegevens en bewijst
niet dat uitschakelen via Proxmox al is getest. Op Linux slagen nu 290
Python-tests, zonder overgeslagen tests.

De in dit lab beschikbare Ubuntu 24.04-versie van `fence_pve` ondersteunt geen
API-tokenauthenticatie. Het automatiseringstoken voor de labpool is niet naar de
proxynodes gekopieerd. Proxmox-fencing, activering van de witness en begeleide
inrichting van een beschermd cluster staan nog open.

Bij de tijdcontrole reageerde externe NTP niet; de gateway antwoordde wel, maar
had een vergelijkbare klokafwijking. De vier VM-klokken zijn eenmalig vooruitgezet
naar de tijd van de vertrouwde werk-pc, na vergelijking met een datumheader via
gecontroleerde HTTPS. De Proxmox-host en NTP-instellingen zijn niet gewijzigd.
Dit is een tijdelijke labcorrectie, geen doorlopende tijdsynchronisatie. Een
betrouwbare tijdbron blijft een beheervoorwaarde, vooral voor 2FA en
certificaatvernieuwing.

### HTTPS voor beheer

De volgende lokale build biedt rechtstreeks beheer-HTTPS aan, zonder reverse
proxy, op de zelfstandige node en beide Proxmox-HA-nodes. Iedere node heeft een
andere CA. De applicatieaccount kan de CA-sleutel niet lezen. Inschakelen en
vernieuwen behielden het Tinyproxy-proces-ID. Een daaropvolgende ondersteunde
applicatie-update behield de HTTPS-interface en certificaatkoppeling op de
zelfstandige node.

De foutproeven op de zelfstandige node vernieuwden voortijdig, boden bewust een
verlopen servercertificaat aan en controleerden dat een client dit weigerde.
Daarna herstelde de normale vernieuwingsservice geldige HTTPS. De CA bleef
gelijk. De echte systemd-opstartcontrole herstelde een voorbereide onderbroken
activering. Bij een opzettelijk mislukte bereikbaarheidscontrole werd de vorige
geldige HTTPS-configuratie teruggezet. Native proxybestanden en accounts bleven
behouden. Dit waren gecontroleerde certificaat- en servicefouten, geen fysieke
stroomuitvalproeven.

De browserproeven controleerden op alle drie de nodes afzonderlijk CA-vertrouwen,
HTTPS-inloggen, Secure/HttpOnly/SameSite-sessiecookies, NL/EN, beide thema’s en een
mobiel scherm. Een tijdelijke regel via HTTPS kwam op B aan en is daarna verwijderd.
De oorspronkelijke filterrevisie en gezonde synchronisatie zijn hersteld.
Het browservertrouwen voor de test was beperkt tot de verwachte publieke
certificaatsleutels; de vertrouwde certificaten van de werk-pc zijn niet gewijzigd.
De openbare node-CA’s zijn via vertrouwde SSH opgehaald.

Op Linux slagen 302 Python-tests, lint, installertypecontroles en shellcontroles.
Beide WSGI-servers met twee workers slaagden voor echte HTTP- en CA-gecontroleerde
HTTPS-proeven voor accounts, 2FA, audit en configuratie, inclusief HSTS en
beveiligde cookies. De strikte documentatiebuild en vertaalde responsieve
browserproeven slagen. Installerzelftests isoleren TLS-detectie nu van het echte
hostprofiel.

HTTPS blijft optioneel. Standaardinstallatie, begeleide CA-import/vervanging en
ACME staan nog open. HSTS wordt bij de lokale node-CA niet automatisch aangezet.

## 6 november 2026

Omgeving: Ubuntu 26.04.1 LTS onder WSL 2, systemd als PID 1, Python 3.14.4,
Tinyproxy 1.11.3. De Python-dependencies staan in een aparte Linux-virtualenv
onder `/home/ruben/.venvs/proxypermit`.

| Controle | Resultaat |
| --- | --- |
| Unit-tests op Windows/Python 3.11 en Linux/Python 3.14 | 44 geslaagd |
| Gunicorn 26.2.0, echte HTTP-verzoeken, twee workers | Geslaagd |
| Granian 2.8.7, echte HTTP-verzoeken, twee workers | Geslaagd |
| Login, configuratie opslaan, CSRF-token, versieconflict en statische assets | Geslaagd |
| Nieuwe installatie met Granian via de installer | Geslaagd |
| Bestanden schrijven en Tinyproxy herstarten als serviceaccount | Geslaagd |
| Upgrade naar Gunicorn met behoud van configuratie en managerpoort | Geslaagd |
| Rollback naar de vorige release, met HTTP-controle | Geslaagd |
| Echt Tinyproxy-verkeer naar een lokale HTTP-server | Niet toegestane host: 403; toegestane host: 200 |
| Pylint-fouten, JavaScript-syntax en shellsyntax | Geslaagd |

De installatietest gebruikte `/opt/proxypermit-integration` en localhost:8098.
Testservices worden na de controle gestopt en uitgeschakeld; packages,
testreleases en backups blijven beschikbaar voor inspectie.

De integratietest vond een poortmigratiefout: een luisteradres dat alleen in
de systemd-unit stond, ging verloren bij een upgrade. De installer bewaart die
instelling nu in de environmentconfiguratie en controleert het ingestelde
HTTP-adres, inclusief Unix-sockets en lokale TLS, in plaats van alleen de
processtatus. De TLS-readinesscheck controleert bereikbaarheid; certificaatvertrouwen
wordt daardoor niet bewezen.

Herhalen van de geïsoleerde controles vanuit de projectroot:

```bash
~/.venvs/proxypermit/bin/python scripts/dev/test.py
~/.venvs/proxypermit/bin/python scripts/dev/check_server.py --backend gunicorn
~/.venvs/proxypermit/bin/python scripts/dev/check_server.py --backend granian
```

Nog te controleren: Ubuntu 24.04, upgrades van een echte legacy-HA-installatie,
Nginx/TLS-toegang vanaf clients, en failover/netwerkpartitionering tussen twee
afzonderlijke hosts. WSL op één machine bewijst deze eigenschappen niet.

## Na de herindeling

De 58 Python-tests en de JavaScript-contracttests voor locales en regelkaarten
worden met de nieuwe mappen uitgevoerd. Beide echte HTTP-servers zijn opnieuw
gecontroleerd. De workflow is lokaal met actionlint gevalideerd; de productie-
dependencies zijn met pip-audit gecontroleerd (geen bekende kwetsbaarheden).
De GitHub Actions-run zelf volgt pas nadat de wijzigingen naar GitHub gaan.

De screenshotsignalen zijn als rendercontract opgenomen: eigen inhoudskolom,
aparte actiekolom, vertaald Bewerken-label, behouden iconen en ongewijzigde
gebruikersinhoud. Dit vervangt geen visuele browsercontrole.

## Installatie en failover op 8 november 2026

- De huidige installer heeft de bestaande standalone-testinstallatie in WSL
  bijgewerkt naar een nieuwe release met Granian. De beheerpagina op
  `http://localhost:8098/` gaf ook vanaf Windows HTTP 200. De configuratie-API
  gaf zonder login HTTP 401. Via Tinyproxy op loopback gaf een lokaal testdoel
  HTTP 403 zonder toestemming en HTTP 200 na het toevoegen van een filterregel.
  De oorspronkelijke regels zijn teruggezet. Beide services draaien voor de
  demonstratie, met automatisch opstarten uitgeschakeld.
- Twee tijdelijke WSL-netwerk-namespaces draaiden elk ProxyPermit, Tinyproxy en
  Keepalived. Beide beheerpagina's gaven HTTP 200 en beide proxies leverden het
  lokale testantwoord. Na het stoppen van Tinyproxy op de eerste node nam de
  tweede node het virtuele IP over en werkte een nieuwe HTTP-aanvraag na 2,1
  seconden. De testnodes zijn na afloop opgeruimd.
- De failoverproef gebruikte handmatig ingerichte nodes op één WSL-host.
  Installatie van een nieuw HA-cluster, beleidssynchronisatie en uitval van een
  fysieke host zijn afzonderlijke, nog openstaande tests.

### Gegenereerde configuratie voor nieuwe HA-clusters

Beide configuraties uit de nieuwe installer zijn met Keepalived `--config-test`
gecontroleerd in afzonderlijke WSL-netwerk-namespaces. Beide Tinyproxy-processen
werkten met de gegenereerde configuratie en een lokale testregel. Nadat Tinyproxy
op node A werd gestopt, verplaatste het virtuele IP zich naar node B en gaf een
nieuwe aanvraag via datzelfde adres na 3,2 seconden HTTP 200. Deze proef gebruikte
de gegenereerde configuratie en healthcheck. De volledige `--apply`-route op
twee schone systemd-hosts moet nog afzonderlijk worden gevalideerd.

### Herhaalbaar HA-lab met lokale beheerinterfaces

Gebruik een Linux-testhost met Tinyproxy, Keepalived, iproute2 en de Python-
dependencies uit `requirements/granian.txt`. Start vanuit de projectmap:

```bash
sudo unshare --mount --propagation private .venv/bin/python scripts/dev/ha_lab.py --hold
```

Het lab gebruikt twee geïsoleerde netwerk-namespaces met een eigen bridge.
De beheerpagina's luisteren via loopback op poort 8101 en 8102. De gedeelde
proxy is via loopback bereikbaar op 8130. De startproef controleert inloggen
met 2FA, afwijzing van hergebruik en nieuw HTTP-verkeer na failover. De
inloggegevens staan in bestanden die alleen root kan lezen. Het lab print
de paden. De beheerinterface draait in demomodus zodat de nodes geen services
van de testhost herstarten. De twee Tinyproxy- en Keepalived-processen zijn
echte processen. Automatische beleidssynchronisatie maakt geen deel uit van
dit lab.

## 11 november 2026: beheerde HA en logretentie

Twee disposable Ubuntu 24.04-VM's in VirtualBox zijn vanuit standalone via
gecontroleerde GUI-plannen en een eenmalige koppelcode omgezet naar HA. UFW
bleef inkomend en uitgaand standaard weigeren. Filterregels en gedeelde
Tinyproxy-instellingen kwamen automatisch op B terecht. Echte proxyverzoeken
werkten via het virtuele IP op A en na failover op B. Automatisch foutherstel en
handmatig herstel naar standalone zijn gecontroleerd. De VM's draaien op één
fysieke host; dit bewijst geen fysieke hostfailover, fencing of partitiegedrag.

De nieuwe audit- en journalretentieservices zijn op een echte guest uitgevoerd.
Synthetische records van 31 dagen oud zijn uit het actieve auditbestand en een
archief verwijderd. Records van twee dagen oud bleven via een UTC-datumbereik
doorzoekbaar. Het operationele journal en het Tinyproxy-journal waren via de
ingelogde API leesbaar. Opruiming in deze namespaces liet een testrecord in het
algemene hostjournal intact. Ook schijfbudgetten en succesvolle onderhoudstaken
zijn gecontroleerd.

Regressietests behandelen parallel schrijven/roteren, leeftijds- en grootte-
opruiming, lezen tijdens rotatie, paginering met boventijdstip, beschadigde
records, IPv4/IPv6- en credentialafscherming, veilige logpaden, toegangscontrole
en de publieke melding. Playwright controleert NL/EN, beide thema's, mobiele
logs, datumfilters, wisselen tussen historie/live en contrast van gevaarlijke
acties. De organisatie moet haar eigen privacymelding, externe logs,
back-up-/exportretentie, netwerkplan en belasting blijven valideren.

## 12 november 2026

### Bediening en HA-responsiviteit

De werkversie is gecontroleerd met de volledige projectchecks en afzonderlijke
browserfixtures. De Windows-suite draait 144 Python-tests met 7 platformgebonden
skips. De Linux-installer draait de volledige suite bij iedere labupgrade.
Playwright controleert NL/EN, beide thema's, kleine schermen, toetsenbordbediening,
schrijfblokkades op de back-upnode en de bevestigde conceptworkflow voor filtermodi.
Documentatiescreenshots worden uit fixtures gemaakt met `PP_DOC_SCREENSHOTS=1`.

In het draaiende VirtualBox-lab is de volgorde op A gewijzigd en zonder handmatig
herladen op de geopende pagina van B gecontroleerd en daarna teruggezet. Tinyproxy
op A is tijdelijk met SIGSTOP stilgezet terwijl Keepalived bleef draaien. B nam
het VIP over, toonde de actieve rol en beantwoordde een clientverzoek via het VIP.
Na hervatten kreeg A het voorkeurs-VIP terug en keerde de status van B terug naar
standby. Een afzonderlijke hersteltimer verstuurde eveneens SIGCONT. De
webinterface van de zelfstandige node activeerde de andere filtermodus en herstelde de oorspronkelijke
configuratie. De HA-koppeling en beleidssynchronisatie bleven werken.

Dit bewijst geen productie-beschikbaarheid bij een fysieke netwerkonderbreking,
upstreamstoring of uitval van de gedeelde hypervisor. Accountreplicatie en
afzonderlijke rollen waren op dat moment nog vervolgwerk. De latere [rolimplementatie](rollen.md) voegt beperkte lokale toegang toe.

### Anti-lockout en zichtbare concepten

De standalone en beide HA-labnodes zijn bijgewerkt met een gecontroleerd
beheerbronadres, de echte SSH-/webpoorten en een veiligheidsprofiel van root
(modus 0640, leesbaar voor de servicegroep). De bestaande activatiestatus van UFW
bleef behouden. De proef met een lege firewall ontdekte een ongeldige numerieke
invoegpositie. De installer draaide terug; de aangepaste prepend-opdracht werkte
daarna op dezelfde host.

Ingelogde API-verzoeken om het vaste Allow-blok te verwijderen, de vaste proxypoort
te wijzigen of een Deny voor de beheeruitzonderingen te plaatsen werden geweigerd.
Het actieve bestand bleef gelijk en er ontstond geen concept. Daarna is een
Timeout-wijziging op A gepubliceerd, op B verwerkt met behoud van B's eigen
beheerblok en op beide nodes teruggezet. De volledige overname-/herstelproef en
regelvolgordecontrole slaagden opnieuw na de updates. De aparte UFW-beheerregels
vallen buiten het opruimen van HA-regels.

De browserchecks controleren niet-opgeslagen, opgeslagen en actieve conceptstatus,
de afgeschermde verschillen, opslaan/verwerpen en de bestaande controles voor
beide thema's, talen en mobiele schermen. Het installeroverzicht en de opdracht
voor niet-rootgebruikers behouden de expliciete beschermde adressen en echte
hostpoorten. De Windows-suite draait 144 Python-tests met 7 platformskips.
Bestemmingsfilters en proxy-authenticatie blijven gelden: dit beschermt de
vastgelegde netwerktoegang, niet willekeurige routerings- of upstreamwijzigingen.

De definitieve Linux-run slaagde voor alle 144 Python-tests zonder skips, de
shellchecks en afzonderlijke HTTP-/account-/2FA-/audit-/opslaantests met Gunicorn
en Granian (elk twee workers). De extra backend is in een aparte test-venv
geïnstalleerd; de dependencies van de draaiende installatie bleven intact.

### Lokale gebruikersrollen

De Windows-suite slaagt voor 153 Python-tests (7 platformgebonden skips). De
Linux-installer voert alle 153 tests zonder skips uit. Ook typecontroles,
Python-codecontrole, frontendcontroles, shellsyntaxis en afzonderlijke HTTP-/
account-/2FA-tests met Gunicorn en Granian slagen. De browsertests controleren
monitor- en proxybeheerdersschermen, NL/EN, beide thema's, mobiele opmaak, rolkeuze
en het ongeldig maken van sessies. Bestaande accounts zonder rol behouden hun
beheertoegang.

De drie VirtualBox-nodes zijn bijgewerkt. Via de beveiligde API zijn tijdelijke
monitoraccounts aangemaakt, van rol veranderd en weer verwijderd. Oude sessies
werden ongeldig, terwijl het wachtwoord bruikbaar bleef. Monitors konden geen
de oorspronkelijke Tinyproxy-configuratie lezen of Tinyproxy herstarten. Proxybeheerders konden de
standalone-proxy herstarten, maar geen HA of accounts beheren. Gedeeld beleid
bleef op de gekoppelde back-upnode alleen-lezen. Beide HA-statuspanelen bleven
synchronisatie tonen. Een andere servicegebruiker instellen werd geweigerd zonder
concept of wijziging van actieve bestanden. Afzonderlijke tests controleren ook
beschermde systeemconcepten, optionele 2FA voor monitors en bescherming van de
laatste systeembeheerder in de CLI.

Alle drie de SSH-verbindingen tonen door VirtualBox-NAT `10.0.2.2` als bronadres.
De gelijke beheerbron is in dit lab dus te verwachten en is niet het eigen IP-adres
van elke node. Bronbeperkingen vervangen inloggen niet.

De regressiecontrole voor monitorregels controleert de volle tekstbreedte op
320, 390 en 1440 pixels in beide talen en thema's. Alleen proxy- en systeembeheerders
kunnen filterregels exporteren; een rechtstreeks exportverzoek van een monitor
krijgt 403. Dit is op alle drie de labnodes gecontroleerd met tijdelijke accounts
die na afloop zijn verwijderd.

## Documentatiewebsite

De Zensical-site bouwt met `--clean --strict`, inclusief controle op links en
ankers. Dezelfde build is vanuit een gegenereerd releasearchief gecontroleerd.
Playwright controleert Engelse/Nederlandse handleidingen, light/dark mode,
desktop/mobiele opmaak, taalverwijzingen, echte zoekresultaten en sluiten via het
toetsenbord. De lokale preview gebruikt `/ProxyPermit/` om relatieve Pages-paden
te controleren. Actionlint controleert de Pages-workflow. Dit bereidt publicatie
voor; het betekent niet dat GitHub Pages al is ingeschakeld of gepubliceerd.

## Releasedocumentatie en oude Actions-runs

De release-instructies maken nu onderscheid tussen voorbereiden, CI, taggen,
GitHub Release-bestanden en Pages-publicatie. De voorbeelden voor accountmigratie
maken expliciet een admin aan voordat lokale accounts worden ingeschakeld. Een
strikte documentatiebuild is een verplichte voorwaarde voor het releasearchief.
Actionlint, versiecontrole en schone/strikte Zensical-builds slaagden, ook bij
bouwen vanuit het gegenereerde broncodearchief.

Op 12 november 2026 zijn 39 afgeronde runs van de vervallen Pylint-workflow
verwijderd. Een vergelijking vóór en na de actie bevestigde dat alle 46 huidige
workflowruns en 61 huidige artefacten behouden bleven. Geen van die artefacten
hoorde bij de oude runs. Een oude commit bleef daarna rechtstreeks via SHA
bereikbaar: Actions opruimen wist de broncodegeschiedenis bij GitHub niet. Deze
wijzigingen maken geen release, verplaatsen geen stabiele tag en bewijzen geen
nieuwe geslaagde CI-run op GitHub.

## 13 november 2026 — regressiecontroles voor 1.2.1

Op Windows slaagden 159 Python-tests; zeven platformafhankelijke tests zijn
overgeslagen. Ook de frontendcontroles, Pylint, typecontrole van de installer voor
Windows/Linux en de HTTP-integratiecontrole met Granian slaagden. Afzonderlijke
browsertests bevestigden dat een verouderde bewerking of verwijdering de nieuwere
regel intact laat, ook na een achtergrondverversing terwijl het bewerk- of
bevestigingsvenster openstaat. Dit is in het Nederlands en Engels gecontroleerd.

Regressietests controleren ook gelijktijdige bewerkingen vanuit dezelfde revisie,
een concept of gewijzigd filtertype voordat een wachtend schrijfverzoek het slot
krijgt, ongeldige verzoeken en de telling van overgeslagen importregels. Bestaande
HA-tests controleren publicatie op A, schrijfbeperkingen op B en geauthenticeerde
beleidsoverdracht. Dit is geen nieuwe overnametest op afzonderlijke VM’s.

De strikte documentatiebuild en viewercontroles omvatten beide talen, beide
thema’s en schermbreedtes van 390 en 1440 pixels. De schermafbeeldingen gebruiken
afzonderlijke testgegevens.

In een afzonderlijke Linux-virtualenv met de huidige requirements slaagden ook
159 Python-tests; één test die rootrechten vereist is overgeslagen. De oude
WSL-serviceomgeving gebruikte nog pyrad 2.4. De RADIUS-testfouten verdwenen met
de vereiste 2.6.0 in de afzonderlijke testomgeving. De serviceomgeving is niet
aangepast.


## 15 november 2026

### Reload

De afzonderlijke Linux-controle slaagde voor 191 tests. Op Windows slaagde dezelfde
suite, met 15 overgeslagen tests voor POSIX-rechten of root. Ook de kwaliteits-,
type- en frontendcontroles slaagden. Een upgrade vanuit een afgeschermde bronmap
is daarnaast op een echte VM gecontroleerd.

De zelfstandige node en beide VirtualBox-HA-nodes doorstonden een echte reload als
serviceaccount: verse start- en eindmeldingen in het private journal, dezelfde
systemd-invocatie en hetzelfde proces-ID, plus een geslaagde lokale HTTP-controle.
Oude opstartmeldingen tellen niet als bevestiging. De lees-ACL’s op de native
bestanden blijven bij atomair opslaan en herstel behouden. Tinyproxy krijgt
hiervoor geen toegang tot beheergeheimen via lidmaatschap van de beheergroep.

Een afzonderlijke Tinyproxy-proef met versies 1.11.1 en 1.11.3 hield een
HTTP-overdracht en een CONNECT-tunnel open tijdens drie reloads en wisselingen
tussen allowlist en blocklist. Nieuwe verzoeken volgden het gewijzigde beleid:

```bash
python3 scripts/dev/check_reload.py
```

Deze proef gebruikt eigen tijdelijke bestanden, poorten en een eigen proces.
De geïnstalleerde service wordt niet herladen. Gebruik voor de beheerde HA-proef
wegwerp-nodes: noteer op beide nodes
`systemctl show tinyproxy.service -p MainPID -p InvocationID`. Voeg via A een
tijdelijk `.invalid`-domein toe met automatisch toepassen ingeschakeld. Wacht op
B’s gelijke revisie en verwijder daarna dezelfde regel. Beide proces-ID’s moeten
gelijk blijven; na elke bewerking moeten de revisies overeenkomen.


De geauthenticeerde A → B-proef slaagde voor toevoegen én verwijderen. Beide
Tinyproxy-proces-ID’s bleven gelijk, de oorspronkelijke filterinhoud is exact
hersteld en beide nodes keerden terug naar de oorspronkelijke gedeelde revisie.
OS-controles op alle drie de VM’s bevestigden dat Tinyproxy de native bestanden
alleen kan lezen en de beheeromgeving, accountfile en bestaande peergegevens niet kan lezen.

Deze reloadcontroles bewijzen geen bescherming tegen split-brain. Quorum/fencing
en tests met netwerkonderbrekingen blijven open op de [roadmap](vervolgwerk.md).

### Sleutelrotatie en TLS

De geïsoleerde Linux-suite slaagde voor alle 208 tests, zonder overgeslagen tests.
De Windows-suite slaagde met 19 platform- of OpenSSL-afhankelijke tests overgeslagen.
De rotatietests controleren intrekking van de oude sleutel, het aflopen van de
overgang, gelijktijdige verzoeken en herstel na een verloren bevestigingsantwoord.
Dit is nog geen volledige controle van sleutelrotatie via de browser op twee VM’s.

De TLS-tests gebruiken echte lokale verbindingen met tijdelijk gegenereerde
certificaten. Een eerste handshake controleert de vooraf vertrouwde SHA-256-pin
zonder HTTP-verzoek of peersleutel. Een tweede handshake controleert het gepinde
certificaat met OpenSSL, inclusief geldigheid en handtekening; daarna wordt de pin
opnieuw gecontroleerd. Pas daarna mag de peersleutel worden verstuurd. De pin
identificeert de node; de hostnaam en systeem-CA’s worden hiervoor niet gebruikt.
Een verkeerde pin, een verlopen certificaat en een certificaatwissel tussen beide
handshakes worden geweigerd. Gecontroleerde certificaatvernieuwing en pinmigratie
blijven open, evenals de aanvullende opslag- en herstarttests voor sleutelrotatie.

### Aanvullende HA-controles

De Linux-suite slaagt nu voor 231 tests zonder overgeslagen tests, inclusief
opslagfouten, een nieuwe optionele TOTP-code, de VIP-resource en de volgorde van
publicaties. De bestaande Playwright-instellingensuite en de nieuwe afzonderlijke
HA-beveiligingssuite slagen. De HA-suite controleert NL/EN, beide thema’s,
mobiel/desktop, focus, sluiten met onopgeslagen invoer, verkeerde wachtwoorden
en de beperkingen van de monitorrol.

Een echte sleutelrotatie via de browser slaagde op het VirtualBox-HA-paar.
B bevestigde de nieuwe sleutel automatisch; de oude sleutel kreeg 403 en de
nieuwe 200. De filters en het Tinyproxy-proces-ID op A bleven behouden. De eerste
proef vond een verouderde nginx-padbeperking. Na aanpassing van uitsluitend het
interne commitpad slaagde de volledige proef. Zie de upgradevoorwaarde in
[Beheer](beheer.md#de-ha-peersleutel-vernieuwen).

Een afzonderlijk KVM/libvirt-prototype gebruikte twee Ubuntu 24.04-nodes,
Pacemaker/Corosync, een TLS-qdevice-witness en de standaardagent `fence_xvm`.
De hostfencer was beperkt tot de UUID’s en bronadressen van de twee proxynodes;
de witness had geen fencing-sleutel. De proeven slaagden voor een vastgelopen proxy,
herstel zonder automatische terugkeer van het VIP, een achtergebleven VIP na het
doden van Keepalived, witnessverlies met verbonden peers, eenzijdige/volledige
peeronderbreking en een bevroren node met een onbereikbare fencer. Overname bleef
geblokkeerd tot fencing weer beschikbaar was. Daarna werd de bevroren VM eerst
uitgeschakeld voordat het VIP gezond op de andere node verscheen.

Dit bewijst de geteste foutscenario’s van het prototype, niet de productie-integratie.
De gewone HA-wizard en bestaande ProxyPermit-nodes zetten dit niet automatisch aan.
Platformadapters, integratie met beheerhandelingen, bredere storingstests,
certificaatvernieuwing en HTTPS voor de beheerinterface blijven open. Zet een volledig
oud OS-image bij herstel eerst via het platform in quarantaine totdat de clusterstatus
is beoordeeld. Gastsoftware kan geen herstel tegenhouden dat ook haar eigen
beveiligingsmaatregelen verwijdert.

De laatste Linux-controle slaagde voor 247 tests zonder overgeslagen tests, plus
shellcontroles en echte HTTP-controles met Gunicorn en Granian met twee workers.
Het echte HA-paar doorstond ook de volgordecontrole: B weigerde een tijdelijk
teruggezet lager publicatienummer, behield zijn filter en Tinyproxy-proces en
synchroniseerde weer nadat de oorspronkelijke publicatie was hersteld.

Daarna slaagde de interne certificaatvernieuwing op dat paar. B bevestigde de
nieuwe pin en verwijderde de oude uit zijn toegestane pins. Op beide nodes bleven
de Tinyproxy- en Keepalived-proces-ID’s en de filterbestanden behouden.
Peersleutelrotatie over de vernieuwde TLS-verbinding slaagde ook. De OS-UID in de
auditregistratie en het ontbreken van de peersleutel in die logregels zijn
gecontroleerd. De afgeronde herstelroute kon zonder wijzigingen opnieuw draaien.

De drie VM’s van het afzonderlijke KVM-prototype delen één werkstation. Uitval
van die gedeelde fysieke host valt buiten deze proeven. De VM’s zijn opnieuw
gestart voor onderstaande onderhoudsproeven. De bestaande standalone- en twee VirtualBox-HA-nodes blijven
draaien. Standaard HTTPS voor de beheerwebsite blijft gepland: interne HA-TLS-
vernieuwing schakelt HTTPS op die website niet in.

#### Controle van clusterstatus en onderhoud per node

Het afzonderlijke KVM-paar draait nu echte, door de installer beheerde
ProxyPermit-services boven op het door het OS voorbereide cluster. Beide nodes
doorliepen de ondersteunde route `--upgrade --cluster-maintenance` met succes.
Voor en na iedere update zijn pakketversies, Keepalived-configuratie en
gezondheidscontrole, clusterconfiguratie en -profiel, native proxyconfiguratie,
filterbestand en accounts vergeleken. Die bleven allemaal behouden; de
applicatierelease veranderde op beide nodes.

De actieve node droeg de VIP over voordat lokale wijzigingen begonnen. Een tweede
onderhoudsaanvraag werd geweigerd zolang de eerste reservering bestond. Na
procesafsluiting bleven het herstelbestand en de bijbehorende reservering intact;
expliciet herstel zette standby terug. Ook een afzonderlijke mislukte
gezondheidscontrole liet de reservering staan. De echte root-herstelopdracht
controleerde vervolgens de lokale beheerinterface en proxy en de bescherming op
de andere node voordat hij de reservering vrijgaf.

De root-statusexport is op beide nodes gecontroleerd. De applicatieaccount kon
alleen de beperkte status lezen en kreeg geen toegang tot de CIB. Witnessverlies
leverde een verminderde beschermingsstatus op. Na het stoppen van de exporter
verviel de gezonde status automatisch naar onbekend. Geïsoleerde tests weigeren
ook fencingtoewijzingen zonder verschillende doelen voor beide nodes,
tegenstrijdig VIP-bezit, ongeldige gegevens en onveilige bestandsrechten.
Playwright slaagde voor NL/EN, beide thema’s, kleine en grote schermen,
toetsenbord/focus, onopgeslagen wijzigingen, herauthenticatie en de monitorrol.

Hiermee wordt de productieclusterinrichting nog niet automatisch ingeschakeld.
Andere platformadapters, clusterbewust verwijderen/terugdraaien en de overige
onderbrekingsproeven staan nog open. Zie [Vervolgwerk](vervolgwerk.md).

De laatste Linux-controle slaagde voor alle 280 Python-tests, zonder overgeslagen
tests. Lint- en installertypecontroles, shellcontroles en de echte HTTP-proeven
met Gunicorn en Granian met twee workers slaagden ook. De strikte documentatiebuild
slaagde eveneens. De schone installatietest vond een fout in de voorbereiding van
de back-upmap vóór de import als serviceaccount; die is opgelost. Installerzelftests
isoleren nu zowel de clusterreservering als certificaatvernieuwing van de echte
host. Beschrijfbare native conceptback-ups worden gecontroleerd zonder recursieve
rechtenmigratie als root.
