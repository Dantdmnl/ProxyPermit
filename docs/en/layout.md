# Project layout

[Nederlands](../nl/layout.md) · [Documentation](README.md)

| Path | Contents |
| --- | --- |
| `app/core/` | File locks, validation, accounts, filters, and configuration |
| `app/web/` | Flask pages and API routes |
| `app/runtime/` | Gunicorn and Granian launcher |
| `app/i18n/catalogs/` | Dutch and English text for templates, API messages, and browser code |
| `app/templates/`, `app/static/` | Pages, CSS, JavaScript, and assets |
| `deploy/` | systemd units, Nginx examples, log rotation, and Gunicorn configuration |
| `scripts/deploy/`, `scripts/tools/` | Installer and administration tools |
| `scripts/dev/` | Demo, test runners and the test lab |
| `scripts/docs/` | Builds the documentation website |
| `scripts/check.py`, `scripts/release.py` | Local and CI checks, versioning, and release preparation |
| `requirements/` | Runtime, Granian, development and documentation dependencies |
| `tests/` | Python, JavaScript, Playwright, and fixtures |
| `docs/nl/`, `docs/en/` | Dutch and English documentation |
| `legacy/` | Synchronization and recovery tools for existing HA deployments |

Run commands from the repository root. [Maintain the project](maintenance.md) explains how to prepare your computer and which tests to run.

## Try the console without a server

The demo runs the console on Windows, Linux or macOS. It needs Python 3.10 or later, but no Tinyproxy, systemd or root rights:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements/base.txt
.venv/bin/python scripts/dev/demo.py
```

On Windows, in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\base.txt
powershell -ExecutionPolicy Bypass -File .\scripts\dev\run-demo-windows.ps1
```

Open the address that it shows and sign in with the user name and password next to it. You are then a system administrator with a few example
rules. Stop the demo with Ctrl+C.

| Good to know | |
| --- | --- |
| Your changes | They stay in `.demo/console`. `--reset` starts again with the example, or `-Reset` in PowerShell. |
| The password | A new one after every start. |
| Another port | `--port 8090`, or `-Port 8090`. |
| On a phone in the same network | `--host 0.0.0.0`, or `-HostAddress 0.0.0.0`. Open the IP address of your computer on the phone and allow Python in the firewall of your computer. Use this only on a network that you trust: the demo has no HTTPS. |
| What does not work | Everything that needs a server: publishing to Tinyproxy, system logs, HTTPS, updates and two servers. Messages, automatic backups and filter lists are saved, but no timer runs them. |

The demo refuses to start on a computer where ProxyPermit is installed.

## Start the web application yourself

For a direct application import, set `FLASK_SECRET_KEY`, `WHITELIST_PATH`, `AUDIT_LOG_PATH`, and `SESSION_STATE_FILE`.
`TINYPROXY_CONFIG_PATH` selects the configuration file. `DEPLOYMENT_MODE=standalone` disables peer status and sync APIs. Existing installations
with both node addresses retain HA behavior if the mode is omitted. `scripts/dev/demo.py` has a complete example.

The console uses the browser language initially, with Dutch as the fallback. The **NL / EN** choice is stored in a cookie for one year.
Descriptions that people enter, raw configuration and original log contents stay in their original language.
