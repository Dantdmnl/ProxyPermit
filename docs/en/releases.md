# Prepare and publish a release

[Nederlands](../nl/releases.md) · [Documentation](README.md)

**For:** the maintainer publishing ProxyPermit. Installing or updating a server
is covered by [Installation](installation.md). Preparing files, pushing code,
publishing a release and deploying a server are separate actions.

In short, for a stable release:

1. [Check the guides and the upgrade](#1-check-the-documentation-and-upgrade-behavior), and make the
   [screenshots](maintenance.md#make-the-screenshots-again) again.
2. [Prepare the version](#2-prepare-the-version) and [check it](#3-validate-the-candidate).
3. Merge it through a pull request, wait for CI on `main`, and [push the tag](#4-push-check-ci-then-tag-the-tested-commit).
4. [Sign the release](#sign-the-release) after GitHub has published it. Consoles cannot install it before that.
5. [Check the published release and start the next version](#6-after-the-publication).

## 1. Check the documentation and upgrade behavior

Before choosing the release version:

- Update both languages for changed user actions, permissions and installer options.
- Check the [roles](roles.md): existing role-less accounts remain administrators;
  new accounts default to monitor. Monitors cannot export filter rules. Accounts stay on
  their own node unless an administrator [shares those of A](high-availability.md#use-the-same-accounts-on-both-nodes).
- Check [anti-lockout](administration.md#anti-lockout-profile) with the real
  management source and host-side ports. A NAT source is not the node's own address.
- Verify standalone and paired HA behavior. Compare policy revisions and test
  actual client traffic; a green status alone is insufficient.
- Review [verification](verification.md) and the [roadmap](planned-work.md).
  Do not describe a planned feature as available in the release.
- Check backup and recovery instructions before asking operators to upgrade.
- Update the version in **New in version …** in `README.md`, in the [roadmap](planned-work.md) and in
  [Download and check a release](installation.md#download-and-check-a-release).

CI verifies the checksum and complete file manifest, then runs the standalone
HTTP, standalone HTTPS and two-node HA installer plans from the release
archive. Before tagging a stable release, use that archive on disposable hosts
to test a clean install, an upgrade from the last supported stable release,
rollback and uninstall. Record the version, platform and archive checksum.
Verify sign-in and active policy after install, upgrade and rollback. Test one
allowed and one blocked destination through Tinyproxy. After uninstall, check
that SSH and pinned management firewall rules still work.

The documentation website follows `main`, including unreleased work. For a stable
release, its source tag and bundled documentation identify the matching version.
The website is static documentation, not the management console.

## 2. Prepare the version

`VERSION` is the version source; the Python/browser version files are generated
from it. Inspect the current state:

```sh
python scripts/release.py show
python scripts/release.py check
```

Write the changes under **Unreleased** in `CHANGELOG.md`. Choose a new version
that has not been released. The following uses **1.2.0 only as an example**:

```sh
python scripts/release.py prepare 1.2.0 --dry-run
python scripts/release.py prepare 1.2.0
```

Review the diff. Preparation updates `VERSION`, generated files and the dated
changelog section. It stops if the notes or version are invalid. Dates use UTC.
It does not commit, tag, push, publish or deploy anything. Published tags, including prereleases,
must not be moved to new code; give changed code a new version.

### Development prereleases

Use `MAJOR.MINOR.PATCH-dev.N` for a test release, for example:

```sh
python scripts/release.py prepare 1.4.0-dev.1 --dry-run
python scripts/release.py prepare 1.4.0-dev.1
```

Each numbered prerelease must be newer than the previous version; `.10` follows
`.9`. A stable `1.4.0` follows `1.4.0-dev.N`. Give every published build its own
tag and dated notes; never replace an earlier prerelease's code or assets.

The same CI checks apply to stable and development releases. Publication adds
GitHub's **Pre-release** flag and explicitly leaves **Latest** unchanged for
`-dev.N`. Include tested capabilities, known limitations and test-deployment
advice in the notes. A prerelease is not a recommendation to upgrade production.

## 3. Validate the candidate

From a Python virtual environment with `requirements/dev.txt` installed:

```sh
python scripts/check.py
python scripts/release.py archive
python scripts/release.py verify-archive
```

Use Linux/WSL for shell checks and Gunicorn. Windows checks use Granian and
report platform skips. Run the [browser tests](maintenance.md#which-tests-do-i-run) as well; they cover both languages, both themes and small screens.

Build the documentation with the pinned tools in `requirements/docs.txt` using
`python scripts/docs/site.py build`. The
[documentation-site guide](documentation-site.md#preview-locally) explains setup.

The archive is `dist/proxypermit-VERSION.tar.gz`, accompanied by a SHA-256
checksum. Its internal manifest lists file hashes. Rebuilding with the same
toolchain, source bytes and executable permissions yields the same checksum.
Secrets, local environments,
runtime state and the generated website must stay outside the archive.

## 4. Push, check CI, then tag the tested commit

Review and commit the prepared release. Push it through the repository's normal
review process. Wait for **ProxyPermit CI** on the exact commit to succeed.
A local test pass is not proof that the remote workflow succeeded.

Create the release tag on that tested commit. Replace `TESTED_COMMIT_SHA` below
with its actual SHA and use your chosen version:

```sh
git tag -a v1.2.0 TESTED_COMMIT_SHA -m "ProxyPermit v1.2.0"
git push origin v1.2.0
```

Every release tag must be exactly `vVERSION` and have a dated changelog section.
Tag CI verifies both before producing the release archive.

## 5. Publish the download and documentation

Once tag CI passes, **Publish GitHub Release** calls the reusable
**Publish release** workflow. It publishes the exact **proxypermit-source-release**
archive and checksum from that successful run, with notes from the tagged changelog.
It verifies repository, tag, commit, CI result, archive manifest and checksums.
Existing releases are left unchanged; release assets are never silently replaced.

To publish an older tested tag whose CI did not yet publish releases, run
**Actions → Publish release → Run workflow** on `main`. Enter the stable or development tag and
its successful **ProxyPermit CI** tag-push run ID. A PR or branch run is rejected.
Expired artifacts require a new successful CI run on that same tag; do not move it.
Only the publication job has release write permission. Actions artifacts expire
after 14 days, so they are temporary build outputs rather than permanent downloads.

### Sign the release

Consoles install only releases signed with your own key. GitHub and CI never
have this key. Create it once, on your own computer, with a strong passphrase:

```sh
ssh-keygen -t ed25519 -a 100 -C "ProxyPermit release" -f ~/.ssh/proxypermit-release
python scripts/release.py trust-key ~/.ssh/proxypermit-release.pub
```

`trust-key` adds only the public key to `deploy/release-signers`. Review and
commit that change. Installations trust the key from the first release that
contains it, and accept signed releases after that one. Keep an offline backup of
the private key and never commit, share or upload it.

After each publication, fetch the tag and sign the release:

```sh
git fetch --tags
python scripts/release.py sign --tag v1.2.0 --key ~/.ssh/proxypermit-release
```

This compares every file and permission of the published archive with your local
tag, signs the archive, checks the signature and adds it to the release as
`.tar.gz.sig`. It stops without signing when something differs. Add `--dry-run`
to leave the signature unpublished. The command needs the GitHub CLI and OpenSSH.
Leave GitHub's immutable releases off: they do not accept a signature afterwards.

### Replace or revoke the key

To replace the key, publish one release that contains both public keys and is
signed with the old one. Remove the old key in a later release. If the private
key is lost or stolen, remove its public key and tell operators to upgrade
once with the installer: installations keep trusting the old key until then. The fingerprint in
[Download and check a release](installation.md#download-and-check-a-release) changes too.

### Publish the website

Pages deployment is separate. The **Documentation** workflow validates pull
requests and can publish `main` after Pages is configured for GitHub Actions.
See [Enable GitHub Pages](documentation-site.md#enable-github-pages). Verify
navigation, search, images and language links at the deployed project URL.

## 6. After the publication

1. [Download and check the release](installation.md#download-and-check-a-release) as a user would.
2. Update a test server [from its console](administration.md#update-from-the-console), starting from the previous stable release. Test an
   allowed and a blocked address.
3. Record the result in the [verification report](verification.md).
4. Start the next version: set `VERSION` to the next patch version with `-dev.1` and run `python scripts/release.py sync`. The console and
   test installations then show that they contain unreleased code. This number is not published by itself.

**Is something wrong with a published release?** Leave its tag and files as they are. Correct the problem and publish a new patch version. If
people should not install the old one, say so at the top of its release notes on GitHub.

## What CI checks

`.github/workflows/ci.yml` checks workflow syntax, Python quality and installer
types, version consistency, shell syntax, installer plans, Linux/Windows unit
tests, JavaScript/locales, Playwright flows, real HTTP with Gunicorn/Granian,
dependency vulnerabilities and a strict documentation build. The release job
waits for all these jobs, including documentation.

Actions are pinned to commits and ordinary CI jobs use a read-only token. Coverage is
available as **proxypermit-coverage**. The release publication job receives contents write access; the separate Pages
deployment job receives Pages and identity-token write permissions. Dependabot proposes Action
and Python dependency updates.

## Root tests and coverage

A separate disposable Ubuntu container runs the full isolated suite as root.
`--require-root --fail-on-skip` makes missing privileges or skipped tests fail
that job. The ordinary Linux/Windows matrix still checks unprivileged behavior.
The release archive waits for both jobs.

Coverage includes `app`, `scripts`, `legacy` and `deploy`, including namespace
packages. The combined line/branch score must stay at least 48%, based on the
initial broader measurement of about 49%. This is a regression baseline, not a
claim of sufficient coverage. The `proxypermit-coverage` artifact contains XML,
JSON and the raw data so deployment-helper gaps remain visible.
