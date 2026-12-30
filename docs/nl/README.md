# Begin hier

[English](../en/README.md) · [ProxyPermit op GitHub](https://github.com/Dantdmnl/ProxyPermit)

Met ProxyPermit beheer je een Tinyproxy-server via een webinterface. Je bepaalt welke
apparaten de proxy mogen gebruiken en welke websites zij mogen bereiken, en je ziet in de
logs wat er gebeurt. Met twee servers neemt de ene het over als de andere uitvalt.

## Wat wil je doen?

| Jouw situatie | Begin bij |
| --- | --- |
| Ik heb een adres voor de beheerinterface en een account | [Eerste stappen](eerste-stappen.md) |
| Ik wil een website toevoegen, regels importeren of instellingen wijzigen | [De interface gebruiken](werkinstructie.md) |
| Ik wil domeinlijsten van anderen blokkeren of toestaan | [Filterlijsten](filterlijsten.md) |
| Ik wil dat browsers en apparaten de proxy gebruiken | [Apparaten instellen](apparaten-instellen.md) |
| Ik wil dat Ansible, een ticketsysteem of een script regels beheert | [Regels beheren met een script](scripts.md) |
| Ik wil ProxyPermit installeren, bijwerken of verwijderen | [Installeren](installatie.md) |
| Ik wil weten welke pakketten nodig zijn en waarop ProxyPermit is getest | [Vereisten en geteste platformen](vereisten.md) |
| Ik wil weten wat elk account mag | [Gebruikers en rollen](rollen.md) |
| Ik beheer een server: back-ups, updates, inloggen en HTTPS | [Beheerdershandleiding](beheer.md) |
| Ik wil twee servers die elkaar kunnen overnemen | [Hoge beschikbaarheid](hoge-beschikbaarheid.md) |
| Ik wil voorkomen dat beide servers tegelijk actief zijn | [Beveiligde HA](beveiligde-ha.md) (experimenteel) |
| Ik wil eerst rondkijken, zonder server | [Demo op je eigen computer](layout.md#de-console-proberen-zonder-server) |
| Iets werkt niet | [Problemen oplossen](problemen-oplossen.md) |
| Ik moet een server of cluster via SSH herstellen | [Herstelcommando’s](noodprocedures.md) |
| Ik heb een beveiligingsprobleem gevonden | [Meld het vertrouwelijk](https://github.com/Dantdmnl/ProxyPermit/security/policy) |
| Ik begrijp een technische term niet | [Begrippen uitgelegd](begrippen.md) |

## Twee adressen

ProxyPermit heeft twee adressen die je makkelijk verwart:

- **De console** is de website waar je de instellingen beheert. Je opent hem in je browser
  en logt in.
- **De proxy** is het adres dat apparaten gebruiken om websites te bereiken, meestal op
  poort 3128.

Een account voor de console stelt de proxy op een apparaat niet in. Zie [Apparaten instellen](apparaten-instellen.md).

## Voor ontwikkelaars

- [Het project onderhouden](onderhoud.md) beschrijft vast onderhoud, tests, pakketten en beveiligingsmeldingen.
- [Probeer de console zonder server](layout.md#de-console-proberen-zonder-server) op je eigen computer.
- Oefen veranderingen eerst in het [VM-testlab](vm-lab.md).
- [Architectuur](architecture.md) en [projectstructuur](layout.md) leggen de broncode uit.
- [Releases en CI](releases.md) beschrijft controles en het maken van releases.
- [Documentatiewebsite](documentatiewebsite.md) legt lokaal bekijken en publiceren uit.
- [Verificatie](verification.md) beschrijft wat daadwerkelijk is getest.
- De [roadmap](vervolgwerk.md) toont wat beschikbaar, experimenteel en gepland is.

Deze pagina's volgen `main`, inclusief werk dat nog niet is uitgebracht.
Gebruik voor een oudere versie de documentatie die bij die release hoort.
