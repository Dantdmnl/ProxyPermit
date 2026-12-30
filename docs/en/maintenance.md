# Maintain the project

[Nederlands](../nl/onderhoud.md) · [Documentation](README.md)

**For:** the person who keeps ProxyPermit itself up to date: fixes, dependencies, tests and releases. To maintain a server that
runs ProxyPermit, read the [administrator guide](administration.md).

| What do you want to do? | Go to |
| --- | --- |
| Know what needs attention, and when | [Regular work](#regular-work) |
| Prepare your computer | [Set up your computer](#set-up-your-computer) |
| Fix or change something | [Make a change](#make-a-change) |
| Choose the right tests | [Which tests do I run?](#which-tests-do-i-run) |
| Make the screenshots again | [Screenshots](#make-the-screenshots-again) |
| Understand a red check on GitHub | [When a check fails](#when-a-check-fails) |
| Handle a security problem | [Security reports](#security-reports) |
| Publish a version | [Prepare and publish a release](releases.md) |

## Regular work

| When | What | How |
| --- | --- | --- |
| Every week | Updates that Dependabot proposes | Read the release notes of the package, wait for green checks, and merge. See [Dependencies](#dependencies). |
| Every week | New issues and [security reports](#security-reports) | Ask for the [information for a support request](troubleshooting.md#what-to-include-in-a-support-request). |
| At once | A warning under **Security → Dependabot alerts** | Update the package and publish a patch release if installations contain it. Packages in `requirements/docs.txt` and `scripts/docs` are used only to build the website. |
| Every three months | A new version of Debian, Ubuntu, Python or Tinyproxy | See [New versions of other software](#new-versions-of-other-software). |
| Every three months | Your own access | Check that you can still use the [release key](#keys-and-access) and its backup. |

Nothing in the project expires by itself: installations keep working when no new version appears. They do miss security fixes.

## Set up your computer

You need Git, Python 3.11 or later, Node.js 24 or later and the [GitHub CLI](https://cli.github.com/). On Windows, also install
[WSL](https://learn.microsoft.com/windows/wsl/install) with Ubuntu for the tests that need Linux.

```bash
git clone https://github.com/Dantdmnl/ProxyPermit.git
cd ProxyPermit
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate`, or on Windows with `.venv\Scripts\Activate.ps1`. Then install the
tools and run the checks once:

```bash
python -m pip install -r requirements/dev.txt
python scripts/dev/browser.py --install
python scripts/check.py
```

To see the console without a server, [start the demo](layout.md#try-the-console-without-a-server).

## Make a change

1. Create a branch from the latest `main`.
2. Make the change, with a test that fails without it. [Project layout](layout.md) shows where everything is, and
   [AGENTS.md](https://github.com/Dantdmnl/ProxyPermit/blob/main/AGENTS.md) lists the working agreements.
3. Does it change what people see or do? Update `docs/en` and `docs/nl`, both catalogs in `app/i18n/catalogs`, and add a line
   under **Unreleased** in `CHANGELOG.md`.
4. Run the [tests that belong to it](#which-tests-do-i-run) and `python scripts/check.py`.
5. Push the branch, open a pull request and wait until every check is green. **Publish GitHub Release** and the publication of
   the website are skipped on a pull request; that is normal.
6. Merge it, and check that **ProxyPermit CI** also succeeds on `main`.

`main` always has a version such as `1.5.1-dev.1`. That number is not published by itself. Only a [tag](releases.md) publishes a version.

## Which tests do I run?

`python scripts/check.py` runs the version check, code quality, types, unit tests, JavaScript, translations and a real web server.
Use `--only python` for one part. A single test file is faster:

```bash
python -m unittest tests.python.test_filter_lists
```

| You changed | Also run |
| --- | --- |
| A page, its style or JavaScript | `python scripts/dev/browser.py`, or only the part that you changed, such as `browser.py lists touch` |
| The installer, a systemd unit or file permissions | `bash scripts/dev/container_lab.sh debian:13` on Linux or WSL with Docker |
| Publishing or restoring rules | `python scripts/dev/check_policy_faults.py --help` lists tests for crashes, a full disk and simultaneous changes |
| Two servers | [Two HA nodes](vm-lab.md#two-ha-nodes) in the test lab |
| Protected HA | A lab with two nodes, a witness and fencing. Switch a node off for real; a green status proves nothing |
| The guides | `python scripts/docs/site.py build`; see [Documentation website](documentation-site.md) |

The browser tests have twelve parts, which `browser.py --help` lists. They run at the same time. The report of each part is in `.browser/logs`.
`--jobs 2` helps when a slower computer gives time-outs.

On Windows, tests that need Linux are skipped. GitHub runs everything on Linux and Windows, and installs ProxyPermit on every supported
system.

## Make the screenshots again

Do this before a stable release, and after a visible change:

```bash
python scripts/dev/browser.py --screenshots
```

This replaces the images in `docs/assets` with example data, in both languages, and corrects their sizes in the guides. Look at every
changed image before you commit it. The version in the images has no `-dev`, because the guides are about the release.

## Dependencies

Dependabot proposes new versions of the Python packages, the GitHub Actions and the packages that build the website. A few versions are
elsewhere, so change them by hand:

| What | Where |
| --- | --- |
| Playwright and axe-core | `.github/workflows/ci.yml`. `browser.py --install` uses the same versions |
| actionlint and pip-audit | `.github/workflows/ci.yml`. Keep pip-audit equal to `requirements/dev.txt` |
| Python and Node.js for the checks | `.github/workflows/ci.yml` and `docs.yml` |
| The fencing agent for Proxmox | `deploy/fence-agents`, with its [source and checksums](https://github.com/Dantdmnl/ProxyPermit/blob/main/deploy/fence-agents/README.md) |

Installations receive a new package only with a new release of ProxyPermit. `requirements/base.txt` and `granian.txt` contain what they install.

## New versions of other software

- **Debian or Ubuntu:** add the version to the `systems` job in `.github/workflows/ci.yml`. If it passes, add it to the
  [requirements](requirements.md) and test the two-server setup in the lab.
- **Python:** add the version to the `unit` job. The oldest supported version follows the oldest supported system.
- **Tinyproxy:** ProxyPermit restarts it after a rule change, because reloading can make versions 1.11.1 to 1.11.3 crash. Test a version
  that solves this with `python scripts/dev/check_reload.py --help` on Linux before you change that.

## When a check fails

Open the check, and read the first error instead of the last one. Does the same test fail on your own computer? Then it is the change.
These causes are outside the project:

| What you see | What to do |
| --- | --- |
| `Couldn't retrieve`, a failed `apt-get` or a time-out while downloading | Choose **Re-run failed jobs**. The builds already try again a few times. |
| Every job waits and none starts | Look at [GitHub Status](https://www.githubstatus.com/). It starts by itself when GitHub has capacity again. |
| **Dependency vulnerabilities** fails on an unchanged branch | A new vulnerability was published. Update that package first, in a separate pull request. |
| One browser part fails now and then | Run that part again on your computer. If it passes there ten times, look for something in the test that waits too short. |

Do not switch a check off to publish a version. A release contains only what passed all of them.

## Security reports

Reports arrive under **Security → Advisories** on GitHub. They are private until you publish them.

1. Confirm the report, and try it on a test installation. Ask questions in the advisory, not in a public issue.
2. Make the fix in a private fork that GitHub offers in the advisory, so that the change does not reveal the problem.
   GitHub runs no checks there, so run them on your own computer.
3. Publish a [patch release](releases.md) and sign it. Consoles offer it within a day.
4. Publish the advisory at the same time, with the versions that have the problem and what administrators must do.

Only the latest stable version gets fixes. The [security policy](https://github.com/Dantdmnl/ProxyPermit/security/policy) promises no
response time; if you need longer, say so in the advisory.

## Keys and access

| What | Why it matters |
| --- | --- |
| The private release key and its passphrase | Consoles install only what this key signed. Keep an offline backup. [Replace or revoke the key](releases.md#replace-or-revoke-the-key) if you lose it. |
| The GitHub account that owns the repository | It can change the code and the downloads, but cannot sign. Use 2FA and keep the recovery codes. |
| Access to your test lab | Keep addresses, passwords and tokens outside the repository. |

The repository contains no secrets, and GitHub does not need any to publish: a workflow gets a temporary token for that.

## Choices to keep in mind

| Choice | Reason |
| --- | --- |
| Published tags and files never change | Installations and checksums rely on them. Give changed code a new version. |
| Protected HA is experimental | It has not been tested on real VMware or physical servers, or by others. |
| `VIP_SURVIVOR_RECOVERY` is off by default | An administrator must decide whether a node that is left alone may continue by itself. |
| A new installation uses `LogLevel Warning` | Visited websites are personal data. |
| New functions that contact another system are off | After the installation, the console contacts only the update server until you turn something on. |
| Tinyproxy is the only engine | See [Why Tinyproxy](architecture.md#why-tinyproxy). |

**Known small problems**, without a fix so far:

- After you restore older rules or a backup, a temporary rule that had already ended works again for at most a minute.
- If the console restarts within half a second after you save a rule, Tinyproxy can miss that change. Restart Tinyproxy from the console.
- A deliberately damaged backup file can give a general error instead of a clear message. Nothing is restored.

## If you stop

Tell users before you stop: put it at the top of `README.md` and in `SECURITY.md`, and archive the repository on GitHub. Everyone can still
download the releases. Someone who continues the project needs their own release key; installations trust it after one upgrade with the
installer.
