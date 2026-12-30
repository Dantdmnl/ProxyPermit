"""Settings, stored versions and refreshes of subscribed filter lists.

A refresh never changes the proxy by itself. It stores a candidate, and only a
version that passed the checks or that a person accepted counts as accepted.
"""
import http.client
import json
import re
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import filter_lists as lists
from .connection import FAILURES, explain, receive
from .files import file_lock
from .tinyproxy import atomic_write
from .update_check import HttpsOnly, SourceError

SETTINGS, STATE, FOLDER = 'filter-lists.json', 'filter-lists-state.json', 'filter-lists'
IDENTIFIER = re.compile(r'[0-9a-f]{12}')
MAX_SOURCES, MAX_EXCLUSIONS = 25, 1000
HOURS = (1, 6, 12, 24, 72, 168)
FETCH_SECONDS = 30
FAILED_RETRY = 3600
PARENTS = ('drop', 'keep', None)
DEFAULTS = dict(limit=lists.DEFAULT_LIMIT, night=True, sources=[], exclusions=[])
NIGHT = range(1, 5)  # Hours in the time zone of the server. New rules can restart Tinyproxy and end open connections.
EMPTY = dict(accepted=None, previous=None, candidate=None)


class ListError(ValueError):
    """The message is shown to the administrator."""


def address(text):
    """The address of a list, or an error that explains what is wrong with it."""
    text = text.strip() if isinstance(text, str) else ''
    try:
        parts = urlsplit(text)
        valid = (parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password and not parts.fragment
                 and parts.port != 0 and len(text) <= 1024 and text.isascii() and text.isprintable() and ' ' not in text)
    except ValueError:
        valid = False
    if not valid:
        raise ListError('Use a complete https:// address without a user name or password.')
    return text


def clean_source(value, identifier=None):
    if not isinstance(value, dict):
        raise ListError('Invalid input.')
    name, kind, hours = value.get('name'), value.get('kind'), value.get('hours')
    name = name.strip() if isinstance(name, str) else ''
    if not name or len(name) > 60 or not name.isprintable():
        raise ListError('Give the list a name of at most 60 characters.')
    if kind not in lists.KINDS or type(hours) is not int or hours not in HOURS:
        raise ListError('Invalid input.')
    if any(type(value.get(key)) is not bool for key in ('enabled', 'subdomains', 'automatic')):
        raise ListError('Invalid input.')
    identifier = identifier or value.get('id')
    if not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier):
        raise ListError('Invalid input.')
    return dict(id=identifier, name=name, url=address(value.get('url')), kind=kind, hours=hours,
                enabled=value['enabled'], subdomains=value['subdomains'], automatic=value['automatic'])


def new_identifier():
    return secrets.token_hex(6)


def clean_exclusion(value):
    if not isinstance(value, dict) or not isinstance(value.get('name'), str) or value.get('parents') not in PARENTS:
        raise ListError('Invalid input.')
    text = value['name'].strip()
    name = lists.host_name(text[2:] if text.startswith('*.') else text)
    if name is None:
        raise ListError('Enter a domain name, such as example.com.')
    return dict(name=name, parents=value.get('parents'))


def clean(value):
    """The complete settings; every part has to be valid."""
    if not isinstance(value, dict) or not all(isinstance(value.get(key), list) for key in ('sources', 'exclusions')):
        raise ListError('Invalid input.')
    limit = value.get('limit')
    if type(limit) is not int or not 1000 <= limit <= lists.HIGHEST_LIMIT:
        raise ListError('Choose a limit between 1,000 and 150,000 domains.')
    if type(value.get('night')) is not bool:
        raise ListError('Invalid input.')
    if len(value['sources']) > MAX_SOURCES or len(value['exclusions']) > MAX_EXCLUSIONS:
        raise ListError('Use at most 25 lists and 1,000 exclusions.')
    sources = [clean_source(item) for item in value['sources']]
    exclusions = [clean_exclusion(item) for item in value['exclusions']]
    if len({item['id'] for item in sources}) != len(sources) or len({item['url'] for item in sources}) != len(sources):
        raise ListError('This list has already been added.')
    if len({item['name'] for item in exclusions}) != len(exclusions):
        raise ListError('This domain is already excluded.')
    return dict(limit=limit, night=value['night'], sources=sources, exclusions=sorted(exclusions, key=lambda item: item['name']))


