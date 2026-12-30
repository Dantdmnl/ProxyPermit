# Beveiligde HA (experimenteel)

[English](../en/protected-ha.md) · [Documentatie](README.md)

Gewone HA kan niet uitsluiten dat beide nodes tegelijk het gedeelde adres gebruiken.
Beveiligde HA kan dat wel: Pacemaker en Corosync bepalen welke node verder mag, een derde
server (de **witness**) geeft de doorslag, en **fencing** schakelt een node uit voordat de
andere overneemt.

**Voor:** een OS-beheerder met twee werkende, gekoppelde HA-nodes. Heb je die nog niet,
begin dan met [hoge beschikbaarheid instellen](hoge-beschikbaarheid.md).

!!! warning "Experimenteel"
    De gewone HA-installatie bevat deze beveiliging niet, en een upgrade zet haar nooit aan.
    Ze is getest in een Proxmox-lab. Probeer haar eerst op servers die je kunt herstellen.

| Wat wil je doen? | Ga naar |
| --- | --- |
| Een bestaand paar beveiligen | [Het cluster voorbereiden](#het-cluster-voorbereiden) |
| Verdergaan na een onderbreking | [De installatie afronden](#de-installatie-afronden) |
| Het VIP terugzetten naar A | [Het VIP terugzetten](#het-vip-terugzetten-naar-a) |
| Regels wijzigen terwijl A uit staat | [Filterregels op B beheren](#filterregels-op-b-beheren-terwijl-a-uit-staat) |
| Een node bijwerken of terugdraaien | [Onderhoud](#onderhoud) |
| Uitzoeken waarom het VIP niet werkt | [Een gestopt of haperend VIP](#een-gestopt-of-haperend-vip-onderzoeken) |
| Node B vervangen door een nieuwe server | [Node B vervangen](#node-b-vervangen-op-proxmox) |

## Het cluster voorbereiden

Voorbereiden verandert niets aan je huidige HA: het gedeelde adres blijft werken zoals nu. Plan
een onderhoudsvenster voor het laatste deel, de activering.

**Dit heb je nodig:**

- twee gekoppelde nodes met werkende [gewone HA](hoge-beschikbaarheid.md);
- een derde, kleine Linux-server als witness. Die mag niet afhangen van dezelfde host, stroom of
  hetzelfde netwerk als de nodes; een ander IP-adres alleen bewijst dat niet;
- toegang tot de Proxmox-API, of een van de andere [fencingplatformen](#fencingplatformen);
- SSH-toegang tot alle drie de servers die niet via het gedeelde adres loopt.

**In de console:**

1. Open het adres van node A zelf, niet het gedeelde adres. Ga naar **Instellingen → Hoge
   beschikbaarheid → Split-brainbescherming voorbereiden** en kies **Proxmox VE**. Bij
   **Vereiste netwerkverbindingen** staat welke poorten open moeten.
2. Vul de Proxmox-VM-ID's in, de IPv4-adressen van de witness en de Proxmox-API, en de hostnaam
   van de andere node. Kies **Proxmox-plan controleren**.
3. Lees **Firewallregels bij activering** als dat wordt getoond. Kies **Plan op deze node
   opslaan** en download het plan.
4. Kies op B **Proxmox VE** en **Importeer het plan van node A**. Vergelijk de vingerafdrukken en
   sla het plan ook daar op.
5. Kies op elke node **Clusterpakketten voorbereiden** en wacht tot dat klaar is. De nieuwe
   diensten blijven uit. Het plan op die node kan daarna niet meer worden gewijzigd.

Bevestig elke wijziging met je wachtwoord en, als je 2FA gebruikt, je code. Met **Opgeslagen plan
laden** zie je het plan terug. Mislukt de voorbereiding, kijk dan in het log en start haar opnieuw
met hetzelfde plan:

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-cluster-web.service
```

### De installatie afronden

De rest gebeurt op de servers, via SSH. Je voert hetzelfde commando uit op A, B en de witness. Het
doet telkens de volgende stap op die server en vertelt je waar je verdergaat. De console kan deze
stappen niet starten, dus iemand die in de console komt kan daarmee geen server uitschakelen.

Op A en B:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_guide
```

Installeer voor fencing via Proxmox eerst op A en B de bibliotheek van het besturingssysteem:

```bash
sudo apt install fence-agents-common python3-pycurl
```

Op Debian 12 heet het eerste pakket `fence-agents`.

Pak op de witness dezelfde [release](installatie.md) uit en voer dit uit in die map. De witness heeft een
actieve UFW-firewall nodig die je SSH-verbinding toelaat:

```bash
sudo python3 -m scripts.deploy.cluster_guide
```

**1. Certificaten en sleutels.** De servers hoeven elkaar niet via SSH te bereiken. Elke server toont
een tekstblok dat je op de volgende plakt, met de regels `BEGIN` en `END` erbij.

| Voer het uit op | Dit gebeurt er | Plakken |
| --- | --- | --- |
| A | Maakt de certificaataanvraag | Nog niets |
| Witness | Installeert de witnessdienst en ondertekent de aanvraag | Het blok van A |
| B | Maakt een eigen sleutel voor deze uitwisseling | Nog niets |
| A | Bewaart het certificaat en maakt de clustersleutel | De blokken van de witness en B |
| B | Bewaart het certificaat en de clustersleutel | Het tweede blok van A |

Het laatste blok bevat de sleutels van het cluster. Het is versleuteld en alleen B kan het lezen. Heb
je het venster gesloten? Voer het commando op A uit met `--keys` om het blok opnieuw te zien.

**2. Fencing.** Plan een onderhoudsvenster. B gaat meteen door met deze stap; voer het commando op A
uit als B klaar is. Elke node:

1. vraagt om het [API-token van Proxmox](#fencingtoegang-op-proxmox) waarmee de andere VM kan worden
   uitgeschakeld, en bewaart het alleen als Proxmox het bevestigt;
2. vraagt je de naam van de andere node te typen en schakelt die node dan uit, alsof de stroom uitvalt;
3. wacht tot je die VM weer hebt gestart in Proxmox.

**3. Activeren.** Begin op de node die het gedeelde adres **niet** heeft. Die toont een blok dat vijf
minuten geldig is. Plak het op de andere node en voer het commando daarna nog eens uit op de eerste
node. Beide nodes wachten op elkaar en ronden de installatie af. De proxy is een of twee minuten onbereikbaar.

**Onderbroken?** Voer het commando opnieuw uit: het gaat verder waar het stopte. Als de installatie
klaar is, toont het de status van het cluster. Weigert het verder te gaan, dan noemt het de reden; los
die eerst op en start Keepalived niet zelf.

De controles in de console gaan over één node en verlopen na 90 seconden. Ze tonen wat klaar is,
maar vervangen de test niet waarin je echt een node uitschakelt.

## De losse stappen

Het commando hierboven doet dit allemaal voor je. Gebruik deze stappen om te bekijken wat er gebeurt,
of om een installatie te herstellen waarmee het commando niet verder wil.

### Het plan controleren vanaf de opdrachtregel

Je kunt het plan ook zelf schrijven. Er staan geen geheimen in. Gebruik je eigen gegevens, met A
als eerste en B als tweede:

```json
{
  "version": 1,
  "platform": "proxmox",
  "witness": "192.0.2.13",
  "fenceAddress": "192.0.2.100",
  "nodes": [
    {"name": "proxy-a", "address": "192.0.2.11", "target": "201"},
    {"name": "proxy-b", "address": "192.0.2.12", "target": "202"}
  ]
}
```

Kopieer hetzelfde bestand naar alle drie de hosts. Voer dit uit op A en B, in de map van de
geïnstalleerde applicatie (`/opt/proxypermit/current`). De eerste opdracht controleert alleen; de
tweede slaat het plan op:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node
sudo .venv/bin/python -m scripts.deploy.cluster_setup --plan /root/cluster-plan.json --role node --stage
```

Gebruik op de witness `--role witness`, in de map met de uitgepakte release.

- `checkedHost` moet `a` zijn op A, `b` op B en `witness` op de witness.
- `planHash` moet op alle drie de hosts gelijk zijn, ook als de opmaak van de bestanden verschilt.

Het plan komt in `/etc/proxypermit/cluster-plan.json`, alleen leesbaar voor root. De firewall,
Keepalived en Pacemaker veranderen niet. Los gemelde problemen eerst op, zoals een klok die niet
gelijkloopt of ontbrekende pakketten.

### Het OS en de witness voorbereiden

Heb je in de console **Clusterpakketten voorbereiden** gebruikt? Dan zijn de nodes klaar en is
alleen de witness nog over. Voer anders dit uit op elke node. De eerste opdracht toont het plan,
de tweede installeert de pakketten:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node
sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node --apply
```

Gebruik op de witness `--role witness`. De clusterdiensten blijven uit.

Houd met elke host een SSH-sessie open. Controleer of je een node via Proxmox zelf weer kunt
starten, want de fencingtest schakelt hem uit.

### De witness inschrijven en fencing van beide nodes testen

Deze stappen zijn voor een nieuw cluster met een lege certificaatopslag. Bestaat er al een opslag,
of is een stap halverwege onderbroken? Bewaar de bestanden dan en zoek eerst uit waar ze bij horen.

**1. Bereid de witness voor.** Voer dit uit op de witness en kopieer het openbare CA-bestand naar
`/root/witness-ca.crt` op A en B:

```bash
sudo corosync-qnetd-certutil -i
sudo python3 -m scripts.deploy.cluster_witness --apply
sudo openssl x509 -in /etc/corosync/qnetd/nssdb/qnetd-cacert.crt -noout -sha256 -fingerprint
```

**2. Kies één operatie-ID** met `openssl rand -hex 16`. Geef de variabele `operation` op beide nodes
die waarde en voer uit:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight workspace --operation "$operation"
```

`planHash` moet op beide nodes gelijk zijn. De uitvoer noemt ook `cluster`, de naam voor het
certificaat, en `directory`, de afgeschermde werkmap.

**3. Maak het certificaat.** Breng de bestanden over via SSH. De
[handleiding van Corosync](https://manpages.debian.org/bookworm/corosync-qdevice/corosync-qdevice-net-certutil.8.en.html)
legt elke opdracht uit.

| Host | Opdracht | Resultaat |
| --- | --- | --- |
| A en B | `corosync-qdevice-net-certutil -i -c /root/witness-ca.crt` | De node vertrouwt de witness |
| A | `corosync-qdevice-net-certutil -r -n "$cluster"` | Een aanvraag; kopieer die naar de witness |
| Witness | `corosync-qnetd-certutil -s -c /root/qdevice-net-node.crq -n "$cluster"` | Een ondertekend certificaat; kopieer dat naar A |
| A | `corosync-qdevice-net-certutil -M -c BESTAND` | Een PKCS#12-bundel; kopieer die naar B |
| B | `corosync-qdevice-net-certutil -m -c BESTAND` | B heeft hetzelfde certificaat |

De bundel bevat een privésleutel: houd die alleen leesbaar voor root. Sommige pakketversies melden
op B een fout terwijl de import is gelukt. De volgende stap laat zien of dat zo is.

**4. Controleer het certificaat en deel de sleutel.** Geef `witness_ca_sha256` de vingerafdruk uit
stap 1, het deel na `=`. Voer de eerste opdracht op beide nodes uit en vergelijk `certificateHash`.
Voer de tweede uit op A, kopieer `authkey` naar de werkmap op B en voer haar ook op B uit:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_preflight witness --operation "$operation" --ca-sha256 "$witness_ca_sha256"
sudo .venv/bin/python -m scripts.deploy.cluster_preflight key --operation "$operation"
```

**5. Test fencing in een onderhoudsvenster**, één node tegelijk:

1. Laat de fencingagent op de ene node de andere uitschakelen.
2. Leg op de node die nog draait vast dat de andere uit staat:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-off --operation "$operation"
    ```

3. Start de andere node via Proxmox en controleer de diensten.
4. Leg binnen tien minuten op dezelfde node vast dat de andere terug is:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_preflight fence-on --operation "$operation"
    ```

5. Herhaal dit andersom.

Beide opdrachten vragen de echte status op bij Proxmox. Wijzig je daarna de agent, het token of de
CA, herhaal dan de test.

### De nodes reserveren

Met een reservering draag je een node over aan het cluster: Keepalived stopt daar en kan niet meer
vanzelf starten. Gebruik deze sectie voor de eerste reservering en om na een onderbreking verder te
gaan.

1. Plan een onderhoudsvenster en kijk welke node het VIP heeft.
2. Reserveer eerst de **andere** node. Gebruik op beide nodes hetzelfde operatie-ID:

    ```bash
    sudo .venv/bin/python -m scripts.deploy.cluster_native --phase reserve --operation "$operation" --experimental
    ```

    Het JSON-rapport bevestigt dat Keepalived is gestopt en het VIP niet op die node staat.

3. Kopieer dat rapport via SSH naar de node met het VIP. Bewaar het, alleen leesbaar voor root, als
   `/var/lib/proxypermit-cluster-bootstrap/<operation>/peer-reserved.json`. Het is vijf minuten
   geldig; herhaal stap 2 voor een nieuw rapport.
4. Reserveer de node met het VIP met dezelfde opdracht. Die vergelijkt eerst de certificaten en de
   sleutel van beide nodes. Daarna is het VIP weg totdat je
   [het cluster activeert](#het-cluster-activeren).

**Onderbroken?** Bekijk beide nodes met `--phase status` en ga verder met hetzelfde operatie-ID.
Wacht na een herstart tot `timedatectl show --property=NTPSynchronized` de waarde `yes` geeft. Meldt
de opdracht dat het beschermingsprofiel of de Keepalived-instellingen zijn gewijzigd, zoek dan eerst
uit waarom.

### Het cluster activeren

Elke node meldt welke stap aan de beurt is. Je ziet dat onder **Instellingen → Hoge beschikbaarheid → Beschermde HA migreren
en herstellen**, op het adres van de node zelf, of op de opdrachtregel. Het operatie-ID en de
vingerafdruk van het plan moeten op beide nodes gelijk zijn; de fasen mogen verschillen. Wijkt een ID
af, ontbreekt het of is het verlopen? Stop dan en controleer beide hosts via SSH.

Voer dit uit op A en B vanuit de geïnstalleerde applicatiemap:

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native --phase status
```

Deze opdracht wijzigt niets. Doe wat elke node als vervolgstap meldt:

| Vervolgstap | Wat je kunt doen |
| --- | --- |
| `inspect-reservation` | Controleer de VIP-eigenaar, de migratie-ID's en de tijdsynchronisatie. Hervat eerst op de stand-bynode en daarna op de VIP-eigenaar. |
| `transport` | Controleer of Keepalived inactief is en geen node het VIP heeft. Bereid Corosync voor met de gedeelde sleutel en de witnesscertificaten. |
| `start` | Vergelijk het plan op beide nodes. Start vervolgens op elke node het versleutelde clusterverkeer. |
| `inspect-transport-and-pacemaker` | Controleer of beide nodes lid zijn en wederzijdse TLS met de witness werkt. Start Pacemaker en bereid vervolgens op beide nodes de gestopte VIP-resource voor. |
| `activate` | Controleer op beide nodes quorum, fencing en het gestopte VIP. Activeer het VIP één keer en rond de activering af op de andere node. |
| `finalize` | De bedoelde clusterconfiguratie is actief en het VIP heeft één gezonde eigenaar. Rond de activering af op de node die deze stap meldt. |
| `retry-activation` | Het VIP staat volgens de clusterconfiguratie nog stil, en de witness en fencing zijn beschikbaar. Controleer beide nodes en probeer het opnieuw op de node die de activering heeft aangevraagd. De opdracht herhaalt eerst de controles. |
| `verify-fencing-test` | Controleer het bewijs van de fencingtest. Bevestig een actuele test van uitschakelen en herstellen voordat je doorgaat. |
| `inspect-vip-health` of `review` | Onderzoek Pacemaker en de logs op de hosts. Start Keepalived niet zelf en bewaar de vastgelegde voortgang. |

Vervang `--phase status` door `transport`, `start`, `pacemaker`, `seed`, `activate`, `finalize` of
`retry-activation` om een stap uit te voeren, en voeg `--operation "$operation" --experimental` toe.

## Fencingplatformen

| Platform | Inrichting en teststatus |
| --- | --- |
| Proxmox VE met QEMU | ProxyPermit richt de clusterconfiguratie en firewallregels in. Gebruik certificaatcontrole en per node een eigen token dat alleen de andere VM kan bedienen. Getest in het Proxmox-lab: migratie, plotselinge stroomuitval, een netwerkscheiding en teruggaan naar een oudere release. |
| VMware vSphere | Richt `fence_vmware_rest` zelf in, met certificaatcontrole en unieke VM-namen. Geef het account alleen stroombeheer over deze VM’s. ProxyPermit leest de clusterconfiguratie die daaruit volgt. [Voorbeeld](#fencing-op-vmware-vsphere). Getest met een nagebootste vCenter, nog niet op VMware. |
| KVM/libvirt | Richt `fence_virtd` op de host en `fence_xvm` in het cluster zelf in. Gebruik een apart beheernetwerk en koppel elke node aan de UUID van de VM. Getest: ProxyPermit herkent dit in een draaiend cluster. |
| Fysieke servers | Gebruik per server één beheercontroller (BMC) met `fence_ipmilan`, IPMIv2 LAN+, ciphersuite 17 en de methode `onoff`, op een apart netwerk. Deelt de BMC de voeding met de server, voeg dan een fencingmethode met eigen voeding toe. [Voorbeeld](#fencing-op-fysieke-servers). Getest met een nagebootste BMC, nog niet op hardware. |

Op andere platformen dan Proxmox richt je Corosync, de witness, Pacemaker en de VIP-resource zelf in.
Test of elke node precies de juiste server kan uitschakelen en of die uit blijft, en of je hem op een
andere manier weer kunt starten. Dat een agent in het cluster staat, bewijst dit niet.

Meer informatie: [VMware REST-agent](https://github.com/ClusterLabs/fence-agents/blob/main/tests/data/metadata/fence_vmware_rest.xml),
[IPMI-agent](https://github.com/ClusterLabs/fence-agents/blob/main/agents/ipmilan/fence_ipmilan.py),
[Pacemaker over fencing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/fencing.html#fence-devices)
en de [testresultaten](verification.md).

### Fencing op VMware vSphere

In dit voorbeeld draait vCenter op `vcenter.example.com`, met de VM's `proxy-a` en `proxy-b`.

1. Maak in vCenter een account met een rol die alleen deze twee VM's kan in- en uitschakelen.
2. Installeer op beide nodes de agent, en voeg het CA-certificaat van vCenter toe aan de vertrouwde certificaten van het
   systeem:

   ```bash
   sudo apt install fence-agents-vmware-rest   # Debian 12: fence-agents
   sudo cp vcenter-ca.crt /usr/local/share/ca-certificates/
   sudo update-ca-certificates
   ```

3. Zet op beide nodes het wachtwoord in een script dat alleen root kan lezen, bijvoorbeeld `/etc/proxypermit-vmware/password`.
   Doe dat op dezelfde manier als in stap 3 voor [fysieke servers](#fencing-op-fysieke-servers).
4. Controleer op beide nodes of de agent beide VM's ziet:

   ```bash
   sudo fence_vmware_rest --ip=vcenter.example.com --username=fence@vsphere.local \
     --password-script=/etc/proxypermit-vmware/password --ssl --ssl-secure --action=list
   ```

5. Voeg op één node de fencing toe. `pcmk_host_map` koppelt de naam van elke node aan de naam van zijn VM:

   ```bash
   sudo pcs stonith create fence-vmware fence_vmware_rest ip=vcenter.example.com \
     username=fence@vsphere.local password_script=/etc/proxypermit-vmware/password ssl=1 ssl_secure=1 \
     pcmk_host_check=static-list pcmk_host_list="node-a node-b" \
     pcmk_host_map="node-a:proxy-a;node-b:proxy-b" op monitor interval=60s
   ```

6. Controleer met `sudo pcs stonith status` dat de fencing `Started` is, en test tijdens onderhoud beide richtingen.

Is vCenter uitgevallen, dan kan geen node worden uitgeschakeld en wacht een overname. Draai vCenter dus niet alleen op de host van
een van de nodes.

### Fencing op fysieke servers

In dit voorbeeld heeft node A zijn BMC op 10.0.1.11 en node B zijn BMC op 10.0.1.12.

1. Maak op beide BMC's een account `fence`. Dat heeft alleen het recht nodig om de stroom te bedienen.
2. Installeer op beide nodes de agent en `ipmitool`. Zonder `ipmitool` staat de agent er wel, maar kan hij niets uitschakelen,
   en de meeste systemen installeren het niet vanzelf mee:

   ```bash
   sudo apt install fence-agents-ipmilan ipmitool   # Debian 12: fence-agents ipmitool
   ```

3. Zet op beide nodes het wachtwoord in een script dat alleen root kan lezen. Zo staat het niet in de
   clusterconfiguratie:

   ```bash
   sudo install -d -m 700 /etc/proxypermit-bmc
   sudo install -m 700 /dev/null /etc/proxypermit-bmc/password
   sudoedit /etc/proxypermit-bmc/password
   ```

   Inhoud van het bestand:

   ```sh
   #!/bin/sh
   echo 'WACHTWOORD'
   ```

4. Voeg op één node fencing voor beide servers toe. Gebruik de namen die `crm_node -l` toont:

   ```bash
   sudo pcs stonith create fence-a fence_ipmilan ip=10.0.1.11 username=fence \
     password_script=/etc/proxypermit-bmc/password lanplus=1 cipher=17 method=onoff \
     pcmk_host_check=static-list pcmk_host_list=node-a op monitor interval=30s
   sudo pcs stonith create fence-b fence_ipmilan ip=10.0.1.12 username=fence \
     password_script=/etc/proxypermit-bmc/password lanplus=1 cipher=17 method=onoff \
     pcmk_host_check=static-list pcmk_host_list=node-b op monitor interval=30s
   ```

   Voeg geen locatieregel toe die `fence-a` bij node A weghoudt, zoals sommige handleidingen aanraden. Pacemaker laat het
   uitschakelen al door de andere node doen. Met zo'n regel is een upgrade van B niet af te ronden, omdat fencing van A stilstaat
   zolang B in onderhoud is.

5. Controleer met `sudo pcs stonith status` dat beide `Started` zijn; op welke node maakt niet uit. Test daarna tijdens
   onderhoud beide richtingen.

Sluit UFW ook uitgaand verkeer af, sta dan UDP 623 naar beide BMC's toe. Verliezen een server en zijn BMC tegelijk hun stroom,
dan kan de andere node niet bevestigen dat de server uit is. Hij neemt het gedeelde adres dan niet over, en clients hebben geen
proxy totdat de BMC terug is. Fencing met een eigen voeding, zoals een schakelbare stekkerdoos, voorkomt dit.

## Dagelijks gebruik

### Het VIP terugzetten naar A

Zet het VIP alleen terug naar A met de gecontroleerde actie op node A:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_vip status
sudo .venv/bin/python -m scripts.deploy.cluster_vip return-to-a
```

`status` wijzigt niets. Je ziet waar het VIP draait en wat een terugkeer
tegenhoudt. `return-to-a` weigert, tenzij aan alles is voldaan:

- het cluster is volledig beschermd en het VIP draait alleen op B;
- beide nodes zijn online en niet in stand-by;
- Pacemaker heeft op A geen VIP-fout geregistreerd;
- de proxy op A slaagt voor de gezondheidscontrole;
- de clusterconfiguratie komt overeen met het oorspronkelijke plan.

Daarna voegt de actie een tijdelijke plaatsingsregel voor A toe en wacht tot A
het VIP onder volledige bescherming voert. De regel wordt altijd weer
verwijderd, ook als de verplaatsing mislukt; daarna houdt de behoudscore het
VIP waar het draait. Clients kunnen tijdens de verplaatsing een korte
onderbreking merken. Staat er een fout op A geregistreerd, zoek dan eerst de
oorzaak; `status` toont het opschoonbevel. Gebruik nooit `crm_resource --move` of
`pcs resource move`: die laten een blijvende plaatsingsregel achter.

#### Het VIP automatisch terugzetten

Beleidswijzigingen doe je op A. Bereikt je beheernetwerk alleen het VIP, dan
kun je A het VIP zelf laten terugnemen. Zet daarvoor in `/etc/proxypermit/.env`
op node A:

```ini
VIP_AUTO_RETURN=true
VIP_AUTO_RETURN_DELAY=15
```

Een timer controleert elke minuut; na een wijziging is geen herstart nodig. De
terugkeer gebruikt dezelfde controles en dezelfde tijdelijke regel als
`return-to-a`, en vereist daarnaast dat:

- alle controles zonder onderbreking `VIP_AUTO_RETURN_DELAY` minuten slagen
  (5 tot 1440, standaard 15);
- Pacemaker op A minstens zo lang draait, zodat een herstarte of gefencete A
  een volledige periode wacht;
- B in de afgelopen 90 seconden de beleidsrevisie heeft bevestigd die A heeft
  gepubliceerd, zonder publicatiefout.

Clients merken dezelfde korte onderbreking als bij een handmatige terugkeer;
kies dus een vertraging die bij je gebruikers past. Het auditlog legt
`cluster_vip_auto_return_requested` en `cluster_vip_auto_returned` vast, op naam
van `automatic`.

Verlaat het VIP A binnen een uur na een automatische terugkeer opnieuw, dan zet
A het VIP niet meer zelf terug en legt `cluster_vip_auto_return_suspended` vast.
Een mislukte automatische verplaatsing doet hetzelfde. Gepland onderhoud of
standby van A telt niet mee. Zoek de oorzaak en voer daarna `return-to-a` uit;
een geslaagde handmatige terugkeer zet de automatische terugkeer weer aan.
`status` toont de instelling, een eventuele schorsing en wanneer de volgende
terugkeer mogelijk is.

### Filterregels op B beheren terwijl A uit staat

Op een beschermd cluster kan B tijdelijk de filterregels beheren als A uit staat.
Beide nodes hebben een versie met deze functie nodig, en B moet het beleid van A
daarmee minstens één keer hebben opgehaald. Werk dus beide nodes bij voordat je
dit nodig hebt.

**Overnemen op B.** Meld je op B aan als systeembeheerder. Het clusteroverzicht
toont **Regels hier beheren** als aan alles is voldaan:

- B heeft quorum, voert het VIP en heeft werkende fencing;
- de hypervisor heeft bevestigd dat A uit staat, door fencing nadat A het cluster
  verliet. Een onbereikbare A is niet genoeg;
- B heeft geen openstaande wijzigingen, en de actieve regels zijn die van A.

Anders noemt het overzicht de ontbrekende voorwaarde. Bevestig met je wachtwoord
en eventueel 2FA. De overname gebeurt nooit vanzelf: een wijziging die vlak voor
de uitval op A is gepubliceerd, heeft B misschien niet bereikt. Daarna kan
iedereen die regels mag bewerken dat op B doen. Tinyproxy-instellingen, accounts
en HA-instellingen worden nog steeds op hun eigen node beheerd.

Bij gewoon afsluiten van A komt geen fencing kijken, dus dat levert geen bewijs.
Moet A uit blijven, laat het cluster dat dan op B bevestigen:

```bash
sudo stonith_admin --fence NAAM_NODE_A
```

Dit schakelt de stroom van A uit. Controleer eerst de naam met `sudo crm_mon -1`.
Herstart B zelf terwijl A uit staat, dan is op dezelfde manier nieuw bewijs nodig.

**Als A terugkomt.** Start A gewoon. Op een beschermd cluster blijven de regels
op A na elke start alleen-lezen tot het cluster bevestigt dat A ze beheert. B
stopt met bewerken, biedt de regels aan A aan en wacht tot A ze heeft
gepubliceerd. Daarna beheert A de regels weer. Dit duurt normaal minder dan een
minuut en vraagt geen actie.

**Als beide nodes gewijzigd zijn.** Had A een wijziging gepubliceerd die B nooit
heeft ontvangen, dan wordt niets automatisch vervangen. A toont **Vergelijken en
kiezen**: een systeembeheerder ziet welke regels alleen op A of alleen op B staan
en kiest een van beide versies. De andere versie wordt op beide nodes vervangen;
elke node bewaart een back-up van de eigen vorige regels onder **Geschiedenis**.

**Als B niet terugkomt.** Gaat B verloren voordat de regels terug zijn, kies dan
op A **Doorgaan met de regels van deze node**. Wijzigingen op B worden dan
vervangen zodra B terug is. Doe dit voordat je B definitief vervangt: `rotate-key`
weigert zolang B nog als beheerder geregistreerd staat.

Dit commando toont op elke node wie de regels beheert en wijzigt niets:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.policy_writer --status
```

Bedient je eigen nginx-configuratie het interne HA-endpoint? Sta dan ook
`/internal/ha/handback` toe; zie `deploy/nginx/proxypermit-ha.conf.example`.

### Het cluster beheren als alleen het VIP bereikbaar is

Laat je beheernetwerk alleen het VIP toe, dan kom je altijd uit op de node die
het VIP op dat moment heeft. Regel dit voordat je het nodig hebt:

- **Accounts:** laat node B [de accounts van A gebruiken](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken), of
  maak dezelfde personen aan op beide nodes. Anders kun je met een account dat alleen op A bestaat niet op B inloggen.
- **SSH-hostsleutels:** elke node heeft een eigen hostsleutel. Na een verhuizing
  van het VIP waarschuwt SSH dat de sleutel van het VIP is veranderd. Zet die
  controle niet uit. Lees de vingerafdruk op de console van elke node met
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` en bewaar beide
  gecontroleerde sleutels voor het VIP-adres in `known_hosts`.
- **Terugkeer van het VIP:** zet [automatisch terugzetten](#het-vip-automatisch-terugzetten)
  aan. Zodra A terug is, beheert A de regels weer, maar het VIP blijft op B
  totdat het wordt verplaatst. Tot dat moment kun je via het VIP geen regels
  wijzigen.
- **Beide nodes gewijzigd:** het VIP keert dan niet vanzelf terug, omdat de nodes
  niet dezelfde regels hebben. De keuze tussen beide maak je op A. Iemand met
  toegang tot A zelf voert dan eerst [`return-to-a`](#het-vip-terugzetten-naar-a) uit.

Een SSH-tunnel naar het VIP, bijvoorbeeld `ssh -L 8080:127.0.0.1:8080 USER@VIP`,
stopt als het VIP verhuist. Open hem opnieuw en log in op de andere node. De
aanmeldpagina toont of dat A of B is.

## Onderhoud

### De nodes bijwerken

Werk één node tegelijk bij. De installer bouwt en controleert de nieuwe release eerst, terwijl de node
gewoon in dienst blijft. Daarna verplaatst hij het VIP naar de andere node en voert hij de wijziging uit.
Clients merken hooguit één korte onderbreking.

1. Controleer onder **Instellingen → Hoge beschikbaarheid → Bescherming bij overname** of het cluster gezond is.
2. Pak de nieuwe release uit op de node en start de installer. Voeg `--install-dir /jouw/pad` toe als
   je een andere map gebruikt:

    ```bash
    sudo bash install.sh --upgrade --cluster-maintenance --plan
    sudo bash install.sh --upgrade --cluster-maintenance --apply
    ```

3. Wacht tot **Bescherming bij overname** weer gezond is en werk dan de andere node bij.

Tijdens de wijziging kan maar één node het VIP bedienen. Een fout op die node, bijvoorbeeld doordat een
overbelaste hypervisor hem even stilzet, stopt het VIP dan tot de fout na
[1 minuut](#fouttime-out-en-automatische-updates) verloopt. Werk bij op een rustig moment en geef de hypervisor intussen geen ander zwaar werk. Wil je het eerder opnieuw
proberen, zie dan [De oorzaak zoeken en opnieuw proberen](#de-oorzaak-zoeken-en-opnieuw-proberen). Meldt
de installer **Cluster maintenance was not released**, wacht dan tot het VIP werkt en volg
[Na een onderbroken upgrade](#na-een-onderbroken-upgrade).

De installer start niet zonder quorum, een verbonden witness en werkende fencing. Pakketten van het
besturingssysteem, de Keepalived-configuratie en de clusterdiensten blijven zoals ze zijn. Regels
wijzig je nog steeds op A, ook terwijl B het VIP heeft. Na elke start zijn de regels op A alleen-lezen
totdat het cluster bevestigt dat A ze beheert.

### Terug naar de vorige versie

Gebruik de back-upnaam die de laatste upgrade toonde, en de installer van diezelfde upgrade:

```bash
sudo bash install.sh --rollback BACKUPNAAM --cluster-maintenance --plan
sudo bash install.sh --rollback BACKUPNAAM --cluster-maintenance --apply
```

Het plan toont welke versie terugkomt. Kijk in de releasenotities of die je huidige gegevens kan
lezen: accounts, regels, instellingen, fencing en firewallregels blijven zoals ze nu zijn. Dit werkt
alleen na een upgrade die met `--cluster-maintenance` is afgerond.

### Na een onderbroken upgrade

De andere node kan pas in onderhoud als deze klaar is. Herstel eerst de installatie op deze node; de
installer toont waar de back-up staat. Laat ProxyPermit die daarna controleren en het onderhoud
beëindigen:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_maintenance --recover
```

Wordt dit geweigerd, los dan de genoemde reden op. Verwijder
`/etc/proxypermit/cluster-maintenance.json` niet, hef het onderhoud van de andere node niet op en
start Keepalived niet zelf. Een volledige installatieback-up kun je op een beveiligde node niet met
de installer terugzetten; herstel het cluster dan via het besturingssysteem.

### Een losgekoppelde beschermde node verwijderen

Gebruik dit als een node het cluster voorgoed verlaat, maar de server blijft bestaan. Wil je een
nieuwe server op de plaats van B zetten, zie dan [Node B vervangen](#node-b-vervangen-op-proxmox).

**Houd vooraf** SSH-toegang tot beide nodes en toegang tot het fencingplatform.

1. Zorg dat de andere node het VIP heeft en quorum houdt. Dat regel je in het cluster zelf: de
   installer wijzigt het lidmaatschap, de witness en de fencing van de andere node niet.
2. Stop en maskeer op de vertrekkende node `pacemaker.service`, `corosync.service`,
   `corosync-qdevice.service` en `keepalived.service`.
3. Pak de release uit op die node, controleer het plan en voer het uit. Het noemt de diensten en
   firewallregels die worden verwijderd:

    ```bash
    sudo bash install.sh --retire-ha --detached-ha --plan
    sudo bash install.sh --retire-ha --detached-ha --apply
    ```

De console op deze node blijft werken, en de firewallregels voor beheer blijven staan. Is de stap
onderbroken, controleer dan of de diensten nog gemaskeerd zijn en voer hem opnieuw uit, te beginnen met
`--plan`. `alreadyRetired` betekent dat hij was afgerond. Bewaar de back-up als een controle mislukt.

Wil je ook de console verwijderen, controleer dan eerst je SSH-toegang:

```bash
sudo bash install.sh --uninstall --detached-ha --plan
sudo bash install.sh --uninstall --detached-ha --apply
```

SSH-instellingen, firewallregels voor beheer, de fencingagent, pakketten van het besturingssysteem, de
regels en de back-ups blijven op de server staan.

Weigert de installer een opgeslagen concept vanwege de eigenaar, rechten of koppelingen? Controleer dat
bestand dan met de hand. Wijzig niet de rechten van een hele map tegelijk.

## Een gestopt of haperend VIP onderzoeken

Maak via SSH verbinding met het eigen adres van elke node. Vergelijk welke
nodes online zijn, waar het VIP staat en wat er rond de eerste fout is gelogd.

```bash
sudo crm_mon --one-shot --failcounts
sudo corosync-quorumtool -s
sudo journalctl --namespace=proxypermit -u pacemaker.service -u keepalived.service --since "30 minutes ago"
```

**Na een volledige herstart** moeten beide nodes elkaar één keer zien voordat het cluster start (`wait_for_all`), ook als een van de twee de witness
al bereikt. **Bescherming bij overname** meldt het als daarop wordt gewacht. Controleer of Corosync op beide nodes draait en of ze elkaar bereiken.
Start Keepalived niet zelf. Zie de
[handleiding van Corosync](https://manpages.debian.org/bookworm/corosync/votequorum.5.en.html).

Dezelfde wachttoestand komt terug als één node alleen draait en de witness
kwijtraakt, ook al is het maar enkele seconden. Het VIP blijft dan weg, ook als
de witness weer bereikbaar is, totdat de andere node terug is. Start de andere
node als dat kan. Moet B uit blijven en is A geblokkeerd, voer dan op A uit:

```bash
cd /opt/proxypermit/current
sudo .venv/bin/python -m scripts.deploy.cluster_replace status
sudo .venv/bin/python -m scripts.deploy.cluster_replace recover-quorum --retired-vm B_VMID
```

Ga alleen verder als `status` als volgende stap `recover-quorum` noemt, en gebruik
de `standbyTarget` daaruit als `B_VMID`. Het commando weigert als de witness niet
verbonden is of Proxmox niet bevestigt dat B uit staat. B wordt niet verwijderd en
kan later weer aansluiten. Voor B bestaat zo'n commando niet: is B geblokkeerd,
breng dan A terug.

### De node met het VIP is uitgevallen en geen node neemt over

Op de pagina Overzicht staat **Clients hebben mogelijk geen proxy**. De andere node wacht, omdat hij niet kan bevestigen dat de
uitgevallen server uit is. Dit gebeurt als het fencingapparaat ook onbereikbaar is, bijvoorbeeld als een server en zijn BMC
tegelijk hun stroom verliezen, of als de Proxmox-host uit staat.

1. Herstel zo mogelijk de verbinding met het fencingapparaat. De overname volgt dan vanzelf: binnen 2 minuten op een cluster dat
   met 1.5 of nieuwer is ingericht, en binnen 15 minuten op een ouder cluster. Wil je het meteen opnieuw proberen, voer dan op de
   werkende node uit:

   ```bash
   sudo pcs stonith fence NODE --off
   ```

2. Lukt dat niet, ga dan naar de uitgevallen server. **Zorg dat hij echt uit is**, bijvoorbeeld door de stekker eruit te halen.
   Vertrouw niet op een ping of op een console die niet opent: een server zonder netwerk kan nog gewoon draaien.
3. Bevestig het pas daarna op de werkende node, met de naam die `sudo crm_mon -1` toont:

   ```bash
   sudo pcs stonith confirm NODE
   ```

De werkende node neemt binnen ongeveer een minuut over. Bevestig je dit terwijl de server nog draait, dan kunnen beide nodes
hetzelfde adres gebruiken.

### Mogelijk hebben beide nodes het virtuele IP

Op de pagina Overzicht staat **Mogelijk hebben beide nodes het virtuele IP** als Pacemaker twee eigenaren meldt, of als een node het adres
heeft terwijl Pacemaker dat niet weet. Dat tweede gebeurt ook korter dan een minuut nadat Pacemaker opnieuw is gestart op de node met het VIP:
het moet dan nog nagaan wat er draait. De waarschuwing verdwijnt dan vanzelf en er is niets mis.

Blijft hij langer dan een minuut staan, voer dan dit uit op beide nodes, met je eigen virtuele IP:

```bash
sudo crm_mon --one-shot
ip -4 address show | grep -F VIRTUEEL_IP
```

- **Maar één node toont het adres:** laat Pacemaker opnieuw kijken met `sudo pcs resource refresh proxypermit-vip`.
- **Beide nodes tonen het adres:** zet de node uit die `crm_mon` niet als eigenaar noemt, of B als hij beide noemt. Voer `sudo pcs stonith fence NODE --off` uit
  op de andere node. Zoek de oorzaak voordat je hem weer start.

### Pacemaker is gestopt na een storing

Pacemaker blijft uit na een fatale fout, bijvoorbeeld als de hypervisor een node
bijna een minuut stilzet. ProxyPermit stopt dan Keepalived op die node, omdat niets
het VIP nog beschermt tegen een tweede eigenaar. Na 30 seconden start het Pacemaker
opnieuw. Draaide de andere node, dan heeft die de defecte node meestal al
uitgeschakeld en het VIP overgenomen.

Pacemaker start het VIP pas als de node quorum heeft. Een node die alleen draait,
wacht soms eerst op de andere node; volg dan de stappen hierboven. Tot die tijd is de
proxy via het VIP onbereikbaar. Start Keepalived niet zelf. De oorzaak staat in het log:

```bash
sudo journalctl --namespace=proxypermit -u proxypermit-vip-release.service -u pacemaker.service -n 50
sudo crm_mon --one-shot
```

### Een node die alleen draait automatisch laten herstellen

A of B kan deze wachttoestand zelf opheffen. Zet daarvoor op beide nodes in
`/etc/proxypermit/.env`:

```ini
VIP_SURVIVOR_RECOVERY=true
```

Een timer controleert elke 15 seconden; na een wijziging is geen herstart nodig.
Een node heft de wachttoestand alleen op als:

- hij eerder in dezelfde Corosync-run quorum had, zodat hij na een herstart nog
  steeds op de andere node wacht;
- de andere node geen lid van het cluster is en de witness verbonden is;
- er geen clusteronderhoud bezig is;
- zijn eigen fencingagent via Proxmox bevestigt dat de andere VM uit staat.

Is Proxmox onbereikbaar of draait de andere VM, dan blijft de node geblokkeerd.
Het VIP is nog steeds onderbroken totdat de witness weer bereikbaar is en de
controles zijn geslaagd. Het auditlog legt `cluster_quorum_auto_recovery_requested`
en `cluster_quorum_auto_recovered` vast, op naam van `automatic`. Na drie
vrijgaven die Corosync niet bevestigt, stopt de node met proberen totdat hij weer
quorum heeft.

Heb je het cluster zelf ingericht, dan kunnen er andere quoruminstellingen gelden. Noteer die, en het
aantal stemmen, als je een koude start test.

### De oorzaak zoeken en opnieuw proberen

1. **Leg eerst de fouten vast.** Na het opschonen zijn ze weg. Gebruik het tijdstip in de foutmelding
   zelf: Pacemaker kan een oude fout later opnieuw melden.
2. **Lees wat de controle vond:** een onverwachte status van Keepalived, een ontbrekend adres of een
   proxy die niet antwoordde. Na een time-out ontbreekt de reden soms; vergelijk dan het journal en het
   kernellog met de belasting van processor, geheugen en opslag op de host.
3. **Los de oorzaak op** en controleer quorum, de witness, fencing en de proxy op de node.
4. **Laat Pacemaker het opnieuw proberen** als oude fouten beide nodes uitsluiten. Doe dit voor één
   node en vervang `proxy-node-a` door de clusternaam daarvan:

    ```bash
    sudo crm_resource --cleanup --resource proxypermit-vip --node proxy-node-a --operation monitor --interval 5s
    ```

5. Controleer of precies één node het VIP heeft en test de proxy vanaf een client.

Dit is getest in het [Proxmox-lab](verification-history.md#vip-herstellen-en-een-losgekoppelde-node-verwijderen-op-proxmox).

Een upgrade werkt ook het programma bij dat het VIP controleert, tenzij je dat zelf hebt aangepast.

**Een fout die je kunt negeren:** `pacemaker-controld` logt soms `error receiving from setup sock … Transport endpoint is
not connected (107)`. ProxyPermit leest elke paar seconden de clusterstatus, en een verbinding kan sluiten vlak voordat
Pacemaker klaar is met opzetten. In het lab gebeurde dit ongeveer 20 tot 40 keer per dag, zonder gevolgen voor de status
of het VIP.
Meldt de console ook een probleem, volg dan de stappen hierboven.

## Achtergrond: hoe het VIP verhuist

### Waarom het VIP terug kan komen op A

Pacemaker heeft een voorkeur voor A, maar laat het VIP staan zolang die node goed werkt. Na een overname houdt B het dus normaal als A terugkomt: de
voorkeur voor A telt voor `100` en blijven staan voor `1000`.

Verhuist het toch terug naar A? Dan had B meestal een fout. Eén fout sluit een node uit (`migration-threshold=1`). Krijgt A daarna ook een fout, dan heeft
geen van beide nodes het VIP, ook al zijn ze allebei online. Vergelijk het tijdstip van de verhuizing met de meldingen op B, en bekijk de fouttellers van
beide nodes. Dit gebeurde een keer [in het Proxmox-lab](verification-history.md#vip-van-b-naar-a-na-een-monitortime-out). Pacemaker legt
[plaatsing](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/constraints.html) en
[foutafhandeling](https://clusterlabs.org/projects/pacemaker/doc/3.0/Pacemaker_Explained/html/operations.html) uit.

### Fencing eerder opnieuw proberen

Mislukt fencing tien keer, dan wacht Pacemaker met een nieuwe poging tot zijn volgende periodieke controle. Standaard is dat
na 15 minuten. Clusters die met 1.5 of nieuwer zijn ingericht, controleren elke 2 minuten. Voer op een ouder cluster dit
eenmalig op één node uit:

```bash
sudo crm_attribute --type crm_config --set-name proxypermit-bootstrap-options \
  --id proxypermit-option-cluster-recheck-interval --name cluster-recheck-interval --update 2min
```

Gebruik de namen precies zoals hier, zodat ProxyPermit zijn eigen configuratie blijft herkennen.

### Kortere start van het VIP op een beveiligd cluster

Op een beveiligd cluster start Pacemaker Keepalived op maar één node, na quorum
en bevestigde fencing. Wachten op een andere VRRP-master heeft daar geen zin.
ProxyPermit start Keepalived daarom met
`/etc/keepalived/proxypermit-protected.conf`: een kopie van de gegenereerde
configuratie met VRRP versie 3 en een advertentie-interval van 0,2 seconden in
plaats van 1. Het systemd-bestand
`/etc/systemd/system/keepalived.service.d/proxypermit-protected-start.conf`
selecteert die kopie. Een upgrade per node voegt beide bestanden toe terwijl de
node in onderhoud is. Is de gegenereerde `keepalived.conf` of een van deze
bestanden aangepast, dan laat de upgrade alles zoals het is. Paren zonder
clusterbeveiliging houden het interval van 1 seconde, omdat hun nodes met de
advertenties bepalen wie het VIP krijgt.

### Fouttime-out en automatische updates

Eén VIP-fout sluit die node uit van het VIP (`migration-threshold=1`). Die fout
verloopt na 1 minuut (`failure-timeout=1min`). Staat de andere node uit, dan bepaalt dit
hoelang apparaten geen proxy hebben na een fout op de node die overblijft.

**Clusters die vóór 1.5.0-dev.5 zijn ingericht** gebruiken 10 minuten, of helemaal geen
grens. Verkort dit eenmalig. Werk eerst beide nodes bij naar 1.5.0-dev.5 of nieuwer en voer
dit dan op één ervan uit. Gebruik de namen precies zoals hier, zodat ProxyPermit zijn eigen
configuratie blijft herkennen:

```bash
sudo crm_resource --resource proxypermit-vip --meta --set-name proxypermit-vip-options \
  --nvpair proxypermit-vip-failure-timeout --set-parameter failure-timeout --parameter-value 1min
```

De VIP-monitor controleert elke 5 seconden Keepalived, het adres en de lokale
proxy, en is normaal binnen een seconde klaar. Een gezondheidscontrole die
2 seconden blijft hangen, krijgt nog één poging, zodat een kort gepauzeerde
gast het VIP niet meer verplaatst. Een proxy die weigert, krijgt 3 seconden om
terug te komen, omdat die na een gepubliceerde regelwijziging herstart; pas daarna
faalt de monitor. De eigen controle van Keepalived, elke 2 seconden, probeert het
ook opnieuw voordat een weigering telt. Nieuwe clusters geven de monitor 20 seconden; eerder
ingerichte clusters houden 10 seconden en krijgen de herhaalde controle bij de
volgende upgrade. Geef beveiligde nodes minstens 2 vCPU's: op het Proxmox-labpaar
met 1 vCPU pauzeerde drukte op de host de gasten 15 tot 38 seconden.

Automatische pakketupdates mogen de clusterdiensten op de node met het VIP niet
herstarten. Een herstart geeft het VIP vrij, en zonder fencing of met een
uitgesloten andere node neemt geen enkele node het over. Beheerde installaties
plaatsen `/etc/needrestart/conf.d/proxypermit-cluster.conf`, zodat needrestart
Pacemaker, Corosync, het quorumapparaat en Keepalived na een update alleen nog
meldt. Herstart ze tijdens gepland
[onderhoud](#onderhoud), één node
tegelijk.

## Node B vervangen op Proxmox

### Een vervangende stand-bynode controleren op Proxmox

Voer de controle uit op A vanuit de map van de actieve release. Gebruik een
kopie van het beschermde clusterplan die alleen root kan lezen. Wijzig in die
kopie alleen het Proxmox-VM-ID van B. Behoud de nodenaam en netwerkadressen van B,
zodat de vervangende VM dezelfde plaats in het cluster inneemt.

```bash
sudo .venv/bin/python -m scripts.deploy.cluster_native \
  --phase replacement-review --candidate-plan /root/replacement-plan.json
```

Het commando leest de lokale clusterstatus en geeft aan of A aantoonbaar beschermd
is, het VIP voert en de clusterconfiguratie vrij is voor onderhoud. Bij
`waiting-for-quorum` moet het cluster eerst weer quorum hebben. Houd de
vervangende node tot die tijd buiten het cluster.

`initialSetupWouldUse` toont de clusteridentiteit die een nieuwe inschrijving uit
het gewijzigde plan zou afleiden. Zo zie je vóór inschrijving of de identiteit
bij de witness verandert. `reviewed` bevestigt alleen de lokale controles. Voor
definitieve vervanging moet je ook vaststellen dat de oude VM uit blijft staan,
haar toegang tot het cluster en fencing intrekken, en synchronisatie en
VIP-overname met de vervanger testen.

### De node stap voor stap vervangen

Vervang je stand-bynode B door een nieuwe VM? Voeg dan `--replace-b NIEUW_VMID`
toe aan de oorspronkelijke waarden voor `--cluster`, `--pool`, `--node-a` en
`--node-b`. De oude B-VM moet uitstaan. De helper trekt eerst alle eerdere
tokens van B in. Daarna verplaatst hij de bevoegdheid van A van de oude VM naar
de vervanger en maakt hij voor de vervanger een token met een nieuwe naam,
beperkt tot VM A. Het bestaande token van A behoudt zijn waarde en krijgt de
nieuwe vervaldatum. De resultaten staan in `replace-NIEUW_VMID` in de bestaande
map met fencinggegevens. Zie de
[vervangingsproef](verification-history.md#definitieve-vervanging-van-de-stand-bynode-op-proxmox).

Voer daarna op node A als root de beveiligde stappen uit vanuit de actieve release
(`cd /opt/proxypermit/current && sudo .venv/bin/python -m scripts.deploy.cluster_replace STAP`):

1. `status` wijzigt niets. Je ziet de vastgelegde stand-by-VM, of B nog lid is
   van Corosync, of A op alle nodes wacht en welke stap volgt.
2. `recover-quorum --retired-vm OUD_VMID` is alleen nodig als A na het verwijderen
   van de oude B door WaitForAll geblokkeerd blijft. De stap weigert, tenzij B
   afwezig is, het VM-ID overeenkomt met de vastgelegde stand-by, de witness
   verbonden is en de eigen fencingagent van A via Proxmox bevestigt dat de VM
   uitstaat. Dit geldt alleen voor de draaiende Corosync; bij iedere volgende
   koude start wacht het cluster weer op alle nodes.
3. `retarget-fencing --scope BESTAND` gebruikt het root-only bestand
   `node-a-scope.json` uit `replace-NIEUW_VMID`; daar staat geen geheim in. De stap
   vereist quorum, het VIP op A en een ongewijzigde clusterconfiguratie. Hij werkt
   het profiel van A bij, legt het nieuwe doel vast in
   `/etc/proxypermit/cluster-members.json` en past de hosttoewijzing aan. Weigert
   Proxmox het token van A voor de nieuwe VM, dan wordt het vorige profiel
   teruggezet en verandert er verder niets.
4. `bundle --target NIEUW_VMID` schrijft `replacement-NIEUW_VMID.json` in de
   operatiemap. Daarin staan het plan, het ledenbestand en het gedeelde
   clientcertificaat voor de witness, maar nooit de Corosync-sleutel. De bundel
   is een uur geldig. Kopieer hem via een vertrouwd kanaal als root-only bestand
   (modus `0600`) naar de nieuwe B en verwijder de kopie na de join.

Bereid de nieuwe B voor als verse VM met dezelfde hostnaam en hetzelfde adres
als de oude B. Installeer hem vanuit dezelfde release als A met
`--mode ha --ha-node b`. Koppel hem in Instellingen aan A, installeer de
fencingagent (`scripts.deploy.proxmox_fence --apply`), laat de hostnaam van de
Proxmox-host naar het fencingadres verwijzen en schakel UFW in. Kopieer
`node-b.json` uit `replace-NIEUW_VMID` als root-only bestand naar B. Voer daarna op
B uit:

5. `join --bundle BESTAND --token node-b.json`. Met `--token` bouwt `join` het
   fencingprofiel van B uit het token en het Proxmox-adres en de CA die A
   gebruikt. De stap weigert tot aan alles is voldaan: dezelfde
   release als A, het beleid uit de bundel is gesynchroniseerd, de netwerktijd
   werkt, de clusterpakketten zijn voorbereid, de Proxmox-hostnaam verwijst naar
   het fencingadres en het eigen token van B bevestigt dat A aanstaat. Ontbreken
   de pakketten, dan slaat `join` het plan op en vraagt om
   `scripts.deploy.cluster_bootstrap --role node --apply`; voer daarna `join`
   opnieuw uit. `join` reserveert Keepalived, voegt de firewallregels van het
   cluster toe en installeert de Corosync-configuratie, het witnesscertificaat en
   het ledenbestand. Corosync blijft uit: B krijgt de clustersleutel pas bij de
   sleutelwissel vanaf A, zodat de oude B nooit met zijn oude sleutel terug kan.

Wissel daarna de clustersleutel. Clients blijven de hele tijd het VIP op A
gebruiken; in de labproef mislukte tijdens de wissel geen enkel clientverzoek.

6. Op A schrijft `prepare-key` het bestand `next-authkey` in de operatiemap en
   toont de SHA-256. Kopieer het bestand op dezelfde manier als de bundel naar B.
7. Op B controleert `install-key --key BESTAND` opnieuw de fencing van B,
   installeert de sleutel en start Corosync en het quorumapparaat. B wacht
   daarna op A. De stap toont de waarde `keySha256` voor de volgende stap.
8. Op A weigert `rotate-key --peer-key-sha256 WAARDE`, tenzij de waarde gelijk
   is aan de voorbereide sleutel van A. De stap zet maintenance mode aan in de
   eigen clustereigenschappen van ProxyPermit, zodat Pacemaker het VIP laat
   draaien. Daarna stopt hij de clusterdiensten op A, bewaart hij de oude sleutel
   als `previous-authkey`, start hij Corosync met de nieuwe sleutel en wacht hij
   tot B en de witness samen quorum vormen. Dan start hij Pacemaker op A.
   Verschijnt B niet binnen twee minuten, dan stopt de stap terwijl het VIP op A
   blijft; voer hem opnieuw uit om verder te wachten.
9. Op B start `start-cluster` Pacemaker zodra beide nodes en de witness het eens
   zijn. De clusterdiensten starten voortaan automatisch; Keepalived blijft uit.
10. Op A vereist `finish` dat beide nodes online zijn in Pacemaker. De stap haalt
    de stand-byvlag van B weg, zet maintenance mode uit en wacht tot de
    bescherming is bevestigd. Daarna verwijdert hij beide sleutelbestanden.
    Verwijder de oude VM pas na deze stap.

Gebruik in dit cluster nooit `pcs property set` voor maintenance mode. Dat schrijft
een tweede eigenschap `maintenance-mode` in een andere set. ProxyPermit weet dan
niet welke waarde geldt en meldt het cluster als gedegradeerd. `status` noemt
zulke dubbele eigenschappen en laat zien hoe je de extra kopie verwijdert.

De clusternaam en het witnesscertificaat blijven gelijk: die horen bij het
oorspronkelijke plan. Het ledenbestand bevat de huidige stand-by-VM en alle oude.
Een oud VM-ID kan nooit opnieuw als stand-by worden gebruikt.

## Fencingtoegang op Proxmox

### Een fencingtoken vernieuwen

Instellingen waarschuwt zeven dagen voordat het token van een node verloopt. Vernieuw het dan: zonder
geldig token kan de node de andere niet uitschakelen.

1. Is het al verlopen? Laat het VIP op de andere node totdat dit is opgelost, en open de console op het
   adres van de node zelf.
2. Maak in Proxmox een nieuw token dat alleen de andere VM kan bedienen.
3. Zet het in `/etc/proxypermit/proxmox-fencing.json`. Houd dat bestand alleen leesbaar voor root en
   behoud het CA-bestand. Controleer of `target` het ID van de andere VM is.
4. Controleer op beide nodes onder **Bescherming bij overname** of quorum en fencing gezond zijn en of
   één node het VIP heeft.

Ben je het cluster nog aan het voorbereiden? Herhaal dan de fencingtest met het nieuwe token.

### Toegang maken in een Proxmox-lab

In een testlab maakt `scripts/dev/proxmox_fencing.py` de toegang voor je aan. Voer het uit op de
Proxmox-host. Zonder `--apply` toont het alleen wat het zou doen.

- Het maakt één gebruiker, één rol en twee tokens. Elk token kan alleen de andere VM bedienen, binnen
  een bestaande pool. De rol heeft `VM.Audit` en `VM.PowerMgmt`; met die laatste kun je die VM ook
  starten en resetten.
- Het weigert bestaande accounts en uitvoermappen en controleert de rechten die eruit volgen. Na een
  fout laat het alles staan, zodat je kunt kijken wat er is gebeurd. Het schakelt nooit een VM uit.
- Tokens verlopen na 14 dagen, tenzij je anders kiest. Ze worden niet automatisch vernieuwd.

**De fencingagent.** Sommige versies van `fence_pve` kunnen geen API-tokens gebruiken. ProxyPermit
levert een versie mee die dat wel kan, onder een eigen naam; de agent van je distributie blijft staan.
Hij kan alleen de status opvragen en de ingestelde VM uitschakelen. Bekijk het plan en installeer hem
met:

```bash
sudo .venv/bin/python -m scripts.deploy.proxmox_fence
sudo .venv/bin/python -m scripts.deploy.proxmox_fence --apply
```

Zie [de broncode en licentie](https://github.com/Dantdmnl/ProxyPermit/tree/main/deploy/fence-agents).

**De bestanden.** `/etc/proxypermit/proxmox-fencing.json` bevat `version`, `host`, `pveNode`, `target`
(de andere VM), `expires`, `tokenId` en `token`. Alleen root mag het lezen, niet het account van de
applicatie. De CA staat in `/etc/proxypermit/proxmox-fencing-ca.pem`, en `host` moet overeenkomen met de
naam in het certificaat. Zet de certificaatcontrole nooit uit, en zet een token nooit in de
clusterconfiguratie of op een opdrachtregel.

Test altijd het uitschakelen en starten van een node voordat je het cluster activeert.
