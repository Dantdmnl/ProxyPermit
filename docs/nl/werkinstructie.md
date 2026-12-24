# Werken met de beheerconsole

[English](../en/user-guide.md) · [Documentatie](README.md)

Deze instructie volgt de knoppen in de webinterface. De schermafbeeldingen komen uit
een afzonderlijke voorbeeldinstallatie; adressen, accounts en regels zijn geen
productiegegevens. Installatie- en herstelcommando's staan in de
[beheerdershandleiding](beheer.md).

Nieuw in de interface? Begin bij [Eerste stappen](eerste-stappen.md). Onbekende
termen vind je bij [Begrippen uitgelegd](begrippen.md).

Klik op een schermafbeelding om die te vergroten. Blader met de pijltjes en sluit met **×** of **Escape**.

## Voor je begint

Vraag de beheerder om het beheeradres en een persoonlijk account. De beheerconsole
is iets anders dan de proxyverbinding, die meestal poort 3128 gebruikt. Gebruik
het vertrouwde beheernetwerk en het HTTPS-adres van je organisatie. Negeer geen
certificaatwaarschuwingen.

Je account heeft een [rol](rollen.md): monitor, proxybeheerder of systeembeheerder.
Voor sommige stappen heb je proxy- of systeembeheerdersrechten nodig. Accounts,
wachtwoorden, 2FA en rollen blijven lokaal op iedere node.

## Inloggen en de weg vinden

1. Open het beheeradres en kies **NL** of **EN**. Met de themaknop wissel je
   tussen de lichte en donkere weergave.
2. Vul gebruikersnaam en wachtwoord in. Met het oogje kun je het ingevulde wachtwoord bekijken.
3. Gebruikt je account 2FA? Vul de actuele zescijferige code uit je authenticator
   in. Je kunt ook een volledige code plakken.
4. Open **Overzicht** voor diensten en bestemmingsregels, **Proxyconfiguratie**
   voor concepten en activering, of **Instellingen** voor HA en accounts.
   **Live logs** opent boven de huidige pagina; je verlaat die pagina niet.
5. Druk op **Ctrl+K** (**Cmd+K** op een Mac) of kies **Zoeken** in de zijbalk om
   een pagina, instelling of actie te vinden, of om vanaf elke pagina de
   filterregels te doorzoeken.

Op **Overzicht** filteren de tellers boven de regels de lijst: kies
**Opmerkingen** om alleen opmerkingen te zien, en kies het nogmaals om alles te
zien. **Recente activiteit** toont de laatste wijzigingen van regels,
configuratie en accounts en de laatste aanmeldingen uit het auditlogboek. Kies een
regelwijziging om te zien [wat er veranderde en die terug te draaien](#regelwijzigingen-bekijken-en-terugdraaien).

Functies met het label **Gepland** bestaan nog niet. Kies er een om te lezen wat
de functie gaat doen, wat je nu kunt gebruiken en wat de status is op de
[roadmap](vervolgwerk.md).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Overzicht van de beheerconsole](../assets/nl/overview.png){ loading=lazy width="1360" height="1179" }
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
| Accounts en 2FA beheren | Lokale accounts | Afzonderlijke lokale accounts |

Het VIP kan van eigenaar wisselen. Daarmee verhuist het recht om gedeeld beleid
te wijzigen niet van A naar B. De blijvende melding op B legt dit uit. Zowel de
interface als de server blokkeren pogingen om daar regels te wijzigen.

