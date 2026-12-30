# Een release voorbereiden en publiceren

[English](../en/releases.md) · [Documentatie](README.md)

**Voor:** de projectbeheerder die ProxyPermit uitbrengt. Een server installeren
of bijwerken staat bij [Installeren](installatie.md). Bestanden voorbereiden,
code pushen, een release publiceren en een server bijwerken zijn aparte acties.

In het kort, voor een stabiele release:

1. [Controleer de handleidingen en de upgrade](#1-controleer-documentatie-en-upgradegedrag), en maak de
   [schermafbeeldingen](onderhoud.md#de-schermafbeeldingen-opnieuw-maken) opnieuw.
2. [Bereid de versie voor](#2-bereid-het-versienummer-voor) en [controleer die](#3-controleer-de-kandidaat).
3. Voeg hem samen via een pull request, wacht op CI op `main` en [push de tag](#4-push-controleer-ci-en-tag-de-geteste-commit).
4. [Onderteken de release](#de-release-ondertekenen) nadat GitHub hem heeft gepubliceerd. Eerder kunnen consoles hem niet installeren.
5. [Controleer de gepubliceerde release en begin aan de volgende versie](#6-na-de-publicatie).

## 1. Controleer documentatie en upgradegedrag

Voordat je een versienummer kiest:

- Werk beide talen bij voor gewijzigde handelingen, rechten en installeropties.
- Controleer de [rollen](rollen.md): bestaande accounts zonder rol blijven
  systeembeheerder; nieuwe accounts krijgen standaard de monitorrol. Monitors
  mogen geen filterregels exporteren. Accounts blijven op hun eigen node, tenzij een
  beheerder [die van A deelt](hoge-beschikbaarheid.md#dezelfde-accounts-op-beide-nodes-gebruiken).
- Controleer [anti-lockout](beheer.md#anti-lockoutprofiel) met de echte beheerbron
  en poorten op de host. Een NAT-bronadres is niet het eigen adres van de node.
- Controleer de zelfstandige installatie en gekoppelde HA-nodes. Vergelijk de
  beleidsrevisies en test echt clientverkeer; alleen een groene status is niet genoeg.
- Lees [Verificatie](verification.md) en [Vervolgwerk](vervolgwerk.md).
  Beschrijf een geplande functie niet als onderdeel van de release.
- Controleer de back-up- en herstelinstructies voordat beheerders gaan bijwerken.
- Werk de versie bij onder **New in version …** in `README.md`, in de [roadmap](vervolgwerk.md) en bij
  [Een release downloaden en controleren](installatie.md#een-release-downloaden-en-controleren).

CI controleert de checksum en het volledige bestandsmanifest. Daarna draait
CI vanuit het archief de installatieplannen voor standalone HTTP, standalone
HTTPS en HA met twee nodes. Test met datzelfde archief op tijdelijke hosts
een schone installatie, een upgrade vanaf de laatste ondersteunde stabiele
versie, rollback en uninstall. Noteer de versie, het platform en de checksum
van het archief. Controleer na installatie, upgrade en rollback de aanmelding
en het actieve beleid. Test via Tinyproxy een toegestane en een geblokkeerde
bestemming. Controleer na verwijdering of SSH en de vaste beheerregels in de
firewall nog werken.

De documentatiewebsite volgt `main`, inclusief werk dat nog niet is uitgebracht.
Voor een stabiele release bepalen de bijbehorende tag en meegeleverde documentatie
welke versie je gebruikt. De website is statische documentatie, geen beheerinterface.

## 2. Bereid het versienummer voor

`VERSION` bepaalt de versie. De versievelden voor Python en de browser worden
hieruit gegenereerd. Bekijk eerst de huidige stand:

```sh
python scripts/release.py show
python scripts/release.py check
```

Beschrijf de wijzigingen onder **Unreleased** in `CHANGELOG.md`. Kies een nieuwe,
nog niet uitgebrachte versie. Hieronder is **1.2.0 alleen een voorbeeld**:

```sh
python scripts/release.py prepare 1.2.0 --dry-run
python scripts/release.py prepare 1.2.0
```

Controleer de wijzigingen. De voorbereiding past `VERSION`, de gegenereerde
bestanden en de gedateerde changelogsectie aan. Bij ongeldige notities of een
ongeldig versienummer stopt de opdracht. Datums zijn UTC. De opdracht maakt geen
commit of tag en pusht, publiceert of installeert niets. Verplaats een bestaande tag,
ook van een prerelease, niet naar nieuwe code; geef gewijzigde code een nieuwe versie.

### Prereleases voor testgebruik

Gebruik `MAJOR.MINOR.PATCH-dev.N` voor een testrelease, bijvoorbeeld:

```sh
python scripts/release.py prepare 1.4.0-dev.1 --dry-run
python scripts/release.py prepare 1.4.0-dev.1
```

Iedere genummerde prerelease moet nieuwer zijn dan de vorige versie; `.10` volgt
op `.9`. Een stabiele `1.4.0` volgt op `1.4.0-dev.N`. Geef iedere gepubliceerde
build een eigen tag en gedateerde notities. Vervang nooit de code of bestanden
van een eerdere prerelease.

Voor stabiele releases en prereleases gelden dezelfde CI-controles. Bij
`-dev.N` zet publicatie het GitHub-label **Pre-release** en blijft **Latest**
uitdrukkelijk ongewijzigd. Beschrijf de geteste functies, bekende beperkingen en
het bedoelde testgebruik in de notities. Een prerelease is geen advies om
productie-installaties bij te werken.

## 3. Controleer de kandidaat

Vanuit een virtuele Python-omgeving met `requirements/dev.txt` geïnstalleerd:

```sh
python scripts/check.py
python scripts/release.py archive
python scripts/release.py verify-archive
```

Gebruik Linux/WSL voor shellcontroles en Gunicorn. De Windows-controle gebruikt
Granian en vermeldt platformgebonden overgeslagen tests. Voer ook de [browsertests](onderhoud.md#welke-tests-voer-ik-uit) uit; die omvatten
beide talen, beide thema's en kleine schermen.

Bouw de documentatie met de vastgelegde tools uit `requirements/docs.txt` en
`python scripts/docs/site.py build`. De
[handleiding voor de documentatiewebsite](documentatiewebsite.md#lokaal-bekijken)
legt de voorbereiding uit.

Het archief heet `dist/proxypermit-VERSION.tar.gz` en krijgt een SHA-256-checksum.
Het interne manifest bevat de hashes van de bestanden. Met dezelfde
bouwomgeving, bronbestanden en uitvoerrechten krijg je bij opnieuw bouwen
dezelfde checksum. Geheimen, lokale
omgevingen, runtimegegevens en de gegenereerde website horen niet in het archief.

## 4. Push, controleer CI en tag de geteste commit

Controleer de voorbereide release en maak een commit. Push via de normale
reviewprocedure van de repository. Wacht tot **ProxyPermit CI** voor precies die
commit slaagt. Geslaagde lokale tests bewijzen niet dat de GitHub-workflow is geslaagd.

Maak de releasetag op die geteste commit. Vervang `TESTED_COMMIT_SHA` hieronder
door de echte SHA en gebruik het gekozen versienummer:

```sh
git tag -a v1.2.0 TESTED_COMMIT_SHA -m "ProxyPermit v1.2.0"
git push origin v1.2.0
```

Elke releasetag moet exact `vVERSION` heten en een gedateerde changelogsectie
hebben. De tag-build controleert beide voordat het releasearchief wordt gemaakt.

## 5. Downloads en documentatie publiceren

Na een geslaagde CI-run voor een tag roept **Publish GitHub Release**
de herbruikbare workflow **Publish release** aan. Die publiceert precies het archief
en controlebestand uit **proxypermit-source-release**, met de notities uit de
changelog van de tag. Repository, tag, commit, CI-resultaat, manifest en hashes
worden gecontroleerd. Bestaande releases worden overgeslagen; releasebestanden
worden niet stilzwijgend vervangen.

Een oudere, al geteste tag publiceren? Kies **Actions → Publish release → Run
workflow** op `main`. Vul de stabiele of ontwikkeltag en het run-ID van de geslaagde
**ProxyPermit CI**-tagrun in. Een PR- of branchrun wordt geweigerd. Zijn de
artefacten verlopen, voer CI dan opnieuw uit op dezelfde tag; verplaats de tag niet.
Alleen de publicatiejob heeft schrijfrechten voor releases. Actions-artefacten
verlopen na 14 dagen en zijn tijdelijke bouwresultaten.

### De release ondertekenen

Consoles installeren alleen releases die met je eigen sleutel zijn ondertekend.
GitHub en CI krijgen deze sleutel nooit. Maak hem één keer aan, op je eigen
computer, met een sterke wachtwoordzin:

```sh
ssh-keygen -t ed25519 -a 100 -C "ProxyPermit release" -f ~/.ssh/proxypermit-release
python scripts/release.py trust-key ~/.ssh/proxypermit-release.pub
```

`trust-key` zet alleen de publieke sleutel in `deploy/release-signers`. Controleer
en commit die wijziging. Installaties vertrouwen de sleutel vanaf de eerste
release waar hij in zit, en accepteren ondertekende releases daarna. Bewaar een
offline back-up van de privésleutel en commit, deel of upload hem nooit.

Haal na elke publicatie de tag op en onderteken de release:

```sh
git fetch --tags
python scripts/release.py sign --tag v1.2.0 --key ~/.ssh/proxypermit-release
```

Dit vergelijkt elk bestand en elk bestandsrecht in het gepubliceerde archief met
je lokale tag, ondertekent het archief, controleert de handtekening en voegt die
als `.tar.gz.sig` toe aan de release. Bij een verschil stopt het zonder te
ondertekenen. Met `--dry-run` wordt de handtekening niet gepubliceerd. Het
commando heeft de GitHub CLI en OpenSSH nodig. Laat onveranderlijke releases
(immutable releases) in GitHub uit: die accepteren achteraf geen handtekening.

### De sleutel vervangen of intrekken

Wil je de sleutel vervangen, publiceer dan één release waar beide publieke sleutels in
zitten, ondertekend met de oude. Verwijder de oude sleutel in een latere release.
Is de privésleutel kwijt of gestolen, verwijder dan de publieke sleutel en laat
beheerders één keer bijwerken met de installer: tot dan blijven installaties de
oude sleutel vertrouwen. Ook de vingerafdruk bij
[Een release downloaden en controleren](installatie.md#een-release-downloaden-en-controleren) verandert dan.

### De website publiceren

Pages staat hier los van. De workflow **Documentation** controleert
pull requests en kan `main` publiceren zodra Pages op GitHub Actions is ingesteld.
Zie [GitHub Pages inschakelen](documentatiewebsite.md#github-pages-inschakelen).
Controleer daarna navigatie, zoeken, afbeeldingen en taalverwijzingen op het
gepubliceerde projectadres.

## 6. Na de publicatie

1. [Download en controleer de release](installatie.md#een-release-downloaden-en-controleren) zoals een gebruiker dat doet.
2. Werk een testserver bij [vanuit de console](beheer.md#bijwerken-vanuit-de-console), vanaf de vorige stabiele release. Test een toegestaan en
   een geblokkeerd adres.
3. Leg het resultaat vast in het [verificatierapport](verification.md).
4. Begin aan de volgende versie: zet `VERSION` op het volgende patchnummer met `-dev.1` en voer `python scripts/release.py sync` uit. De console en
   testinstallaties laten dan zien dat ze nog niet uitgebrachte code bevatten. Dit nummer wordt niet vanzelf gepubliceerd.

**Is er iets mis met een gepubliceerde release?** Laat de tag en de bestanden zoals ze zijn. Los het probleem op en breng een nieuwe patchversie
uit. Moeten mensen de oude versie niet meer installeren, zet dat dan boven aan de releaseopmerkingen op GitHub.

## Wat CI controleert

`.github/workflows/ci.yml` controleert workflowsyntaxis, Python-code en installertypes,
versiesynchronisatie, shellsyntaxis, installatieplannen, Linux-/Windows-tests,
JavaScript en vertalingen, Playwright-scenario's, echte HTTP met Gunicorn/Granian,
bekende kwetsbaarheden in dependencies en een strikte documentatiebuild. De
releasejob wacht op al deze controles, inclusief de documentatie.

Actions zijn vastgezet op commits. Gewone CI-jobs hebben alleen leesrechten;
de releasepublicatiejob krijgt schrijfrechten voor releases. Het dekkingsrapport
staat in **proxypermit-coverage**. De aparte Pages-publicatiejob krijgt
schrijfrechten voor Pages en het identiteitstoken.
Dependabot stelt updates van Actions en Python-dependencies voor.

## Root-tests en coverage

Een afzonderlijke tijdelijke Ubuntu-container voert de volledige geïsoleerde
suite als root uit. Met `--require-root --fail-on-skip` faalt die job bij ontbrekende
rechten of overgeslagen tests. De gewone Linux-/Windows-matrix blijft gedrag
zonder root controleren. Het releasearchief wacht op beide jobs.

Coverage omvat `app`, `scripts`, `legacy` en `deploy`, inclusief namespacepackages.
De gecombineerde score voor regels en branches moet minimaal 48% blijven,
gebaseerd op de eerste bredere meting van ongeveer 49%. Dit is een ondergrens
tegen terugval, geen bewijs van voldoende testdekking. Het artefact
`proxypermit-coverage` bevat XML, JSON en ruwe meetgegevens, zodat ontbrekende
dekking van deploymenthelpers zichtbaar blijft.
