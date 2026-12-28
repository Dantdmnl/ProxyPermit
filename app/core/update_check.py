"""Optional check for a newer ProxyPermit release; the check itself never downloads or installs anything.

UPDATE_SOURCE names a "latest release" JSON endpoint compatible with GitHub, Gitea
or Forgejo, so a fork or a successor maintainer can point installations at its own
releases. UPDATE_CHECK=false disables the check, for example on offline networks.
Both can be changed in the console; see console_settings.
"""
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .connection import receive
from .files import file_lock
from .tinyproxy import atomic_write

DEFAULT_SOURCE = 'https://api.github.com/repos/Dantdmnl/ProxyPermit/releases/latest'
CACHE = Path('/var/lib/proxypermit/update-check.json')
FRESH = 24 * 3600
RETRY = 3600
MANUAL_INTERVAL = 60
MANUAL_RETRY = 5  # After an error, someone may have just corrected the address or the firewall.
MAX_RESPONSE = 256 * 1024
MAX_LIST = 1024 * 1024
LATEST = '/releases/latest'
VERSION = re.compile(r'v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-dev\.(\d{1,4}))?')


REPOSITORY = re.compile(r'/([^/]+)/([^/]+?)(?:\.git)?(?:/releases(?:/latest)?)?/?')


class SourceError(ValueError):
    pass


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != 'https':
            raise SourceError('The release source redirected to an unsafe address.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def settings(values=None):
    """Whether the check is enabled and its validated source; an invalid source disables it."""
    values = os.environ if values is None else values
    enabled = values.get('UPDATE_CHECK', 'true').strip().lower() not in ('false', '0', 'no', 'off')
    source = values.get('UPDATE_SOURCE', '').strip() or DEFAULT_SOURCE
    try:
        parts = urlsplit(source)
        valid = (parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password
                 and not parts.fragment and len(source) <= 512 and source.isascii() and not any(c.isspace() for c in source))
    except ValueError:
        valid = False
    return dict(enabled=enabled and bool(valid), source=source if valid else None,
                host=parts.hostname if valid else None, invalid=enabled and not valid)


def release_address(text):
    """The release endpoint of a repository page, so that people can paste what is in their browser."""
    text = text.strip()
    try:
        parts = urlsplit(text if '://' in text else 'https://' + text)
        match = REPOSITORY.fullmatch(parts.path)
    except ValueError:
        return text
    if not text or not match or parts.query or parts.fragment or match[1] == 'api':
        return parts.geturl() if text else ''
    api = 'api.github.com/repos' if parts.netloc.lower() in ('github.com', 'www.github.com') else f'{parts.netloc}/api/v1/repos'
    return f'{parts.scheme}://{api}/{match[1]}/{match[2]}{LATEST}'


def parse_version(text):
    """Comparable key for X.Y.Z or X.Y.Z-dev.N; a stable release sorts after its development builds."""
    match = VERSION.fullmatch(text.strip()) if isinstance(text, str) else None
    if not match:
        return None
    major, minor, patch, dev = match.groups()
    return (int(major), int(minor), int(patch), 1 if dev is None else 0, int(dev or 0))


def suits(current, version, prerelease=False):
    """Whether this installation may move to that release: newer, and no test version for a stable installation.

    A name with -dev counts as a test version, also when the release source forgot to mark it.
    """
    mine, theirs = parse_version(current), parse_version(version)
    if mine is None or theirs is None or theirs <= mine:
        return False
    return mine[3] == 0 or (theirs[3] == 1 and not prerelease)


def fetch(source, current, timeout=5):
    """The release as shown in the console; signed means it can be verified and installed there."""
    release = read_release(source, current, timeout)
    return dict(version=release['version'], url=release['url'], prerelease=release['prerelease'], signed=bool(release['assets']))


def signed_assets(release, version):
    """Download addresses of the archive and its signature, or None unless both exist."""
    names = {f'proxypermit-{version}.tar.gz': 'archive', f'proxypermit-{version}.tar.gz.sig': 'signature'}
    found = {}
    entries = release.get('assets')
    for entry in entries if isinstance(entries, list) else ():
        name = names.get(entry.get('name')) if isinstance(entry, dict) and isinstance(entry.get('name'), str) else None
        url = entry.get('browser_download_url') if name else None
        if isinstance(url, str) and len(url) <= 1024 and url.isascii() and urlsplit(url).scheme == 'https' and urlsplit(url).hostname:
            found[name] = url
    return found if len(found) == 2 else None


def read_release(source, current, timeout=5):
    """Read the newest release for this installation and keep only validated fields.

    A "latest release" endpoint leaves out prereleases, so a development build reads
    the list of recent releases next to it and takes the highest version.
    """
    mine = parse_version(current)
    if mine is None or mine[3] == 1 or not source.endswith(LATEST):
        return validated(read_json(source, current, timeout, MAX_RESPONSE))
    # GitHub reads per_page, Gitea and Forgejo read limit.
    releases = read_json(source[:-len('/latest')] + '?per_page=10&limit=10', current, timeout, MAX_LIST)
    found = []
    for release in releases if isinstance(releases, list) else ():
        try:
            found.append(validated(release))
        except SourceError:
            continue  # A draft or a release with another naming scheme.
    if not found:
        raise SourceError('The release source did not return a published release.')
    return max(found, key=lambda release: parse_version(release['version']))


def read_json(address, current, timeout, limit):
    request = urllib.request.Request(address, headers={'Accept': 'application/json',
                                                       'User-Agent': f'ProxyPermit/{current} update-check'})
    try:
        with urllib.request.build_opener(HttpsOnly).open(request, timeout=timeout) as response:
            body = receive(response, limit, 4 * timeout)
    except ConnectionError:
        raise
    except http.client.HTTPException:
        raise SourceError('The release source did not give a usable answer.') from None
    if len(body) > limit:
        raise SourceError('The release source returned too much data.')
    try:
        return json.loads(body)
    except ValueError:
        raise SourceError('The release source did not return JSON.') from None


def validated(release):
    if not isinstance(release, dict) or release.get('draft') is True:
        raise SourceError('The release source did not return a published release.')
    tag, url = release.get('tag_name'), release.get('html_url')
    if parse_version(tag) is None:
        raise SourceError('The release source returned an unrecognized version.')
    if not isinstance(url, str) or len(url) > 512 or urlsplit(url).scheme != 'https' or not urlsplit(url).hostname:
        url = None
    version = tag.lstrip('v')
    return dict(version=version, url=url, prerelease=release.get('prerelease') is True, assets=signed_assets(release, version))


def status(current, values=None, *, cache=None, now=None, refresh=False, reader=None):
    """The update state shown to system administrators, checked at most once a day."""
    config = settings(values)
    now = time.time() if now is None else now
    reader = reader or fetch
    cache = Path(cache or CACHE)
    result = dict(enabled=config['enabled'], current=current, host=config['host'], source=config['source'],
                  official=config['source'] == DEFAULT_SOURCE, invalidSource=config['invalid'],
                  latest=None, newer=False, signed=False, url=None, checked=None, error=None)
    if not config['enabled']:
        return result
    saved = read_cache(cache, config['source'])
    if due(saved, now, refresh):
        try:
            with file_lock(str(cache) + '.lock', timeout=0):
                saved = read_cache(cache, config['source'])  # Another worker may have just checked.
                if due(saved, now, refresh):
                    saved = check(config['source'], current, now, reader)
                    write_cache(cache, saved)
        except (OSError, TimeoutError):
            # Another request is checking, or the cache cannot be written; show what is known.
            saved = saved or dict(source=config['source'], checked=int(now), latest=None, error='unavailable')
    result.update(checked=saved.get('checked'), error=saved.get('error'))
    latest = saved.get('latest')
    if latest:
        result.update(latest=latest['version'], url=latest.get('url'), signed=latest['signed'])
        result['newer'] = suits(current, latest['version'], bool(latest.get('prerelease')))
    return result


def try_source(source, current, *, cache=None, now=None, reader=None):
    """Read a source before it is used; the answer is kept for the next status. Returns the problem, if any."""
    result = check(source, current, time.time() if now is None else now, reader or fetch)
    if not result['error']:
        cache = Path(cache or CACHE)
        try:
            with file_lock(str(cache) + '.lock', timeout=5):
                write_cache(cache, result)
        except (OSError, TimeoutError):
            pass  # The next status reads the source again.
    return result['error']


def due(saved, now, refresh):
    """Check daily, retry an hour after a failure, and allow a manual check once a minute, or almost at once after a failure."""
    if saved is None:
        return True
    age = now - saved['checked']
    if age < 0:
        return True  # The clock moved back; do not trust the cached time.
    if refresh:
        return age >= (MANUAL_RETRY if saved.get('error') else MANUAL_INTERVAL)
    return age >= (RETRY if saved.get('error') else FRESH)


def check(source, current, now, reader):
    try:
        return dict(source=source, checked=int(now), latest=reader(source, current), error=None)
    except SourceError:
        return dict(source=source, checked=int(now), latest=None, error='invalid-response')
    except urllib.error.HTTPError as error:
        # The server answered; it only has nothing at this address.
        return dict(source=source, checked=int(now), latest=None, error='invalid-response' if error.code == 404 else 'unreachable')
    except (OSError, urllib.error.URLError, TimeoutError, ValueError):
        return dict(source=source, checked=int(now), latest=None, error='unreachable')


def read_cache(path, source):
    try:
        if path.is_symlink() or path.stat().st_size > 16384:
            return None
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(value, dict) or value.get('source') != source or type(value.get('checked')) is not int
            or value.get('error') not in (None, 'unreachable', 'invalid-response')):
        return None
    latest = value.get('latest')
    if latest is not None and (not isinstance(latest, dict) or parse_version(latest.get('version')) is None
                               or not isinstance(latest.get('signed'), bool)
                               or not isinstance(latest.get('url'), (str, type(None)))):
        return None
    return value


def write_cache(path, value):
    atomic_write(path, json.dumps(value), 0o640)