Is A onbereikbaar? B blijft het laatst succesvol toegepaste beleid gebruiken.
Herstel A voordat je gedeeld beleid wijzigt, of laat een systeembeheerder op een
beschermd cluster [de filterregels op B overnemen](hoge-beschikbaarheid.md#filterregels-op-b-beheren-terwijl-a-uit-staat). Trek de koppeling niet in om de
leesbeperking te omzeilen.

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
  `example.com.attacker.test`.

De console weigert een patroon dat op elke bestemming past. Staat zo'n regel al in
het bestand, bijvoorbeeld na een handmatige wijziging, dan toont de lijst er een
waarschuwing bij. Op een allowlist geeft die regel toegang tot elke bestemming:
bewerk of verwijder hem.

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
- Een website laadt vaak onderdelen van andere namen. Zoek die op in **Live logs** en
  controleer ze ook.
- De controle kijkt alleen naar de filterregels. De proxyconfiguratie
  kan een clientadres of poort nog steeds weigeren, en een opgeslagen wijziging werkt
  pas nadat Tinyproxy die heeft toegepast.

## Een bestemmingsregel toevoegen

1. Kies op de zelfstandige node of op A **Nieuwe regel**.
2. Gebruik **Domeinnaam** voor normale bestemmingen. `example.com` geldt voor
   dat domein; `*.example.com` neemt ook de subdomeinen mee.
3. Voeg eventueel een omschrijving toe die de reden uitlegt. Gebruik
   **Opmerking** voor een tussenkop. Gebruik regex alleen als je het ingestelde
   POSIX-patroontype begrijpt.
4. Wacht op de validatie naast de invoer en los fouten op voordat je opslaat.
5. Laat **Tinyproxy herstarten na opslaan** aangevinkt om de wijziging toe te
   passen. Kies **Regel opslaan** en wacht op het resultaat van opslaan en herstarten.
6. Controleer bij HA op beide nodes **Instellingen → Hoge beschikbaarheid →
   Beleidssynchronisatie**. De gepubliceerde en toegepaste revisie moeten gelijk
   worden. De overdracht verloopt asynchroon; een geopende regellijst op B wordt
   automatisch ververst.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Een nieuwe bestemmingsregel](../assets/nl/new-rule.png){ loading=lazy width="520" height="554" }
<figcaption>Voeg een domein en eventueel een omschrijving toe. De validatie staat bij de invoer.</figcaption>
</figure>

Zonder automatische herstart wordt het bestand wel opgeslagen, maar is het
nieuwe filtergedrag daarmee nog niet actief of als gewijzigd actief beleid
gepubliceerd. Herstart na controle via de console. Ga er niet van uit dat alleen
opslaan de wijziging al naar B heeft gebracht.

## Regels bewerken, verwijderen en ordenen

Zoek op domein, patroon of omschrijving. Met **Bewerk** wijzig je de gekozen regel.
**Verwijder** vraagt om bevestiging: controleer welke regel je verwijdert.
Wijzigingen kunnen de toegang van clients direct veranderen.

Meerdere regels verwijderen doe je in één keer:

1. Kies **Kiezen** boven de lijst en vink de regels aan. Met Shift vink je alles
   tussen twee regels aan. Zoek eerst en kies **Alles in beeld selecteren** om alle
   gevonden regels te nemen; eerdere keuzes blijven staan als je opnieuw zoekt.
2. Kies **Verwijderen** en controleer het aantal in de vraag.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Meerdere regels kiezen](../assets/nl/select-rules.png){ loading=lazy width="770" height="925" }
<figcaption>De balk boven de lijst toont hoeveel regels je hebt gekozen.</figcaption>
</figure>

Tinyproxy verwerkt dit als één wijziging. Met **Geschiedenis** zet je alle regels
in één stap terug.

Versleep de handgreep op de zelfstandige node of A om regels te ordenen. De
volgorde wordt automatisch naar B gepubliceerd. Heeft iemand de lijst intussen
gewijzigd? Ververs de lijst voordat je opnieuw sleept; een oude volgorde mag nieuw
werk niet overschrijven. Opmerkingen en ordening maken de lijst leesbaarder.
Welke bestemmingen passen, wordt bepaald door filtermodus en patroontype, niet
alleen door de zichtbare groepering.

