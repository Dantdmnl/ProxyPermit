# Roadmap

[English](../en/planned-work.md) · [Documentatie](README.md)

Wat komt eraan, en wat heb je eraan? In de
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) staat wat er al in elke
versie zit, en in het [verificatierapport](verification.md) wat er is getest.

Bijgewerkt op 29 december 2026, met **v1.4.4** als nieuwste stabiele versie. Er zijn geen toegezegde
datums en de volgorde kan veranderen.

| Onderwerp | Status |
| --- | --- |
| [Versie 1.5: aansluiten op je organisatie](#versie-15-aansluiten-op-je-organisatie) | Gebouwd. Je kunt het proberen in een testversie |
| [Beveiligde HA](#beveiligde-ha) | Werkt, nog experimenteel |
| [Veel grotere filterlijsten](#veel-grotere-filterlijsten) | In overweging |
| [Bescherming tegen quantumcomputers](#bescherming-tegen-quantumcomputers) | Deels aanwezig, wacht op andere software |

## Versie 1.5: aansluiten op je organisatie

**Wat heb je eraan?** ProxyPermit past bij de systemen die je organisatie al gebruikt, en je hoeft minder vaak op de server
zelf in te loggen. Alles hieronder is gebouwd.

**Inloggen en accounts**

- [Bedrijfsaccount](beheer.md#aanmelden-met-een-bedrijfsaccount): log in via OpenID Connect, bijvoorbeeld met Microsoft
  Entra ID. Groepen bepalen wie welke rol krijgt.
- [RADIUS](beheer.md#aanmelden-via-radius): log in via je eigen server, met een tweede als reserve.
- [Dezelfde accounts op twee nodes](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken): node B gebruikt die van node A.

Lokale accounts blijven altijd werken, zodat je ook kunt inloggen als een ander systeem niet bereikbaar is.

**Weten wat er gebeurt**

- [Meldingen](beheer.md#meldingen-ontvangen): een e-mail of chatbericht als iets aandacht vraagt, zoals een certificaat dat
  verloopt of een proxy die is gestopt. Als je wilt ook een [weekoverzicht](beheer.md#een-weekoverzicht-ontvangen).
- [Bewaking](beheer.md#bewaken-met-prometheus): laat Prometheus de status van de proxy, certificaten en HA uitlezen.
- [Auditlog elders](logging.md#het-auditlog-naar-een-logserver-sturen): stuur het naar een centrale logserver of SIEM.

**Dagelijks beheer**

- [Tijdelijke regels](werkinstructie.md#een-regel-vanzelf-laten-aflopen): sta een website toe voor een uur, een week of tot een datum.
- [Regels met tijden](werkinstructie.md#een-regel-alleen-op-bepaalde-tijden-laten-werken): sta een website alleen op bepaalde dagen en tijden toe, of blokkeer die dan juist.
- [Regels uitzetten](werkinstructie.md#een-regel-tijdelijk-uitzetten): gebruik een regel even niet, zonder hem kwijt te raken.
- [Geblokkeerde bestemmingen](werkinstructie.md#bekijken-wat-is-geblokkeerd): zie wat het filter weigerde, en maak van daaruit een regel.
- [Ongebruikte regels](werkinstructie.md#regels-vinden-die-niemand-gebruikt): vind en verwijder regels die niemand meer nodig heeft.
- [Importeren uit andere programma's](werkinstructie.md#regels-importeren-of-exporteren): zet regels van Squid, een hosts-bestand of een adblocker om.
- [Filterlijsten](filterlijsten.md): abonneer je op domeinlijsten die anderen bijhouden, ook tegen malware en phishing.
- [Proxyinstellingen in gewone taal](beheer.md#de-proxyconfiguratie-wijzigen): bekijken, wijzigen en verwijderen zonder het configuratiebestand.
- [Apparaten automatisch instellen](apparaten-instellen.md): browsers en apparaten halen het adres van de proxy zelf op.
- [Toegang voor scripts](scripts.md): Ansible, een ticketsysteem of je eigen script leest en wijzigt regels.
- [Automatische back-ups](beheer.md#automatisch-back-ups-maken): versleuteld, en als je wilt op een ander systeem bewaard.
- [Bewaartermijnen](beheer.md#inlogbeveiliging-logs-en-privacy): kies in de console hoelang logs blijven staan.
- [Duidelijkere instellingen](beheer.md#de-weg-vinden-in-instellingen): aanbevolen stappen laten zien wat je eerst doet.
- [Van http:// naar https://](beheer-https.md#van-http-naar-https): stuur bezoekers door naar het beveiligde adres.

### Voordat 1.5 stabiel wordt

Je kunt dit allemaal proberen in de [testversies](https://github.com/Dantdmnl/ProxyPermit/releases). Voor sommige onderdelen
is een systeem nodig dat wij niet hebben. Heb jij dat wel, dan helpt jouw ervaring:

- [ ] inloggen met een bedrijfsaccount van Microsoft Entra ID, en RADIUS met Microsoft NPS;
- [ ] meldingen in Microsoft Teams, Slack of Discord;
- [ ] het auditlog in Splunk of Microsoft Sentinel. [Graylog is getest](verification.md#25-december-2026-het-auditlog-op-een-centrale-logserver);
- [ ] de console op een echte telefoon of tablet;
- [ ] de console door iemand die elke dag een schermlezer gebruikt, zoals NVDA of VoiceOver. [Een proef met NVDA is geslaagd na verbeteringen](verification.md#29-december-2026-de-console-met-een-schermlezer).

Lukt zo'n test niet op tijd, dan staat dat bij dat onderdeel in de release notes.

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
