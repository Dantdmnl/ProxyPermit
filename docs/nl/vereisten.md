# Vereisten en geteste platformen

[English](../en/requirements.md) · [Installatie](installatie.md) · [Verificatie](verification.md)

## Wat je nodig hebt

| Opstelling | Vereisten voor hosts en netwerk |
| --- | --- |
| Zelfstandig | Eén Debian- of Ubuntu-host met systemd, Bash, Python 3.10 of hoger en root- of sudo-toegang. Zorg dat de host de OS-pakketbronnen en de gebruikte Python-pakketbron kan bereiken. |
| Beheerde HA met twee nodes | Twee Linux-hosts met vaste IPv4-adressen, een vrij virtueel IPv4-adres (VIP) buiten DHCP, directe SSH- en beheertoegang tot beide nodes en een clientnetwerk dat het VIP kan bereiken. Gebruik de [HA-netwerkchecklist](hoge-beschikbaarheid.md). |
| Beveiligde HA (experimenteel) | Het beheerde HA-paar, gesynchroniseerde tijd, een onafhankelijke witness en een fencingpad dat ook werkt als een node onbereikbaar is. Gebruik de [handleiding voor beveiligde HA](beveiligde-ha.md) om het netwerk en gedeelde uitvalpunten te controleren. |

## Wat wordt geïnstalleerd

