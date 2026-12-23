# ProxyPermit installeren

[English](../en/installation.md) · [Documentatie](README.md)

**Voor:** de systeembeheerder die de server installeert of onderhoudt. Wil je een
bestaande beheerinterface gebruiken? Begin bij [Eerste stappen](eerste-stappen.md).

Zorg voor een ondersteunde Debian-/Ubuntu-host, root- of sudotoegang en een
onafhankelijke manier om de server weer te bereiken. Haal de broncode op van de
versie die je wilt installeren. Voer opdrachten uit vanuit de map met `install.sh`.
De voorbeelden gebruiken documentatieadressen; vervang ze door je eigen netwerkgegevens.
Bekijk de [vereisten en geteste platformen](vereisten.md) voordat je een host kiest.

## Kies je route

- [Zelfstandige node installeren](#nieuwe-installatie-op-debian-of-ubuntu)
- [HA-cluster met twee nodes opzetten](#nieuw-ha-cluster-met-twee-nodes)
- [Beheerdersaccounts en 2FA instellen](#persoonlijke-beheerdersaccounts-en-optionele-2fa)
- [Bijwerken, migreren of herstellen](#upgrade-migratie-en-herstel)
- [Beheerconsole verwijderen](#beheerconsole-verwijderen)

## Nieuwe installatie op Debian of Ubuntu

### Installatie uitvoeren

Gebruik Debian of Ubuntu met systemd en Python 3.10 of hoger. Voer de
opdrachten uit vanuit de hoofdmap van de broncode.

Open de wizard in een Linux-console of via SSH. Start je als gewone
gebruiker, dan vraagt de wizard na je bevestiging om sudo-toegang. De
instellingen die je al hebt ingevoerd worden overgenomen.

```bash
bash install.sh
```

Wil je het standaardplan voor één node eerst apart bekijken? Controleer de
uitvoer van `--plan` en voer daarna pas `--apply` uit.

```bash
bash install.sh --plan
sudo bash install.sh --apply
```

Bij een nieuwe installatie vraagt het installatieprogramma om een
beheerderswachtwoord. Het installeert de benodigde pakketten, bouwt een release
in een virtuele Python-omgeving en voert de tests uit. Een zelfstandige node
gebruikt een eigen serviceaccount met een sudoers-regel voor het herstarten
van Tinyproxy.

Tijdens het toepassen toont het installatieprogramma genummerde fases met hun
duur. Bij de controle van de release zie je in een terminal één regel die
meeloopt met de voortgang en de huidige test; zonder terminal, bijvoorbeeld in
een logbestand, verschijnt één regel per testmodule. Mislukt een controle, dan
toont het installatieprogramma alleen de mislukte controles, zet het de vorige
configuratie terug en bewaart het volledige rapport als `release-checks.log` in
de back-upmap die het noemt.

Druk op Enter om een getoonde standaardwaarde te gebruiken. De wizard
controleert de lokale consolepoort en stelt zo nodig een andere poort voor.
In het overzicht kun je instellingen nog aanpassen. Kies **Discard plan and
start over** om je keuzes te wissen en het systeem opnieuw te laten uitlezen.
Dit kan bij een nieuwe installatie en bij een upgrade. Gunicorn is de standaard.
Gunicorn en Granian ondersteunen allebei rechtstreeks HTTPS.

### Beheertoegang beschermen

De wizard vraagt naar het vertrouwde beheer-IP of netwerk en de echte SSH- en
webpoorten op de host. Controleer deze gegevens in het overzicht. Vul het
bronadres in dat de host daadwerkelijk ziet; NAT en een reverse proxy kunnen
dit veranderen. Kies geen breed netwerk om de installatie makkelijker te maken.
Een lokale installer kan het netwerk van een externe beheerder niet veilig raden.

Gebruik bij automatisering of een bestaande installatie de expliciete opties
`--management-cidr`, `--management-ssh-port` en `--management-web-port`.
Bij het [anti-lockoutprofiel](beheer.md#anti-lockoutprofiel) staan een voorbeeld,
herstelgedrag en beperkingen.

Kies bij een nieuwe installatie **Enable UFW after adding ProxyPermit rules**
om UFW te activeren zodra de regels voor beheer en proxy zijn toegevoegd.
Het standaardbeleid moet inkomend verkeer blokkeren. Als de wizard je
SSH-verbinding herkent, moeten het vertrouwde netwerk en de SSH-poort die
verbinding toelaten. Zorg voor een onafhankelijke console en controleer
bestaande firewallregels en andere diensten die inkomend verkeer nodig hebben.

Gebruik bij automatisering `--enable-ufw` met een expliciete `--management-cidr`.
Geef de SSH- en webpoorten op als ze afwijken van de standaard. De standaardkeuze
en upgrades laten de activatiestatus van UFW staan zoals die is.

### Beheerconsole openen

Kies **Direct HTTPS** in de wizard om de beheerconsole vanaf een ander apparaat
te openen. Selecteer een vast IPv4-adres van de server en geef het vertrouwde
IPv4-adres of subnet op van waaruit je beheert. In het overzicht staat de URL
die je kunt openen. Directe toegang vereist actieve UFW met een standaardbeleid
dat inkomend verkeer blokkeert. Controleer bestaande inkomende regels voordat je
het plan uitvoert. Gebruik je een lokale CA, verifieer dan de vingerafdruk en
vertrouw de CA op elk apparaat waarmee je beheert. Gebruik je een eigen
certificaat, open de console dan via een naam of IP dat in het certificaat staat.

Dit voorbeeld schakelt directe HTTPS-toegang met een lokale CA in. Vervang de
voorbeeldadressen door het IP-adres van de server en je eigen beheeradres.

```bash
sudo bash install.sh --apply --manager-bind 192.0.2.10 \
  --manager-tls local-ca --management-cidr 192.0.2.8/32 --enable-ufw
```

Kies de loopbackoptie voor een SSH-tunnel of reverse proxy. Stuur de luisterpoort
door en open lokaal de ingestelde poort en het bijbehorende protocol.

```bash
ssh -L 8080:127.0.0.1:8080 gebruiker@server
# Open http://127.0.0.1:8080 en log in.
```

Tinyproxy zelf luistert bij een nieuwe zelfstandige installatie op loopback.
Stel `Listen` en `Allow`/`Deny` in voor LAN-clients. De Nginx-voorbeelden staan in
`deploy/nginx/`. Zet `PROXY_FIX_ENABLED=true` alleen achter een vertrouwde proxy.
Een bestaande, door de beheerder ingerichte Tinyproxy-configuratie wordt behouden.

Voor installatie zonder interactie kan `--admin-password-file /pad/naar/bestand` worden
gebruikt. Beperk de rechten van dat bestand; wachtwoorden worden niet als
commandoregelargument doorgegeven. Het standaard releasepad is
`/opt/proxypermit/releases/`, met `/opt/proxypermit/current` als actieve verwijzing.

### HTTPS en HSTS

Authenticatie staat standaard aan. Gebruik `/connection` om zonder sessie te
controleren of ProxyPermit bereikbaar is. Voor de uitgebreide status via
`/health` heb je een ingelogd account nodig. Extra browserorigins in
`MANAGER_ALLOWED_ORIGINS` gelden alleen voor de oude sessieoverdracht.

Bij een nieuwe interactieve installatie stelt de wizard **HTTPS** met een
lokale CA voor op poort 8444. Voor loopback kun je ook **HTTP** op poort 8080
kiezen. Via **Edit management and firewall settings** kun je je keuzes aanpassen
voordat je het plan uitvoert. Poort 8443 is gereserveerd voor HA-synchronisatie.
Bij een installatie zonder wizard gebruikt de installer HTTP op loopback, tenzij
je `--manager-tls` opgeeft; het plan meldt dat. Die standaard is bewust: HTTP op
loopback verlaat de host niet, bestaande automatisering houdt haar adres en poort,
en een direct luisteradres op de host vereist altijd HTTPS. Gebruik het met een
SSH-tunnel of een TLS-reverse proxy, of geef `--manager-tls local-ca` op voor
directe HTTPS.

Bij HTTPS kun je kiezen uit twee opties.

- **Local CA** maakt een zelfondertekende CA en een servercertificaat dat
  automatisch wordt vernieuwd. Het gekozen luisteradres staat in het certificaat.
  Voeg andere DNS-namen of IP-adressen toe die gebruikers invoeren.
  Controleer de getoonde SHA-256-vingerafdruk en vertrouw
  `/etc/proxypermit/management-tls/ca.pem` op elk apparaat dat de console opent.
- **Own certificate** importeert een PEM-keten met het servercertificaat
  vooraan. Geef absolute paden op naar bestanden van root. De bijbehorende
  PEM-sleutel moet onversleuteld zijn en permissies `0600` hebben. Open de
  console via een naam op het certificaat. Regel de vernieuwing van de
  geïmporteerde bestanden zelf.

Bij automatisering kun je het plan bekijken met
`bash install.sh --manager-tls local-ca --plan`. Voor een eigen certificaat
gebruik je `--manager-tls custom`, `--manager-cert` en `--manager-key`.
Bij upgrades blijft de bestaande verbinding behouden. Zie [HTTPS voor beheer](beheer-https.md)
om HTTPS in te schakelen op een bestaande installatie.

Via HTTPS stuurt ProxyPermit standaard HSTS voor de huidige host. Met de
lokale CA staat HSTS eerst uit, zodat je de CA op de apparaten kunt vertrouwen. Zet
`HSTS_INCLUDE_SUBDOMAINS=true` alleen als alle subdomeinen HTTPS ondersteunen.
Achter een reverse proxy moet de HTTPS-indicatie uit een vertrouwde proxy
komen. Beperk de toegang tot de app-listener tot die proxy. De meegeleverde
Nginx-configuratie verbergt het versienummer; de generieke servernaam vereist
een afzonderlijke headerfilter om te verwijderen.

## Nieuw HA-cluster met twee nodes

Deze werkwijze stelt Keepalived en beleidsynchronisatie in. Quorum, een witness
en fencing worden niet automatisch ingericht. Lees vóór productiegebruik
[HA-bescherming en de beperkingen](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname).

### Twee zelfstandige nodes vanuit de webinterface koppelen

Installeer of upgrade beide hosts eerst als zelfstandige node. Gebruik vaste
IPv4-adressen op het HA-netwerk. UFW moet al actief zijn met inkomend verkeer
standaard geweigerd en met werkende beheertoegang. De omzetting behoudt de
bestaande regels en voegt gerichte regels voor clients, VRRP en intern
TLS-verkeer toe. Bij een uitgaand geblokkeerde firewall staan de nieuwe regels
B’s TLS-verbinding naar A en een TCP-controle via het virtuele IP toe. Proxyverkeer blijft onder het bestaande uitgaande beleid vallen.

1. Open op A **Instellingen → Hoge beschikbaarheid → HA instellen**.
   Kies **Nieuw HA-cluster maken** en selecteer het gedetecteerde HA-netwerk.
   De interface, het lokale adres, het clientsubnet en een voorstel voor het
   virtuele IP worden ingevuld. Vul het vaste adres van de tweede node in.
   Controleer het clientsubnet en reserveer het virtuele IP buiten DHCP.
2. Controleer het plan en de UFW-regels. Bevestig met je huidige wachtwoord
   en, als ingeschakeld, je authenticatorcode. De beheerconsole start opnieuw.
3. Log opnieuw in op A en kies **Node toevoegen**. De code is tien minuten geldig.
4. Kies op B **HA instellen → Aansluiten met koppelcode**. Plak de code en
   kies B’s eigen HA-interface. Controleer en bevestig de omzetting.
5. Log opnieuw in op B. Controleer dat beide nodes dezelfde beleidsrevisie
   tonen en test proxyverkeer via het virtuele IP.

De helper maakt een herstelback-up voordat instellingen veranderen. Bij een
mislukte uitvoering worden de vorige configuratie en servicestatus hersteld.
Geïnstalleerde pakketten blijven aanwezig. De back-upnaam staat in de voortgang
en in het servicelogboek van proxypermit-ha-setup.service. Een wijziging van
configuratie of filterregels na de plancontrole maakt het plan ongeldig.
Als packagebronnen door de firewall geblokkeerd zijn, moeten Keepalived, UFW
en OpenSSL vooraf beschikbaar zijn. Algemene internettoegang wordt niet geopend.
Bij een onzekere servicestart blijft de aanvraag geblokkeerd voor herhaling.
Controleer eerst `sudo journalctl -u proxypermit-ha-setup.service` en
`sudo systemctl status proxypermit-ha-setup.service`. Pas nadat de service is
gestopt en het herstel is gecontroleerd, mag een beheerder een achtergebleven
`/var/lib/proxypermit/ha-setup-request.json` verwijderen en een nieuw plan controleren.
Behandel koppelcodes als wachtwoorden; zet ze niet in tickets of logs.
Netwerkdetectie leest lokale interfaces, routes en bekende buren zonder het
subnet te scannen. Voor het aanmaken van A controleert de helper met ARP of
het virtuele IP al in gebruik is. Een stil apparaat of latere DHCP-toewijzing
kan nog steeds een conflict veroorzaken; reserveer het adres in IPAM/DHCP.
Bij het koppelen kiest B automatisch de interface als precies één gedetecteerd
adres overeenkomt met de koppelcode.

### Nieuwe hosts via de installer

Onder **Instellingen → Hoge beschikbaarheid (HA)** kun je de adressen,
netwerkinterface en VRRP-ID vooraf controleren. De webinterface geeft een
planopdracht voor een nieuwe host. Voer de installatie op beide hosts uit
volgens de stappen hieronder. Voor een bestaande node is het scherm bedoeld
om instellingen vooraf te controleren.

Bij een nieuwe HA-installatie voegt de installer drie UFW-regels toe. De
omschrijvingen beginnen met **ProxyPermit HA IN** of **ProxyPermit HA OUT**.

| Richting | Verkeer |
| --- | --- |
| IN | TCP 3128 vanaf het gekozen clientnetwerk naar het virtuele IP |
| IN | VRRP vanaf het peeradres naar het lokale node-adres |
| OUT | VRRP vanaf het lokale node-adres naar het peeradres |

Het installatieprogramma behoudt het standaardbeleid van UFW. Met de
standaardkeuze bewaart een uitgeschakelde firewall de nieuwe regels voor
later. De herstelback-up bevat de oorspronkelijke regels en legt vast of het
installatieprogramma UFW heeft geactiveerd. Automatisch herstel controleert
of die bestanden intussen zijn gewijzigd.

Gebruik twee schone Debian- of Ubuntu-hosts met systemd, vaste IPv4-adressen op
hetzelfde netwerk en een vrij virtueel IP-adres. De hosts moeten unicast VRRP
(IP-protocol 112) onderling kunnen uitwisselen. Sta TCP 3128 toe vanaf het
gekozen clientnetwerk en kies een VRRP-ID die op dat netwerk vrij is.

Kies in `bash install.sh` voor **Two-node HA**. Kies een gedetecteerd
vast IPv4-adres om de lokale interface en het adres vooraf in te vullen, of
voer beide handmatig in. Vul ook het adres van de andere node, het
gereserveerde virtuele IP en het clientnetwerk in. De wizard controleert je
invoer meteen. Bekijk en bevestig daarna het overzicht. Gebruik
de pijltjestoetsen of cijfers in een geschikte terminal. In eenvoudige
terminals werkt de genummerde invoer. Stoppen is de standaard bij het
bevestigingsscherm.

Voer dit op beide hosts uit. Gebruik op de tweede host `node=b` en vul per host
de eigen netwerkinterface in. Vervang de voorbeeldadressen door je eigen adressen.

```bash
node=a
iface=ens18
cluster=(
  --mode ha --ha-node "$node" --ha-interface "$iface"
  --ha-node-a 192.0.2.11 --ha-node-b 192.0.2.12
  --ha-vip 192.0.2.10/24 --ha-client-cidr 192.0.2.0/24 --ha-vrid 51
)
bash install.sh "${cluster[@]}" --plan        # Alleen het plan
sudo bash install.sh "${cluster[@]}" --apply  # Installeer deze node
```

Clients gebruiken het virtuele IP op poort 3128. De beheerde Keepalived-controle test of Tinyproxy lokaal
HTTP beantwoordt. Node A heeft voorrang en node B neemt over wanneer A uitvalt.
Met de loopbackoptie gebruik je per node een SSH-tunnel
zoals bij een zelfstandige installatie. De installer begint met een lege
allowlist. Koppel de nodes via **Instellingen → Hoge beschikbaarheid → Node toevoegen**.
Publiceer het beleid op A en controleer vóór ingebruikname van het virtuele IP
dat B dezelfde revisie heeft toegepast.

Bij upgrades van bestaande clusters blijven de bestaande Keepalived- en
sync-instellingen behouden. De installer weigert een wijziging van topologie
tijdens een upgrade.

Voor bestaande clusters met legacy-whitelistsync gebruiken de peers standaard
HTTPS met certificaatcontrole. Gebruik peeradressen die op het certificaat
staan en stel `SYNC_SCHEME=https`, `SYNC_VERIFY_CERT=true` en zo nodig
`SYNC_PORT` in. Bij TLS-terminatie
moet ProxyFix uitsluitend via de vertrouwde reverse proxy bereikbaar zijn.
`SYNC_ALLOW_INSECURE_TRANSPORT=true` maakt een tijdelijke uitzondering mogelijk
voor oude omgevingen. Nieuw ingerichte, gekoppelde HA-clusters synchroniseren
gepubliceerd beleid automatisch van A naar B.

### Een HA-node uit bedrijf nemen

Controleer tijdens een onderhoudsvenster dat de andere node het virtuele IP
heeft en dat clients via dat IP kunnen proxyen. Open op de standby-node
**Instellingen → Hoge beschikbaarheid (HA) → HA-beheeracties → Deze HA-node uit bedrijf nemen**.
Bevestig de overname en voer je wachtwoord en eventueel een authenticatorcode
in. Kies **Deze HA-node uit bedrijf nemen**.

De host controleert dat het virtuele IP niet lokaal is en dat TCP 3128 via dat
IP bereikbaar is, ook nadat de lokale services zijn gestopt. De actie verwijdert
de vastgelegde UFW-regels van deze node. Bij een fout herstelt de installer de
firewallbestanden en eerdere servicestatus. De beheerconsole blijft bereikbaar.
Bekijk de back-upnaam en eventuele foutdetails in het servicelogboek:

```bash
sudo journalctl -u proxypermit-ha-retire.service -n 50 --no-pager
```

Hetzelfde kan vanaf de host met `sudo bash install.sh --retire-ha --plan` en
daarna `sudo bash install.sh --retire-ha --apply`. Gebruik bij een afwijkend
pad dezelfde `--install-dir` als bij installatie. De actie is bedoeld voor
beheerde nodes met een vastgelegde set UFW-regels. Voor oudere clusters is een
afzonderlijke migratie nodig.

## Persoonlijke beheerdersaccounts en optionele 2FA

Een nieuwe installatie maakt een persoonlijk beheeraccount aan. Onder
**Instellingen** kun je accounts toevoegen of verwijderen, je wachtwoord wijzigen
en optionele 2FA voor je eigen account instellen. Het eerste account is systeembeheerder. Voor nieuwe accounts kies je een
[passende rol](rollen.md). Voor wijzigingen bevestig je je wachtwoord en, als die actief is,
een nieuwe authenticatorcode. De terminal blijft beschikbaar voor herstel.
Gebruik HTTPS voor beheer op afstand. Lokaal beheer via loopback kan via HTTP.

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python scripts/tools/accounts.py set alice --role admin --totp
sudo .venv/bin/python scripts/tools/accounts.py set bob --role manager
sudo .venv/bin/python scripts/tools/accounts.py list
```

Dit voorbeeld maakt expliciet een systeembeheerder en een proxybeheerder aan.
Laat `--totp` weg als je tijdens deze stap geen optionele 2FA wilt instellen.

Bij verlies van de authenticator kan de serverbeheerder een nieuwe sleutel
registreren met `set GEBRUIKER --totp`. Gebruik `--no-totp` om 2FA voor dat
account uit te schakelen. Een accountwijziging trekt de bestaande sessies voor
dat account in. Bij een bestaande installatie kun je eerst accounts aanmaken en
controleer daarna met `list` of minstens één account de rol `admin` heeft. Nieuwe
CLI-accounts krijgen standaard de rol `monitor` als je geen `--role` opgeeft. Stel
vervolgens `AUTH_ACCOUNTS_FILE=/var/lib/proxypermit/accounts.json` instellen en ProxyPermit
herstarten. Dit kiest lokale accounts in plaats van de oude enkele login of RADIUS.

Op HA-nodes registreer je accounts en authenticatoren per node. Log op elke node
afzonderlijk in. De lokale JSON-auditlog legt bij wijzigingen de accountnaam en
node vast. Gebruik een besloten terminal en deel de authenticatorsleutel alleen
met de eigenaar van het account.

## Upgrade, migratie en herstel

### Beheerde installatie bijwerken

Gebruik bij een door het OS ingericht quorum/fencingcluster
[onderhoud aan een beveiligd cluster](beheer.md#onderhoud-aan-een-door-het-os-beveiligd-cluster)
in plaats van de gewone upgradeopdrachten hieronder. Zelfstandige inrichting,
rollback, uit bedrijf nemen en verwijderen zijn op die beveiligde nodes geblokkeerd.
Via clusteronderhoud kun je een afgeronde applicatie-upgrade wel terugdraaien.
Gebruik na loskoppeling via het OS de procedure voor een
[losgekoppelde beschermde node](beheer.md#een-losgekoppelde-beschermde-node-verwijderen).

Werk voor v1.3.0 **beide** HA-nodes bij voordat je hun peersleutel of interne
certificaat vernieuwt. Bestaande HA blijft op Keepalived werken, tenzij je het
experimentele beveiligde cluster afzonderlijk inricht. Een upgrade zet reload niet aan;
bestaande HTTP-luisteradressen voor beheer blijven behouden.

Een upgrade verandert het beheertransport nooit. Gebruikt de console nog HTTP
zonder vertrouwde TLS-reverse proxy, dan verwijst het plan naar de migratie:
[schakel daarna over op HTTPS](beheer-https.md#via-de-webinterface), via
Instellingen of de OS-herstelroute.

Voor een installatie die door dit installatieprogramma wordt beheerd, haal je
eerst de gewenste release op en voer je vanuit die bronmap een upgrade uit.
De opdracht gebruikt de broncode in die map. Gebruik bij een afwijkend
installatiepad in alle opdrachten dezelfde `--install-dir`.

Stem opgeslagen configuratieconcepten vóór de upgrade af met degene die eraan
werkt. Publiceer of verwerp ze bewust; anti-lockout overschrijft een openstaand
concept niet. Houd een herstelconsole beschikbaar en bewaar de back-upnaam.
Wachtwoorden, 2FA en beheertoegang van bestaande accounts zonder rol blijven
behouden. Controleer na bijwerken de [rollen](rollen.md), het beheerbronprofiel en
de HA-beleidsstatus op beide nodes. Een monitor kan geen beleid exporteren;
gebruik daarvoor vóór de upgrade een proxy- of systeembeheerder.

```bash
sudo bash install.sh --upgrade --plan
sudo bash install.sh --upgrade --apply
```

De installer bouwt en test de release vóór de wissel en controleert na de
wissel of de beheerconsole bereikbaar is.

### Oudere installatie migreren

Gebruik deze route voor een installatie zonder installatiemarkering.

```bash
bash install.sh --plan                  # detectie en migratieplan, zonder wijzigingen
sudo bash install.sh --apply            # migratie met back-up
```

De installer zoekt eerst `/etc/proxypermit/.env`, daarna de `.env` in het
installatiepad en de bronmap. Bestaande instellingen, wachtwoordhashes, secrets,
filterregels en Tinyproxy-configuratie worden behouden. Een bestaande
Nginx/Unix-socket- of TLS-binding wordt bij upgrade niet overschreven.
De installer voegt expliciete migratie-instellingen toe aan de bestaande `.env`.

### Terugzetten vanuit een back-up

Bekijk eerst het herstelplan. Gebruik de back-upnaam uit de uitvoer van de installer.

```bash
sudo bash install.sh --rollback BACKUPNAAM --plan
sudo bash install.sh --rollback BACKUPNAAM --apply
```

Back-ups bevatten een herstelmanifest onder `/opt/proxypermit/backups/`.
Bij een mislukte installatie worden gevolgde bestanden en de vorige release
hersteld. Pakketten, nieuw aangemaakte systeemaccounts en lege directories blijven
bestaan. Onderbreking door stroomuitval vereist handmatig herstel met het manifest.
De herstelback-ups bevatten geheime sleutels en zijn alleen voor root toegankelijk.

## Beheerconsole verwijderen

Voer de verwijdering uit vanuit een bronmap buiten het actieve installatiepad.
Het plan toont welke bestanden worden verwijderd en welke gegevens bewaard
blijven. De installer stopt en deactiveert de beheerconsole en verwijdert de
actieve releaseverwijzing, unit en installatiemarkering. Een sudoers-regel die
exact overeenkomt met de standaardregel van de installer wordt ook verwijderd.

```bash
sudo bash install.sh --uninstall --plan
sudo bash install.sh --uninstall --apply
```

Gebruik de getoonde back-upnaam om de
[beheerconsole te herstellen](#terugzetten-vanuit-een-back-up).
Configuratie, accounts, logs, releases en back-ups blijven beschikbaar; de
retentietimers laten de eigen logs verder verlopen. Tinyproxy, Keepalived,
het serviceaccount en de systeempakketten blijven op de host. Plan bij bestaande
HA-synchronisatie eerst een onderhoudsmoment. De synchronisatie kan afhankelijk
zijn van de beheer-API op deze node.

Wil je de lokale ProxyPermit-gegevens ook definitief wissen? Bekijk en voer
de opschoning uit vanuit een aparte kopie van de broncode.

```bash
sudo bash install.sh --uninstall --purge --plan
sudo bash install.sh --uninstall --purge --apply
```

Deze optie wist lokale accounts, beheerinstellingen, certificaten, eigen
ProxyPermit-logs, releases en herstelback-ups. Exporteer vooraf wat je wilt
bewaren. Tinyproxy kan kort herstarten om terug te schakelen naar de
systeemlogging. SSH-instellingen, vaste regels voor beheertoegang,
UFW-configuratie, Tinyproxy-configuratie en systeempakketten blijven behouden.
Een latere installatie begint daardoor met de bestaande Tinyproxy-filterlijst;
vervang die eerst als je leeg wilt beginnen. Neem een HA-node eerst uit bedrijf. Gebruik bij een beveiligd HA-cluster ook
`--detached-ha` na het loskoppelen en uit bedrijf nemen van de node.

## Opslaan en activeren

Een opgeslagen concept staat apart van de bestanden die Tinyproxy leest.
Publiceren maakt een herstelpunt en past proxyconfiguratie en eventuele
filterwijzigingen samen toe. Bij mislukte
activatie worden die configuratie en eventuele wijzigingen in het filterbestand
teruggezet, waarna Tinyproxy opnieuw wordt gestart. Als ook herstel faalt,
meldt de interface dat de service op de server moet worden gecontroleerd.

Een herstart kan verbindingen onderbreken. Gelijktijdig gewijzigde bestanden geven
een conflict in plaats van stilzwijgend overschrijven. Tijdens een openstaande
configuratiewijziging wordt schrijven via de oude domein-editor geblokkeerd.
De bestaande HA-sync en oudere bewerkingsroutes gebruiken nog niet overal
hetzelfde versie- en transactiemodel; coördineer HA-onderhoud per node.

## Webserver kiezen

Gunicorn blijft de standaard en is bijgewerkt naar 26.2.0. Granian 2.8.7 is
beschikbaar als optionele Rust HTTP-server voor dezelfde Python/WSGI-app:

```bash
bash install.sh --server granian        # bekijk eerst het plan
sudo bash install.sh --server granian --apply
```

Voor lokaal gebruik: installeer `requirements/granian.txt` en start
`python -m app.runtime.server --backend granian`. Met `--check` toon je alleen de opdracht.
`APP_BIND` en `APP_WORKERS` regelen luisteradres en workers. Upgrades behouden
de eerdere `APP_SERVER` tenzij je expliciet een andere server kiest.
Beide servers ondersteunen directe TLS en kunnen achter een TLS-reverse-proxy
draaien. Zie [architectuur en HA-keuzes](architecture.md).

Een echte HTTP-test met tijdelijke configuratie kan met
`python scripts/dev/check_server.py --backend granian` of `--backend gunicorn`.
