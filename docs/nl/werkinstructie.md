# Werken met de beheerconsole

[English](../en/user-guide.md) · [Documentatie](README.md)

Voor iedereen die met de webinterface werkt: inloggen, regels beheren, instellingen publiceren en logs
lezen. De schermafbeeldingen komen uit een voorbeeldinstallatie.

| Wat wil je doen? | Ga naar |
| --- | --- |
| Uitzoeken waarom een website niet werkt | [Een adres controleren](#een-adres-controleren) |
| Een bestemming toestaan of blokkeren | [Een regel toevoegen](#een-bestemmingsregel-toevoegen) |
| Iets alleen op bepaalde tijden toestaan of blokkeren | [Een regel alleen op bepaalde tijden laten werken](#een-regel-alleen-op-bepaalde-tijden-laten-werken) |
| Een regel een tijdje niet gebruiken | [Een regel tijdelijk uitzetten](#een-regel-tijdelijk-uitzetten) |
| Een wijziging terugdraaien | [Wijzigingen bekijken en terugdraaien](#regelwijzigingen-bekijken-en-terugdraaien) |
| Veel regels tegelijk toevoegen | [Regels importeren of exporteren](#regels-importeren-of-exporteren) |
| Wijzigen wat een match betekent | [Wisselen tussen allowlist en blocklist](#wisselen-tussen-allowlist-en-blocklist) |
| Zien wat er is gebeurd | [Logs lezen](#logs-bekijken-en-problemen-onderzoeken) |
| Je wachtwoord wijzigen of 2FA gebruiken | [Je account](#accounts-wachtwoorden-en-optionele-2fa) |

Nieuw hier? Begin bij [Eerste stappen](eerste-stappen.md). Onbekende woorden staan bij
[Begrippen uitgelegd](begrippen.md), en de [beheerdershandleiding](beheer.md) gaat over de server zelf.

Klik op een schermafbeelding om die te vergroten. Blader met de pijltjes en sluit met **×** of
**Escape**.

## Voor je begint

Vraag je beheerder om het adres van de console en een eigen account. De console is iets anders dan de
proxy die apparaten gebruiken, meestal op poort 3128. Waarschuwt je browser voor het certificaat, ga dan
niet verder maar vraag het je beheerder.

Je account heeft een [rol](rollen.md): monitor, proxybeheerder of systeembeheerder. De rol bepaalt welke
acties je kunt gebruiken. Bij twee servers kan je account per node verschillen; vraag het je beheerder.

## Inloggen en de weg vinden

1. Open het beheeradres en kies **NL** of **EN**. Met de themaknop wissel je
   tussen de lichte en donkere weergave.
2. Vul je gebruikersnaam en wachtwoord in. Met het oogje zie je wat je hebt getypt.
3. Gebruikt je account 2FA? Vul de actuele zescijferige code uit je authenticator
   in. Je kunt ook een volledige code plakken.
4. Open **Overzicht** voor diensten en bestemmingsregels, **Proxyconfiguratie**
   voor concepten en activering, of **Instellingen** voor HA en accounts.
   **Live logs** opent boven de huidige pagina.
5. Druk op **Ctrl+K** (**Cmd+K** op een Mac) of kies **Zoeken** in de zijbalk om
   een pagina, instelling of actie te vinden, of om vanaf elke pagina de
   filterregels te doorzoeken.

Op **Overzicht** filteren de tellers boven de regels de lijst: kies
**Opmerkingen** om alleen opmerkingen te zien, en kies het nogmaals om alles te
zien. **Recente activiteit** toont de laatste wijzigingen van regels,
configuratie en accounts en de laatste aanmeldingen uit het auditlogboek. Kies een
regelwijziging om te zien [wat er veranderde en die terug te draaien](#regelwijzigingen-bekijken-en-terugdraaien).

Een venster sluit je met **Escape** of door ernaast te klikken. Had je al iets ingevuld, dan vraagt de
console eerst of je dat wilt weggooien.

Functies met het label **Gepland** bestaan nog niet. Kies er een om te lezen wat
de functie gaat doen, wat je nu kunt gebruiken en wat de status is op de
[roadmap](vervolgwerk.md).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Overzicht van de beheerconsole](../assets/nl/overview.png){ loading=lazy width="1360" height="1178" }
<figcaption>Het overzicht brengt nodestatus, serviceacties, bestemmingsregels en recente activiteit samen.</figcaption>
</figure>

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Pagina's, acties en filterregels zoeken](../assets/nl/search.png){ loading=lazy width="580" height="189" }
<figcaption>Eén zoekveld vindt pagina's, instellingen, acties en filterregels.</figcaption>
</figure>

## Begrijp de twee HA-rollen

| Wat wil je doen? | Node A | Gekoppelde node B |
| --- | --- | --- |
| Gedeelde regels wijzigen, verwijderen of verplaatsen | Ja | Alleen lezen |
| Gedeelde Tinyproxy-instellingen publiceren | Ja | Worden automatisch van A overgenomen |
| Clients via het VIP bedienen | Wanneer deze node het VIP heeft | Na overname, wanneer deze node het VIP heeft |
| Accounts en 2FA beheren | Lokale accounts | Eigen accounts, en [die van A als dat aanstaat](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken) |

Het gedeelde adres (VIP) kan naar B verhuizen als A uitvalt. B handelt het verkeer dan af met de laatst
ontvangen regels, maar regels wijzigen doe je nog steeds op A. De melding op B herinnert je daaraan.

Is A langer onbereikbaar? Herstel die eerst. Op een cluster met
[beveiligde HA](beveiligde-ha.md#filterregels-op-b-beheren-terwijl-a-uit-staat) kan een systeembeheerder
de regels intussen op B beheren. Verwijder de koppeling niet alleen om te kunnen wijzigen.

## Hoe filterregels werken

Een filterregel beschrijft een **bestemming**: de hostnaam of het IP-adres dat een
client bij de proxy opvraagt. De actieve [modus](#wisselen-tussen-allowlist-en-blocklist)
bepaalt wat een match betekent. Op een allowlist wordt een passende bestemming
toegestaan en al het andere geblokkeerd. Op een blocklist is dat andersom.

| Je vult in | Past op | Past niet op |
| --- | --- | --- |
| `example.com` | `example.com` | `www.example.com` |
| `*.example.com` | `example.com`, `www.example.com`, `a.b.example.com` | `badexample.com` |
| `192.0.2.10` | verzoeken naar precies dat IP-adres | namen die naar dat adres verwijzen |
| Regex `^mirror[0-9]+\.example\.net$` | `mirror1.example.net`, `mirror25.example.net` | `mirror.example.net` |
| Opmerking `Kantoor` | niets; het is een tussenkop in de lijst | |

- **Eén passende regel is genoeg.** De volgorde maakt niet uit en een regel kan
  geen uitzondering op een andere regel maken.
- **Alleen de host telt.** Plak je `https://example.com/pagina`, dan bewaart de
  console `example.com`. Je kunt niet één pagina van een website toestaan of blokkeren.
- **Let op subdomeinen.** Veel websites laden onderdelen van andere namen. Werkt
  een site maar half? Zoek de geblokkeerde namen op in **Live logs**.
- **Namen met speciale tekens** vul je in als `xn--`-naam, bijvoorbeeld
  `xn--mnchen-3ya.de`, omdat browsers die vorm opvragen.
- **Kies liever een domeinnaam dan regex.** Regex gebruikt POSIX ERE: schrijf
  `[0-9]` in plaats van `\d`, zet een backslash voor een punt en gebruik `^` en `$`
  voor de volledige naam. Zonder die tekens past `example\.com` ook op
  `example.com.attacker.test`. Een spatie kan niet in een patroon, en `#` alleen als `\#`.

De console weigert een patroon dat op elke bestemming past. Staat zo'n regel al in
het bestand, bijvoorbeeld na een handmatige wijziging, dan toont de lijst er een
waarschuwing bij. Op een allowlist geeft die regel toegang tot elke bestemming:
bewerk of verwijder hem. Een regel uit een eerdere versie kan ook de waarschuwing hebben dat Tinyproxy
maar een deel ervan gebruikt: schrijf dan een patroon zonder spatie of los `#`.

## Een adres controleren

Meldt iemand dat een website niet werkt? Kies **Adres controleren** op de pagina
Overzicht en vul de hostnaam, een IP-adres of de volledige URL in. De console toont of
de opgeslagen regels het adres toestaan of blokkeren, en welke regels passen.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Een adres controleren met de filterregels](../assets/nl/check-address.png){ loading=lazy width="560" height="266" }
<figcaption>Bij elke passende regel staat de omschrijving.</figcaption>
</figure>

- Past er geen regel, dan opent **Nieuwe regel voor dit adres** het regelvenster met de
  naam ingevuld.
- Een website laadt vaak onderdelen van andere namen. [Geblokkeerde bestemmingen](#bekijken-wat-is-geblokkeerd) toont ze.
- De controle kijkt alleen naar de filterregels. De proxyconfiguratie
  kan een clientadres of poort nog steeds weigeren, en een opgeslagen wijziging werkt
  pas nadat Tinyproxy die heeft toegepast.

## Bekijken wat is geblokkeerd

Kies **Geblokkeerd** boven de filterregels om te zien welke bestemmingen het filter het laatste uur, de laatste dag of
week weigerde. De lijst toont hoe vaak elk adres is opgevraagd en wanneer dat voor het laatst gebeurde.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Bestemmingen die het filter de laatste 24 uur weigerde](../assets/nl/blocked.png){ loading=lazy width="720" height="464" }
<figcaption>Maak direct vanuit de lijst een regel voor een adres.</figcaption>
</figure>

- Op een allowlist opent **Toestaan…** een nieuwe regel voor het adres. Kies **Geldig voor** als het maar tijdelijk
  nodig is. Na het opslaan kom je terug in de lijst en ga je verder met het volgende adres.
- Op een blocklist toont **Waarom?** welke regel of filterlijst het adres blokkeert.
- **Nu toegestaan** betekent dat de opgeslagen regels het adres inmiddels doorlaten.

Sta niet alles uit de lijst toe. Veel ervan is reclame, tracking of software die naar updates zoekt. Begin met de
namen die bij de website horen die niet werkt.

**De lijst blijft leeg totdat Tinyproxy weigeringen vastlegt.** Een nieuwe installatie gebruikt `LogLevel Warning` en
bewaart geen namen van bezochte websites. Kies **Deze wijziging klaarzetten** in het venster als je organisatie dat
toestaat: `LogLevel Notice` staat dan klaar in je concept onder **Proxyconfiguratie**, en jij publiceert het. In het log staat dan de geweigerde bestemming en niet de client die erom vroeg, 7 dagen lang tenzij je
[een andere termijn koos](logging.md). Kijk bij HA op de node met het virtuele IP: elke node kent alleen zijn eigen verkeer.

## Een bestemmingsregel toevoegen

1. Kies op de zelfstandige node of op A **Nieuwe regel**.
2. Gebruik **Domeinnaam** voor normale bestemmingen. `example.com` geldt voor
   dat domein; `*.example.com` neemt ook de subdomeinen mee.
3. Voeg eventueel een omschrijving toe, zodat anderen de reden begrijpen. Gebruik
   **Opmerking** voor een tussenkop in de lijst. Gebruik regex alleen als je weet hoe dat werkt.
4. Wacht op de controle naast de invoer en los fouten op voordat je opslaat.
5. Laat **Wijzigingen na het opslaan toepassen** aangevinkt om de wijziging toe te
   passen. Kies **Regel opslaan** en wacht op het resultaat van opslaan en herstarten.
6. Controleer bij HA op beide nodes **Instellingen → Hoge beschikbaarheid →
   Beleid synchroniseren**. Na een moment tonen beide dezelfde revisie. Een regellijst
   die op B openstaat, ververst vanzelf.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Een nieuwe bestemmingsregel](../assets/nl/new-rule.png){ loading=lazy width="520" height="740" }
<figcaption>Voeg een domein toe, eventueel een omschrijving, en hoelang de regel blijft.</figcaption>
</figure>

Zet je deze keuze uit, dan is de regel wel opgeslagen maar nog niet actief, en ontvangt B hem niet.
Herstart Tinyproxy in de console als je klaar bent.

### Een regel vanzelf laten aflopen

Heeft iemand een website één dag nodig, of een leverancier voor één project? Kies bij **Geldig voor** hoe lang
de regel blijft: van één uur tot 30 dagen, of tot een datum en tijd. De lijst toont de eindtijd, en ProxyPermit
verwijdert de regel binnen een minuut daarna.

- **Bewerk** laat de eindtijd staan totdat je een andere kiest. **Geen eindtijd** maakt de regel blijvend.
- **Geschiedenis** toont wanneer een regel afliep, en het auditlog legt het vast. Zet je een regel terug
  waarvan de tijd voorbij is, dan wordt die opnieuw verwijderd.
- De eindtijd werkt ook op een blocklist: daarna is de bestemming weer open.
- Een open verbinding wordt niet verbroken. De proxy weigert het volgende verzoek.
- Staan er wijzigingen klaar in **Proxyconfiguratie**, of is een publicatie onderbroken? Dan blijft de regel
  actief totdat dat is opgelost. De lijst toont dit, en [meldingen](beheer.md#meldingen-ontvangen) geven het door.
- Bij HA verwijdert de node die de regels beheert de regel, en de andere node volgt. Zolang die node uit staat,
  blijft de regel op de andere actief.

In het filterbestand, een export of een import staat de eindtijd vooraan in de omschrijving, in UTC:
`example.com # [until 2026-12-29 10:00 UTC] Installatie van de printer`. Oudere versies van ProxyPermit
lezen dit als een gewone omschrijving en verwijderen de regel niet.

### Een regel alleen op bepaalde tijden laten werken

Mag een website alleen tijdens kantooruren open zijn, of moet die juist tijdens de les dicht? Kies bij **Actief** voor
**Op bepaalde dagen en tijden…**, kies de dagen en vul beide tijden in.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![De dagen en tijden van een regel](../assets/nl/rule-hours.png){ loading=lazy width="474" height="176" }
<figcaption>De tijdzone is die van je browser. Die blijft bij de regel horen, ook in zomer- en wintertijd.</figcaption>
</figure>

- **Op een allowlist** is de bestemming tijdens deze uren open. **Op een blocklist** is die tijdens deze uren geblokkeerd.
- Ligt het einde vóór het begin, dan is dat op de volgende dag: vrijdag 22:00 tot 06:00 eindigt op zaterdagochtend.
- Twee keer dezelfde tijd, zoals 00:00 en 00:00, betekent de hele dag.
- De lijst toont de tijden. Daarbuiten heeft de regel het label **Buiten de tijden**.
- De regel gaat binnen een minuut open en dicht. Een verbinding die op dat moment open is, blijft open totdat de browser of de
  website die sluit. Een video of chat kan dus nog even doorgaan.
- **Geschiedenis** toont alleen wat mensen wijzigen, niet elke keer dat een regel open of dicht gaat. Het auditlog legt beide vast.
- Staan er wijzigingen klaar in **Proxyconfiguratie**? Dan wachten de tijden ook. [Meldingen](beheer.md#meldingen-ontvangen)
  geven het door. Bij HA opent en sluit de node die de regels beheert ze, en de andere node volgt. Zolang die node uit
  staat, verandert er op de andere niets.

Je kunt dit combineren met een eindtijd, bijvoorbeeld voor een cursus van vier weken.

## Regels bewerken, verwijderen en ordenen

Zoek op domein, patroon of omschrijving. Met **Bewerk** wijzig je de gekozen regel.
**Verwijder** toont eerst om welke regel het gaat. Een wijziging kan direct gevolgen
hebben voor wie de proxy gebruikt.

### Een regel tijdelijk uitzetten

Wil je testen of een regel nog nodig is, of een website volgende maand weer toestaan? Kies **Uitzetten**. De regel blijft in de lijst
staan met de omschrijving, tijden en eindtijd, maar de proxy gebruikt hem niet meer. Met **Aanzetten** werkt hij weer.

<figure class="docs-figure" markdown="span">
![Regels die uit staan of buiten hun tijden vallen](../assets/nl/rules-off.png){ loading=lazy width="796" height="320" }
<figcaption>Een regel die uit staat is doorgestreept. De teller "Niet actief" boven de lijst toont alleen deze regels.</figcaption>
</figure>

Een regel die je uitzet blijft uit, ook als hij tijden heeft. **Adres controleren** vertelt je wanneer er wel een regel is, maar die nu niet werkt.

### Meerdere regels tegelijk wijzigen

Regels verwijderen, uitzetten of aanzetten kan voor meerdere regels tegelijk:

1. Kies **Kiezen** boven de lijst en vink de regels aan. Met Shift vink je alles
   tussen twee regels aan. Zoek eerst en kies **Alles in beeld selecteren** om alle
   gevonden regels te nemen; eerdere keuzes blijven staan als je opnieuw zoekt.
2. Kies **Uitzetten**, **Aanzetten** of **Verwijderen**. Controleer bij het verwijderen het aantal in de vraag.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Meerdere regels kiezen](../assets/nl/select-rules.png){ loading=lazy width="770" height="967" }
<figcaption>De balk boven de lijst toont hoeveel regels je hebt gekozen.</figcaption>
</figure>

Tinyproxy verwerkt dit als één wijziging. Met **Geschiedenis** zet je alle regels
in één stap terug.

### Regels vinden die niemand gebruikt

Een allowlist groeit alleen maar. Wil je opruimen, kies dan **Kiezen** en daarna **Ongebruikte regels zoeken**. Kies hoelang
een regel ongebruikt moet zijn. **Deze … regels selecteren** vinkt ze aan in de lijst; bekijk ze daar en kies **Verwijderen**.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Regels die op 30 dagen met verkeer niet zijn gebruikt](../assets/nl/unused-rules.png){ loading=lazy width="720" height="378" }
<figcaption>Het venster toont wanneer elke regel voor het laatst is gebruikt.</figcaption>
</figure>

- **Alleen dagen met verkeer tellen.** Een weekend, een server die uit stond of een stand-bynode maakt een regel nooit
  ongebruikt. Het tellen begint bij de installatie van deze versie, dus de eerste regels verschijnen na 7 dagen met verkeer.
- **Controleer voordat je verwijdert.** Sommige regels zijn maar eens per jaar nodig, bijvoorbeeld voor een aangifte. De
  omschrijving helpt daarbij. Op een heel drukke proxy kan het log ook een verzoek missen.
- **Tijdelijke regels, regels met tijden, regels die uit staan en filterlijsten** staan er niet bij.
- **Bij HA** kent elke node alleen zijn eigen verkeer. Kijk op de node die normaal het virtuele IP heeft.

ProxyPermit kan alleen tellen wat Tinyproxy vastlegt. Voor een blocklist is `LogLevel Notice` nodig. Voor een allowlist is dat
`Connect` of `Info`, en dan toont [het log ook wie wat bezocht](logging.md#wat-wordt-bewaard), zolang je het bewaart.
Verhoog het niveau hiervoor niet zonder overleg met wie over privacy gaat. ProxyPermit bewaart zelf alleen de laatste dag
waarop elke regel is gebruikt: geen websites, apparaten of aantallen verzoeken.

### De volgorde wijzigen

Versleep de handgreep voor een regel om de volgorde te wijzigen. Dat werkt met de muis en met je vinger.
Op een toetsenbord ga je met **Tab** naar de handgreep en druk je op de pijltjestoetsen, **Home** of
**End**. De volgorde maakt de lijst leesbaarder, maar verandert niet welke bestemmingen passen.

Heeft iemand anders de lijst gewijzigd terwijl je bezig was? Dan wordt je actie geweigerd, zodat er niets
wordt overschreven. Je tekst blijft in het venster staan: kopieer wat je nodig hebt, ververs de lijst en
open de regel opnieuw.

## Regelwijzigingen bekijken en terugdraaien

1. Kies **Geschiedenis** boven de regels, of een regelwijziging onder **Recente activiteit**.
2. Selecteer een wijziging om te zien welke regels erbij kwamen en verdwenen, en
   wie dat wanneer deed.
3. Kies **Deze regels herstellen** om terug te gaan. De hele lijst wordt weer zoals
   vóór de gekozen wijziging; nieuwere wijzigingen vervallen dus ook. Het venster
   toont vooraf precies welke regels veranderen.

Tinyproxy past de herstelde regels direct toe. Herstellen is een nieuwe wijziging in
de geschiedenis, dus ook die kun je terugdraaien. Wijzigt iemand de regels terwijl het
venster openstaat, dan wordt er niets hersteld: controleer de ververste vergelijking
en probeer het opnieuw.

- De laatste 50 versies van de regellijst blijven bewaard op de node, naast het filterbestand.
- De gebruikersnaam komt uit het auditlogboek en verdwijnt als die regel verloopt.
- Wie de regels mag bekijken, mag ook de geschiedenis bekijken. Herstellen kan met de
  rol proxybeheerder of systeembeheerder. Herstel bij een gekoppelde back-up op node A.
- Ook het publiceren van het filterbestand vanuit **Proxyconfiguratie** staat erin.
  Andere instellingen niet. Is het bestand buiten de console gewijzigd, dan meldt de
  geschiedenis dat er andere wijzigingen bij kunnen zitten.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Wijzigingsgeschiedenis met het verschil en het herstelvoorbeeld](../assets/nl/history.png){ loading=lazy width="980" height="700" }
<figcaption>Kies een wijziging om te zien wat die deed. Daaronder staat wat herstellen zou veranderen.</figcaption>
</figure>

## Regels importeren of exporteren

1. Exporteer de huidige lijst voor een grote wijziging en bewaar de download veilig.
2. Kies **Importeren** en plak regels of open een tekstbestand. Zet iedere regel
   op een eigen regel; opmerkingen beginnen met `#`.
3. Kies of je de regels toevoegt of de lijst vervangt. Vervangen verwijdert alle bestaande regels;
   kies dat alleen voor een complete lijst. Bij **Verwachte wijzigingen** zie je welke regels erbij
   komen en verdwijnen, en welke regels niet bruikbaar zijn.
4. Kies of Tinyproxy herstart en bevestig. Controleer daarna het resultaat. Controleer bij HA op B
   of dezelfde revisie actief is.

Bijvoorbeeld:

```text
# Bedrijfstoepassingen
github.com # Broncode
*.office.com # E-mail en documenten
^mirror[0-9]+\.example\.net$ # Pakketmirrors
```

Ongeldige regels worden overgeslagen en met hun regelnummer gemeld; de rest wordt
geïmporteerd. Regels die al bestaan, worden ook overgeslagen.

Je kunt ook regels uit een ander programma gebruiken. ProxyPermit zet ze om naar regels met dezelfde betekenis:

| Regel | Gebruikt door | Wordt |
| --- | --- | --- |
| `.example.com` | Squid, een tekstbestand met domeinen | `*.example.com` |
| `acl kantoor dstdomain .example.com www.example.org` | Squid | `*.example.com` en `www.example.org` |
| `0.0.0.0 ads.example.com` | Hosts-bestand, Pi-hole | `ads.example.com` |
| <code>&#124;&#124;ads.example.com^</code> | AdGuard, uBlock Origin | `*.ads.example.com` |
| `address=/ads.example.com/0.0.0.0` | dnsmasq | `*.ads.example.com` |

De laatste drie blokkeren een adres. Een allowlist weigert ze, omdat dezelfde regel dat adres daar juist
zou openen. Regels over een pad, een bestand of een apparaat kunnen niet worden omgezet.

!!! tip "Houdt iemand anders de lijst bij?"
    Voeg het adres ervan dan toe onder [Filterlijsten](filterlijsten.md). ProxyPermit houdt de lijst dan bij.

Een patroon wordt alleen als domeinnaam getoond en geëxporteerd als het precies
dat domein of `*.domein` betekent. Elke andere reguliere expressie, zoals
`^mirror[0-9]+\.example\.net$`, blijft ongewijzigd in de lijst, in een leesbare
export en bij een import.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Filterregels importeren uit tekst of een bestand](../assets/nl/import.png){ loading=lazy width="638" height="576" }
<figcaption>Open een tekstbestand of plak de filterregels, elk op een eigen regel. Controleer daarna de importwijze.</figcaption>
</figure>

Een export laat zien welke bestemmingen je toestaat of blokkeert. Bewaar het bestand zorgvuldig en
verwijder het als je het niet meer nodig hebt.

## Wisselen tussen allowlist en blocklist

Een **allowlist** staat passende bestemmingen toe en blokkeert de rest. Een
**blocklist** blokkeert passende bestemmingen en staat de rest toe. In beide gevallen controleert de
proxy nog steeds wie hem mag gebruiken en welke poorten zijn toegestaan.

1. Open **Proxyconfiguratie → Allowlist of blocklist**.
2. Kies de gewenste modus en klik op **Wijziging bekijken**.
3. Lees wat dit betekent. Je regels blijven staan, maar hun betekenis draait om. Een lege allowlist blokkeert alles; een lege blocklist blokkeert geen
   bestemmingen.
4. Bevestig dat je dit begrijpt en kies **Toepassen op concept**. Er is nog niets actief.
5. Loop alle regels na. Sla het concept op als iemand anders het eerst moet controleren.
6. Kies **Publiceren en activeren** en bevestig de herstart. Mislukt dit, dan komt de vorige
   configuratie terug en toont de console de fout.
7. Test vanaf een apparaat dat de proxy gebruikt: één bestemming die moet werken en één die
   geblokkeerd moet zijn. Controleer bij HA ook op B of dezelfde revisie actief is.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![De gevolgen van een moduswijziging controleren](../assets/nl/filter-mode.png){ loading=lazy width="760" height="384" }
<figcaption>Controleer het effect voordat je een andere filtermodus op je concept toepast.</figcaption>
</figure>

Staat filteren uit? Stel dan eerst het filterbestand in; de modus wisselen maakt er geen aan.

Bij HTTPS ziet de proxy alleen de naam van de website, niet de pagina. Hij kan een website daarom alleen
in zijn geheel toestaan of blokkeren.

## Precies zien wat in je concept staat

**Jouw concept** op de pagina **Proxyconfiguratie** laat zien of je werk nog niet is opgeslagen, wel is
opgeslagen maar niet actief is, of gelijk is aan de actieve configuratie. Rode regels met een min
verdwijnen; groene regels met een plus komen erbij. Wachtwoorden zijn verborgen.

<figure class="docs-figure docs-figure--wide" markdown="span">
![De werkversie controleren](../assets/nl/draft.png){ loading=lazy width="1078" height="365" }
<figcaption>De vergelijking toont precies welke instellingen je concept toevoegt of verwijdert.</figcaption>
</figure>

Met de knoppen in het paneel sla je het concept op, publiceer je het of gooi je het weg. Een opgeslagen
concept staat er nog als je de pagina opnieuw opent; tekst die je niet hebt opgeslagen niet. Het concept
van de instellingen en dat van het filterbestand staan los van elkaar. Gebruik bij heel grote bestanden de
editor om alles te zien.

## De status controleren

De status op **Overzicht** gaat over de node waarvan je de console open hebt. **Status niet bevestigd**
betekent dat de console de huidige toestand niet kon controleren; een eerdere groene status zegt dan niets.

Elke node controleert regelmatig of de eigen proxy antwoordt. Dat zegt niet of een bepaalde website werkt:
test dat vanaf een apparaat dat de proxy gebruikt, of [controleer het adres](#een-adres-controleren).

Bij twee servers kan de beheerder een overname oefenen in het [testlab](vm-lab.md). Bij
[bescherming bij overname](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname) staat wat HA wel en
niet voorkomt.

## Logs bekijken en problemen onderzoeken

Open **Live logs** op elke pagina. Kies een bron en niveau, zoek op tekst of gebruik **Periode** voor een
begin- en einddatum in je eigen tijdzone. Pauzeer de weergave tijdens het lezen en ga met de liveknop terug
naar de nieuwste regels.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Live logs in donkere modus met voorbeeldgebeurtenissen](../assets/nl/logs-dark.png){ loading=lazy width="1118" height="624" }
<figcaption>Filter op bron of niveau en bekijk afzonderlijke gebeurtenissen. De getoonde logregels zijn voorbeelden.</figcaption>
</figure>

Op een breed scherm zet je het logvenster met de dockknop onder de pagina. Het
blijft open met dezelfde filters en positie als je naar een andere pagina gaat.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Het logvenster vastgezet onder de filterregels](../assets/nl/logs-docked.png){ loading=lazy width="1360" height="1160" }
<figcaption>Met vastgezette logs voeg je een regel toe en zie je het effect op hetzelfde scherm.</figcaption>
</figure>

- Controles door de server zelf zijn verborgen. **Gezondheidscontroles tonen** laat ze zien.
- Een download bevat de pagina die je ziet, niet alles wat is bewaard.
- Audit- en beheerlogs blijven 30 dagen bewaard en proxyverkeer 7 dagen, tenzij de opslaglimiet eerder is
  bereikt. Is een resultaat onvolledig, dan meldt de console dat.

Niets vinden bewijst niet dat iets niet is gebeurd: het kan ouder zijn dan de logs. Meer uitleg staat in de
[logginghandleiding](logging.md).

## Accounts, wachtwoorden en optionele 2FA

**Wijzig je wachtwoord** onder **Instellingen → Mijn account → Wachtwoord wijzigen**. Je hebt je huidige wachtwoord nodig
en, als je 2FA gebruikt, je huidige code. Daarna ben je overal elders uitgelogd.

**Zet 2FA aan** met **2FA instellen**. Scan de QR-code met je authenticator-app en bevestig met een nieuwe
code. 2FA is optioneel, maar aanbevolen. Deel de QR-code of sleutel met niemand. Raak je je authenticator
kwijt, dan kan je beheerder je toegang herstellen.

**Controleer je aanmeldingen** onder **Instellingen → Mijn account → Aanmeldingen**: de tijden, IP-adressen en browsers
waarmee je account is gebruikt. Systeembeheerders vinden de aanmeldingen van iedereen onder **Gebruikers en inloggen**. Herken je iets niet, wijzig dan je wachtwoord en waarschuw je beheerder. Zie
[aanmeldingen en IP-adressen](logging.md#aanmeldingen-en-ip-adressen).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Recente aanmeldingen met tijd, adres en browser](../assets/nl/sign-ins.png){ loading=lazy width="850" height="320" }
<figcaption>Mislukte pogingen en een eerste aanmelding vanaf een ander adres vallen op.</figcaption>
</figure>

Systeembeheerders kunnen [een bericht krijgen](beheer.md#meldingen-ontvangen) als de
proxy, het cluster of een certificaat aandacht nodig heeft.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Meldingen instellen voor e-mail en een webhook](../assets/nl/notifications.png){ loading=lazy width="850" height="1199" }
<figcaption>Kies waar berichten naartoe gaan en waarover, en verstuur daarna een testbericht.</figcaption>
</figure>

Systeembeheerders kunnen ook [een back-up van de node downloaden en terugzetten](beheer.md#back-uppen-en-terugzetten-vanuit-de-console).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Een back-up terugzetten met de verschillen per onderdeel](../assets/nl/backup.png){ loading=lazy width="672" height="846" }
<figcaption>Bekijk wat een back-up verandert voordat je hem terugzet, en kies de onderdelen.</figcaption>
</figure>

Geef iedereen een eigen account en verwijder het als iemand vertrekt. Vraagt de proxy zelf om een
gebruikersnaam, dan is dat een aparte lijst: een consoleaccount verwijderen verandert daar niets aan.

## Verbinding verloren tijdens een wijziging

Houd het tabblad open: wat je hebt ingevuld, blijft op de pagina staan. De console probeert steeds opnieuw
verbinding te maken en herhaalt niets vanzelf. Controleer of je wijziging is doorgevoerd voordat je het
opnieuw probeert.

## Anti-lockoutbescherming

**Instellingen → Console → Anti-lockout** toont de netwerken van waaruit de server altijd te beheren is, en de poorten
die daarvoor open blijven. Geen enkele wijziging in de console kan die sluiten, dus je kunt jezelf niet
buitensluiten. Bij twee servers heeft elke node een eigen lijst.

Dit geeft die netwerken geen vrije toegang tot websites: de filterregels blijven gelden. Gebruikt je browser
de proxy, maak dan een uitzondering voor het adres van de console.

Staat er **Nog niet ingesteld**? Vraag de beheerder om
[het profiel in te stellen](beheer.md#anti-lockoutprofiel).

## Op een telefoon of kleiner scherm

De beheerconsole werkt in de browser van een telefoon of tablet, zoals Safari op iPhone en iPad en
Chrome op Android. Je hebt geen app nodig. Je gebruikt dezelfde pagina’s met dezelfde rechten.

- Tik op de navigatieknop naast het logo om het menu te openen. Na je keuze sluit het vanzelf.
- Tik naast een venster om het te sluiten.
- Versleep de handgreep voor een regel om die te verplaatsen. Met de rest van de regel schuif je door de
  pagina.

Op deze documentatiewebsite kun
je een schermafbeelding aanklikken om die te vergroten. Zoom in voor
meer detail en sluit de afbeelding met **Escape**.

??? example "Toon de mobiele beheerconsole in donkere modus"

    <figure class="docs-figure docs-figure--mobile" markdown="span">
    ![Mobiel overzicht in donkere modus](../assets/nl/overview-mobile.png){ loading=lazy width="390" height="844" }
    <figcaption>Het mobiele overzicht houdt status en serviceacties binnen handbereik.</figcaption>
    </figure>
