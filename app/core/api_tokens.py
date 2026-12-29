"""Tokens with which scripts read and change filter rules. Only their digests are saved."""
import hashlib
import ipaddress
import json
import re
import secrets
import time
from pathlib import Path

from .files import file_lock
from .tinyproxy import atomic_write

FILE, USED = 'api-tokens.json', 'api-tokens-used.json'
TOKEN = re.compile(r'ppa_[A-Za-z0-9_-]{43}')
NAME = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9 ._-]{0,38}[A-Za-z0-9])?')
ACCESS = ('read', 'rules')
MAX_TOKENS, MAX_NETWORKS = 20, 10
DAY = 86400
EXPIRY_WARNING = 14 * DAY
USED_EVERY = 300  # Seconds; a script that asks every second must not write every second.


def networks(values):
    if not isinstance(values, list) or len(values) > MAX_NETWORKS or any(not isinstance(value, str) or len(value) > 64 for value in values):
        raise ValueError('Enter at most 10 addresses or networks.')
    result: list[str] = []
    for value in filter(None, (value.strip() for value in values)):
        try:
            network = str(ipaddress.ip_network(value, strict=False))
        except ValueError:
            raise ValueError('Enter addresses or networks, for example 192.0.2.10 or 192.0.2.0/24.') from None
        if network not in result:
            result.append(network)
    return result


def clean(value):
    """Every saved token, checked. A damaged file gives nobody access."""
    if not isinstance(value, dict) or not isinstance(value.get('tokens'), list) or len(value['tokens']) > MAX_TOKENS:
        raise ValueError('Invalid access tokens.')
    result = []
    for item in value['tokens']:
        if (not isinstance(item, dict) or not re.fullmatch(r'[0-9a-f]{16}', str(item.get('id'))) or not NAME.fullmatch(str(item.get('name')))
                or item.get('access') not in ACCESS or not re.fullmatch(r'[0-9a-f]{64}', str(item.get('digest')))
                or type(item.get('created')) is not int or not isinstance(item.get('by'), str)
                or not (item.get('expires') is None or type(item['expires']) is int)):
            raise ValueError('Invalid access tokens.')
        result.append({key: item[key] for key in ('id', 'name', 'access', 'digest', 'created', 'by', 'expires')} | dict(networks=networks(item.get('networks'))))
    if any(len({item[key] for item in result}) != len(result) for key in ('id', 'digest')) or len({item['name'].lower() for item in result}) != len(result):
        raise ValueError('Invalid access tokens.')
    return dict(tokens=result)


def read(path):
    try:
        return clean(json.loads(Path(path).read_text(encoding='utf-8')))
    except FileNotFoundError:
        return dict(tokens=[])


def write(path, value):
    value = clean(value)
    if value['tokens']:
        atomic_write(path, json.dumps(value), 0o600)
    else:
        Path(path).unlink(missing_ok=True)


def create(path, name, access, days, sources, by, now=None):
    """Add a token and return it with its description. This is the only moment at which the token itself exists here."""
    now = int(time.time() if now is None else now)
    name = name.strip() if isinstance(name, str) else ''
    if not NAME.fullmatch(name):
        raise ValueError('Use a name of at most 40 letters, digits, spaces, dots, hyphens or underscores.')
    if access not in ACCESS or not (days is None or type(days) is int and 1 <= days <= 3650):
        raise ValueError('Invalid input.')
    token = 'ppa_' + secrets.token_urlsafe(32)
    item = dict(id=secrets.token_hex(8), name=name, access=access, digest=digest(token), created=now, by=by,
                expires=None if days is None else now + days * DAY, networks=networks(sources))
    with file_lock(str(path) + '.lock'):
        saved = read(path)['tokens']
        if any(other['name'].lower() == name.lower() for other in saved):
            raise ValueError('Another token already has this name.')
        if len(saved) >= MAX_TOKENS:
            raise ValueError('There are 20 tokens already. Remove one that is no longer used.')
        write(path, dict(tokens=[*saved, item]))
    return token, item


def remove(path, identifier):
    """The removed token, or None when it was already gone."""
    with file_lock(str(path) + '.lock'):
        saved = read(path)['tokens']
        gone = next((item for item in saved if item['id'] == identifier), None)
        if gone:
            write(path, dict(tokens=[item for item in saved if item is not gone]))
        return gone


def expiring(saved, now):
    """The first token that ends soon, or that ended and was not replaced yet."""
    soon = [item for item in saved['tokens'] if item['expires'] is not None and item['expires'] - now <= EXPIRY_WARNING]
    return min(soon, key=lambda item: item['expires'], default=None)


def digest(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()  # A long random token needs no slow hash.


def find(saved, header, address, now=None):
    """(token, None) for a valid Authorization header, otherwise (known token or None, reason)."""
    now = time.time() if now is None else now
    kind, _, text = (header or '').partition(' ')
    text = text.strip()
    if kind.lower() != 'bearer' or not TOKEN.fullmatch(text):
        return None, 'missing' if not header else 'invalid'
    given, match = digest(text), None
    for item in saved['tokens']:
        if secrets.compare_digest(item['digest'], given):
            match = item
    if match is None:
        return None, 'invalid'
    if match['expires'] is not None and now >= match['expires']:
        return match, 'expired'
    if match['networks']:
        try:
            source = ipaddress.ip_address(address)
        except ValueError:
            return match, 'address'
        source = getattr(source, 'ipv4_mapped', None) or source
        if not any(source in ipaddress.ip_network(network) for network in match['networks']):
            return match, 'address'
    return match, None


def last_used(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return {key: moment for key, moment in value.items() if type(moment) is int} if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def note_use(path, identifier, known, now=None):
    """Remember when a token was last used, for the tokens that still exist."""
    now = int(time.time() if now is None else now)
    if 0 <= now - last_used(path).get(identifier, 0) < USED_EVERY:
        return
    with file_lock(str(path) + '.lock', timeout=1):
        atomic_write(path, json.dumps({**{key: moment for key, moment in last_used(path).items() if key in known}, identifier: now}), 0o600)
