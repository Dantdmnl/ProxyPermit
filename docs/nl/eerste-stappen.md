# Eerste stappen

[English](../en/getting-started.md) · [Documentatie](README.md)

Log voor het eerst in en voeg je eerste regel toe. Je hebt het adres van de beheerinterface
en een account nodig; die krijg je van je systeembeheerder.

Is ProxyPermit nog niet geïnstalleerd? Begin dan bij de
[installatiehandleiding](installatie.md).

## 1. Gebruik het juiste adres

Vraag je systeembeheerder om het **adres van de beheerinterface**, je gebruikersnaam
en je eerste wachtwoord. Open dat adres in je browser. Het proxyadres, dat vaak
op `:3128` eindigt, is voor verkeer van apparaten; het is niet de beheerinterface.

Gebruik het HTTPS-adres van je organisatie of de lokale SSH-tunnel die je
beheerder heeft ingericht. Ga niet verder bij onverwachte certificaatwaarschuwingen.

## 2. Log in

Kies **NL** of **EN** en vul je gegevens in. Met het oogje controleer je het
wachtwoord. Staat tweefactorauthenticatie (2FA) aan voor je account? Vul dan de
actuele zescijferige code uit je authenticatorapp in.

2FA is optioneel. Je kunt het later instellen onder **Instellingen → Mijn account**.
Stuur wachtwoorden, QR-codes voor 2FA en koppelcodes nooit mee in een supportticket.

<figure class="docs-figure docs-figure--signin" markdown="span">
![Log in met je persoonlijke account. De taalkeuze en themaknop staan bovenaan.](../assets/nl/sign-in.png){ loading=lazy width="420" height="450" }
<figcaption>Log in met je persoonlijke account. De taalkeuze en themaknop staan bovenaan.</figcaption>
</figure>

## 3. Controleer op welke node je werkt

**Overzicht** toont of de proxy draait. Heb je één server, ga dan meteen door naar stap 4.

Heb je twee servers, dan zie je ook of je op **node A** of **node B** werkt. Regels wijzig
je op A. B ontvangt ze automatisch en toont dat de regels daar alleen-lezen zijn, ook als B
het verkeer afhandelt. Lees [Hoge beschikbaarheid](hoge-beschikbaarheid.md).

## 4. Voeg één regel toe

Hiervoor heb je de rol **Proxybeheerder** of **Systeembeheerder** nodig. Een **Monitor** kan
de regels alleen bekijken. Zie [Gebruikers en rollen](rollen.md).

Wat een regel doet, hangt af van de modus onder **Proxyconfiguratie → Allowlist of
blocklist**:

- **Allowlist:** alleen de bestemmingen in de lijst zijn toegestaan.
- **Blocklist:** de bestemmingen in de lijst zijn geblokkeerd, de rest is toegestaan.

1. Kies **Nieuwe regel** op de pagina Overzicht.
2. Laat **Domeinnaam** staan en vul een website in, bijvoorbeeld `www.example.com`.
3. Voeg een omschrijving toe, zodat anderen weten waarom de regel er is.
4. Laat **Wijzigingen na het opslaan toepassen** aangevinkt en kies **Regel opslaan**. Wacht
   op de melding dat de regel actief is. Tinyproxy herstart hiervoor; dat kan verbindingen kort onderbreken.
5. Test op een apparaat dat de proxy gebruikt: open een website die moet werken en een die
   niet mag werken.

`example.com` geldt alleen voor precies die naam en niet voor `www.example.com`. Gebruik
`*.example.com` om alle subdomeinen mee te nemen. Zie
[Hoe filterregels werken](werkinstructie.md#hoe-filterregels-werken).

Heb je twee servers? Controleer dan onder **Instellingen → Hoge beschikbaarheid →
Beleid synchroniseren** of B de wijziging heeft ontvangen. Dat kan even duren.

Iets fout gedaan? Kies **Geschiedenis** boven de regels om elke wijziging te bekijken
en [terug te draaien](werkinstructie.md#regelwijzigingen-bekijken-en-terugdraaien).

## 5. Weet wat opslaan doet

| Actie | Wat gebeurt er? |
| --- | --- |
| Tekst in een formulier aanpassen | Alleen je huidige browserweergave verandert |
| Een configuratieconcept opslaan | De server bewaart het, maar Tinyproxy gebruikt nog de actieve versie |
| Publiceren en activeren | De gecontroleerde configuratie wordt toegepast en Tinyproxy herstart |

Een regel die je zonder **Wijzigingen na het opslaan toepassen** opslaat, is bewaard maar nog niet actief.

Lees daarna de [werkinstructie](werkinstructie.md) voor importeren, filtermodi,
logs en accountinstellingen. Is het resultaat anders dan verwacht? Begin bij
[Problemen oplossen](problemen-oplossen.md) voordat je de wijziging herhaalt.
