"""One file with everything an administrator configured on a node, and its safe interpretation."""
import base64
import binascii
import hashlib
import json
import re
import secrets
import zlib
from datetime import datetime, timezone

from . import api_tokens, audit_forward, branding, console_settings, device_setup, filter_sources, metrics, notifications, oidc, radius
from .accounts import ROLES, account_role, is_company, is_shared
from .ha_policy import POLICY, portable_config
from .tinyproxy import ConfigError, config_lines, parse, summary, validate

FORMAT, SCHEMA = 'proxypermit-backup', 1
PARTS = ('rules', 'lists', 'proxy', 'settings', 'branding', 'notifications', 'connections', 'accounts')
SECRET_PARTS = frozenset({'notifications', 'connections', 'accounts'})  # Only in an encrypted file.
# How the settings of each connection are checked.
CONNECTIONS = dict(company=lambda value: oidc.clean(dict(value, enabled=True)), radius=lambda value: radius.clean(dict(value, enabled=True)),
                   metrics=metrics.clean, forward=audit_forward.clean, devices=device_setup.clean, scripts=api_tokens.clean)
MAX_FILE, MAX_TEXT = 4 * 1024 * 1024, 8 * 1024 * 1024
MIN_PASSPHRASE = 12
# Fixed work factor: a file cannot ask for more memory, or for a weaker key.
SCRYPT: dict[str, int] = dict(n=2 ** 16, r=8, p=1)
USERNAME = re.compile(r'[A-Za-z0-9_.-]{1,64}')
HASH = re.compile(r'(?:scrypt:[0-9]+:[0-9]+:[0-9]+|pbkdf2:sha(?:256|512):[0-9]+)\$[A-Za-z0-9./]+\$[0-9a-f]+')
SECRET_DIRECTIVE = re.compile(r'\s*(basicauth)\b|\s*(upstream)\b.*@', re.I)
# Choices that mean the same on another server. Addresses, certificates, paths,
# secrets, HA roles and developer options belong to one host and are left out.
SETTINGS = (
    'AUTH_LOGIN_RATE_LIMIT_ENABLED', 'AUTH_LOGIN_MAX_ATTEMPTS', 'AUTH_LOGIN_WINDOW_SECONDS', 'AUTH_LOGIN_LOCKOUT_SECONDS',
    'AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED', 'AUTH_LOGIN_MAX_LOCKOUT_SECONDS', 'AUTH_LOGIN_STRIKE_RESET_SECONDS',
    'AUDIT_LOG_RETENTION_DAYS', 'LOG_RETENTION_DAYS', 'PROXY_TRAFFIC_RETENTION_DAYS', 'HTTP_ACCESS_LOGS', 'LOG_IP_MODE',
    'SIGNIN_IP_MODE', 'AUDIT_ENTRY_MODE', 'PRIVACY_CONTACT', 'PRIVACY_POLICY_URL', 'CLIENT_IP_MAP_JSON',
    'MANAGER_TLS_MIN_VERSION', 'ENABLE_HSTS', 'HSTS_MAX_AGE', 'HSTS_INCLUDE_SUBDOMAINS', 'HSTS_PRELOAD',
    'TINYPROXY_RELOAD_ENABLED', 'UPDATE_CHECK', 'UPDATE_SOURCE')


class BackupError(ValueError):
    """The message is shown to the administrator."""


class PassphraseRequired(BackupError):
    pass


def policy_lines(config, secret):
    """Tinyproxy settings that are not bound to this host, and which kinds were left out."""
    text = portable_config(config, POLICY)
    if secret:
        return text, []
    found = {next(filter(None, match.groups())).lower() for match in map(SECRET_DIRECTIVE.match, config_lines(text)) if match}
    kept = [line for line in config_lines(text) if (line.split() or [''])[0].lower() not in found]
    return '\n'.join(kept), sorted(found)