Wijzigt een andere beheerder de lijst terwijl je een regel bewerkt of een
verwijdering bevestigt? Dan wordt jouw actie geweigerd. Je invoer blijft in het
bewerkvenster staan. Kopieer tekst die je wilt bewaren, sluit het venster, ververs
de lijst en open de bedoelde regel opnieuw. Controleer de huidige inhoud voordat
je het opnieuw probeert.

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
3. Controleer de validatie en kies toevoegen of vervangen. Vervangen verwijdert
   de bestaande lijst: kies dit alleen als het bestand de volledige gewenste lijst is.
4. Controleer de herstartkeuze en bevestig. Controleer daarna resultaat,
   servicestatus en bij HA de toegepaste revisie op B.

Bijvoorbeeld:

```text
# Bedrijfstoepassingen
github.com # Broncode
*.office.com # E-mail en documenten
^mirror[0-9]+\.example\.net$ # Pakketmirrors
```

Ongeldige regels worden overgeslagen en met hun regelnummer gemeld; de rest wordt
geïmporteerd. Regels die al bestaan, worden ook overgeslagen.

!!! warning "Lijsten voor adblockers en DNS-filters"
    Een regel als `||ads.example.com^` of `0.0.0.0 ads.example.com` is geen
    filterregel en wordt overgeslagen. Zet zo'n lijst eerst om naar één domein per
    regel en importeer hem alleen in een blocklist. Een lijst via een URL volgen
    is [gepland](vervolgwerk.md#geabonneerde-filterlijsten).

Een patroon wordt alleen als domeinnaam getoond en geëxporteerd als het precies
dat domein of `*.domein` betekent. Elke andere reguliere expressie, zoals
`^mirror[0-9]+\.example\.net$`, blijft ongewijzigd in de lijst, in een leesbare
export en bij een import.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Filterregels importeren uit tekst of een bestand](../assets/nl/import.png){ loading=lazy width="638" height="576" }
<figcaption>Open een tekstbestand of plak de filterregels, elk op een eigen regel. Controleer daarna de importwijze.</figcaption>
</figure>

Een export bevat bestemmingsinformatie. Volg het opslag- en verwijderbeleid van
je organisatie; downloads hebben geen automatische bewaartermijn.

## Wisselen tussen allowlist en blocklist

Een **allowlist** staat passende bestemmingen toe en blokkeert de rest. Een
**blocklist** blokkeert passende bestemmingen en staat de rest toe. Clienttoegang,
proxy-authenticatie en CONNECT-poortbeperkingen blijven in beide modi gelden.

1. Open **Proxyconfiguratie → Allowlist of blocklist**.
2. Kies de gewenste modus en klik op **Wijziging bekijken**.
3. Lees de gevolgen. Bestaande regels blijven behouden en krijgen een omgekeerde
   betekenis. Een lege allowlist blokkeert alles; een lege blocklist blokkeert geen
   bestemmingen.
4. Bevestig dat je dit begrijpt en kies **Toepassen op concept**. Er is nog niets actief.
5. Controleer alle bestaande regels. Sla een gewijzigd filterconcept op voordat
   je publiceert. Controleer het concept en sla het eventueel eerst op voor review.
6. Kies **Publiceren en activeren** en bevestig de herstart. Mislukt de activering,
   dan wordt de vorige configuratie teruggezet. Onderzoek de getoonde fout.
7. Test vanaf een echte proxyclient zowel een bestemming die toegestaan moet
   zijn als een bestemming die geblokkeerd moet zijn. Controleer bij HA ook de
   toegepaste revisie op B.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![De gevolgen van een moduswijziging controleren](../assets/nl/filter-mode.png){ loading=lazy width="760" height="384" }
<figcaption>Controleer het effect voordat je een andere filtermodus op je concept toepast.</figcaption>
</figure>

Is filtering uitgeschakeld, configureer dan eerst het bedoelde filterbestand.
Deze snelkoppeling maakt niet stilzwijgend een nieuw bestand, wist geen regels,
verandert geen patroontype en schakelt clientbeperkingen niet uit. Bij HTTPS kan
Tinyproxy de CONNECT-bestemming filteren; URL-paden binnen de versleutelde tunnel
zijn niet zichtbaar.

