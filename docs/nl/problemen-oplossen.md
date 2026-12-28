# Problemen oplossen

[English](../en/troubleshooting.md) · [Documentatie](README.md)

Zoek hieronder je probleem op. Viel de verbinding weg tijdens het opslaan? Controleer dan eerst of de wijziging is doorgevoerd,
voordat je haar herhaalt.

| Probleem | Ga naar |
| --- | --- |
| De console opent niet | [Console](#de-beheerinterface-opent-niet) |
| Je kunt niet inloggen | [Inloggen](#inloggen-is-geblokkeerd-of-een-2fa-code-wordt-geweigerd) |
| Een website is geblokkeerd | [Geblokkeerde website](#een-website-wordt-onverwacht-geblokkeerd) |
| Een wijziging heeft geen effect | [Wijziging niet actief](#een-opgeslagen-wijziging-is-niet-actief) |
| De proxy start niet | [Onderbroken publicatie](#tinyproxy-start-niet-na-een-onderbroken-publicatie) |
| Je kunt geen regels wijzigen | [Op B](#ik-kan-op-b-geen-regels-aanpassen) of [op A](#regels-op-a-zijn-na-een-herstart-alleen-lezen) |
| Twee nodes verschillen | [Revisies en VIP](#de-nodes-tonen-verschillende-revisies-of-het-vip-verhuist-niet) |
| E-mail, een lijst, een inlogserver of een back-upserver is niet bereikbaar | [Andere servers](#een-andere-server-is-niet-bereikbaar) |
| Logs ontbreken | [Oudere logs](#oudere-logs-ontbreken) |

Een server of cluster herstellen via SSH staat bij [Herstel via de commandoregel](noodprocedures.md).

## De beheerinterface opent niet

1. Controleer het adres van je beheerder. De beheerinterface en proxypoort zijn
   verschillende diensten.
2. Controleer je VPN, verbinding met het beheernetwerk of SSH-tunnel.
3. Stond de pagina al open? Wacht tot de verbindingsmelding verdwijnt.
   Niet-opgeslagen tekst blijft in dat tabblad staan; herladen kan die verliezen.
4. Blijft de pagina onbereikbaar? Laat de hostbeheerder de webdienst controleren.
   Maak de interface niet publiek bereikbaar als tijdelijke oplossing.

## Inloggen is geblokkeerd of een 2FA-code wordt geweigerd

Wacht tot het getoonde tijdstip. Van taal wisselen reset de blokkade op de server
niet. Controleer gebruikersnaam en toetsenbordindeling voordat je opnieuw probeert.

Gebruik voor 2FA een actuele code en controleer of de tijd op het apparaat met je
authenticator klopt. Ben je de authenticator kwijt? Neem contact op met de
beheerder die herstel kan uitvoeren. Plaats geen wachtwoord, 2FA-geheim of QR-code
voor het instellen in een ticket.

## Een website wordt onverwacht geblokkeerd

Controleer deze onderdelen afzonderlijk:

1. **Clienttoegang:** mag het bronnetwerk van dit apparaat de proxy gebruiken?
2. **Filtermodus:** staat de lijst passende bestemmingen toe of blokkeert zij die?
3. **Bestemmingsregel:** staat het juiste domein erin, zo nodig inclusief subdomeinen?
4. **Activering:** heb je gepubliceerd of opgeslagen met herstart ingeschakeld?
5. **Clientinstelling:** gebruikt het apparaat het bedoelde proxyadres en de juiste poort?

De snelste controle: kies [**Adres controleren**](werkinstructie.md#een-adres-controleren) op de pagina Overzicht. Je ziet dan welke
regel het adres toestaat of blokkeert.

Werkt een website maar half? [Geblokkeerde bestemmingen](werkinstructie.md#bekijken-wat-is-geblokkeerd) toont welke andere namen zijn geweigerd.

Een `HTTP 403` betekent dat de proxy het verzoek heeft geweigerd, maar niet waarom. Laat de controle het adres wel door? Kijk dan in
**Live logs**, kies Tinyproxy als bron en vergelijk met een website die wel werkt.

## Een opgeslagen wijziging is niet actief

Open **Proxyconfiguratie → Jouw concept**. Een opgeslagen concept doet niets totdat je **Publiceren en activeren** kiest. Is dat
mislukt? Dan is de vorige configuratie nog actief, en vertelt de melding waarom.

Heeft iemand anders het bestand gewijzigd, laad dan de nieuwste versie en maak je wijziging opnieuw.

### Tinyproxy start niet na een onderbroken publicatie

Wordt een publicatie onderbroken, bijvoorbeeld door stroomuitval, dan herstelt ProxyPermit de laatst bevestigde regels en configuratie
voordat Tinyproxy start. Meestal hoef je niets te doen.

| Melding | Wat het betekent en wat je doet |
| --- | --- |
| **Beleidsherstel nodig** | Het herstellen is niet gelukt. Je concepten blijven bewaard, maar je kunt niets wijzigen totdat een systeembeheerder de node heeft gecontroleerd. Ook upgrades, terugdraaien en verwijderen wachten daarop. |
| Het nieuwe beleid is actief, maar ProxyPermit **kon niet bevestigen dat de publicatie is voltooid** | Meestal is de schijf vol. Maak eerst ruimte vrij. Totdat dit is opgelost, kan een herstart de vorige regels terugbrengen. |

Bij twee servers toont **Beleid synchroniseren** dat er wordt gewacht. Los dit op de node op die het probleem heeft.

Voer deze opdrachten uit via directe SSH naar de getroffen node.

```bash
sudo systemctl status tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit-traffic -u tinyproxy.service -b --no-pager
sudo df -h /etc/tinyproxy
sudo df -i /etc/tinyproxy
```

1. **Schijf vol?** Maak ruimte vrij. Controleer zowel de ruimte (`df -h`) als het aantal bestanden (`df -i`).
2. **Geen toestemming?** Het serviceaccount `proxypermit` moet de map `/etc/tinyproxy` en de back-ups daarin kunnen lezen en schrijven.
3. **Back-up beschadigd of weg?** Bewaar de map `/etc/tinyproxy/.proxypermit-config-backups` en bekijk de bestanden daarin voordat je
   iets herstart.
4. Start de dienst opnieuw. Volg bij beveiligde HA eerst [Herstel](noodprocedures.md).
5. Test een toegestaan en een geblokkeerd adres voordat je opnieuw publiceert.

## Ik kan op B geen regels aanpassen

Zo hoort het: bij twee servers wijzig je gedeelde regels op A, ook terwijl B het gedeelde adres heeft. Werkt A niet, herstel die dan.
Verwijder de koppeling niet alleen om te kunnen wijzigen.

Met beveiligde HA kan een systeembeheerder
[de regels op B beheren](beveiligde-ha.md#filterregels-op-b-beheren-terwijl-a-uit-staat) terwijl A uit staat. Het clusteroverzicht toont
wat daarvoor nog ontbreekt.

## Regels op A zijn na een herstart alleen-lezen

Op een beschermd cluster wacht A tot het cluster bevestigt dat A de regels
beheert. Dat duurt enkele seconden nadat A deelneemt. Blijft het zo, bekijk dan
het clusteroverzicht op A: misschien ontbreekt quorum, geeft B de regels nog
terug of wacht B op jouw keuze.

## De nodes tonen verschillende revisies of het VIP verhuist niet

**Verschillende revisies.** Een revisie is de versie van de gedeelde regels. B haalt een nieuwe na een moment op. Blijft het verschil?
Controleer op beide nodes het laatste contact en eventuele fouten, en of de wijziging echt op A is gepubliceerd.

**Het gedeelde adres verhuist niet.** Controleer op de servers welke node het heeft en test de proxy via dat adres. De opdrachten staan in de
[beheerdershandleiding](beheer.md#een-storing-onderzoeken).

**Met beveiligde HA** kijk je op elke node ook naar het cluster:

```bash
sudo corosync-quorumtool -s
sudo crm_mon --one-shot --failcounts
```

Zie je `WaitForAll` met `Activity blocked`, of is het VIP gestopt terwijl de proxy werkt? Ga dan verder bij
[Een gestopt of haperend VIP onderzoeken](beveiligde-ha.md#een-gestopt-of-haperend-vip-onderzoeken).

## Een andere server is niet bereikbaar

De melding van een testknop of een filterlijst noemt de oorzaak:

| Melding | Wat te doen |
| --- | --- |
| De naam van de server is niet gevonden | Controleer de naam, en de DNS-server van deze node met `getent hosts NAAM`. |
| De server gaf geen antwoord | Meestal houdt een firewall de verbinding tegen. Controleer het adres en de poort, de firewall van deze node en die onderweg. |
| De server weigerde de verbinding | De server is er wel, maar op deze poort draait niets. Controleer de poort en de dienst. |
| De firewall van deze node blokkeert deze uitgaande verbinding | Voeg een uitgaande regel toe. |

Bij [Uitgaande verbindingen](vereisten.md#uitgaande-verbindingen) staat wat elke functie nodig heeft, met de UFW-regels.

## Oudere logs ontbreken

Audit- en beheerlogs blijven 30 dagen bewaard en proxyverkeer 7 dagen, of korter als de opslaglimiet is bereikt. Controleer de gekozen bron
en kies een kortere periode. Meldt de console dat een resultaat onvolledig is, dan kan er meer zijn. Zie [Logging](logging.md).

## Wat vermeld je in een hulpvraag?

Open als systeembeheerder **Instellingen → Back-up en updates → Diagnose** en download het
JSON-rapport. Het bevat een momentopname van de lokale proxyservice en de
laatste bevestigde clusterstatus. Het rapport bevat geen logs, proxyregels,
accountgegevens of sleutels. Onderzoek je een overname? Download dan een
rapport via het rechtstreekse beheeradres van elke node.

Vermeld de geïnstalleerde versie, node, het tijdstip met tijdzone, de pagina/actie,
de exacte fout en of echt proxyverkeer nog werkt. Beschrijf wat je verwachtte en
wat er gebeurde. Verwijder wachtwoorden, koppelcodes, 2FA-gegevens en onnodige
clientadressen of bestemmingsgegevens uit bijlagen.
