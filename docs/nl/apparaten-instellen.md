# Apparaten instellen

[English](../en/device-setup.md) · [Documentatie](README.md)

Een apparaat gebruikt de proxy pas als het het adres kent. Je kunt dat adres op elk apparaat invullen, of apparaten de instellingen laten
ophalen bij ProxyPermit. Met de tweede manier wijzig je de proxy later op één plek.

| Jouw situatie | Ga naar |
| --- | --- |
| Computers, telefoons en tablets met een browser | [Laat apparaten de instellingen ophalen](#laat-apparaten-de-instellingen-ophalen) |
| Veel computers tegelijk | [Deel het adres centraal uit](#deel-het-adres-centraal-uit) |
| Servers, scripts en opdrachtregelprogramma's | [Vul de proxy met de hand in](#vul-de-proxy-met-de-hand-in) |
| Er werkt iets niet | [Problemen oplossen](#problemen-oplossen) |

!!! important "De firewall beslist, niet het apparaat"

    Deze instellingen wijzen apparaten de weg. Ze houden niemand tegen die ze weghaalt. Moet het filter altijd gelden, laat je firewall
    dan alleen verkeer van de proxy naar internet toe.

## Laat apparaten de instellingen ophalen

ProxyPermit biedt een klein bestand aan met het adres van de proxy en je uitzonderingen: een *PAC-bestand*. Windows, macOS, Linux-desktops,
iOS, Android en alle gangbare browsers kunnen het lezen. Dit staat standaard uit, omdat het TCP-poort 80 opent.

Je hebt de rol systeembeheerder nodig.

1. Open **Instellingen → Console → Apparaten automatisch instellen** en kies **Instellen**.
2. Controleer het **adres van de proxy**. Vul de naam of het IP-adres in dat je apparaten gebruiken. Met twee servers is dat het virtuele IP.
   Zonder poortnummer staat altijd de poort van Tinyproxy in het bestand.
3. Vul in wat apparaten **zonder de proxy** moeten bereiken, zoals je eigen websites. De privénetwerken staan er al.
4. Kies **Opslaan** en bevestig met je wachtwoord.
5. Heeft de server een firewall, sta dan TCP-poort 80 toe voor de netwerken van je apparaten, bijvoorbeeld:

   ```bash
   sudo ufw allow from 192.0.2.0/24 to any port 80 proto tcp comment 'ProxyPermit apparaten'
   ```

6. Vul het adres dat de kaart toont, zoals `http://proxy.example.com/proxy.pac`, in op je apparaten. **Waar vul ik dit adres in?** toont de
   plek in elk systeem.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Apparaten automatisch instellen met het adres voor apparaten en de uitzonderingen](../assets/nl/device-setup.png){ loading=lazy width="851" height="831" }
<figcaption>Het adres bovenaan is alles wat een apparaat nodig heeft.</figcaption>
</figure>

Een apparaat leest het bestand opnieuw na een paar minuten, of als de browser of de netwerkverbinding opnieuw start.

### Uitzonderingen

| Je vult in | Zonder de proxy |
| --- | --- |
| `office.example.com` | Deze naam en alles eronder, zoals `mail.office.example.com` |
| `10.0.0.0/8` | Adressen in dit netwerk, zoals `http://10.0.0.5`. Het telt niet voor namen die naar zo'n adres leiden |
| niets | Namen zonder punt, zoals `intranet`, gebruiken de proxy nooit |

### Als de proxy niet antwoordt

Standaard heeft een apparaat dan geen internet, zodat het filter altijd geldt. Met **Laat apparaten zonder de proxy naar internet gaan als
hij niet antwoordt** gaat het verder zonder filter. Dat werkt alleen als je firewall het apparaat doorlaat.

### Met twee servers

Stel dit in op node A, met het virtuele IP of een naam daarvoor. Node B neemt de instellingen binnen een minuut over en biedt hetzelfde
bestand aan, zodat het adres na een failover blijft werken. Sta poort 80 toe in de firewall van beide servers.

### Wat anderen kunnen zien

Het bestand is niet versleuteld en iedereen die poort 80 bereikt, kan het lezen: het adres van de proxy en je uitzonderingen. Sta alleen
je eigen netwerken toe. Een kleine, aparte service antwoordt op deze poort. Die kan niet bij regels of accounts en biedt verder niets aan,
behalve de [doorverwijzing naar https://](beheer-https.md#van-http-naar-https) als je die gebruikt.

Heb je al een webserver die elk apparaat bereikt? Kies **Bestand downloaden** en bied het daar aan met het type
`application/x-ns-proxy-autoconfig`. Download het na een wijziging opnieuw.

## Deel het adres centraal uit

| Apparaten | Zo doe je dat |
| --- | --- |
| Windows in een domein | Groepsbeleid: **Gebruikersconfiguratie → Voorkeuren → Windows-instellingen → Register**. Zet de tekstwaarde `AutoConfigURL` in `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Internet Settings` |
| Windows met Intune | Een profiel uit de **instellingencatalogus**. Zoek op *proxy* en vul het adres van het installatiescript in |
| Edge en Chrome | Volgen Windows of macOS. Stel ze niet apart in, tenzij ze een andere proxy nodig hebben |
| Firefox | Volgt het systeem. Beheer je het zelf: het beleid `Proxy` met `"Mode": "autoConfig"` en `"AutoConfigURL"` |
| iPhone, iPad, Mac en Android | Het netwerk- of proxyprofiel in je apparaatbeheer |

### Apparaten die zelf zoeken

Sommige systemen zoeken naar `http://wpad.jouw-domein/wpad.dat`, of vragen de DHCP-server om het adres (optie 252). ProxyPermit biedt het
bestand ook onder die naam aan. We raden aan om het volledige adres uit te delen: bij automatisch zoeken bepaalt iedereen die in je
netwerk antwoord kan geven op de naam `wpad` welke proxy je apparaten gebruiken. Windows-DNS-servers blokkeren die naam om deze reden.

## Vul de proxy met de hand in

De meeste opdrachtregelprogramma's en services lezen geen PAC-bestand. Vul daar het adres en de poort zelf in.

| Systeem | Instelling |
| --- | --- |
| Linux, de meeste programma's | In `/etc/environment`: `http_proxy=http://proxy.example.com:3128`, hetzelfde voor `https_proxy`, en `no_proxy=localhost,127.0.0.1,.office.example.com` |
| Debian en Ubuntu, pakketten | In `/etc/apt/apt.conf.d/80proxy`: `Acquire::http::Proxy "http://proxy.example.com:3128";` en dezelfde regel voor `https` |
| Docker | In `/etc/docker/daemon.json`: `"proxies": {"http-proxy": "http://proxy.example.com:3128", "https-proxy": "http://proxy.example.com:3128"}` |
| Windows-services | `netsh winhttp set proxy proxy-server="proxy.example.com:3128" bypass-list="*.office.example.com"` |

Het adres van de proxy begint met `http://`, ook bij `https_proxy`. De verbinding met een HTTPS-website blijft versleuteld van het
apparaat tot aan die website.

## Problemen oplossen

| Wat je ziet | Wat je doet |
| --- | --- |
| De kaart meldt dat een ander programma poort 80 gebruikt | Stop dat programma, of download het bestand en bied het met dat programma aan. ProxyPermit probeert het elke 30 seconden opnieuw |
| Een apparaat vindt het bestand niet | Open het adres in een browser op dat apparaat. Geen antwoord: controleer de firewall op poort 80. Dat de console op een andere poort werkt, zegt hier niets over |
| Het bestand opent, maar de proxy wordt niet gebruikt | Sluit de browser helemaal en open hem opnieuw. Controleer de uitzonderingen, en of ander beleid een proxy instelt |
| Elke website geeft een fout | Controleer of het apparaat de proxy mag gebruiken: voeg het netwerk toe bij **Proxyconfiguratie → Clientnetwerk toestaan** |
| Een interne website gaat via de proxy | Een netwerk telt alleen voor adressen. Voeg de naam van de website toe aan de uitzonderingen |
| De console zelf opent niet meer | Voeg de naam of het adres van de console toe aan de uitzonderingen |
