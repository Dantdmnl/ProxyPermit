# ProxyPermit installeren

[English](../en/installation.md) · [Documentatie](README.md)

**Voor:** de systeembeheerder die de server installeert of onderhoudt. Wil je een console gebruiken
die al draait, begin dan bij [Eerste stappen](eerste-stappen.md).

| Wat wil je doen? | Ga naar |
| --- | --- |
| Eén server installeren | [Installeren op Debian of Ubuntu](#nieuwe-installatie-op-debian-of-ubuntu) |
| Twee servers met één gedeeld adres gebruiken | [Twee servers](#nieuw-ha-cluster-met-twee-nodes) |
| Een account toevoegen of herstellen | [Accounts en 2FA](#persoonlijke-beheerdersaccounts-en-optionele-2fa) |
| Een nieuwe versie installeren of teruggaan | [Bijwerken en herstellen](#upgrade-migratie-en-herstel) |
| ProxyPermit verwijderen | [De console verwijderen](#beheerconsole-verwijderen) |

**Dit heb je nodig:**

- een server met Debian of Ubuntu, systemd en Python 3.10 of hoger; zie
  [vereisten en geteste platformen](vereisten.md);
- root- of sudotoegang, en een tweede manier om bij de server te komen, zoals de console van de
  hypervisor;
- de release die je wilt installeren; zie [Een release downloaden en controleren](#een-release-downloaden-en-controleren).

Voer de opdrachten uit in de map met `install.sh`. Vervang de voorbeeldadressen door die van jezelf.

## Een release downloaden en controleren

Voer dit uit op de server, of op een andere computer en kopieer daarna de map. Gebruik het nummer van de
[nieuwste release](https://github.com/Dantdmnl/ProxyPermit/releases/latest):

```bash
version=1.5.0
base="https://github.com/Dantdmnl/ProxyPermit/releases/download/v$version"
curl -fLO "$base/proxypermit-$version.tar.gz"
curl -fLO "$base/proxypermit-$version.tar.gz.sha256"
curl -fLO "$base/proxypermit-$version.tar.gz.sig"
sha256sum -c "proxypermit-$version.tar.gz.sha256"
```

`OK` betekent dat de download compleet is. De handtekening bewijst daarnaast dat de projectbeheerder dit bestand heeft uitgebracht:

```bash
curl -fLO https://raw.githubusercontent.com/Dantdmnl/ProxyPermit/main/deploy/release-signers
ssh-keygen -Y verify -f release-signers -I release -n proxypermit-release \
  -s "proxypermit-$version.tar.gz.sig" < "proxypermit-$version.tar.gz"
```

Het antwoord moet beginnen met `Good "proxypermit-release" signature` en eindigen met deze vingerafdruk:

```text
SHA256:5BRL0tWGtbHVoXgdl7wUPmDSinj2QWU2DZsS+Nvthi8
```

Is het anders? Installeer het bestand dan niet en [meld het vertrouwelijk](https://github.com/Dantdmnl/ProxyPermit/security/policy).
Klopt het, pak het dan uit en open de map:

```bash
tar -xzf "proxypermit-$version.tar.gz"
cd "proxypermit-$version"
```

Heeft de server geen internettoegang? Download en controleer de bestanden dan op een andere computer en kopieer ze.
De console controleert de handtekening zelf als hij [een update installeert](beheer.md#bijwerken-vanuit-de-console).

## Nieuwe installatie op Debian of Ubuntu

### Installatie uitvoeren

```bash
bash install.sh
```

De wizard stelt vragen, toont een plan en wijzigt niets totdat je bevestigt. Als gewone gebruiker
word je daarna om sudotoegang gevraagd. Druk op Enter om een voorstel over te nemen. In het overzicht
kun je je antwoorden nog wijzigen, of **Discard plan and start over** kiezen.

Daarna doet de installer dit:

1. hij vraagt een wachtwoord voor de eerste beheerder;
2. hij installeert de benodigde pakketten en Tinyproxy;
3. hij bouwt ProxyPermit in een eigen map en test het;
4. hij start de console en controleert of die antwoordt.

Je ziet genummerde fases met hun duur. Mislukt een controle, dan toont de installer welke, zet hij de
vorige toestand terug en noemt hij de back-upmap met het volledige rapport, `release-checks.log`.

**Zonder vragen:** bekijk eerst het plan en voer het daarna uit. Geef
`--admin-password-file /pad/naar/bestand` mee voor een installatie zonder enige invoer, en maak dat
bestand alleen leesbaar voor root.

```bash
bash install.sh --plan
sudo bash install.sh --apply
```

### Beheertoegang beschermen

De wizard vraagt vanaf welk netwerk je de server beheert en welke poorten SSH en de console gebruiken.
Dit wordt het [anti-lockoutprofiel](beheer.md#anti-lockoutprofiel), zodat je jezelf later niet kunt
buitensluiten.

- Vul het adres in dat de server zelf ziet. Achter een router of reverse proxy kan dat een ander adres
  zijn dan dat van je computer.
- Houd het netwerk klein. Vul geen groot netwerk in voor de zekerheid.

Kies **Enable UFW after adding ProxyPermit rules** om de firewall in dezelfde stap aan te zetten.
Inkomend verkeer moet standaard geweigerd worden. Controleer eerst of andere diensten op de server open
poorten nodig hebben. Ben je via SSH verbonden, dan moet je eigen adres binnen het ingevulde netwerk
vallen.

Zonder wizard gebruik je `--management-cidr`, `--management-ssh-port`, `--management-web-port` en
`--enable-ufw`. Een upgrade zet de firewall nooit aan of uit.

### Beheerconsole openen

Kies in de wizard hoe je de console bereikt:

| Keuze | Gebruik dit als | Adres |
| --- | --- | --- |
| **Direct HTTPS** | Je de console vanaf een andere computer opent | Het adres in het overzicht, meestal poort 8444 |
| Alleen loopback | Je een SSH-tunnel of reverse proxy gebruikt | `https://127.0.0.1:8444`, of poort 8080 met HTTP |

**Direct HTTPS** vereist een vast IPv4-adres en een actieve firewall. Zonder wizard:

```bash
sudo bash install.sh --apply --manager-bind 192.0.2.10 \
  --manager-tls local-ca --management-cidr 192.0.2.8/32 --enable-ufw
```

**SSH-tunnel:** stuur de poort door die de installer toont en open dezelfde poort op je eigen computer.
Voor HTTP op poort 8080:

```bash
ssh -L 8080:127.0.0.1:8080 gebruiker@server
```

**Reverse proxy:** zie [Achter een reverse proxy](beheer-https.md#achter-een-reverse-proxy).

### HTTPS en HSTS

Bij HTTPS kies je waar het certificaat vandaan komt:

- **Local CA:** de installer maakt een certificaat en vernieuwt het. Vergelijk de getoonde vingerafdruk
  en vertrouw `/etc/proxypermit/management-tls/ca.pem` op de computers van waaruit je beheert. Voeg elke
  naam en elk adres toe waarmee je de console opent.
- **Own certificate:** geef het volledige pad van de certificaatketen en de sleutel, allebei in
  PEM-formaat en van root. De sleutel mag geen wachtwoord hebben en moet alleen leesbaar zijn voor root
  (`0600`). Zie [hoe je het vernieuwt](beheer-https.md#je-eigen-certificaat-vervangen-en-vernieuwen).

Zonder wizard gebruik je `--manager-tls local-ca`, of `--manager-tls custom` met `--manager-cert` en
`--manager-key`. Zonder deze opties gebruikt een nieuwe installatie HTTP dat alleen op de server zelf
bereikbaar is; het plan meldt dat. Poort 8443 is gereserveerd voor de verbinding tussen twee nodes.

Via HTTPS vertelt de console browsers om HTTPS te blijven gebruiken (HSTS). Bij de lokale CA staat dit
uit totdat je de CA hebt vertrouwd; zie [HSTS](beheer-https.md#hsts).

### Je apparaten toelaten

Na een nieuwe installatie kan alleen de server zelf de proxy gebruiken, en is de allowlist leeg. Open in
de console **Proxyconfiguratie** om het adres te kiezen waarop de proxy luistert en de netwerken die hem
mogen gebruiken. Voeg daarna je eerste regels toe. [Eerste stappen](eerste-stappen.md) laat zien hoe. Een
bestaande Tinyproxy-configuratie blijft behouden.

## Nieuw HA-cluster met twee nodes

Twee servers delen één adres, zodat de proxy blijft werken als er een uitvalt. Lees eerst
[wat dit wel en niet voorkomt](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname).

| Uitgangspunt | Route |
| --- | --- |
| Twee servers met ProxyPermit, of je gebruikt liever de console | Installeer beide zoals hierboven en volg [Hoge beschikbaarheid instellen](hoge-beschikbaarheid.md) |
| Twee nieuwe servers die je met één opdracht wilt inrichten | [Nieuwe servers direct als paar installeren](#nieuwe-hosts-via-de-installer) |

### Nieuwe hosts via de installer

Je hebt twee schone servers nodig met vaste IPv4-adressen op hetzelfde netwerk, een derde vrij adres voor
het gedeelde adres (VIP) en een VRRP-ID dat niemand anders op dat netwerk gebruikt. De
[HA-handleiding](hoge-beschikbaarheid.md#bereid-het-netwerk-voor) legt elke waarde uit.

Kies in de wizard op beide servers **Two-node HA** en controleer de waarden. Voer zonder wizard dit uit op
beide servers. Gebruik `node=b` op de tweede en de interfacenaam van elke server:

```bash
node=a
iface=ens18
cluster=(
  --mode ha --ha-node "$node" --ha-interface "$iface"
  --ha-node-a 192.0.2.11 --ha-node-b 192.0.2.12
  --ha-vip 192.0.2.10/24 --ha-client-cidr 192.0.2.0/24 --ha-vrid 51
)
bash install.sh "${cluster[@]}" --plan
sudo bash install.sh "${cluster[@]}" --apply
```

Daarna:

1. Open de console van elke node op het eigen adres.
2. Kies op A **Instellingen → Hoge beschikbaarheid → Node toevoegen** en gebruik de code op B.
3. Publiceer je regels op A en controleer op B of ze zijn aangekomen.
4. [Stel je apparaten in](apparaten-instellen.md) op het gedeelde adres, poort 3128.

De installer voegt deze firewallregels toe. Hun naam begint met **ProxyPermit HA**:

| Richting | Verkeer |
| --- | --- |
| In | TCP 3128 van je clientnetwerk naar het gedeelde adres |
| In | VRRP (IP-protocol 112) van de andere node |
| Uit | VRRP naar de andere node |
| In op A, uit op B | TCP 8443 van B naar A, om de regels te synchroniseren |
| Uit | TCP 3128 naar het gedeelde adres, om de proxy te controleren |

De adressen van een cluster kun je tijdens een upgrade niet wijzigen.

### Een HA-node uit bedrijf nemen

Hiermee haal je één node uit het paar. De console daarvan blijft werken, maar de proxy en de HA-diensten
stoppen.

1. Plan een onderhoudsvenster. Controleer dat de **andere** node het gedeelde adres heeft en dat apparaten
   via dat adres de proxy kunnen gebruiken.
2. Open op de vertrekkende node **Instellingen → Hoge beschikbaarheid → HA-beheeracties → Deze
   HA-node uit bedrijf nemen**. Bevestig de overname en vul je wachtwoord in en, als je 2FA gebruikt, je
   code.
3. Test de proxy opnieuw via het gedeelde adres.

De console weigert dit als de andere node het adres niet heeft. Mislukt een stap, dan komt de vorige
toestand terug. In het log staan de reden en de naam van de back-up:

```bash
sudo journalctl -u proxypermit-ha-retire.service -n 50 --no-pager
```

Op de server doe je hetzelfde met `sudo bash install.sh --retire-ha --plan` en daarna `--apply`. Volg bij
een cluster met beveiligde HA
[Een losgekoppelde node verwijderen](beveiligde-ha.md#een-losgekoppelde-beschermde-node-verwijderen).

## Persoonlijke beheerdersaccounts en optionele 2FA

De installer maakt het eerste account, een systeembeheerder. Voeg andere mensen toe onder
**Instellingen**, met een [rol](rollen.md) die bij hun werk past. Iedereen kan 2FA voor het eigen account
aanzetten.

Maak de accounts bij twee servers op allebei aan, of laat node B
[de accounts van node A gebruiken](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken).

Je kunt accounts ook op de server beheren, bijvoorbeeld als niemand meer kan inloggen:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python scripts/tools/accounts.py list
sudo .venv/bin/python scripts/tools/accounts.py set alice --role admin
sudo .venv/bin/python scripts/tools/accounts.py set bob --role manager
```

`set` maakt een account aan of geeft een bestaand account een nieuw wachtwoord. Andere acties:

| Opdracht of optie | Effect |
| --- | --- |
| `set NAAM --role ROL` | De rol van een nieuw account: `admin`, `manager` of `monitor`. Zonder deze optie wordt het een monitor. |
| `set NAAM --totp` | Toont ook een nieuwe 2FA-sleutel, bijvoorbeeld als iemand de authenticator kwijt is |
| `set NAAM --no-totp` | Zet ook 2FA uit |
| `role NAAM ROL` | Wijzigt alleen de rol |
| `remove NAAM` | Verwijdert het account |

Een wijziging logt die persoon overal uit. Geef een 2FA-sleutel alleen aan degene van wie hij is.

**Oudere installatie met één gedeelde login of RADIUS?** Maak eerst de accounts aan en controleer met
`list` of er minstens één `admin` is. Zet daarna
`AUTH_ACCOUNTS_FILE=/var/lib/proxypermit/accounts.json` in `/etc/proxypermit/.env` en herstart de console.

## Upgrade, migratie en herstel

### Beheerde installatie bijwerken

Je kunt ook [bijwerken vanuit de console](beheer.md#bijwerken-vanuit-de-console). Op de server:

1. Publiceer of verwerp concepten in de console. De installer overschrijft ze niet.
2. [Download en controleer de nieuwe release](#een-release-downloaden-en-controleren) en open de map.
3. Controleer het plan en voer het uit. Voeg `--install-dir` toe als je niet de standaardmap gebruikt:

    ```bash
    sudo bash install.sh --upgrade --plan
    sudo bash install.sh --upgrade --apply
    ```

4. Noteer de naam van de back-up die de installer toont.
5. Log in en test de proxy met een toegestaan en een geblokkeerd adres.

Accounts, wachtwoorden, 2FA, regels, instellingen en het adres van de console blijven gelijk. Werkt de
nieuwe versie niet, dan gaat de installer terug naar de oude.

Een upgrade bewaart de laatste vijf versies, inclusief de versie die draait, en verwijdert oudere kopieën
van het programma (ongeveer 80 MB per stuk). Alle back-ups van instellingen, regels en accounts blijven staan.

- **Twee servers:** werk één node tegelijk bij en test de proxy ertussen. Werk ze allebei bij voordat je
  de peersleutel of het interne certificaat vernieuwt.
- **Beveiligde HA:** gebruik [de onderhoudsstappen daarvoor](beveiligde-ha.md#onderhoud).
- **Nog op HTTP?** De upgrade verandert dat niet. Je kunt daarna
  [overstappen op HTTPS](beheer-https.md#via-de-webinterface).

### Oudere installatie migreren

Heb je een versie die niet met deze installer is geïnstalleerd? Begin dan zonder `--upgrade`:

```bash
bash install.sh --plan
sudo bash install.sh --apply
```

De installer zoekt de bestaande instellingen, eerst in `/etc/proxypermit/.env` en daarna in de
installatiemap en de bronmap. Hij behoudt je instellingen, wachtwoorden, regels, Tinyproxy-configuratie en
de manier waarop je de console bereikt.

### Terugzetten vanuit een back-up

De installer maakt vóór elke wijziging een back-up. Hiermee ga je terug naar de versie en bestanden van dat
moment:

```bash
sudo bash install.sh --rollback BACKUPNAAM --plan
sudo bash install.sh --rollback BACKUPNAAM --apply
```

De back-ups staan in `/opt/proxypermit/backups/`, elk met een lijst van de inhoud. Ze bevatten geheimen en
zijn alleen leesbaar voor root. Heb je sindsdien regels gewijzigd? Exporteer die eerst, want de back-up
vervangt ze. Zijn de firewallregels sinds de back-up gewijzigd, dan stopt de installer, zodat je die eerst
kunt bekijken.

Je kunt terug naar de laatste vijf versies. Bij een oudere back-up meldt de installer dat die versie niet
meer op de server staat en verandert hij niets. De bestanden blijven in de back-upmap staan.

Geïnstalleerde pakketten en systeemaccounts blijven staan. Is de stroom tijdens een installatie
uitgevallen, gebruik dan de lijst in de back-up om de bestanden zelf terug te zetten.

## Beheerconsole verwijderen

Voer dit uit vanuit een map buiten de installatie, bijvoorbeeld de uitgepakte release:

```bash
sudo bash install.sh --uninstall --plan
sudo bash install.sh --uninstall --apply
```

Dit verwijdert alleen de console. De proxy blijft draaien met zijn regels, en je configuratie, accounts,
logs, releases en back-ups blijven staan. Neem bij twee servers eerst
[de node uit bedrijf](#een-ha-node-uit-bedrijf-nemen).

Wil je de console weer gebruiken? Voer dan `sudo bash install.sh --apply` uit, zonder andere opties. Het
adres, het certificaat, de accounts en de instellingen blijven hetzelfde. Met de naam van de back-up kun
je ook [de verwijderde versie terughalen](#terugzetten-vanuit-een-back-up).

**Ook alle gegevens verwijderen** doe je met `--purge`. Exporteer eerst wat je wilt bewaren:

```bash
sudo bash install.sh --uninstall --purge --plan
sudo bash install.sh --uninstall --purge --apply
```

Dit wist ook de accounts, instellingen, certificaten, logs, releases en back-ups. De
Tinyproxy-configuratie, SSH, de firewallregels voor beheer en de geïnstalleerde pakketten blijven staan. Een
latere installatie begint dus met de bestaande filterlijst. Voeg bij beveiligde HA `--detached-ha` toe nadat
je [de node uit het cluster hebt gehaald](beveiligde-ha.md#een-losgekoppelde-beschermde-node-verwijderen).

## Webserver kiezen

De console draait op Gunicorn. Daar hoef je niets aan te wijzigen. Granian is een optioneel alternatief;
beide ondersteunen HTTPS en een reverse proxy:

```bash
bash install.sh --server granian --plan
sudo bash install.sh --server granian --apply
```

Een upgrade behoudt je keuze. Bij [Architectuur](architecture.md#webserver) staan de verschillen.
