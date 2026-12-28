# Hoge beschikbaarheid instellen

[English](../en/high-availability.md) · [Documentatie](README.md)

Met twee servers gebruiken apparaten één gedeeld proxyadres. Valt een server uit, dan neemt de
andere dat adres over. Regels wijzig je op één node; de andere ontvangt ze automatisch.

**Voor:** een systeembeheerder met twee werkende zelfstandige servers. Probeer het eerst in het
[testlab](vm-lab.md).

!!! warning "Beide nodes kunnen actief worden"
    Valt het netwerk tussen de nodes uit, dan kan gewone HA niet voorkomen dat beide het
    gedeelde adres gebruiken. Lees [Begrijp de bescherming bij overname](#begrijp-de-bescherming-bij-overname)
    voordat je het in gebruik neemt.

## Begrijp de taak van elke node

Een node is één server. In deze handleiding pas je op **A** de gedeelde regels en
instellingen aan. **B** ontvangt ze automatisch. **Keepalived** verplaatst een
gedeeld virtueel IP-adres (het **VIP**) naar de gezonde node. Apparaten gebruiken
het VIP als proxyadres en hebben na overname dus geen ander adres nodig.

Er zijn twee verschillende taken:

| Taak | Zo werkt het |
| --- | --- |
| Beleid aanpassen en kopiëren | Publiceer op A; B haalt het beleid automatisch op en past het toe |
| Verkeer afhandelen | De gezonde node met het VIP bedient de apparaten |

B blijft alleen-lezen, ook terwijl die het verkeer afhandelt. Alleen met
[beveiligde HA](beveiligde-ha.md#filterregels-op-b-beheren-terwijl-a-uit-staat) kan een
beheerder regels op B wijzigen terwijl A uit staat.

Instellingen van de server zelf worden niet gekopieerd, en accounts alleen als je dat
[aanzet](#dezelfde-accounts-op-beide-nodes-gebruiken). HA is dus geen back-up.

### Dezelfde accounts op beide nodes gebruiken

Standaard heeft elke node eigen accounts. Wil je dat iedereen zich op beide nodes met hetzelfde wachtwoord, dezelfde 2FA en
dezelfde rol aanmeldt?

1. Open op **node A** **Instellingen → Gebruikers en inloggen → Accounts synchroniseren tussen nodes** en kies **Aanzetten**.
2. Doe op **node B** hetzelfde, met een beheerdersaccount van node B zelf. De ontvangen accounts verschijnen meteen, met de
   aanduiding **Van node A**.

Daarna kijkt node B elke minuut of er iets is gewijzigd.

- **Wijzig deze accounts op node A.** Wie je daar verwijdert, kan ook niet meer op B inloggen. Een nieuw wachtwoord, een andere
  rol of een wijziging van 2FA beëindigt de sessies op B.
- **Houd een eigen beheerder op node B.** Accounts van B zelf blijven zoals ze zijn. Bestaat een naam op beide nodes, dan
  gebruikt B het eigen account en toont het de naam.
- **Staat node A uit,** dan blijven de ontvangen accounts werken.
- **Uitzetten** op een van beide nodes verwijdert de ontvangen accounts van B. Komt A niet terug, kies dan eerst op B **Bewaar de
  ontvangen accounts op deze node**.

De accounts gaan over de beveiligde verbinding tussen de gekoppelde nodes, nooit als leesbare wachtwoorden. Node B ontvangt wel
de wachtwoordhashes en 2FA-geheimen. Beveilig B dus net zo goed als A. Bedrijfs- en RADIUS-accounts worden niet gekopieerd: stel
die aanmelding op elke node in.

### Zien op welke node je werkt

De inlogpagina en **Instellingen** tonen of je op A of B werkt. Dat blijft gelijk als het
gedeelde adres verhuist. Verhuist het terwijl je de console open hebt, dan bewaart de pagina
wat je hebt ingevuld en vraagt je opnieuw in te loggen: kies **Beheerconsole opnieuw openen**
en gebruik je account op die node.

Wil je een eigen naam op de inlogpagina tonen, stel dan `PROXYPERMIT_PUBLIC_NODE_LABEL` in
`/etc/proxypermit/.env` in en herstart `proxypermit.service`. Gebruik maximaal 32 letters,
cijfers, spaties, lage streepjes of koppeltekens. Iedereen die de pagina kan openen, kan de
naam lezen.

## Bereid het netwerk voor

Verzamel deze gegevens voordat je het instelformulier opent:

| Gegeven | Wat vul je in? |
| --- | --- |
| Adressen van A en B | Twee vaste IPv4-adressen op het HA-netwerk |
| Netwerkinterface | De verbinding op elke server die het HA-netwerk draagt; de naam kan per server verschillen |
| VIP met prefix | Een derde, ongebruikt adres dat buiten DHCP is gereserveerd, met de subnetgrootte erbij |
| Toegestaan clientnetwerk | Het netwerk waarvan apparaten de proxy mogen gebruiken |
| VRRP-ID | Op beide nodes hetzelfde ID, afwijkend van andere VRRP-groepen op dat netwerk |

De console stelt een vrij adres voor het VIP voor, maar kan het niet reserveren. Doe dat in je DHCP-server of
adresplan, of vraag het je netwerkbeheerder.

Op beide servers moet de firewall (UFW) aan staan en inkomend verkeer standaard weigeren. Controleer of het
[anti-lockoutprofiel](beheer.md#anti-lockoutprofiel) je eigen netwerk toont en houd een tweede sessie open. Het
instellen voegt alleen de firewallregels toe die HA nodig heeft. Dat vraagt UFW 0.36.2 of hoger; Ubuntu 22.04 is
dus niet geschikt voor HA.

B haalt de regels op bij A via een versleutelde verbinding op poort 8443 (TLS 1.3). B herkent A aan het
certificaat, zodat een andere server die plaats niet kan innemen.

## Maak A aan en laat B deelnemen

1. Open op **A**: **Instellingen → Hoge beschikbaarheid → HA instellen** en kies
   **Nieuw HA-cluster maken**.
2. Selecteer de gedetecteerde HA-verbinding. Controleer alle ingevulde gegevens, vul
   het vaste adres van B in en controleer het VIP en clientnetwerk.
3. Bekijk het plan en de firewallregels. Bevestig met je huidige wachtwoord en,
   indien ingesteld, je authenticatorcode. Wacht op afronding en log opnieuw in
   nadat de beheerinterface is herstart.
4. Kies op A **Node toevoegen** en kopieer de koppelcode. Deze verloopt na tien
   minuten. Behandel de code als een wachtwoord; plaats hem niet in logs of tickets.
5. Kies op **B**: **HA instellen → Aansluiten met koppelcode**. Plak de code,
   selecteer de HA-verbinding van B, controleer de wijzigingen en bevestig.
6. Wacht op afronding en log opnieuw in op B.

### Als het instellen mislukt

De console maakt eerst een back-up en gaat daarnaar terug als er iets misgaat; geïnstalleerde pakketten blijven
staan. Lees het getoonde resultaat voordat je het opnieuw probeert.

| Melding of situatie | Wat doe je? |
| --- | --- |
| De configuratie is na je controle gewijzigd | Bekijk het nieuwe plan en bevestig opnieuw. |
| Pakketten kunnen niet worden gedownload | Installeer `keepalived`, `ufw`, `openssl` en `iputils-arping` zelf. Er wordt geen internettoegang geopend. |
| Het gedeelde adres is in gebruik | Kies een ander adres en reserveer het. De controle ziet geen apparaat dat uit staat. |
| Een nieuwe poging blijft geblokkeerd | De vorige loopt misschien nog; zie hieronder. |

```bash
sudo systemctl status proxypermit-ha-setup.service
sudo journalctl -u proxypermit-ha-setup.service
```

Is de dienst gestopt en werkt de server zoals eerst? Verwijder dan
`/var/lib/proxypermit/ha-setup-request.json`, als dat bestand er nog staat, en begin opnieuw.

## Controleer vóór overdracht

- Onder **Instellingen** moeten de gepubliceerde en toegepaste revisies gelijk
  worden. Een revisie is een kenmerk van een versie van het gedeelde beleid.
  Geef B de tijd om dat beleid op te halen.
- Publiceer een kleine testwijziging zonder gevolgen voor gebruikers op A, controleer die op B en draai de wijziging terug.
- Test vanaf een echt apparaat een toegestane en een geblokkeerde website via het **VIP**.
- Stop tijdens een onderhoudsmoment de proxy op A. Controleer of B het VIP overneemt
  en dat apparaat bedient. Herstel A en controleer beide statusweergaven opnieuw.
- Leg de beheeradressen, het VIP, de hersteltoegang en de back-uplocatie vast.

Het paneel **Cluster** op de pagina Overzicht toont beide nodes: de rol, de proxy, het VIP, het laatste contact en de
synchronisatie. Een node kan niet in de andere kijken. Zonder beveiligde HA zie je daarom alleen van de node waarop je
bent ingelogd of die het VIP heeft.

Gelijke revisies bewijzen dat het beleid overeenkomt, niet dat clientverkeer werkt.
Controleer beide. Lees [Problemen oplossen](problemen-oplossen.md) bij een afwijking.

## Een node zorgvuldig verwijderen

Er zijn twee verschillende acties. Voor allebei heb je je wachtwoord nodig en, als je 2FA gebruikt, je code.

| Actie | Wat het doet | Gebruik dit om |
| --- | --- | --- |
| **Koppeling intrekken** | Stopt het kopiëren van de regels. Beide proxy's werken door met hun laatste regels. | De nodes opnieuw te koppelen |
| **Deze HA-node uit bedrijf nemen** | Stopt de proxy en de HA-diensten op deze node | Een server uit het paar te halen |

**Opnieuw koppelen:** kies op beide nodes **Instellingen → Hoge beschikbaarheid → HA-beheeracties → Koppeling
intrekken**. Maak daarna op A een nieuwe code en gebruik die op B. Een nieuwe code vervangt een eerdere die niet is
gebruikt, en een code werkt één keer. De klokken van beide nodes moeten goed staan.

**Een server eruit halen:** controleer eerst of de andere node het VIP heeft. Volg daarna
[Een HA-node uit bedrijf nemen](installatie.md#een-ha-node-uit-bedrijf-nemen).

## Begrijp de bescherming bij overname

De inrichting op deze pagina installeert Keepalived. Dat verplaatst het gedeelde adres als een
server of de proxy daarop uitvalt. Daarmee zijn de meeste storingen opgevangen, maar niet alle.

**Wat kan er misgaan?** Verliezen de twee nodes het contact met elkaar terwijl ze de apparaten
nog wel bereiken, dan denken ze allebei dat de ander is uitgevallen. Beide gebruiken dan het
gedeelde adres. Dit heet split-brain. Verbindingen kunnen mislukken totdat het netwerk is
hersteld. De regels blijven kloppen, omdat alleen A ze kan wijzigen.

| Bescherming | Wat het doet | Gewone HA | Beveiligde HA |
| --- | --- | --- | --- |
| Keepalived | Verplaatst het adres als een node of proxy uitvalt | Ja | Ja |
| Quorum met een derde server | Bepaalt welke node verder mag | Nee | Ja |
| Fencing | Schakelt een node uit voordat de andere overneemt | Nee | Ja |

**Instellingen → Hoge beschikbaarheid → Bescherming bij overname** toont bij gewone HA daarom **Quorum en fencing zijn
niet ingesteld**. Dat is geen fout en zegt niets over de synchronisatie van regels.

Verklein de kans op split-brain met twee gescheiden netwerkverbindingen tussen de nodes. Moet
je het uitsluiten, gebruik dan [beveiligde HA](beveiligde-ha.md). Die is experimenteel, en een
upgrade zet haar nooit vanzelf aan.

## De HA-peersleutel vernieuwen

Met deze sleutel haalt B de regels op bij A. Vernieuw hem als iemand anders hem gezien kan hebben, of als je eigen
beleid dat vraagt. De proxy en de regels blijven werken.

1. Controleer of beide nodes dezelfde versie hebben en of de synchronisatie werkt.
2. Kies op A **Instellingen → Hoge beschikbaarheid → Peersleutel vernieuwen** en bevestig met je wachtwoord en,
   als je 2FA gebruikt, je code.
3. Wacht tot de console meldt dat het klaar is. B ontvangt de nieuwe sleutel vanzelf.

Reageert B niet binnen tien minuten, dan worden beide sleutels geweigerd.
[Koppel de nodes dan opnieuw](#een-node-zorgvuldig-verwijderen).

??? note "Gebruik je een eigen nginx voor poort 8443?"

    Sta vooraf ook `/internal/ha/credential-commit`, `/internal/ha/handback` en `/internal/ha/accounts` toe, naast
    `enroll` en `policy`. Behoud de beperking tot het adres van de andere node en weiger elk ander pad. Test met `sudo nginx -t` en herlaad nginx. Zie
    `deploy/nginx/proxypermit-ha.conf.example`.

## Het interne HA-certificaat vernieuwen

Dit certificaat beveiligt de verbinding tussen de nodes. Het is niet het certificaat van de website waarmee je
ProxyPermit beheert. Het is een jaar geldig; de console waarschuwt 30 dagen voordat het verloopt.

Controleer eerst of beide nodes dezelfde versie hebben en of de synchronisatie werkt. Voer daarna dit uit op A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates plan
sudo .venv/bin/python -m scripts.deploy.ha_certificates stage
sudo .venv/bin/python -m scripts.deploy.ha_certificates activate
```

- `plan` toont wat er gaat gebeuren en wijzigt niets.
- `stage` biedt het nieuwe certificaat aan B aan.
- `activate` neemt het in gebruik. Heeft B het nog niet ontvangen, dan wordt dit geweigerd: wacht even en probeer het
  opnieuw.

De console herstart kort; de proxy blijft draaien. Voeg `--install-dir /jouw/pad` toe als je een andere map gebruikt, en
`--tls-service nginx.service` bij `stage` als je eigen nginx poort 8443 afhandelt.

**Toch niet?** Vóór `activate` trek je het aanbod in met `cancel`. Daarna kun je alleen nog afmaken: zet het oude
certificaat niet terug. **Onderbroken?** De server gaat bij de volgende start verder, of voer `recover` en daarna
`activate` uit. Accepteren de nodes elkaar niet meer, [koppel ze dan opnieuw](#een-node-zorgvuldig-verwijderen).

### Een verlopen intern certificaat vervangen

Is het certificaat verlopen, dan weigert B de verbinding en blijft B de laatste regels gebruiken. `stage` werkt dan niet
meer. Voer op A uit:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates replace-expired
```

Dit werkt alleen bij een certificaat dat verlopen is of binnen elf minuten verloopt. Het toont de vingerafdruk (pin) van
het nieuwe certificaat. Neem die over via je eigen SSH-verbinding en voer op B uit:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.ha_certificates trust --pin NIEUWE_PIN
```

B slaat de pin pas op nadat het geldige regels van A heeft ontvangen. Wacht op de volgende synchronisatie en voer
`activate` uit op A. De nodes blijven gekoppeld.

Het oude certificaat en de sleutels blijven bewaard in `/etc/proxypermit/ha-tls/maintenance`, alleen leesbaar voor root.
Het auditlog legt vast wie dit heeft gedaan.