def _json(path, default):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default
    except (ValueError, UnicodeError):
        raise ListError('The saved filter lists are damaged. Restore a backup or remove the file on the server.') from None
    return value if isinstance(value, dict) else default


def download(source, version, etag='', modified='', opener=None):
    """The text of a list with its validators, or None when it has not changed."""
    headers = {'User-Agent': f'ProxyPermit/{version} filter-list', 'Accept': 'text/plain, */*;q=0.1'}
    if etag:
        headers['If-None-Match'] = etag
    if modified:
        headers['If-Modified-Since'] = modified
    try:
        opener = opener or urllib.request.build_opener(HttpsOnly).open
        with opener(urllib.request.Request(source, headers=headers), timeout=10) as response:
            try:
                body = receive(response, lists.MAX_BYTES, FETCH_SECONDS)
            except TimeoutError:
                raise ListError('The server took too long to send the list.') from None
            except http.client.IncompleteRead:
                raise ListError('The list was not received completely.') from None
            etag, modified = (response.headers.get(key, '') for key in ('ETag', 'Last-Modified'))
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 304:
            return None
        raise ListError('There is no list at this address.' if error.code in (404, 410) else 'The server refused the list. Check the address.' if error.code in (401, 403)
                        else 'The server answered with an error. ProxyPermit tries again later.') from None
    except SourceError:
        raise ListError('The server redirected to an address without HTTPS.') from None
    except FAILURES as error:
        if isinstance(error, ListError):
            raise
        raise ListError(explain(error, 'The server could not be reached. Check the address, DNS and the certificate.')) from None
    if len(body) > lists.MAX_BYTES:
        raise ListError('The list is larger than 16 MB.')
    text = body.decode('utf-8', errors='replace')
    if re.match(r'\s*<(?:!doctype|html|\?xml)', text, re.IGNORECASE):
        raise ListError('This address shows a web page, not a list. Use the address of the raw text file.')
    return dict(text=text, etag=etag if len(etag) <= 256 and etag.isprintable() else '',
                modified=modified if len(modified) <= 64 and modified.isprintable() else '')


def interpret(text, source):
    """The names of one downloaded list after its own exceptions."""
    # With *.example.com, most lists also mean example.com itself. When in doubt, block it, and do not open access to it.
    names, exceptions, skipped = lists.parse(text, source['subdomains'], lists.TREE if source['kind'] == 'block' else lists.BELOW)
    names, covered = lists.exclude(names, exceptions)
    if source['kind'] == 'allow':
        # An exception that cannot be made leaves access closed, not open.
        names = {name: shape for name, shape in names.items() if not any(name in above for above in covered.values())}
    return names, skipped