| Onderdeel | Afhankelijkheden en functie |
| --- | --- |
| OS-pakketten | De gewone installer gebruikt APT voor `python3-venv`, `tinyproxy`, `sudo`, `logrotate`, `ufw` en `acl`. Tinyproxy verwerkt proxyverkeer. Systemd beheert diensten en journals. Bij een nieuw HA-paar installeert de installer ook `keepalived`. |
| Beheerinterface | De installer maakt een virtuele Python-omgeving. Flask en Werkzeug leveren de webapplicatie. Gunicorn is de standaardserver, Granian is optioneel. Requests en python-dotenv verzorgen HTTP en configuratie. PyOTP en Segno ondersteunen optionele 2FA met een authenticator, PyJWT controleert optionele aanmeldingen met een bedrijfsaccount en pyrad ondersteunt optionele RADIUS. De precieze versies staan in de [requirements-bestanden](https://github.com/Dantdmnl/ProxyPermit/tree/main/requirements). |
| Beschermde HA-nodes | De voorbereiding installeert `pacemaker`, `pacemaker-cli-utils`, `corosync`, `corosync-qdevice`, `pcs` en `libnss3-tools`. De fencingagent en zijn afhankelijkheden verschillen per platform. Voor Proxmox levert de ingebouwde procedure een vastgezette agent op basis van ClusterLabs die de OS-bibliotheek voor fencing en PycURL gebruikt. |
| Witness | `corosync-qnetd` en `libnss3-tools` op een eigen Linux-host. Gebruik wederzijdse TLS tussen qdevice en QNetd. De witness heeft geen proxy, beheerinterface of fencingtoken nodig. |
| Ontwikkeling en documentatie | `requirements/dev.txt` bevat de ontwikkelafhankelijkheden. De browsertests gebruiken Node.js en Playwright met Chromium en WebKit. Voor het [bouwen van de docs](documentatiewebsite.md) gebruik je Python 3.11 of hoger, `requirements/docs.txt`, Node.js 24 en het npm-lockbestand in `scripts/docs`. Deze hulpmiddelen draaien op ontwikkelsystemen en in CI. |

Voor sommige opties gelden extra versie-eisen. Het [herladen van filterregels
met behoud van verbindingen](beheer.md) is getest met Tinyproxy **1.11.1, 1.11.2 en 1.11.3**.
Ubuntu 22.04 heeft 1.11.0; daar herstart ProxyPermit de proxy na een regelwijziging.

Beheerde HA heeft UFW **0.36.2 of hoger** nodig, omdat oudere versies VRRP niet kunnen toestaan. Gebruik Debian 12 of 13,
of Ubuntu 24.04 of 26.04. Op Ubuntu 22.04 werkt alleen een zelfstandige server.

Op Ubuntu 26.04 beperkt AppArmor welke bestanden Tinyproxy mag lezen. De installer staat de bestanden in
`/etc/tinyproxy` toe in `/etc/apparmor.d/local/tinyproxy`. Voeg daar zelf een regel toe voor bestanden in een andere
map, zoals eigen foutpagina's.

## Uitgaande verbindingen

Een nieuwe installatie met UFW blokkeert inkomend verkeer en staat uitgaand verkeer toe. Sluit je ook uitgaand verkeer af,
sta dan toe wat deze server nodig heeft. Laat functies weg die je niet gebruikt.

| Voor | Bestemming | Poort |
| --- | --- | --- |
| Namen (altijd) | Je DNS-servers | 53, UDP en TCP |
| De proxy zelf | De websites die clients mogen bezoeken | 80 en 443, TCP, en andere poorten die je met `ConnectPort` toestaat |
| Juiste tijd | Je NTP-servers | 123, UDP |
| Installeren en bijwerken | De pakketbronnen van het systeem, `pypi.org` en `files.pythonhosted.org` | 443, TCP; 80 voor sommige pakketbronnen |
| Updates zoeken en downloaden | `github.com`, `api.github.com` en de servers waarnaar ze verwijzen, of je eigen updateserver | 443, TCP |
| Filterlijsten | De servers van je lijsten | 443, TCP |
| Meldingen per e-mail | Je mailserver | 587, 465 of 25, TCP |
| Webhook | De server van de webhook | 443, TCP |
| Inloggen met een bedrijfsaccount | Je identiteitsprovider | 443, TCP |
| RADIUS | Je RADIUS-servers | 1812, UDP |
| Auditregels versturen | Je logserver | 6514 voor TLS, 514 voor gewone syslog |
| Geplande back-ups | Je back-upserver | 22 voor SFTP, 443 voor WebDAV |

Dit zijn de gebruikelijke poorten; gebruik de poort die je bij de instellingen hebt ingevuld. Prometheus maakt zelf verbinding
met de console en heeft dus alleen een inkomende regel nodig.

Voorbeeld voor een server met een proxy, een mailserver op 10.0.0.25 en een logserver op 10.0.0.30:

```bash
sudo ufw allow out 53
sudo ufw allow out 123/udp
sudo ufw allow out 80,443/tcp
sudo ufw allow out to 10.0.0.25 port 587 proto tcp
sudo ufw allow out to 10.0.0.30 port 6514 proto tcp
sudo ufw default deny outgoing
```

Voeg de regels toe vóór de laatste opdracht. Bij beheerde HA voegt de installer de uitgaande regels tussen de nodes zelf toe.
Gebruik na een wijziging de testknop van elke functie bij **Instellingen**. De melding zegt of het aan de naam, de poort of een firewall ligt.

## Netwerkverkeer voor beheerde HA

| Bron en bestemming | Verkeer |
| --- | --- |
| Toegestane clients → VIP | TCP 3128 voor het beheerde Tinyproxy-luisteradres. |
| A ↔ B | VRRP voor gewone HA. Sta voor het beschermde profiel UDP 5405 toe voor Corosync. |
| B → A | TCP 8443 voor de beheerde beleidssynchronisatie. |
| A en B → witness | TCP 5403 voor QNetd met wederzijdse TLS. |
| A en B → Proxmox-API | TCP 8006 voor de ingebouwde Proxmox-fencingagent, met certificaatcontrole en rechten voor alleen de andere VM. |
| Beheerders → elke node | Directe SSH en het ingestelde adres van de beheerinterface. Gebruik bij onderhoud het eigen adres van elke node. |

Controleer in het installatieplan de precieze netwerkinterfaces en adressen.
Zorg dat zowel de witness als het fencingpad beschikbaar blijft bij de
storingen die het cluster moet opvangen.

## Waarop is getest?

| Omgeving | Wat is gecontroleerd? |
| --- | --- |
| Linux- en Windows-CI | De Python-matrix gebruikt Linux met 3.10, 3.12 en 3.14 en Windows met 3.14. De root-tests draaien in een Ubuntu 24.04-container. Windows dient voor applicatie- en browsercontroles. De installer richt zich op Linux. |
| Debian 12 en 13, Ubuntu 22.04, 24.04 en 26.04 | Installeren, bijwerken, teruggaan en verwijderen op een zelfstandige server, in [containers met systemd](verification.md#27-december-2026-versies-van-debian-en-ubuntu). Op Ubuntu 22.04 en 26.04 heb je voor een nieuwe installatie ProxyPermit 1.5 of nieuwer nodig. Gewone en [beveiligde HA](verification.md#28-december-2026-beveiligde-ha-op-debian-en-ubuntu) in containers, behalve op Ubuntu 22.04. |
| Ubuntu in WSL 2 en VirtualBox | Zelfstandige integratie op Ubuntu 26.04.1 in WSL 2. Installatie, koppeling, synchronisatie en gewone HA op Ubuntu 24.04 in VirtualBox. |
| Proxmox VE met Ubuntu 24.04-VM’s | Zelfstandige en beschermde HA-proeven, waaronder een onderbroken migratie, fencing van een VM, herstel van een netwerkscheiding en het terugdraaien van een release per node. De nodes en witness deelden in deze proeven één hypervisor. |
| KVM/libvirt met Ubuntu 24.04-VM’s | OS-beheerde beschermde HA met `fence_xvm` en `fence_virtd`. De proeven dekken fencing, VIP-eigendom en herstel na uitval van de fencer. De OS-beheerder richt dit cluster in en onderhoudt het. |
| VMware vSphere en fysieke servers met IPMIv2 | ProxyPermit beoordeelt ondersteunde fencinggegevens uit OS-beheerde clusters. De echte agents zijn getest [tegen een nagebootste vCenter en BMC](verification.md#28-december-2026-fencing-voor-vmware-en-fysieke-servers). Proeven op een echte vCenter en op hardware staan nog open. |

In het [verificatierapport](verification.md) vind je datums, scenario’s en de
grenzen van elke proef. De [roadmap](vervolgwerk.md) houdt het resterende werk
bij. Gebruik bij een oudere installatie de documentatie uit die release.