## Actuele status en overname controleren

De VIP-indicator toont eigenaarschap op de node waarvan je de console hebt
geopend, geen garantie voor het hele cluster. **Status niet bevestigd** betekent
dat de actuele toestand niet gecontroleerd kon worden. Een oude groene status
is geen bewijs dat een node nog werkt.

Keepalived controleert lokale HTTP-antwoorden van Tinyproxy met een tijdslimiet
en wisselt VRRP-berichten uit. Daarmee kan ook een proxy worden afgekeurd die nog
een luisterpoort heeft, maar niet meer antwoordt. Dit test geen externe DNS,
achterliggende proxyservers, elke toegangsregel of volledige proxyverzoeken. Test die apart.

Gebruik voor een geplande overnametest het [VM-testlab](vm-lab.md). Noteer
VIP-eigenaar, clientresultaat en beleidsrevisies voor en na de test. VRRP met twee
nodes sluit split-brain bij een netwerkonderbreking niet uit. Redundante netwerken
en een passend fencing-ontwerp zijn afzonderlijke beheerkeuzes.

## Logs bekijken en problemen onderzoeken

Open **Live logs** vanaf de huidige pagina. Kies bron en niveau, zoek tekst of
gebruik **Periode** met begin- en einddatum. De datums gebruiken de lokale
tijdzone van je browser. Pauzeer tijdens het lezen en keer daarna terug naar live.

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

Herkenbaar lokaal verkeer van gezondheidscontroles is standaard verborgen. Met
**Gezondheidscontroles tonen** of een expliciete serverzoekopdracht zie je het
wel. Waarschuwingen, fouten, externe verzoeken en niet-herkende historische
gesloten-socketmeldingen blijven zichtbaar. Een download bevat de geselecteerde
pagina, niet de volledige bewaarde geschiedenis.

Beheerde logs worden standaard 30 dagen bewaard voor audit en beheer, en 7 dagen
voor Tinyproxy-verkeer. Schijflimieten kunnen de geschiedenis verkorten. Let op
meldingen over onvolledige resultaten en lees de [logginghandleiding](logging.md).
Een ontbrekende logregel bewijst niet dat een actie nooit is uitgevoerd.

## Accounts, wachtwoorden en optionele 2FA

Gebruik onder **Instellingen** de knop **Wachtwoord wijzigen** voor je eigen
account. Volg de labels voor het nieuwe wachtwoord en de bevestiging met je
huidige wachtwoord; gevoelige acties kunnen ook je huidige authenticatorcode
vragen. Een wachtwoordwijziging trekt oude sessies in.

Kies **2FA instellen**, bevestig je identiteit, scan de QR-code met je
authenticator en bevestig met een verse code. 2FA is optioneel. Deel geen foto
van de QR-code of instelsleutel. Volg bij verlies van je authenticator de
herstelprocedure van de beheerder.

