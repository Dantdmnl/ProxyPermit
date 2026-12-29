# Beheerdershandleiding

[English](../en/administration.md) · [Documentatie](README.md)

Voor wie de server beheert: ProxyPermit in gebruik nemen, instellingen wijzigen, back-ups
maken en updates installeren. Voor het dagelijkse werk met regels is er de
[werkinstructie](werkinstructie.md).

| Wat wil je doen? | Ga naar |
| --- | --- |
| Een nieuwe installatie controleren | [Voordat je begint](#voordat-je-begint) |
| Een instelling vinden | [De weg vinden in Instellingen](#de-weg-vinden-in-instellingen) |
| Bepalen wanneer iemand wordt geblokkeerd en hoelang logs blijven | [Inlogbeveiliging, logs en privacy](#inlogbeveiliging-logs-en-privacy) |
| Mensen met hun werkaccount laten inloggen | [Bedrijfsaccount](#aanmelden-met-een-bedrijfsaccount) |
| Mensen via een RADIUS-server laten inloggen | [RADIUS](#aanmelden-via-radius) |
| Je eigen naam en logo gebruiken | [Huisstijl](#je-eigen-huisstijl-gebruiken) |
| Een bericht krijgen als er iets mis is | [Meldingen](#meldingen-ontvangen) |
| De node volgen in Prometheus | [Bewaken](#bewaken-met-prometheus) |
| Het auditlog naar een logserver of SIEM sturen | [Centrale logserver](logging.md#het-auditlog-naar-een-logserver-sturen) |
| Een back-up maken of terugzetten | [Back-up en herstel](#back-up-en-herstel) |
| Op vaste tijden een back-up maken | [Automatische back-ups](#automatisch-back-ups-maken) |
| Een nieuwe versie installeren | [Updates](#updates) |
| Toegang tot de server en console houden | [Anti-lockoutprofiel](#anti-lockoutprofiel) |
| Een probleem oplossen | [Een storing onderzoeken](#een-storing-onderzoeken) |

Heb je twee servers? Bij [hoge beschikbaarheid](hoge-beschikbaarheid.md) staan de
instellingen die daarbij horen.

## Kies de opstelling

| Opstelling | Regels en instellingen | Adres voor apparaten |
| --- | --- | --- |
| Eén server | Eén console | Het adres van de server |
| Twee servers (HA) | Regels wijzig je op node A; B ontvangt ze | Eén gedeeld adres |

De [installatiehandleiding](installatie.md) beschrijft beide. Noteer de versie, de adressen
en poorten, het clientnetwerk en de naam van de installatieback-up.

## Voordat je begint

1. **Beperk de toegang tot de console.** Gebruik HTTPS of een SSH-tunnel en laat alleen je
   beheernetwerk toe.
2. **Geef iedereen een eigen account** met de juiste [rol](rollen.md). Log met elk account
   een keer in. Spreek af wie op de server de toegang herstelt als iemand de authenticator
   kwijtraakt.
3. **Beperk wie de proxy mag gebruiken.** Laat alleen de netwerken van je eigen apparaten toe.
4. **Test echt verkeer** vanaf een toegestaan apparaat, zoals hieronder. Controleer ook dat
   een apparaat buiten die netwerken wordt geweigerd.
5. **Maak een kleine wijziging** en zoek die op in **Live logs**: je hoort te zien wie dat
   deed. Heb je twee servers, wijzig dan op A en controleer of B het heeft ontvangen.
6. **Download een back-up** onder **Instellingen → Back-up en updates → Back-up en herstel**.

Zo test je de proxy met twee eigen adressen; vervang de voorbeelden:

```bash
proxy=http://192.0.2.10:3128
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://toegestaan.example/
curl --noproxy '' --proxy "$proxy" --max-time 10 -i http://geblokkeerd.example/
```

Bij een allowlist geeft het eerste adres de gewone pagina en het tweede `HTTP 403`. Test ook
een `https://`-adres als je apparaten HTTPS gebruiken. Een console die opent zegt niets over
de proxy, dus sla deze stap niet over.

## De proxyconfiguratie wijzigen

1. Noteer welke bestemmingen na de wijziging moeten werken.
2. Open **Proxyconfiguratie** en maak de wijziging. Kies **Controleer concept**, los de
   meldingen op en kies daarna **Concept opslaan**. Er is nog niets actief.
3. Kies **Publiceren en activeren** op een rustig moment. De bevestiging meldt of de proxy
   herstart; dat kan verbindingen onderbreken.
4. Test het verkeer opnieuw en zoek de wijziging op in **Live logs**.

Heb je twee servers, publiceer dan op A. B haalt de wijziging zelf op en activeert die.

**Huidige instellingen** op die pagina toont alles in je concept in gewone woorden, zoals de clientnetwerken met
toegang, de open poorten en de route via een andere proxy:

- **Verwijderen** haalt een netwerk, poort of route uit het concept, en **Wijzigen** opent een enkele instelling in het formulier.
- **Omhoog** staat waar de volgorde telt. Voor clients geldt het eerste netwerk dat past. Voor routes geldt de laatste.
- Wachtwoorden worden nooit getoond. De regels die het beheer bereikbaar houden, staan vast.

Je kunt nog steeds het hele bestand bewerken onder **Native configuratie**. Voor het publiceren controleert
ProxyPermit of Tinyproxy het kan lezen, ook de aanhalingstekens en het commentaar.

## Optioneel filters herladen

Een reload past filterwijzigingen toe zonder bestaande verbindingen te sluiten. De
optie staat aan bij nieuwe installaties en is bij bestaande in te schakelen.
ProxyPermit kiest alleen een reload als dit allemaal klopt. Anders kondigt het een
herstart aan, die verbindingen kan verbreken:

- alleen filterregels of de standaardactie van het filter zijn gewijzigd;
- Tinyproxy heeft versie **1.11.1, 1.11.2 of 1.11.3**; die zijn getest;
- de configuratie bevat `Syslog On` en `LogLevel Notice`, `Connect` of `Info`,
  zodat Tinyproxy de reload kan bevestigen.

Nieuwe installaties gebruiken vanwege de privacy `LogLevel Warning`. Ze herstarten
dus nog totdat je bij **Proxyconfiguratie** `Notice` kiest. `Notice` legt ook de
namen van geblokkeerde bestemmingen vast in het private verkeersjournal, zonder het
adres van de client. Zie de [loginstellingen](logging.md).

Een mislukte reload wordt gemeld en leidt nooit vanzelf tot een herstart. Bestaande
tunnels blijven open: een nieuwe blokkade sluit een bestaande verbinding niet.
Herstart de service als een blokkade meteen moet gelden.

Wil je dit bij een bestaande installatie inschakelen, zet dan `TINYPROXY_RELOAD_ENABLED=true`
in `/etc/proxypermit/.env` en voer een [installerupgrade](installatie.md#beheerde-installatie-bijwerken)
uit. De installer laat Tinyproxy daarna zijn configuratie en filterbestand lezen. Gebruik je
eigen bestandsrechten (ACL's) of een ander account voor Tinyproxy, controleer dan of het die
bestanden kan lezen. Wil je altijd een herstart, zet de optie dan op `false` en herstart de
console.

## De weg vinden in Instellingen

**Instellingen** opent met **Aan de slag**: de stappen die we voor deze node aanraden, welke al
klaar zijn, en per stap een knop naar de juiste plek. Het getal in het menu toont hoeveel er nog
over zijn. De stappen zijn advies: ProxyPermit werkt ook zonder.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Aan de slag met de aanbevolen stappen en de groepen](../assets/nl/settings-start.png){ loading=lazy width="1078" height="1068" }
<figcaption>Bij elke stap staat waarom hij helpt. In het menu links staat al het andere.</figcaption>
</figure>

| Groep | Wat je er vindt |
| --- | --- |
| **Mijn account** | Je wachtwoord, 2FA en thema |
| **Gebruikers en inloggen** | Accounts en rollen, inlogbeveiliging, bedrijfsaccount, RADIUS, [toegang voor scripts](scripts.md) en recente aanmeldingen |
| **Console** | HTTPS, het doorsturen van `http://`, [apparaten automatisch instellen](apparaten-instellen.md), het anti-lockoutprofiel en de huisstijl |
| **Hoge beschikbaarheid** | De tweede node, het synchroniseren van beleid en bescherming bij overname |
| **Meldingen en logs** | Berichten, monitoring, de centrale logserver en hoelang logs blijven |
| **Back-up en updates** | Back-ups, nieuwe versies en diagnose |

Je ziet alleen de groepen die bij je rol horen. Met **Zoeken** (Ctrl+K) vind je elke instelling op naam.

Bij een functie die uit staat, zie je **Instellen**. Het formulier opent met alles wat nodig is, in
stappen, en er wijzigt niets totdat je opslaat. Pas dan vraagt de console om je wachtwoord en, als
je 2FA gebruikt, je code. Na een verkeerd wachtwoord probeer je het opnieuw; wat je hebt ingevuld
blijft staan.

## Inlogbeveiliging, logs en privacy

Een systeembeheerder wijzigt deze instellingen zonder toegang tot de server. De eerste zes staan
onder **Instellingen → Gebruikers en inloggen → Inlogbeveiliging**, de andere onder
**Instellingen → Meldingen en logs → Logs en privacy**:

| Instelling | Naam in `.env` | Standaard |
| --- | --- | --- |
| Blokkeren na mislukte aanmeldingen | `AUTH_LOGIN_RATE_LIMIT_ENABLED` | Aan |
| Mislukte pogingen | `AUTH_LOGIN_MAX_ATTEMPTS` | 5 |
| Binnen (minuten) | `AUTH_LOGIN_WINDOW_SECONDS` | 5 minuten |
| Blokkering (minuten) | `AUTH_LOGIN_LOCKOUT_SECONDS` | 2 minuten |
| Verdubbel de blokkering bij elke herhaling | `AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED` | Uit |
| Langste blokkering (minuten) | `AUTH_LOGIN_MAX_LOCKOUT_SECONDS` | 15 minuten |
| IP-adressen in logs en van aanmeldingen | `LOG_IP_MODE`, `SIGNIN_IP_MODE` | Zie [logging](logging.md#aanmeldingen-en-ip-adressen) |
| Filterregels in het auditlogboek | `AUDIT_ENTRY_MODE` | Een code in plaats van de regel |
| Privacycontact en adres van het beleid | `PRIVACY_CONTACT`, `PRIVACY_POLICY_URL` | Leeg |
| Auditlog, beheerlogs, proxyverkeer (dagen) | `AUDIT_LOG_RETENTION_DAYS`, `LOG_RETENTION_DAYS`, `PROXY_TRAFFIC_RETENTION_DAYS` | 30, 30 en 7 dagen |

<figure class="docs-figure docs-figure--dialog" markdown="span">
![De inlogbeveiliging wijzigen](../assets/nl/server-settings.png){ loading=lazy width="496" height="358" }
<figcaption>Het formulier begint met de waarden die nu gelden.</figcaption>
</figure>

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Wijzigen hoelang logs blijven en wat ze vastleggen](../assets/nl/privacy-settings.png){ loading=lazy width="496" height="764" }
<figcaption>Hoelang logs blijven en wat ze over mensen vastleggen.</figcaption>
</figure>

Een wijziging werkt direct en komt in het auditlogboek. Bestaande logregels blijven zoals ze zijn, behalve als je de
bewaartermijn verkort: de opschoning verwijdert de oudere dan binnen een uur definitief.

Een instelling die je hier wijzigt, gaat vóór dezelfde naam in `/etc/proxypermit/.env`; de
andere blijven dat bestand volgen. De keuzes staan in `console-settings.json`, naast de
sessiestatus in de datamap van ProxyPermit. Terug naar `.env`? Dan verwijdert een
OS-beheerder dat bestand. Dat zet ook de [updateserver](#updatemelding) terug. Bij HA heeft
elke node zijn eigen instellingen.

## Je eigen huisstijl gebruiken

Onder **Instellingen → Console → Huisstijl** stelt een systeembeheerder een naam,
accentkleur, logo en tekst voor de aanmeldpagina in. Iedereen ziet ze, voor en na het
inloggen. "ProxyPermit" blijft klein zichtbaar.

- **Accentkleur:** voor knoppen, links en de huidige pagina. ProxyPermit maakt de
  kleur donkerder voor het lichte thema en lichter voor het donkere thema als
  tekst anders slecht leesbaar is. De voorbeelden tonen het resultaat.
- **Logo:** een PNG-, JPEG-, WebP- of SVG-afbeelding van maximaal 10 MB. Je browser
  verwijdert lege randen en verkleint grote afbeeldingen. Een SVG wordt eerst
  omgezet naar PNG, omdat SVG-bestanden scripts kunnen bevatten; de server bewaart
  alleen PNG, JPEG of WebP.
- **Logoformaat:** klein, middel of groot. Een middelgroot of groot logo krijgt een
  eigen rij boven de naam, in de zijbalk en op de aanmeldpagina.
- **Naam bij het logo tonen:** zet dit uit als de naam al in het logo staat. Bij een
  breed logo staat het eerst uit.
- **Witte achtergrond achter het logo:** voor een logo met donkere tekst. De zijbalk
  is altijd donker.
- **Tekst op de aanmeldpagina:** bijvoorbeeld hoe je de servicedesk bereikt. Iedereen
  die de aanmeldpagina kan openen, kan dit lezen; zet er dus geen interne gegevens in.

Het voorbeeld toont je wijzigingen voordat je ze opslaat. De naam staat ook in het
browsertabblad, en een ongeveer vierkant logo wordt het pictogram daarvan.

Maak de velden leeg en kies **Verwijderen** om terug te gaan naar de standaard.
Wijzigingen staan als `branding_changed` in het auditlog. De huisstijl staat op deze
node in `/var/lib/proxypermit/branding.json`; stel hem bij een HA-paar op beide nodes
in. `MANAGER_LOGO_URL` blijft werken en toont een apart logo in de paginakop.

## Meldingen ontvangen

Onder **Instellingen → Meldingen en logs → Meldingen** stelt een systeembeheerder berichten in via
e-mail, een webhook of allebei. De node stuurt één bericht als een probleem begint,
een dagelijkse herinnering zolang het duurt, en een bericht als het voorbij is.

| Onderwerp | Je krijgt bericht als |
| --- | --- |
| Proxy, console en schijfruimte | Tinyproxy twee controles achter elkaar niet antwoordt, de console dan niet draait, of minder dan 5% van de schijf vrij is |
| Filterlijsten (bij het onderwerp hierboven) | een nieuwe versie op je wacht, een lijst een dag lang niet kon worden ververst, of de lijsten niet konden worden toegepast |
| Automatische back-up (bij het eerste onderwerp) | de laatste back-up niet kon worden gemaakt of verzonden |
| Hoge beschikbaarheid | de failoverbescherming niet volledig is, er geen standby-node is, of de nodes geen beleid uitwisselen |
| Verlopende certificaten en tokens | het certificaat voor HTTPS-beheer of interne HA, de fencing-toegang of een [token voor een script](scripts.md) binnenkort verloopt (wekelijkse herinnering) |
| Geblokkeerde aanmeldingen | aanmelden is geblokkeerd na herhaalde mislukte pogingen; hooguit één bericht per uur zolang dit doorgaat |
| Nieuwe versies | er een nieuwere release is, als de updatecontrole aanstaat |

- **E-mail:** gebruik STARTTLS (meestal poort 587) of TLS (465). Het certificaat van de mailserver wordt gecontroleerd. Zonder versleuteling kun je geen gebruikersnaam en wachtwoord gebruiken.
- **Webhook:** kies Microsoft Teams, Slack of Mattermost, of Discord. **Anders (JSON)** stuurt `event`, `state`, `topic`, `title`, `text`, `node`, `version` en `time`. Het adres moet HTTPS gebruiken en doorverwijzingen worden niet gevolgd.
- **Testbericht versturen** gebruikt de opgeslagen instellingen en toont het antwoord van de mailserver of webhook.

Een systemd-timer, `proxypermit-notify.timer`, controleert de node elke minuut, los van
de console. Een mislukt bericht wordt maximaal een dag opnieuw geprobeerd. Een node die
uitstaat kan niets versturen: bij een HA-paar meldt de andere node dat, dus stel
meldingen op beide in. Bewaak een losse server ook vanaf een ander systeem.

De instellingen, met het mailwachtwoord en het webhookadres, staan in
`/var/lib/proxypermit/notifications.json` en zijn alleen leesbaar voor het
serviceaccount. De console toont het wachtwoord en het adres niet meer. Wijzig je de
mailserver, dan vul je het wachtwoord opnieuw in. Berichten bevatten de naam van de node;
die over geblokkeerde aanmeldingen ook een bestaande accountnaam en het IP-adres zoals het
in het auditlog staat.

Bij **Anders (JSON)** heeft elk verzoek de headers `X-ProxyPermit-Timestamp` en
`X-ProxyPermit-Signature`: `sha256=` gevolgd door de HMAC-SHA256 van het tijdstip, een
punt en de inhoud. De sleutel is de waarde `key` van de webhook in het instellingenbestand.

### Een weekoverzicht ontvangen

Kies een dag bij **Weekoverzicht** voor één bericht over de afgelopen zeven dagen. Het gaat naar dezelfde
adressen als de andere berichten, rond 08:00 in de tijdzone van de server. **Overzicht nu versturen** stuurt
er binnen enkele minuten een, zodat je ziet hoe het eruitziet. Bijvoorbeeld:

```text
Er zijn geen bekende problemen op deze node.
Geweigerde verzoeken: 1840, voor 212 bestemmingen.
Meest geweigerd: ads[.]example[.]com (411), tracker[.]example[.]net (230).
Wijzigingen in de filterregels: 3, met 4 toegevoegd en 1 verwijderd.
Tijdelijke regels die binnen een week aflopen: 2.
Regels die op 30 dagen met verkeer niet zijn gebruikt: 5.
Mislukte aanmeldingen: 6. Geblokkeerd na herhaalde pogingen: 1.
```

- Een regel waar niets over te melden is, blijft weg. Een nieuwe versie staat erin als de updatecontrole aanstaat.
- In de namen van bestemmingen staan haakjes om de punten. Zo opent niemand ze per ongeluk en weigert een mailserver het bericht niet.
- Het bericht noemt nooit een apparaat of account. De namen van geweigerde bestemmingen verlaten deze node wel; denk daaraan voordat je het overzicht naar een chatdienst stuurt.
- De proxy legt geweigerde verzoeken alleen vast met `LogLevel Notice` of `Connect`. Worden verkeerslogs korter dan een week bewaard, dan gaat het overzicht over de dagen die er nog zijn.
- Bij een HA-paar telt elke node zijn eigen verkeer en stuurt elke node een eigen overzicht.

## Aanmelden met een bedrijfsaccount

Mensen kunnen zich via OpenID Connect aanmelden met hun werkaccount, bijvoorbeeld van
Microsoft Entra ID of Keycloak. De identiteitsprovider controleert het wachtwoord en
2FA; een rol in de directory bepaalt wat iemand mag. Lokale accounts blijven
daarnaast werken. Houd minstens één lokale systeembeheerder, zodat je ook binnenkomt
als de identiteitsprovider niet antwoordt.

De console moet via HTTPS bereikbaar zijn, en de server moet de identiteitsprovider
via HTTPS kunnen bereiken.

1. Open **Instellingen → Gebruikers en inloggen → Bedrijfsaccount** en kies **Instellen**. Kopieer het
   omleidingsadres.
2. Registreer ProxyPermit als webapplicatie bij de identiteitsprovider. Vul daar het
   omleidingsadres in, voor elk adres waarmee mensen de console openen.
3. Maak een clientgeheim en rollen aan, en geef mensen of groepen een rol.
4. Vul het adres van de uitgever, de client-ID, het clientgeheim en de waarden per
   rol in. Sla op en bevestig met je wachtwoord. ProxyPermit controleert eerst de identiteitsprovider.
5. Test de knop op de aanmeldpagina in een privévenster.

Voor **Microsoft Entra ID**:

- Kies onder **App-registraties** het platform **Web** voor het omleidingsadres.
- Het adres van de uitgever is `https://login.microsoftonline.com/TENANT_ID/v2.0`,
  met je eigen tenant-ID.
- Maak onder **App-rollen** bijvoorbeeld `ProxyPermit.Admin`, `ProxyPermit.Manager`
  en `ProxyPermit.Monitor` aan. Wijs ze toe onder **Bedrijfstoepassingen → Gebruikers
  en groepen**. Laat de claim op `roles` staan.
- Entra ID kan ook groepen meesturen. Gebruik dan de claim `groups` en vul de
  object-ID's in. Wie in meer dan ongeveer 200 groepen zit, kan zich zo niet aanmelden.
- Noteer wanneer het clientgeheim verloopt en vervang het op tijd.

Voor **Keycloak** gebruik je `https://SERVER/realms/REALM` en de claim
`realm_access.roles`. Voeg de realmrollen in het clientbereik toe aan het ID-token.

Wat je kunt verwachten:

- De rol wordt bij elke aanmelding gelezen. Zonder passende waarde krijgt iemand geen toegang.
- Een sessie eindigt na acht uur. Wie in de directory is geblokkeerd, kan een open
  sessie dus tot dat moment houden. Verwijder het account onder **Gebruikers en
  rollen** om die eerder te beëindigen.
- Een gevoelige wijziging, zoals terugzetten of bijwerken, vraagt om een nieuwe
  aanmelding in plaats van een wachtwoord. Entra ID meldt het tijdstip daarvan alleen
  als je de optionele claim `auth_time` toevoegt; ProxyPermit controleert het dan.
- Alleen een lokale systeembeheerder kan deze instellingen wijzigen. Elke wijziging
  meldt alle bedrijfsaccounts af.
- De instellingen horen bij één node. Stel ze op beide nodes van een HA-paar in.
  Een versleutelde [back-up](#back-up-en-herstel) bevat ze.

Lukt aanmelden niet, dan noemt de aanmeldpagina de reden. In het systeemlog staan de
technische details.

## Aanmelden via RADIUS

Mensen kunnen inloggen met de naam en het wachtwoord van een RADIUS-server,
bijvoorbeeld Microsoft Network Policy Server (NPS) of FreeRADIUS. Een attribuut in
het antwoord bepaalt wat iemand mag. Lokale accounts blijven werken, ook als de
server uitvalt. Houd minstens één lokale systeembeheerder.

Ondersteunt je directory OpenID Connect? Kies dan liever
[een bedrijfsaccount](#aanmelden-met-een-bedrijfsaccount): ProxyPermit ziet het
wachtwoord dan nooit. RADIUS beschermt het wachtwoord alleen met het gedeelde geheim.
Gebruik het daarom op een vertrouwd beheernetwerk of via een VPN.

1. Voeg deze node op de RADIUS-server toe als client, met het eigen adres en een lang
   willekeurig gedeeld geheim van minstens 16 tekens.
2. Laat de server de rol teruggeven in `Filter-Id` of `Class`, bijvoorbeeld
   `ProxyPermit-Admin` voor de leden van een groep.
3. Open **Instellingen → Gebruikers en inloggen → RADIUS** en kies **Instellen**. Vul de server, het
   gedeelde geheim, het attribuut en de waarden per rol in. Voeg een reserveserver toe
   als je die hebt.
4. Test met de naam en het wachtwoord van een gebruiker. Het resultaat toont per server
   of het inloggen is geaccepteerd, en welke waarden en rol terugkwamen. Er wordt niets
   opgeslagen.
5. Sla op en bevestig met je wachtwoord. Log daarna in een privévenster in met een
   RADIUS-gebruiker.

Voor **Microsoft NPS** (niet door ons getest; gebruik de test uit stap 4):

- Installeer de actuele Windows-updates. ProxyPermit weigert antwoorden zonder
  `Message-Authenticator`, de bescherming tegen
  [CVE-2024-3596](https://support.microsoft.com/help/5040268).
- Voeg de node toe onder **RADIUS Clients** en kies **Access-Request messages must
  contain the Message-Authenticator attribute**.
- Maak per rol een netwerkbeleid met de Windows-groep als voorwaarde. Je kunt de
  voorwaarde **NAS Identifier** met de waarde `proxypermit` toevoegen.
- Sta alleen voor dit beleid **Unencrypted authentication (PAP, SPAP)** toe als
  authenticatiemethode. RADIUS versleutelt het wachtwoord dan met het gedeelde geheim.
- Voeg onder **Settings → Standard** `Filter-Id` toe met de waarde voor de rol.

Gebruik voor **FreeRADIUS** een versie met de oplossing voor CVE-2024-3596 en stel
`require_message_authenticator = yes` in voor de client. Geef de rol terug vanuit je
beleid, bijvoorbeeld:

```text
if (&LDAP-Group == "proxypermit-admins") {
    update reply { &Filter-Id := "ProxyPermit-Admin" }
}
```

Wat je kunt verwachten:

- Een naam die als lokaal account bestaat, logt altijd lokaal in. Dat wachtwoord gaat
  nooit naar de RADIUS-server, ook niet met andere hoofdletters.
- Een weigering is definitief. De reserveserver krijgt de vraag alleen als de eerste
  server geen bruikbaar antwoord geeft. Daarna is de reserveserver een minuut lang eerst
  aan de beurt.
- De server beslist over 2FA. Goedkeuring op een telefoon werkt: zet de wachttijd op 60
  seconden. Een server die in een tweede stap om een code vraagt, wordt niet ondersteund.
  Sommige servers accepteren de code achter het wachtwoord.
- De rol wordt bij elke aanmelding gelezen en een sessie eindigt na acht uur. Verwijder
  het account onder **Gebruikers en rollen** om een sessie eerder te beëindigen.
- Een gevoelige wijziging, zoals een herstel of een update, vraagt opnieuw om het
  RADIUS-wachtwoord.
- De server ontvangt het adres van de browser als `Calling-Station-Id`, voor het eigen log.
- Alleen een lokale systeembeheerder kan deze instellingen wijzigen. Elke wijziging
  meldt alle RADIUS-gebruikers af.
- De instellingen horen bij één node. Stel ze op beide nodes van een HA-paar in en
  registreer beide nodes als client. Een versleutelde [back-up](#back-up-en-herstel) bevat ze.

| Melding | Wat je controleert |
| --- | --- |
| De server antwoordde niet | Adres, poort, UDP-verkeer, registratie als client en gedeeld geheim. Een server antwoordt niet op een verzoek met een ander geheim. |
| Antwoord zonder Message-Authenticator | Installeer de beveiligingsupdates van de RADIUS-server. |
| Geaccepteerd, maar geen waarde geeft een rol | Het attribuut op de server en de waarden per rol. |

De instellingen `ENABLE_RADIUS` en `RADIUS_*` in `.env` horen bij oudere installaties
met één login. Ze hebben geen effect als je lokale accounts gebruikt.

## Bewaken met Prometheus

ProxyPermit kan meetwaarden geven aan Prometheus of een ander systeem dat dat
tekstformaat leest. Dit staat uit totdat je een token maakt. Het token geeft alleen
toegang tot de meetwaarden, niet tot regels, logs of instellingen.

1. Open **Instellingen → Meldingen en logs → Monitoring**, kies **Token maken** en bevestig met je wachtwoord.
   Kopieer het token; de console toont het één keer.
2. Bewaar het token op de monitoringserver in een bestand dat alleen Prometheus kan
   lezen. Kopieer bij de lokale CA van de installer ook
   `/etc/proxypermit/management-tls/ca.pem`.
3. Voeg het voorbeeld uit de console toe aan `prometheus.yml`. De monitoringserver heeft
   toegang tot de consolepoort nodig; controleer de firewallregels van de node.

| Meetwaarde | Betekenis |
| --- | --- |
| `proxypermit_check_ok{check="…"}` | 1 is goed, 0 vraagt aandacht: `proxy`, `disk`, `certificate`, `token` (0 als een token voor een script binnenkort verloopt), `lists`, `rules` (0 als een regel na zijn eindtijd actief blijft of zijn tijden niet volgt), `backup`, `signins` (0 tot 15 minuten na een blokkade), en op HA-nodes `protection`, `standby` en `sync` |
| `proxypermit_tinyproxy_requests_total` | Verzoeken sinds de start van Tinyproxy |
| `proxypermit_tinyproxy_denied_connections_total` | Verzoeken die het filter of de toegangslijst blokkeerde |
| `proxypermit_tinyproxy_open_connections` | Verbindingen die nu open zijn |
| `proxypermit_filter_rules`, `proxypermit_filter_changed_timestamp_seconds` | Aantal regels dat nu werkt, en de laatste wijziging |
| `proxypermit_filter_list_domains` | Actieve domeinen uit [filterlijsten](filterlijsten.md) |
| `proxypermit_certificate_expires_timestamp_seconds` | Einde van het consolecertificaat en het interne HA-certificaat |
| `proxypermit_disk_free_ratio` | Vrij deel van de schijf, van 0 tot 1 |
| `proxypermit_virtual_ip_active` | 1 op de node die het virtuele IP-adres heeft |

Een meetwaarde zonder bekende waarde ontbreekt. De tellers van `tinyproxy` komen van de
eigen statistiekpagina van Tinyproxy. Bij een allowlist verschijnen ze pas als je de regel
`tinyproxy.stats` toevoegt. Iedereen die de proxy kan gebruiken, kan die pagina dan openen
en dezelfde vijf getallen zien. De tellers beginnen opnieuw als Tinyproxy herstart;
Prometheus houdt daar rekening mee.

Voorbeelden van waarschuwingen:

```yaml
groups:
  - name: proxypermit
    rules:
      - alert: ProxyPermitUnreachable
        expr: up{job="proxypermit"} == 0
        for: 5m
      - alert: ProxyPermitNeedsAttention
        expr: proxypermit_check_ok == 0
        for: 5m
      - alert: ProxyPermitCertificateExpires
        expr: proxypermit_certificate_expires_timestamp_seconds - time() < 14 * 86400
```

**Token vervangen** beëindigt het oude token meteen. Zet je een versleutelde
back-up terug, dan werkt het token van dat moment weer. Bewaak beide nodes van een HA-paar op hun
eigen adres, niet op het virtuele IP-adres.

## Back-up en herstel

Een back-up uit de console bevat je instellingen en regels. Een kopie van de bestanden op de
server bevat ook wat bij die ene machine hoort, zoals sleutels en certificaten.

### Back-uppen en terugzetten vanuit de console

Onder **Instellingen → Back-up en updates → Back-up en herstel** downloadt een systeembeheerder één
bestand met de configuratie van deze node:

| Onderdeel | In het bestand | Terug te zetten vanuit de console |
| --- | --- | --- |
| Filterregels | De volledige lijst met omschrijvingen | Ja |
| Filterlijsten | De adressen, opties en uitzonderingen, niet de domeinen. Een nieuwe lijst wacht weer op je beoordeling | Ja |
| Proxyconfiguratie | Limieten, toegangsregels, filtermodus, upstreams en logging. Proxywachtwoorden alleen in een versleutelde back-up | Ja |
| Huisstijl | Naam, logo, kleur en inlogtekst | Ja |
| Meldingen | Alleen in een versleutelde back-up, met het mailwachtwoord en webhookadres | Ja |
| Koppelingen | Alleen in een versleutelde back-up: bedrijfsaccount, RADIUS, toegang voor Prometheus en de centrale logserver, met hun geheimen | Ja |
| Gebruikers en rollen | Alleen in een versleutelde back-up, met wachtwoordhashes en 2FA-sleutels | Ja |
| Serverinstellingen | Overdraagbare keuzes uit `.env`, zoals bewaartermijnen en aanmeldlimieten | De updateserver, inlogbeveiliging, bewaartermijnen en privacy; voor de rest toont de console de regels die je instelt |

**Versleuteld met een wachtwoordzin** beveiligt het hele bestand met een wachtwoordzin van
minstens 12 tekens (scrypt en AES-256-GCM). Bewaar de wachtwoordzin apart: zonder kan
niemand het bestand openen. **Leesbare tekst** bevat nooit accounts of wachtwoorden, maar
iedereen met het bestand kan de rest lezen, zoals je filterregels en netwerkbereiken. Bevat het
adres van een filterlijst een vraagteken, dan kan daar een sleutel in staan en is een versleuteld bestand nodig.

Zet bij **Inhoud** een onderdeel uit om het weg te laten, bijvoorbeeld **Filterregels** als
je alleen de instellingen naar een andere server wilt kopiëren. De naam van zo'n bestand
eindigt op `-partial`. Bewaar een versleutelde back-up met alle onderdelen om een server
te kunnen vervangen.

Kies voor herstel **Back-up terugzetten** en selecteer het bestand. De console toont per
onderdeel wat er verandert. Er wijzigt niets totdat je de onderdelen kiest en bevestigt
met je wachtwoord en eventueel 2FA. Accepteert Tinyproxy het resultaat niet, dan keert
elk onderdeel terug naar de vorige toestand. De vorige regels blijven ook staan onder
**Geschiedenis**.

- Bedrijfs- en RADIUS-accounts staan niet in het bestand; ze komen terug zodra mensen inloggen.
- Je eigen account blijft zoals het is. Accounts die niet in de back-up staan worden verwijderd, en gewijzigde accounts moeten opnieuw inloggen.
- Een koppeling die niet in de back-up staat, blijft zoals die is. Na het terugzetten van het bedrijfsaccount of RADIUS melden mensen zich daar opnieuw mee aan. Alleen een lokale beheerder kan koppelingen terugzetten.
- Regels voor een andere filtermodus zet je alleen samen met de proxyconfiguratie terug. Anders kan een allowlist een blocklist worden. Staat er geen proxyconfiguratie in de back-up, stel dan eerst dezelfde modus in.
- Luisteradressen, poorten, bestandspaden, certificaten, encryptiesleutels, het anti-lockoutprofiel, de HA-koppeling, het doorsturen van `http://`, logs en de wijzigingsgeschiedenis staan niet in het bestand. Op een nieuwe server regelt de installer die.
- Zet op een gekoppeld cluster filterregels en proxyconfiguratie terug op de node die de regels beheert; de andere node ontvangt ze. Accounts, huisstijl, meldingen en koppelingen zet je op elke node terug. [Accounts van node A](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken) staan alleen in de back-up van A.

Wil je een server vervangen? Installeer ProxyPermit op de nieuwe server, log in met het
account dat de installer maakt en zet de volledige back-up terug. Stel daarna de getoonde
serverinstellingen in en test het inloggen en het proxyverkeer. Downloads en herstel staan
in het auditlog als `backup_created` en `backup_restored`.

### Automatisch back-ups maken

Onder **Instellingen → Back-up en updates → Automatische back-up** laat een systeembeheerder ProxyPermit elke
dag of elke week een versleutelde back-up met alle onderdelen maken. Je kiest de tijd, in de
tijdzone van de server, en hoeveel back-ups op de server blijven staan.

1. Kies **Instellen** en daarna het moment en het aantal.
2. Voer een wachtwoordzin in en bewaar die in een wachtwoordbeheerder. Je hebt hem nodig om een back-up terug te zetten en niemand kan hem herstellen: ProxyPermit bewaart een sleutel die ervan is gemaakt, niet de wachtwoordzin zelf.
3. Kies waar een kopie naartoe gaat. Een back-up op dezelfde server helpt niet als je die server kwijtraakt.
4. Sla op en kies **Nu een back-up maken**. De console toont of het bestand is gemaakt en verzonden.
5. Download een bestand onder **Back-ups op deze server** en open het met **Back-up terugzetten**. Je ziet de verschillen zonder iets te wijzigen.

| Kopie naar | Wat je nodig hebt |
| --- | --- |
| SFTP | Een account op een server met SSH en een bestaande map. Zet de publieke sleutel die de console toont in `~/.ssh/authorized_keys` van dat account. Kies **Server controleren** en vergelijk de vingerafdruk met die op de server zelf: naar een server met een andere sleutel verstuurt ProxyPermit niets. |
| WebDAV, zoals Nextcloud | Het `https://`-adres van een bestaande map, een gebruikersnaam en een app-wachtwoord. Deze server moet het certificaat vertrouwen. |

- Gebruik een account dat alleen voor back-ups is en alleen bij die ene map kan. Bij SFTP laat je met `restrict` en `command="internal-sftp"` vóór de sleutel in `authorized_keys` alleen bestandsoverdracht toe.
- ProxyPermit verwijdert nooit bestanden op het andere systeem. Bepaal daar hoelang ze blijven staan.
- Kan een kopie niet worden verzonden, dan probeert ProxyPermit het elk uur opnieuw en maakt het de volgende back-up gewoon op tijd. Je hoort het via de [meldingen](#meldingen-ontvangen).
- Een nieuwe wachtwoordzin geldt voor nieuwe bestanden. Bewaar de oude zolang je de oudere bestanden bewaart.
- Heb je twee servers, stel dit dan op elke node in. De naam van de node staat in de bestandsnaam.
- Deze instellingen staan niet in een back-up. Voer ze op een nieuwe server opnieuw in.

In het auditlog staan `automatic_backup_changed`, `automatic_backup_created`,
`automatic_backup_sent` en `automatic_backup_downloaded`.

### De bestanden van de server back-uppen

Neem deze mappen op in de gewone back-up van de server:

| Map | Inhoud |
| --- | --- |
| `/etc/proxypermit` | Instellingen, sleutels en certificaten |
| `/var/lib/proxypermit` | Accounts, huisstijl en de keuzes uit de console |
| `/etc/tinyproxy` | Proxyconfiguratie, filterregels en hun geschiedenis |
| `/etc/keepalived` | Het gedeelde adres, alleen bij twee servers |

In `/etc/proxypermit/.env` kan een ander pad staan. Deze bestanden bevatten
wachtwoordhashes, 2FA-sleutels en andere sleutels; beperk dus wie de back-up kan lezen.
Bewaar een kopie op een ander systeem en probeer het terugzetten een keer uit.

De installer maakt ook vóór elke upgrade een back-up en toont de naam. Daarmee kun je
[terug naar de vorige versie](installatie.md#terugzetten-vanuit-een-back-up).

## Updates

De console meldt wanneer er een nieuwe versie is en kan die voor je installeren.

### Updatemelding

Eén keer per dag kijkt de console of er een nieuwe versie is. Systeembeheerders zien dan een melding in de zijbalk en onder
**Instellingen → Back-up en updates → Updates**, waar je ook meteen kunt controleren. Er wordt niets vanzelf geïnstalleerd.

Alleen het versienummer wordt meegestuurd. Mislukt een controle, dan probeert de console het na een uur opnieuw. Een stabiele
installatie hoort alleen over stabiele releases en kan een testversie (met `-dev` in het nummer) niet vanuit de console
installeren. Een testversie hoort ook over nieuwere testversies, en over de stabiele release zodra die uitkomt.

Kies **Updateserver** op de kaart Updates om de controle uit te zetten, bijvoorbeeld op
een offline netwerk, of om releases bij een andere server op te halen:

1. Kies **Een andere server** en plak het adres van de repository, zoals
   `https://git.example.org/team/proxypermit`. GitHub, Gitea en Forgejo werken.
2. Bevestig met je wachtwoord en, als 2FA aan staat, je authenticatorcode. De console
   leest eerst de releases en slaat niets op als dat mislukt.

<figure class="docs-figure docs-figure--dialog" markdown="span">
![Een andere updateserver kiezen](../assets/nl/update-server.png){ loading=lazy width="496" height="506" }
<figcaption>Het adres van de repository is genoeg; de console zoekt de releases zelf.</figcaption>
</figure>

[Bijwerken vanuit de console](#bijwerken-vanuit-de-console) gebruikt dezelfde server, maar
installeert alleen releases die zijn ondertekend met een sleutel die de geïnstalleerde
versie vertrouwt. Een kopie van de officiële releases houdt haar handtekeningen; een fork
ondertekent met een eigen sleutel. De keuze geldt voor één node en staat in het auditlog
als `update_source_changed`.

??? note "Dit in het configuratiebestand instellen"

    `UPDATE_CHECK=false` in `/etc/proxypermit/.env` zet de controle uit. `UPDATE_SOURCE` stelt een ander adres in: het HTTPS-adres
    van de laatste release in het formaat van GitHub, Gitea of Forgejo, zoals
    `https://git.example.org/api/v1/repos/team/proxypermit/releases/latest`. Herstart `proxypermit` na een wijziging. Een keuze in de
    console gaat voor.

### Bijwerken vanuit de console

Een systeembeheerder kan een release installeren die de maker heeft ondertekend:

1. Open **Instellingen → Back-up en updates → Updates** en lees de release notes.
2. Kies **Downloaden en controleren**. De node downloadt het archief, controleert
   de handtekening met de sleutels van de geïnstalleerde versie en toont het plan
   van de installer. Er wordt nog niets geïnstalleerd.
3. Kies binnen 30 minuten **Bekijken en installeren** en bevestig met je
   wachtwoord en, als 2FA aan staat, je authenticatorcode.
4. Wacht enkele minuten. De console herstart en de pagina gaat vanzelf verder.
   Ook de proxy kan kort herstarten. Kies daarna **Pagina herladen**.

De console voert de gewone installer uit, met dezelfde tests, back-up en
automatisch herstel als de installatie mislukt. De naam van de back-up staat in
het systeemlog, om later te kunnen [terugdraaien](noodprocedures.md). Het
auditlogboek legt vast wie welke versie controleerde en installeerde, en hoe dat
afliep.

Dit werkt niet als:

- de release geen handtekening heeft of niet nieuwer is dan de geïnstalleerde versie;
- de node bij een beveiligd cluster hoort; gebruik het
  [onderhoud per node](beveiligde-ha.md#onderhoud);
- de console via gewone HTTP is geopend, behalve via een lokale SSH-tunnel;
- de geïnstalleerde versie 1.4.3 of ouder is, of geen sleutel bevat. Werk dan
  eerst één keer bij met de installer.

Werk bij een onbeveiligd HA-paar elke node bij vanuit zijn eigen console.

**Is dit veilig?** De console zelf heeft geen rootrechten. Ze kan alleen één vaste taak starten, die de beheerder, de versie en de
handtekening opnieuw controleert. Wie de download of de releasepagina wijzigt, krijgt daardoor niets geïnstalleerd. Je vertrouwt wel op de
maker: een release die met die sleutel is ondertekend, draait met rootrechten.

### Onderhoud aan een beveiligd cluster

Gebruikt je cluster [beveiligde HA](beveiligde-ha.md)? Gebruik dan [de onderhoudsstappen op die pagina](beveiligde-ha.md#onderhoud) voor
updates, om terug te gaan naar een oudere versie en na een onderbroken upgrade.

## Anti-lockoutprofiel

Het anti-lockoutprofiel zorgt dat je jezelf niet kunt buitensluiten. Het bevat de netwerken
van waaruit je de server beheert en de poorten voor SSH en de console. Wijzigingen in de
console, of regels die van de andere node komen, kunnen die toegang niet weghalen.

De installer vraagt om deze gegevens. Wil je ze later instellen of uitbreiden, gebruik dan
de adressen en poorten die de server zelf ziet: bij een reverse proxy de poort daarvan, en
bij adresvertaling (NAT) het vertaalde adres. Houd intussen een tweede sessie open.

```sh
sudo bash install.sh --upgrade --install-dir /opt/proxypermit \
  --management-cidr 192.0.2.8/32 --management-ssh-port 22 \
  --management-web-port 443 --plan
```

Controleer het plan en herhaal de opdracht met `--apply`. Je kunt de opties voor netwerken
en poorten vaker opgeven. Gebruik nooit `0.0.0.0/0` of `::/0`: dan staat het beheer voor
iedereen open.

Dit doet de installer ermee:

- Hij bewaart het profiel in `/etc/proxypermit/access-safety.json`. De console kan dit
  bestand lezen, maar niet wijzigen.
- Hij zet firewallregels met de naam `ProxyPermit SAFETY IN - ...` vóór je andere UFW-regels.
  Hij schakelt UFW niet in en wijzigt het standaardbeleid niet.
- Hij houdt een `Allow`-regel voor je beheernetwerken bovenaan de toegangsregels van
  Tinyproxy, omdat [Tinyproxy de eerste passende regel gebruikt](https://github.com/tinyproxy/tinyproxy/blob/master/src/acl.c).
  Deze regel hoort bij de node en gaat niet mee naar de andere.

Nieuwe opties voegen netwerken en poorten toe; ze halen er nooit een weg. Wil je een oude
verwijderen, wijzig dan op de server het profiel, de `Allow`-regel en de UFW-regels samen, en
test een tweede sessie voordat je de eerste sluit. Een beheerder met roottoegang kan het
profiel altijd omzeilen.

### Waarom meerdere nodes hetzelfde adres kunnen tonen

Het profiel bevat de adressen **van waaruit** je beheert, niet het adres van de node. Achter
een gedeelde router of reverse proxy ziet elke node hetzelfde bronadres. Dezelfde waarde op
meerdere nodes is dan normaal. Beperk de toegang in dat geval ook op die router of proxy.

## Een storing onderzoeken

Begin in de console bij **Live logs**: filter op bron en niveau, of kies **Zoek op server** om
ook oudere regels te doorzoeken. [Logging](logging.md) legt uit hoe je zoekt en hoelang regels
bewaard blijven. Bij [Problemen oplossen](problemen-oplossen.md) staan veelvoorkomende
problemen voor elke gebruiker.

Op de server tonen deze opdrachten de diensten en hun meldingen:

```bash
sudo systemctl status proxypermit.service tinyproxy.service --no-pager
sudo journalctl --namespace=proxypermit -u proxypermit.service -n 100 --no-pager
sudo journalctl --namespace=proxypermit-traffic -u tinyproxy.service -n 100 --no-pager
# Bij twee servers
sudo systemctl status keepalived.service --no-pager
ip -br -4 address
sudo journalctl --namespace=proxypermit -u keepalived.service -n 100 --no-pager
```

| Probleem | Controleer |
| --- | --- |
| Inloggen is tijdelijk geblokkeerd | Wacht tot de blokkade voorbij is. De grenzen stel je in onder **Instellingen → Gebruikers en inloggen → Inlogbeveiliging**. |
| De console is niet bereikbaar | De dienst `proxypermit.service`, de poort en de SSH-tunnel of reverse proxy. |
| De proxy antwoordt onverwacht met `HTTP 403` | De toegestane clientnetwerken, de filtermodus, de regel zelf en of de wijziging actief is. |
| Het gedeelde adres verhuist niet | Welke node het heeft (`ip -br -4 address`), de meldingen van Keepalived en of de nodes elkaar bereiken. |
| De nodes hebben verschillende regels | **Instellingen → Hoge beschikbaarheid → Beleid synchroniseren** op beide nodes. |
| De console meldt dat quorum en fencing niet zijn ingesteld | Normaal bij gewone HA; zie [wat die wel en niet voorkomt](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname). |

## Als de console geen verbinding heeft

Elke geopende pagina controleert of de console nog bereikbaar is. Zo niet, dan toont een
melding of je browser offline is of de console niet antwoordt. De pagina probeert het elke vijf
seconden opnieuw.

- Wat je hebt ingevuld, blijft op de pagina staan. Houd het tabblad dus open.
- Opslaan of een andere pagina openen kan pas als de verbinding terug is.
- Er wordt niets vanzelf herhaald. Viel de verbinding weg tijdens het opslaan? Controleer dan
  eerst of de wijziging is doorgevoerd.

De melding gaat over de console. De proxy kan intussen gewoon doorwerken.

## Wat ProxyPermit nog niet doet

- **Gewone HA sluit twee actieve nodes niet uit.** Zie
  [de bescherming bij overname](hoge-beschikbaarheid.md#begrijp-de-bescherming-bij-overname).

In het [verificatierapport](verification.md) staat op welke systemen ProxyPermit is getest.
