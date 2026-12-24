# Herstel via de commandoregel

[English](../en/recovery.md) · [Beheerdershandleiding](beheer.md)

Voor als de console niet werkt of een installatie is onderbroken. Voor elke opdracht heb je root- of sudotoegang nodig.

- Maak verbinding met het **adres van de server zelf**, niet met het gedeelde adres. Werkt SSH niet, gebruik dan de console van de hypervisor
  of de server.
- Houd één sessie open terwijl je een nieuwe test.
- Noteer de geïnstalleerde versie en bewaar de back-ups en herstelbestanden totdat alles weer werkt.

## Lees eerst de status uit

```bash
cat /opt/proxypermit/current/VERSION
systemctl status proxypermit.service tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit -u proxypermit.service --since '30 minutes ago' --no-pager
```

Controleer een beschermd cluster vanaf **beide** hosts:

```bash
sudo corosync-quorumtool -s
sudo crm_mon --one-shot --failcounts
ip -4 address show
```

Controleer quorum, fencing en welke node het VIP heeft, en test de proxy vanaf een apparaat. Is quorum of fencing niet zeker, laat het VIP dan
aan Pacemaker over en herstel eerst de toegang tot de servers.

Kan de console de status van Pacemaker niet lezen, bekijk die dan apart. Corosync kan nog weten of er quorum is terwijl Pacemaker niet weet wie
het VIP heeft.

```bash
sudo systemctl status pacemaker.service corosync.service corosync-qdevice.service --no-pager
sudo journalctl --namespace=proxypermit -u pacemaker.service --since '30 minutes ago' --no-pager
```

## Kies de herstelactie die bij de situatie past

| Situatie | Wat doe je? |
| --- | --- |
| De console start niet na een upgrade | [Zet de back-up terug](installatie.md#terugzetten-vanuit-een-back-up) van vóór de upgrade |
| Niemand kan meer inloggen | [Stel een nieuw wachtwoord in of zet 2FA uit](installatie.md#persoonlijke-beheerdersaccounts-en-optionele-2fa) op de server |
| De regels zijn beschadigd na stroomuitval | [Onderbroken publicatie](problemen-oplossen.md#tinyproxy-start-niet-na-een-onderbroken-publicatie) |
| Het interne HA-certificaat is verlopen | [Vervang het](hoge-beschikbaarheid.md#een-verlopen-intern-certificaat-vervangen) |

Met beveiligde HA:

| Situatie | Wat doe je? |
| --- | --- |
| Het activeren van het cluster is onderbroken | Voer op beide nodes `sudo .venv/bin/python -m scripts.deploy.cluster_native --phase status` uit. Dat wijzigt niets. Volg de [tabel met stappen](beveiligde-ha.md#het-cluster-activeren). |
| Een upgrade of het terugdraaien is onderbroken | Herstel de console en proxy op de node. Bekijk het onderhoud met `sudo .venv/bin/python -m scripts.deploy.cluster_maintenance --status` en beëindig het met `--recover`. Zie [Na een onderbroken upgrade](beveiligde-ha.md#na-een-onderbroken-upgrade). |
| De nieuwe versie werkt niet | [Terug naar de vorige versie](beveiligde-ha.md#terug-naar-de-vorige-versie) |
| Het gedeelde adres is weg | [Een gestopt of haperend VIP onderzoeken](beveiligde-ha.md#een-gestopt-of-haperend-vip-onderzoeken) |
| Een node moet het cluster verlaten | [Een losgekoppelde node verwijderen](beveiligde-ha.md#een-losgekoppelde-beschermde-node-verwijderen) |
| Het fencingtoken is verlopen | [Vernieuw het token](beveiligde-ha.md#een-fencingtoken-vernieuwen) |

Voer de opdrachten die met `.venv` beginnen uit in de map `/opt/proxypermit/current`.

Vervang `BACKUP_NAME` door de naam die de installer toonde. Gebruik je een andere map dan `/opt/proxypermit`, open dan de map `current` daarin en
voeg `--install-dir` toe. Gebruik voor een server zonder beveiligde HA
[Terugzetten vanuit een back-up](installatie.md#terugzetten-vanuit-een-back-up).

De onderhoudsstatus kan ook dit melden:

- `reservation-mismatch`, of het herstelbestand van een andere node: vergelijk beide servers en bewaar de bestanden.
- `peerServingProtectedVIP: false`: deze node kon niet bevestigen dat de andere het VIP heeft.