Bekijk onder **Instellingen → Aanmeldingen** wanneer, vanaf welk IP-adres en met welke
browser je account is gebruikt. Herken je iets niet, wijzig dan je wachtwoord en
waarschuw je beheerder. Zie [aanmeldingen en IP-adressen](logging.md#aanmeldingen-en-ip-adressen).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Recente aanmeldingen met tijd, adres en browser](../assets/nl/sign-ins.png){ loading=lazy width="851" height="319" }
<figcaption>Mislukte pogingen en een eerste aanmelding vanaf een ander adres vallen op.</figcaption>
</figure>

Systeembeheerders kunnen [een back-up van de node downloaden en terugzetten](beheer.md#back-uppen-en-terugzetten-vanuit-de-console).

<figure class="docs-figure docs-figure--wide" markdown="span">
![Een back-up terugzetten met de verschillen per onderdeel](../assets/nl/backup.png){ loading=lazy width="672" height="814" }
<figcaption>Bekijk wat een back-up verandert voordat je hem terugzet, en kies de onderdelen.</figcaption>
</figure>

Gebruik persoonlijke accounts in plaats van een gedeelde beheerderslogin. Voeg
alleen beheerders toe na controle van de bedoelde toegang. Een consoleaccount
verwijderen verwijdert geen afzonderlijke Tinyproxy-proxy-authenticatie.

## Verbinding verloren tijdens een wijziging

Houd het tabblad open: invoer en dialoogvensters blijven op de pagina staan.
De console probeert automatisch opnieuw verbinding te maken. Schrijfverzoeken
worden niet herhaald en de pagina wordt bij herstel niet herladen. Ging een
antwoord verloren, controleer dan eerst het resultaat voordat je de actie
herhaalt. Herladen of een nieuwe pagina openen vereist een bereikbare server.

Geplande verbeteringen staan bij [Vervolgwerk](vervolgwerk.md).

## Precies zien wat in je concept staat

Het paneel **Jouw concept** laat zien of werk nog niet is opgeslagen, is opgeslagen
maar nog niet actief is, of gelijk is aan de actieve configuratie. Rode minregels
verdwijnen; groene plusregels worden toegevoegd. Ook een andere regelvolgorde in
het Tinyproxy-configuratiebestand wordt zichtbaar. Wachtwoordhoudende instellingen worden
in deze vergelijking afgeschermd. Controleer grote bestanden in de editor voor het configuratiebestand.

<figure class="docs-figure docs-figure--wide" markdown="span">
![De werkversie controleren](../assets/nl/draft.png){ loading=lazy width="1078" height="365" }
<figcaption>De vergelijking toont precies welke instellingen je concept toevoegt of verwijdert.</figcaption>
</figure>

Gebruik de zichtbare actie om het betreffende concept op te slaan, te publiceren
of te verwerpen. Een opgeslagen configuratieconcept blijft na herladen bestaan;
niet-opgeslagen editortekst niet. Een filterconcept wordt afzonderlijk aangegeven
en kan afzonderlijk worden verworpen. De back-upnode blijft alleen-lezen, ook wanneer
die het VIP bedient. Op een beschermd cluster kan een systeembeheerder
[filterregels op B beheren](hoge-beschikbaarheid.md#filterregels-op-b-beheren-terwijl-a-uit-staat)
zolang A bevestigd uit staat.

## Anti-lockoutbescherming

Onder **Instellingen → Anti-lockout** zie je de vertrouwde beheernetwerken en de
beschermde SSH-, web- en proxypoorten. Een OS-beheerder zet het profiel via de
installer vast. De webinterface kan het vaste Allow-beheerblok niet verwijderen en kan de
beschermde proxypoort of luisterbinding niet beperken. Deze lokale uitzonderingen
worden niet door HA-beleid vervangen. Bij HA-verwijdering blijven de aparte
UFW-beheerregels behouden.

Bestemmingsfilters blijven gelden: dit geeft geen onbeperkte internettoegang.
Gebruik directe beheertoegang of een proxy-uitzondering voor het consoleadres in
je browser. Het profiel herstelt geen routering, externe firewalls of verkeerde
certificaten. Staat er **Nog niet ingesteld**, laat het profiel dan inrichten
volgens de [beheerdersinstructies](beheer.md#anti-lockoutprofiel).

## Op een telefoon of kleiner scherm

Open het menu met de navigatieknop naast het logo. Op een kleiner scherm gebruik
je dezelfde pagina’s en gelden dezelfde rechten. Op deze documentatiewebsite kun
je een schermafbeelding aanklikken om die te vergroten. Zoom in voor
meer detail en sluit de afbeelding met **Escape**.

??? example "Toon de mobiele beheerconsole in donkere modus"

    <figure class="docs-figure docs-figure--mobile" markdown="span">
    ![Mobiel overzicht in donkere modus](../assets/nl/overview-mobile.png){ loading=lazy width="390" height="844" }
    <figcaption>Het mobiele overzicht houdt status en serviceacties binnen handbereik.</figcaption>
    </figure>
