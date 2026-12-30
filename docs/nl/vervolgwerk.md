# Roadmap

[English](../en/planned-work.md) · [Documentatie](README.md)

Wat komt eraan, en wat heb je eraan? In de
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) staat wat er al in elke
versie zit, en in het [verificatierapport](verification.md) wat er is getest.

Bijgewerkt op 30 december 2026, met **v1.5.0** als nieuwste stabiele versie. Er zijn geen toegezegde
datums en de volgorde kan veranderen.

| Onderwerp | Status |
| --- | --- |
| [Tests met systemen die wij niet hebben](#tests-met-systemen-die-wij-niet-hebben) | Jouw ervaring helpt |
| [Beveiligde HA](#beveiligde-ha) | Werkt, nog experimenteel |
| [Veel grotere filterlijsten](#veel-grotere-filterlijsten) | In overweging |
| [Bescherming tegen quantumcomputers](#bescherming-tegen-quantumcomputers) | Deels aanwezig, wacht op andere software |

## Tests met systemen die wij niet hebben

[Versie 1.5](https://github.com/Dantdmnl/ProxyPermit/releases) sluit ProxyPermit aan op de systemen die je organisatie al gebruikt.
Wij hebben dat getest met software die we zelf konden installeren. Deze onderdelen zijn niet getest:

- [ ] [inloggen met een bedrijfsaccount](beheer.md#aanmelden-met-een-bedrijfsaccount) van Microsoft Entra ID, en [RADIUS](beheer.md#aanmelden-via-radius) met Microsoft NPS. Keycloak en FreeRADIUS zijn wel getest;
- [ ] [meldingen](beheer.md#meldingen-ontvangen) in Microsoft Teams, Slack of Discord. E-mail is wel getest;
- [ ] het [auditlog](logging.md#het-auditlog-naar-een-logserver-sturen) in Splunk of Microsoft Sentinel. [Graylog is getest](verification.md#25-december-2026-het-auditlog-op-een-centrale-logserver);
- [ ] de console op een echte telefoon of tablet;
- [ ] de console door iemand die elke dag een schermlezer gebruikt, zoals NVDA of VoiceOver. [Een proef met NVDA is geslaagd na verbeteringen](verification.md#29-december-2026-de-console-met-een-schermlezer).

Gebruik je een van deze systemen? [Laat ons weten](https://github.com/Dantdmnl/ProxyPermit/issues) wat werkt en wat niet.

## Beveiligde HA

**Wat heb je eraan?** De andere node neemt pas over als zeker is dat de eerste geen verkeer
meer afhandelt.

[Beveiligde HA](beveiligde-ha.md) werkt in het Proxmox-lab: overnemen na stroomuitval of een
netwerkstoring, updates per node, een node vervangen en regels wijzigen op B terwijl A uit
staat. Vanaf 1.5 begeleidt [één commando](beveiligde-ha.md#de-installatie-afronden) de hele inrichting, inclusief de witness.

Het blijft experimenteel totdat:

- [ ] meer mensen het buiten het lab hebben gebruikt;
- [ ] fencing is getest op echte VMware- en fysieke servers. [Nagebootste apparaten zijn geslaagd](verification.md#28-december-2026-fencing-voor-vmware-en-fysieke-servers).

Gewone HA met Keepalived is niet experimenteel, maar
[kan niet voorkomen dat beide nodes actief zijn](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname)
als het netwerk ertussen uitvalt.

## Ideeën voor later

Het staat nog niet vast of en hoe deze er komen.

### Veel grotere filterlijsten

Lijsten mogen samen hoogstens 150.000 domeinen hebben, en hebben dan [enkele honderden MB geheugen](filterlijsten.md#hoe-groot-mag-een-lijst-zijn) nodig.
Een tweede engine op basis van [Squid](filterlijsten.md#squid-als-optionele-engine) zou er meer aankunnen met minder geheugen.

### Bescherming tegen quantumcomputers

De console gebruikt met OpenSSL 3.5 al
[hybride sleuteluitwisseling](beheer-https.md#tls-13-en-post-quantum-sleuteluitwisseling).
Granian en certificaten volgen als hun software dit breed ondersteunt.

## Meedenken of bijdragen

Heb je een voorstel of een probleem? Open een
[GitHub-issue](https://github.com/Dantdmnl/ProxyPermit/issues). Beschrijf wat je wilt doen,
welke versie je gebruikt en of je één of twee servers hebt. Laat wachtwoorden, koppelcodes,
sleutels en privélogs weg.
