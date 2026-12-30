# Projectstructuur

[English](../en/layout.md) · [Documentatie](README.md)

| Pad | Inhoud |
| --- | --- |
| `app/core/` | Bestandsvergrendeling, validatie, accounts, filters en configuratie |
| `app/web/` | Flask-pagina's en API-routes |
| `app/runtime/` | Start Gunicorn of Granian |
| `app/i18n/catalogs/` | Nederlandse en Engelse teksten voor pagina's, API-meldingen en browsercode |
| `app/templates/`, `app/static/` | Pagina's, CSS, JavaScript en afbeeldingen |
| `deploy/` | systemd-units, Nginx-voorbeelden, logrotatie en Gunicorn-configuratie |
| `scripts/deploy/`, `scripts/tools/` | Installer en beheerhulpmiddelen |
| `scripts/dev/` | Demo, testprogramma's en het testlab |
| `scripts/docs/` | Bouwt de documentatiewebsite |
| `scripts/check.py`, `scripts/release.py` | Controles voor lokaal en CI, versiebeheer en releasevoorbereiding |
| `requirements/` | Pakketten voor gebruik, Granian, ontwikkeling en documentatie |
| `tests/` | Python, JavaScript, Playwright en testgegevens |
| `docs/nl/`, `docs/en/` | Nederlandse en Engelse documentatie |
| `legacy/` | Synchronisatie en herstelhulpmiddelen voor bestaande HA-installaties |

Voer opdrachten uit vanuit de hoofdmap van de repository. In [Het project onderhouden](onderhoud.md) staat hoe je je computer inricht en welke
tests je uitvoert.

## De console proberen zonder server

De demo draait de console op Windows, Linux of macOS. Je hebt Python 3.10 of hoger nodig, maar geen Tinyproxy, systemd of rootrechten:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements/base.txt
.venv/bin/python scripts/dev/demo.py
```

Op Windows, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\base.txt
powershell -ExecutionPolicy Bypass -File .\scripts\dev\run-demo-windows.ps1
```

Open het adres dat verschijnt en log in met de gebruikersnaam en het wachtwoord die erbij staan. Je bent dan systeembeheerder, met een paar
voorbeeldregels. Stop de demo met Ctrl+C.

| Goed om te weten | |
| --- | --- |
| Je wijzigingen | Ze blijven bewaard in `.demo/console`. Met `--reset`, of `-Reset` in PowerShell, begin je opnieuw met het voorbeeld. |
| Het wachtwoord | Na elke start een nieuw wachtwoord. |
| Een andere poort | `--port 8090`, of `-Port 8090`. |
| Op een telefoon in hetzelfde netwerk | `--host 0.0.0.0`, of `-HostAddress 0.0.0.0`. Open op de telefoon het IP-adres van je computer en sta Python toe in de firewall van je computer. Doe dit alleen op een netwerk dat je vertrouwt: de demo heeft geen HTTPS. |
| Wat niet werkt | Alles waar een server voor nodig is: publiceren naar Tinyproxy, systeemlogs, HTTPS, updates en twee servers. Meldingen, automatische back-ups en filterlijsten worden bewaard, maar er draait geen timer die ze uitvoert. |

De demo weigert te starten op een computer waarop ProxyPermit is geïnstalleerd.

## De webapplicatie zelf starten

Voor een rechtstreekse import van de webapplicatie stel je `FLASK_SECRET_KEY`, `WHITELIST_PATH`, `AUDIT_LOG_PATH` en `SESSION_STATE_FILE` in.
`TINYPROXY_CONFIG_PATH` kiest het configuratiebestand. Met `DEPLOYMENT_MODE=standalone` staan de status van de andere node en de
synchronisatie-API's uit. Zonder die instelling blijven bestaande installaties met twee node-adressen in HA-modus werken. In
`scripts/dev/demo.py` staat een volledig voorbeeld.

De console gebruikt eerst de taal van de browser, met Nederlands als standaard. De keuze via **NL / EN** staat één jaar in een cookie.
Beschrijvingen die mensen invoeren, de configuratie en originele logberichten houden hun eigen taal.
