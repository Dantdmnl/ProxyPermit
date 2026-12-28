# Roadmap

[English](../en/planned-work.md) · [Documentatie](README.md)

Wat komt eraan, en wat heb je eraan? Deze pagina kijkt vooruit. In de
[release notes](https://github.com/Dantdmnl/ProxyPermit/releases) staat wat er al in elke
versie zit, en in het [verificatierapport](verification.md) wat er is getest.

Bijgewerkt op 28 december 2026, met **v1.4.4** als uitgangspunt. Er zijn geen toegezegde
datums en de volgorde kan veranderen.

## In één oogopslag

| Onderwerp | Status |
| --- | --- |
| [Meldingen per e-mail en chat](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Inloggen met een bedrijfsaccount of RADIUS](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Bewaking met Prometheus](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Auditregels naar een ander systeem sturen](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Duidelijkere instellingen met aanbevolen stappen](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Beveiligde HA](#beveiligde-ha) | Experimenteel |
| [Geplande back-ups](#back-ups-en-instellingen) | Gebouwd, gepland voor 1.5 |
| [Bewaartermijnen in de console](#back-ups-en-instellingen) | Gebouwd, gepland voor 1.5 |
| [Abonneren op filterlijsten](#geabonneerde-filterlijsten) | Gebouwd, gepland voor 1.5 |
| [Van http:// naar https://](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |
| [Accounts tussen nodes synchroniseren](#versie-15-aansluiten-op-je-organisatie) | Gebouwd, gepland voor 1.5 |

## Versie 1.5: aansluiten op je organisatie

**Wat heb je eraan?** ProxyPermit past bij de systemen die je organisatie al gebruikt.

- **Meldingen:** krijg een e-mail of een bericht in een chatkanaal als iets aandacht vraagt,
  zoals een certificaat dat verloopt of een proxy die is gestopt.
- **Bedrijfsaanmelding:** log in met een account van een identiteitsprovider die OpenID
  Connect ondersteunt. Groepen bepalen wie welke rol krijgt.
- **RADIUS:** log in via je eigen RADIUS-server, met een tweede server als reserve.
- **Bewaking:** laat Prometheus de status van de proxy, certificaten en HA uitlezen.
- **Van http:// naar https://:** stuur bezoekers die een adres zonder `https` intypen door naar het beveiligde adres.
  Deze optie staat standaard uit.
- **Auditregels elders:** stuur het auditlog naar een centrale logserver of SIEM.
- **Dezelfde accounts op twee nodes:** laat node B [de accounts van node A gebruiken](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken).
- **Duidelijkere instellingen:** [aanbevolen stappen](beheer.md#de-weg-vinden-in-instellingen) laten zien wat je eerst
  doet, en elke functie stel je stap voor stap in.

Dit is allemaal gebouwd en te proberen in de
[testversies](https://github.com/Dantdmnl/ProxyPermit/releases). Voordat 1.5 een stabiele versie wordt, zien we graag dat
iemand dit probeert:

- [ ] inloggen met een bedrijfsaccount van Microsoft Entra ID, en RADIUS met Microsoft NPS;
- [ ] meldingen in Microsoft Teams, Slack of Discord;
- [x] het auditlog in Graylog ([getest](verification.md#25-december-2026-het-auditlog-op-een-centrale-logserver));
- [ ] het auditlog in Splunk of Microsoft Sentinel;
- [ ] de console op een echte telefoon of tablet.

Lukt zo'n test niet op tijd, dan staat dat bij dat onderdeel in de release notes.

Lokale accounts blijven altijd werken, zodat je ook kunt inloggen als een ander systeem niet
bereikbaar is.

## Beveiligde HA

**Wat heb je eraan?** De andere node neemt pas over als zeker is dat de eerste geen verkeer
meer afhandelt.

[Beveiligde HA](beveiligde-ha.md) werkt in het Proxmox-lab: overnemen na stroomuitval of een
netwerkstoring, updates per node, een node vervangen en regels wijzigen op B terwijl A uit
staat. Het blijft experimenteel totdat:

- [ ] meer mensen het buiten het lab hebben gebruikt;
- [ ] fencing is getest op echte VMware- en fysieke servers ([nagebootste apparaten geslaagd](verification.md#28-december-2026-fencing-voor-vmware-en-fysieke-servers));
- [x] [één commando](beveiligde-ha.md#de-installatie-afronden) de hele inrichting begeleidt, inclusief de witness. Gebouwd, gepland voor 1.5.

Gewone HA met Keepalived is niet experimenteel, maar
[kan niet voorkomen dat beide nodes actief zijn](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname)
als het netwerk ertussen uitvalt.

## Back-ups en instellingen

**Wat heb je eraan?** Je hoeft minder vaak op de server zelf in te loggen.

- [x] **Geplande back-ups:** [maak regelmatig een versleutelde back-up](beheer.md#automatisch-back-ups-maken) en
  bewaar die op een ander systeem. Gebouwd, gepland voor 1.5.
- [x] **Bewaartermijnen:** [kies in de console](beheer.md#inlogbeveiliging-logs-en-privacy) hoelang logs blijven
  staan. Gebouwd, gepland voor 1.5.

Je kunt nu al zelf [een node back-uppen en terugzetten](beheer.md#back-uppen-en-terugzetten-vanuit-de-console).

## Aansluiten op het bedrijfsnetwerk

**Wat heb je eraan?** ProxyPermit meldt problemen uit zichzelf en werkt samen met de
systemen die je organisatie al gebruikt. Gepland voor versie 1.5, in deze volgorde.

- [x] **Meldingen:** [berichten via e-mail en webhook](beheer.md#meldingen-ontvangen) over de proxy, HA, certificaten, geblokkeerde aanmeldingen en nieuwe versies.
- [x] **Aanmelden met je bedrijfsaccount:** [aanmelden via OpenID Connect](beheer.md#aanmelden-met-een-bedrijfsaccount), bijvoorbeeld Microsoft Entra ID, met rollen uit de directory. Een lokaal herstelaccount blijft beschikbaar.
- [x] **RADIUS:** [aanmelden via een RADIUS-server](beheer.md#aanmelden-via-radius) zoals Microsoft NPS of FreeRADIUS, in te stellen en te testen in de console.
- [x] **Monitoring:** [alleen-lezen meetwaarden](beheer.md#bewaken-met-prometheus) voor Prometheus en vergelijkbare systemen.
- [x] **Filterlijsten:** [abonneer je op domeinlijsten](filterlijsten.md) die anderen bijhouden.
- [x] **Van http:// naar https://:** een [optionele dienst](beheer-https.md#van-http-naar-https) die bezoekers alleen naar het beveiligde adres stuurt.
- [x] **Auditlog doorsturen:** [stuur het auditlog](logging.md#het-auditlog-naar-een-logserver-sturen) naar een centrale logserver of SIEM.

## Geabonneerde filterlijsten

**Wat heb je eraan?** Abonneer je via een URL op allow- of blocklijsten, zoals in AdGuard
Home of Pi-hole. ProxyPermit ververst ze, houdt je eigen regels gescheiden en laat je
domeinen uitsluiten.

Dit is gebouwd en gepland voor 1.5. De [handleiding](filterlijsten.md) legt uit hoe het werkt en wat je beschermt tegen een
slechte lijst. Tinyproxy kan ongeveer 20.000 domeinen goed aan. Voor veel grotere lijsten is een tweede engine op basis van
[Squid](filterlijsten.md#squid-als-optionele-engine) in beeld.

## Later te onderzoeken

Dit zijn ideeën. Het staat nog niet vast of en hoe ze er komen.

- **Bescherming tegen quantumcomputers:** de console gebruikt met OpenSSL 3.5 al
  [hybride sleuteluitwisseling](beheer-https.md#tls-13-en-post-quantum-sleuteluitwisseling).
  Granian en certificaten volgen als hun software dit breed ondersteunt.

## Meedenken of bijdragen

Heb je een voorstel of een probleem? Open een
[GitHub-issue](https://github.com/Dantdmnl/ProxyPermit/issues). Beschrijf wat je wilt doen,
welke versie je gebruikt en of je één of twee servers hebt. Laat wachtwoorden, koppelcodes,
sleutels en privélogs weg.