class FilterSources:
    def __init__(self, folder, version='0'):
        self.folder = Path(folder)
        self.version = version

    @property
    def settings_path(self):
        return self.folder / SETTINGS

    def lock(self, timeout=15):
        return file_lock(str(self.settings_path) + '.lock', timeout)

    def refreshing(self, timeout=0):
        """One refresh at a time, so that two processes do not overwrite each other's result."""
        return file_lock(str(self.folder / 'filter-lists-refresh.lock'), timeout)

    def settings(self):
        value = _json(self.settings_path, None)
        if value is None:
            return dict(DEFAULTS, sources=[], exclusions=[])
        try:
            return clean(value)
        except ListError:
            raise ListError('The saved filter lists are damaged. Restore a backup or remove the file on the server.') from None

    def write(self, value):
        value = clean(value)
        atomic_write(self.settings_path, json.dumps(value, indent=2, ensure_ascii=False), 0o600)
        return value

    def tidy(self):
        """Forget the results and versions of lists that no longer exist. The caller holds lock()."""
        value = self.settings()
        kept = {source['id'] for source in value['sources']}
        state = self.state()
        if any(key not in kept for key in state['sources']):
            state['sources'] = {key: item for key, item in state['sources'].items() if key in kept}
            self.write_state(state)
        for path in (self.folder / FOLDER).glob('*.json'):
            if IDENTIFIER.fullmatch(path.stem) and path.stem not in kept:
                path.unlink(missing_ok=True)

    def state(self):
        try:
            value = _json(self.folder / STATE, {})
        except ListError:
            value = {}  # Only results of earlier refreshes; the next refresh writes them again.
        sources = value.get('sources')
        return dict(sources={key: item for key, item in sources.items() if isinstance(item, dict)} if isinstance(sources, dict) else {},
                    applied=value['applied'] if isinstance(value.get('applied'), dict) else {})

    def write_state(self, value):
        atomic_write(self.folder / STATE, json.dumps(value), 0o600)

    def versions(self, source):
        """The accepted, previous and waiting names of one list.

        Names that were stored to block never count after the list was changed to allow,
        because that would open access to exactly those domains.
        """
        try:
            value = _json(self.folder / FOLDER / f"{source['id']}.json", {})
        except ListError:
            value = {}
        if value.get('kind') != source['kind']:
            value = {}
        return {key: value[key] if isinstance(value.get(key), dict) and all(
            shape in lists.SHAPES and lists.NAME.fullmatch(name) for name, shape in value[key].items()) else None for key in EMPTY}

    def write_versions(self, source, value):
        folder = self.folder / FOLDER
        folder.mkdir(mode=0o700, exist_ok=True)
        atomic_write(folder / f"{source['id']}.json", json.dumps(dict(value, kind=source['kind'])), 0o600)

    def due(self, now=None):
        """Lists whose refresh time has come, at night unless chosen otherwise; a failed one is tried again within the hour."""
        now, state = time.time() if now is None else now, self.state()['sources']
        settings, result = self.settings(), []
        night = not settings['night'] or time.localtime(now).tm_hour in NIGHT
        for source in settings['sources']:
            entry = state.get(source['id'], {})
            checked = entry.get('checked') or 0
            wait = min(source['hours'] * 3600, FAILED_RETRY) if entry.get('error') else source['hours'] * 3600
            # A margin, because the timer does not start at the exact second. A clock that went back is not in the future for ever.
            # A new list may come in by day: its first version waits for a person anyway.
            if not night and checked:
                continue
            if source['enabled'] and not 0 <= now - checked < wait - 60:
                result.append(source)
        return result

    def refresh(self, source, now=None, fetch=None):
        """Download one list and decide what may happen with it. Returns its new state.

        The caller holds refreshing(); the settings stay free while the download runs.
        """
        now = int(time.time() if now is None else now)
        identifier = source['id']
        entry, versions = self.state()['sources'].get(identifier, {}), self.versions(source)
        # Validators only count for the same address and meaning, and while a version is stored.
        # The last number changes when ProxyPermit reads the same text in another way.
        origin = [source['url'], source['subdomains'], source['kind'], 2]
        known = entry.get('origin') == origin and (versions['accepted'] is not None or versions['candidate'] is not None)
        if entry.get('origin') != origin:
            entry = {key: value for key, value in entry.items() if key in ('count', 'hold', 'failing')}
        entry = dict(entry, origin=origin, checked=now, error='')
        try:
            result = (fetch or download)(source['url'], self.version, entry.get('etag', '') if known else '', entry.get('modified', '') if known else '')
            if result is not None:
                names, skipped = interpret(result['text'], source)
                if not names:
                    raise ListError('The list contains no domain names that ProxyPermit can use.')
                entry.update(etag=result['etag'], modified=result['modified'], skipped=skipped)
                self._judge(source, entry, versions, names, now)
            entry.pop('failing', None)
        except ListError as error:
            entry['error'] = str(error)
            entry.setdefault('failing', now)
        with self.lock():
            if not any((item['id'], item['kind']) == (identifier, source['kind']) for item in self.settings()['sources']):
                return None  # Removed or changed while the download ran.
            self.write_versions(source, versions)
            state = self.state()
            state['sources'][identifier] = entry
            self.write_state(state)
        return entry

    @staticmethod
    def _judge(source, entry, versions, names, now):
        """Accept a new version, or keep it waiting for a person."""
        digest, accepted = lists.digest(names), versions['accepted']
        if accepted is not None and lists.digest(accepted) == digest:
            versions['candidate'] = None
            entry.pop('waiting', None)
            return
        if entry.get('rejected') == digest:
            versions['candidate'] = None
            entry.pop('waiting', None)
            return
        reason = ('first' if accepted is None else 'large' if lists.suspicious(accepted, names)
                  else 'hold' if entry.get('hold') else None if source['automatic'] else 'review')
        if reason is None:
            versions.update(previous=accepted, accepted=names, candidate=None)
            entry.update(changed=now, count=len(names))
            entry.pop('waiting', None)
            entry.pop('rejected', None)
            return
        added, removed = lists.changes(accepted or {}, names)
        versions['candidate'] = names
        entry['waiting'] = dict(reason=reason, since=now, count=len(names), added=len(added), removed=len(removed), digest=digest)

    def decide(self, source, action, digest=None):
        """Accept or reject the waiting version, or return to the previous one. The caller holds lock()."""
        identifier, state, versions = source['id'], self.state(), self.versions(source)
        entry = state['sources'].get(identifier, {})
        if action == 'previous':
            if versions['previous'] is None:
                raise ListError('There is no earlier version of this list.')
            entry['rejected'] = lists.digest(versions['accepted'] or {})
            versions.update(accepted=versions['previous'], previous=None, candidate=None)
            # Until someone accepts a version again, the next ones wait: they probably contain the same mistake.
            entry.update(hold=True, changed=int(time.time()), count=len(versions['accepted']))
        else:
            candidate = versions['candidate']
            if candidate is None or lists.digest(candidate) != digest:
                raise ListError('The list has changed in the meantime. Look at the changes again.')
            if action == 'accept':
                versions.update(previous=versions['accepted'], accepted=candidate)
                entry.update(changed=int(time.time()), count=len(candidate))
                entry.pop('hold', None)
                entry.pop('rejected', None)
            else:
                entry['rejected'] = digest
            versions['candidate'] = None
        entry.pop('waiting', None)
        self.write_versions(source, versions)
        state['sources'][identifier] = entry
        self.write_state(state)

    def combine(self, kind, settings=None):
        """The names for this filter mode, and what the administrator should know about them."""
        settings = settings or self.settings()
        names: dict[str, str] = {}
        for source in settings['sources']:
            if source['enabled'] and source['kind'] == kind:
                for name, shape in (self.versions(source)['accepted'] or {}).items():
                    names[name] = shape if names.get(name, shape) == shape else lists.TREE
        excluded = [item['name'] for item in settings['exclusions']]
        choice = {item['name']: item['parents'] for item in settings['exclusions']}
        _, covered = lists.exclude(names, excluded)
        # Without a choice, the outcome that gives the least access applies.
        drop = {parent for name, above in covered.items() for parent in above
                if (choice[name] or ('drop' if kind == 'allow' else 'keep')) == 'drop'}
        kept, still = lists.exclude(names, excluded, drop)
        result = lists.compact(kept)
        if len(result) > settings['limit']:
            raise ListError('The lists together contain more domains than the limit. Nothing was changed.')
        return result, dict(dropped=sorted(drop), conflicts=[
            dict(name=name, above=above, decided=choice[name] is not None, effective=name not in still) for name, above in covered.items()])

    def origins(self, kind, host):
        """The names of the lists that contain this host."""
        return [source['name'] for source in self.settings()['sources'] if source['enabled'] and source['kind'] == kind
                and lists.covering(self.versions(source)['accepted'] or {}, host)]
