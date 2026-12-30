# Het project onderhouden

[English](../en/maintenance.md) · [Documentatie](README.md)

**Voor:** degene die ProxyPermit zelf bijhoudt: correcties, pakketten, tests en releases. Onderhoud je een server waarop
ProxyPermit draait, lees dan de [beheerdershandleiding](beheer.md).

| Wat wil je doen? | Ga naar |
| --- | --- |
| Weten wat wanneer aandacht nodig heeft | [Vast onderhoud](#vast-onderhoud) |
| Je computer klaarmaken | [Je computer inrichten](#je-computer-inrichten) |
| Iets herstellen of wijzigen | [Een wijziging maken](#een-wijziging-maken) |
| De juiste tests kiezen | [Welke tests voer ik uit?](#welke-tests-voer-ik-uit) |
| De schermafbeeldingen opnieuw maken | [Schermafbeeldingen](#de-schermafbeeldingen-opnieuw-maken) |
| Een rode controle op GitHub begrijpen | [Als een controle mislukt](#als-een-controle-mislukt) |
| Een beveiligingsprobleem afhandelen | [Beveiligingsmeldingen](#beveiligingsmeldingen) |
| Een versie uitbrengen | [Een release voorbereiden en publiceren](releases.md) |

## Vast onderhoud

| Wanneer | Wat | Hoe |
| --- | --- | --- |
| Elke week | Updates die Dependabot voorstelt | Lees wat er in het pakket verandert, wacht op groene controles en voeg de update samen. Zie [Pakketten](#pakketten). |
| Elke week | Nieuwe issues en [beveiligingsmeldingen](#beveiligingsmeldingen) | Vraag om de [gegevens voor een hulpvraag](problemen-oplossen.md#wat-vermeld-je-in-een-hulpvraag). |
| Direct | Een waarschuwing onder **Security → Dependabot alerts** | Werk het pakket bij, en breng een patchrelease uit als het op installaties staat. Pakketten uit `requirements/docs.txt` en `scripts/docs` zijn alleen nodig om de website te bouwen. |
| Elke drie maanden | Een nieuwe versie van Debian, Ubuntu, Python of Tinyproxy | Zie [Nieuwe versies van andere software](#nieuwe-versies-van-andere-software). |
| Elke drie maanden | Je eigen toegang | Controleer of je de [releasesleutel](#sleutels-en-toegang) en de back-up ervan nog kunt gebruiken. |

Niets in het project verloopt vanzelf: installaties blijven werken als er geen nieuwe versie komt. Ze missen dan wel
beveiligingsoplossingen.

## Je computer inrichten

Je hebt Git, Python 3.11 of hoger, Node.js 24 of hoger en de [GitHub CLI](https://cli.github.com/) nodig. Installeer op Windows ook
[WSL](https://learn.microsoft.com/windows/wsl/install) met Ubuntu, voor de tests die Linux nodig hebben.

```bash
git clone https://github.com/Dantdmnl/ProxyPermit.git
cd ProxyPermit
python -m venv .venv
```

Activeer de omgeving met `source .venv/bin/activate`, of op Windows met `.venv\Scripts\Activate.ps1`. Installeer daarna de
hulpmiddelen en voer de controles één keer uit:

```bash
python -m pip install -r requirements/dev.txt
python scripts/dev/browser.py --install
python scripts/check.py
```

Wil je de console zien zonder server? [Start de demo](layout.md#de-console-proberen-zonder-server).

## Een wijziging maken

1. Maak een branch vanaf de nieuwste `main`.
2. Maak de wijziging, met een test die zonder die wijziging mislukt. [Projectstructuur](layout.md) laat zien waar alles staat, en
   [AGENTS.md](https://github.com/Dantdmnl/ProxyPermit/blob/main/AGENTS.md) bevat de werkafspraken.
3. Verandert er iets aan wat mensen zien of doen? Werk dan `docs/en` en `docs/nl` bij, en beide catalogi in `app/i18n/catalogs`. Zet een
   regel onder **Unreleased** in `CHANGELOG.md`.
4. Voer de [tests uit die erbij horen](#welke-tests-voer-ik-uit), en `python scripts/check.py`.
5. Push de branch, open een pull request en wacht tot elke controle groen is. **Publish GitHub Release** en het publiceren van de
   website worden bij een pull request overgeslagen; dat is normaal.
6. Voeg hem samen, en controleer of **ProxyPermit CI** ook op `main` slaagt.

`main` heeft altijd een versie zoals `1.5.1-dev.1`. Dat nummer wordt niet vanzelf gepubliceerd. Alleen een [tag](releases.md) brengt een versie uit.

## Welke tests voer ik uit?

`python scripts/check.py` controleert de versie, de code, de types, de vertalingen en JavaScript, en voert de unittests en een test met een echte
webserver uit. Met `--only python` kies je één onderdeel. Eén testbestand gaat sneller:

```bash
python -m unittest tests.python.test_filter_lists
```

| Je wijzigde | Voer ook uit |
| --- | --- |
| Een pagina, de vormgeving of JavaScript | `python scripts/dev/browser.py`, of alleen het deel dat je wijzigde, zoals `browser.py lists touch` |
| De installer, een systemd-unit of bestandsrechten | `bash scripts/dev/container_lab.sh debian:13` op Linux of WSL met Docker |
| Het publiceren of herstellen van regels | `python scripts/dev/check_policy_faults.py --help` toont tests voor een crash, een volle schijf en gelijktijdige wijzigingen |
| Twee servers | [Twee HA-nodes](vm-lab.md#twee-ha-nodes) in het testlab |
| Beveiligde HA | Een lab met twee nodes, een witness en fencing. Schakel een node echt uit; een groene status bewijst niets |
| De handleidingen | `python scripts/docs/site.py build`; zie [Documentatiewebsite](documentatiewebsite.md) |

De browsertests hebben twaalf delen; `browser.py --help` noemt ze. Ze draaien tegelijk. Het verslag van elk deel staat in `.browser/logs`.
Geeft een langzamere computer time-outs, gebruik dan `--jobs 2`.

Op Windows worden tests overgeslagen die Linux nodig hebben. GitHub voert alles uit op Linux en Windows, en installeert ProxyPermit op elk
ondersteund systeem.

## De schermafbeeldingen opnieuw maken

Doe dit vóór een stabiele release en na een zichtbare wijziging:

```bash
python scripts/dev/browser.py --screenshots
```

Dit vervangt de afbeeldingen in `docs/assets` door nieuwe met voorbeeldgegevens, in beide talen, en past de afmetingen in de handleidingen aan.
Bekijk elke gewijzigde afbeelding voordat je hem commit. De versie op de afbeeldingen heeft geen `-dev`, omdat de handleidingen over de release gaan.

## Pakketten

Dependabot stelt nieuwe versies voor van de Python-pakketten, de GitHub Actions en de pakketten die de website bouwen. Een paar versies staan
ergens anders. Die wijzig je zelf:

| Wat | Waar |
| --- | --- |
| Playwright en axe-core | `.github/workflows/ci.yml`. `browser.py --install` gebruikt dezelfde versies |
| actionlint en pip-audit | `.github/workflows/ci.yml`. Houd pip-audit gelijk aan `requirements/dev.txt` |
| Python en Node.js voor de controles | `.github/workflows/ci.yml` en `docs.yml` |
| De fencingagent voor Proxmox | `deploy/fence-agents`, met de [bron en checksums](https://github.com/Dantdmnl/ProxyPermit/blob/main/deploy/fence-agents/README.md) |

Installaties krijgen een nieuw pakket alleen met een nieuwe release van ProxyPermit. In `requirements/base.txt` en `granian.txt` staat wat ze installeren.

## Nieuwe versies van andere software

- **Debian of Ubuntu:** voeg de versie toe aan de job `systems` in `.github/workflows/ci.yml`. Slaagt die, zet de versie dan bij de
  [vereisten](vereisten.md) en test de opstelling met twee servers in het lab.
- **Python:** voeg de versie toe aan de job `unit`. De oudste ondersteunde versie volgt het oudste ondersteunde systeem.
- **Tinyproxy:** ProxyPermit herstart Tinyproxy na een regelwijziging, omdat versies 1.11.1 tot en met 1.11.3 kunnen crashen bij opnieuw laden.
  Test een versie die dit oplost op Linux met `python scripts/dev/check_reload.py --help` voordat je dat verandert.

## Als een controle mislukt

Open de controle en lees de eerste fout, niet de laatste. Mislukt dezelfde test op je eigen computer? Dan ligt het aan de wijziging.
Deze oorzaken liggen buiten het project:

| Wat je ziet | Wat je doet |
| --- | --- |
| `Couldn't retrieve`, een mislukte `apt-get` of een time-out bij het downloaden | Kies **Re-run failed jobs**. De controles proberen het zelf al een paar keer opnieuw. |
| Alle jobs wachten en er begint niets | Kijk op [GitHub Status](https://www.githubstatus.com/). Het begint vanzelf als GitHub weer ruimte heeft. |
| **Dependency vulnerabilities** mislukt op een branch zonder wijzigingen | Er is een nieuwe kwetsbaarheid gepubliceerd. Werk eerst dat pakket bij, in een apart pull request. |
| Eén browserdeel mislukt af en toe | Voer dat deel op je eigen computer nog eens uit. Slaagt het daar tien keer, zoek dan in de test naar iets dat te kort wacht. |

Zet geen controle uit om een versie te kunnen uitbrengen. Een release bevat alleen wat ze allemaal heeft doorstaan.

## Beveiligingsmeldingen

Meldingen komen binnen onder **Security → Advisories** op GitHub. Ze zijn vertrouwelijk totdat je ze publiceert.

1. Bevestig de melding en probeer het probleem na te doen op een testinstallatie. Stel vragen in de melding zelf, niet in een openbaar issue.
2. Maak de oplossing in de tijdelijke privéfork die GitHub in de melding aanbiedt, zodat de wijziging het probleem niet verraadt.
   GitHub voert daar geen controles uit. Doe dat dus op je eigen computer.
3. Breng een [patchrelease](releases.md) uit en onderteken die. Consoles bieden hem binnen een dag aan.
4. Publiceer tegelijk de melding, met de versies die het probleem hebben en wat beheerders moeten doen.

Alleen de nieuwste stabiele versie krijgt oplossingen. Het [beveiligingsbeleid](https://github.com/Dantdmnl/ProxyPermit/security/policy) belooft
geen reactietijd. Heb je langer nodig, zeg dat dan in de melding.

## Sleutels en toegang

| Wat | Waarom het belangrijk is |
| --- | --- |
| De privésleutel voor releases en de wachtwoordzin | Consoles installeren alleen wat met deze sleutel is ondertekend. Bewaar een offline back-up. Ben je hem kwijt, [vervang de sleutel of trek hem in](releases.md#de-sleutel-vervangen-of-intrekken). |
| Het GitHub-account dat eigenaar is van de repository | Hiermee kun je de code en downloads wijzigen, maar niet ondertekenen. Gebruik 2FA en bewaar de herstelcodes. |
| Toegang tot je testlab | Bewaar adressen, wachtwoorden en tokens buiten de repository. |

De repository bevat geen geheimen, en GitHub heeft er geen nodig om te publiceren: een workflow krijgt daar een tijdelijk token voor.

## Keuzes om te onthouden

| Keuze | Reden |
| --- | --- |
| Gepubliceerde tags en bestanden veranderen nooit | Installaties en checksums vertrouwen erop. Geef gewijzigde code een nieuwe versie. |
| Beveiligde HA is experimenteel | Het is niet getest op echte VMware- of fysieke servers, en niet door anderen. |
| `VIP_SURVIVOR_RECOVERY` staat standaard uit | Een beheerder moet zelf beslissen of een node die alleen overblijft vanzelf mag doorgaan. |
| Een nieuwe installatie gebruikt `LogLevel Warning` | Bezochte websites zijn persoonsgegevens. |
| Nieuwe functies die contact maken met een ander systeem staan uit | Na de installatie maakt de console alleen contact met de updateserver, totdat je iets aanzet. |
| Tinyproxy is de enige engine | Zie [Waarom Tinyproxy](architecture.md#waarom-tinyproxy). |

**Bekende kleine problemen**, nog zonder oplossing:

- Zet je oudere regels of een back-up terug, dan werkt een tijdelijke regel die al was afgelopen nog hooguit een minuut.
- Herstart de console binnen een halve seconde nadat je een regel opslaat, dan kan Tinyproxy die wijziging missen. Herstart Tinyproxy vanuit de
  console.
- Een met opzet beschadigd back-upbestand kan een algemene fout geven in plaats van een duidelijke melding. Er wordt niets teruggezet.

## Als je stopt

Vertel het gebruikers voordat je stopt: zet het boven aan `README.md` en in `SECURITY.md`, en archiveer de repository op GitHub. Iedereen kan de
releases dan nog downloaden. Wie het project voortzet, heeft een eigen releasesleutel nodig. Installaties vertrouwen die na één upgrade met de
installer.