def create(*, config, rules, lists, settings, style, accounts, alerts, connections, node, version, secret, parts=PARTS):
    """The chosen parts. Accounts, notifications, connections and proxy passwords are present only when the file will be encrypted."""
    if 'lists' in parts and not secret and any('?' in source['url'] for source in lists['sources']):
        raise BackupError('The address of a filter list contains a question mark, so it may hold a key. Encrypt the backup, or leave the filter lists out.')
    proxy, omitted = policy_lines(config, secret)
    mode = summary(config)
    # The identity provider recreates its accounts at the next sign-in.
    local = {name: item for name, item in accounts.items() if not is_company(item)}
    content = dict(rules=rules, lists=lists, proxy=proxy, settings={key: settings[key] for key in SETTINGS if settings.get(key)}, branding=style,
                   accounts=local if secret else None, notifications=alerts if secret else None,
                   connections={name: value for name, value in connections.items() if value} if secret else None)
    return dict(format=FORMAT, schema=SCHEMA, version=version, node=node, omitted=omitted if 'proxy' in parts else [],
                created=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                filterType=mode['filterType'].lower(), filterMode=mode['filterMode'],
                parts={name: value for name, value in content.items() if name in parts and value is not None})


def file_name(document):
    """The name without extension: the node and the moment."""
    name = re.sub(r'[^A-Za-z0-9-]+', '-', document['node']).strip('-')[:40] or 'node'
    return f"proxypermit-{name}-{document['created'][:16].replace(':', '').replace('T', '-')}"


def derive(passphrase, salt):
    return hashlib.scrypt(passphrase.encode('utf-8'), salt=salt, dklen=32, maxmem=128 * 1024 * 1024, **SCRYPT)


def _header(salt, nonce):
    return dict(format=FORMAT, schema=SCHEMA, encrypted='scrypt+aes-256-gcm',
                salt=base64.b64encode(salt).decode('ascii'), nonce=base64.b64encode(nonce).decode('ascii'))


def seal(document, passphrase=None, *, key=None):
    """The text of the file: readable, or encrypted with a passphrase or with the (salt, key) that one gave earlier."""
    if passphrase is None and key is None:
        return json.dumps(document, indent=2, ensure_ascii=False) + '\n'
    if key is None and len(passphrase) < MIN_PASSPHRASE:
        raise BackupError('Use a passphrase of at least 12 characters.')
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if key is None:
        salt = secrets.token_bytes(16)
        key = salt, derive(passphrase, salt)
    salt, nonce = key[0], secrets.token_bytes(12)
    header = _header(salt, nonce)
    data = AESGCM(key[1]).encrypt(nonce, zlib.compress(json.dumps(document).encode('utf-8')),
                                                  json.dumps(header, sort_keys=True).encode('ascii'))
    return json.dumps(dict(header, data=base64.b64encode(data).decode('ascii')), indent=2) + '\n'


def _decrypt(envelope, passphrase, key=None):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        salt, nonce, data = (base64.b64decode(envelope[key], validate=True) for key in ('salt', 'nonce', 'data'))
        header = _header(salt, nonce)
        if envelope['encrypted'] != header['encrypted'] or len(salt) != 16 or len(nonce) != 12:
            raise ValueError
    except (KeyError, TypeError, ValueError, binascii.Error):
        raise BackupError('This backup file is damaged.') from None
    try:
        packed = AESGCM(key[1] if key and key[0] == salt else derive(passphrase or '', salt)).decrypt(nonce, data, json.dumps(header, sort_keys=True).encode('ascii'))
    except InvalidTag:
        raise BackupError('The passphrase is incorrect, or the file is damaged.') from None
    reader = zlib.decompressobj()
    try:
        text = reader.decompress(packed, MAX_TEXT)
    except zlib.error:
        raise BackupError('This backup file is damaged.') from None
    if reader.unconsumed_tail:
        raise BackupError('This backup file is too large.')
    return text


def unseal(text, passphrase=None, *, key=None):
    """Read a backup file. Nothing in it is trusted until its parts are checked."""
    if not isinstance(text, str) or len(text) > MAX_FILE:
        raise BackupError('This backup file is too large.')
    try:
        document = json.loads(text)
        if not isinstance(document, dict) or document.get('format') != FORMAT:
            raise ValueError
    except (ValueError, RecursionError):
        raise BackupError('This is not a ProxyPermit backup.') from None
    if document.get('schema') != SCHEMA:
        raise BackupError('This backup was made by a newer version. Update this node first.')
    if 'encrypted' in document:
        if not passphrase and key is None:
            raise PassphraseRequired('Enter the passphrase of this backup.')
        try:
            document = json.loads(_decrypt(document, passphrase, key))
        except (ValueError, RecursionError) as error:
            raise error if isinstance(error, BackupError) else BackupError('This backup file is damaged.') from None
    return checked(document)


def checked(document):
    """The same document with only known, valid content. A part that was not chosen is absent."""
    try:
        parts, result = document['parts'], {}
        facts = {key: document[key] for key in ('version', 'node', 'created', 'filterType', 'filterMode')}
        omitted = document['omitted']
        if (any(not isinstance(value, str) or len(value) > 255 for value in facts.values())
                or not isinstance(omitted, list) or not set(omitted) <= {'basicauth', 'upstream'}
                or not set(parts) & set(PARTS)
                or any(not isinstance(parts[name], str) for name in ('rules', 'proxy') if name in parts)):
            raise ValueError
        datetime.fromisoformat(facts['created'])
        if 'rules' in parts:
            result['rules'] = parts['rules']
        if 'lists' in parts:
            result['lists'] = filter_sources.clean(parts['lists'])
        if 'proxy' in parts:
            if any(row['name'].lower() not in POLICY for row in parse(parts['proxy'])):
                raise ValueError
            checks = validate('Port 3128\nAllow 127.0.0.1\n' + parts['proxy'])
            if not checks['valid']:
                raise ConfigError(checks['errors'][0])
            result['proxy'] = parts['proxy']
        if 'settings' in parts:
            result['settings'] = {key: value for key, value in parts['settings'].items()
                                  if key in SETTINGS and isinstance(value, str) and len(value) <= 4096 and value.isprintable()}
        if 'branding' in parts:
            style = parts['branding']
            result['branding'] = dict(branding.clean(style['name'], style['accent'], style['plate'], style['size'], style['showName'],
                                                     style['message']), logo=branding.logo(style['logo']['data']) if style['logo'] else None)
        if 'notifications' in parts:
            result['notifications'] = notifications.clean(parts['notifications'], parts['notifications'])
        if 'connections' in parts:
            result['connections'] = {name: check(parts['connections'][name]) for name, check in CONNECTIONS.items() if name in parts['connections']}
        if 'accounts' in parts:
            result['accounts'] = {name: account(name, value) for name, value in parts['accounts'].items()}
            if not result['accounts']:
                raise ValueError
    except (KeyError, TypeError, AttributeError, ValueError):
        raise BackupError('This backup file is damaged.') from None
    return dict(facts, omitted=omitted, parts=result)


def account(name, value):
    if (not USERNAME.fullmatch(name) or not isinstance(value, dict) or account_role(value) not in ROLES
            or not isinstance(value.get('password_hash'), str) or not HASH.fullmatch(value['password_hash'])):
        raise ValueError
    result = dict(password_hash=value['password_hash'], role=account_role(value))
    if 'totp_secret' in value:
        if not isinstance(value['totp_secret'], str) or not re.fullmatch(r'[A-Z2-7]{32}', value['totp_secret']):
            raise ValueError
        result['totp_secret'] = value['totp_secret']
    return result


def merge_accounts(current, restored, actor):
    """Take over the accounts, but never the one that is restoring: its owner must stay signed in."""
    result = {}
    for name, value in restored.items():
        present = current.get(name)
        same = present and all(present.get(key) == value.get(key) for key in ('password_hash', 'totp_secret')) \
            and account_role(present) == value['role']
        # A new revision ends the sessions of an account that changed.
        result[name] = present if same else dict(value, revision=secrets.token_hex(16))
    company = {name: value for name, value in current.items() if is_company(value)}
    shared = {name: value for name, value in current.items() if is_shared(value)}
    return {**shared, **result, **company, actor: current[actor]}


def account_changes(current, merged):
    """Names only; hashes and 2FA secrets never leave the server."""
    return dict(added=sorted(set(merged) - set(current)), removed=sorted(set(current) - set(merged)),
                changed=sorted(name for name in merged if name in current and merged[name] != current[name]))


def setting_changes(current, restored):
    """What the console can restore, and the lines that only the server's administrator can put in .env."""
    changed = {key: value for key, value in restored.items() if (current.get(key) or '') != value}
    own = console_settings.clean(changed)
    return own, [f'{key}={value}' for key, value in changed.items() if key not in own]
