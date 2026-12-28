"""Encrypted backups at a fixed time: the settings, when one is due, and the way to another system."""
import base64
import hashlib
import json
import re
import ssl
import secrets
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from . import backup
from .connection import NAME, REFUSED, SILENT, explain, probe
from .notifications import HOST
from .tinyproxy import atomic_write

RETRY = 3600
TIMEOUT = 60
ALIAS = 'proxypermit-backup'
USERNAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}')
FOLDER = re.compile(r'[A-Za-z0-9_./~-]{1,255}')
FILE = re.compile(r'proxypermit-[A-Za-z0-9-]{1,40}-\d{4}-\d\d-\d\d-\d{4}(?:-\d+)?\.json')
KEY_TYPES = {'ssh-ed25519': 'ssh-ed25519', 'ecdsa-sha2-nistp256': 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384': 'ecdsa-sha2-nistp384',
             'ecdsa-sha2-nistp521': 'ecdsa-sha2-nistp521', 'ssh-rsa': 'rsa-sha2-512,rsa-sha2-256'}


class ScheduleError(ValueError):
    """The message is shown to the administrator."""


def protect(passphrase):
    """The key that this passphrase gives. The passphrase itself is not saved; a file still opens with it."""
    if not isinstance(passphrase, str) or not backup.MIN_PASSPHRASE <= len(passphrase) <= 256:
        raise ScheduleError('Use a passphrase of at least 12 characters.')
    salt = secrets.token_bytes(16)
    return dict(salt=base64.b64encode(salt).decode('ascii'), key=base64.b64encode(backup.derive(passphrase, salt)).decode('ascii'))


def sealing_key(value):
    return base64.b64decode(value['salt']), base64.b64decode(value['key'])


def _key(value):
    try:
        salt, key = sealing_key(value)
    except (KeyError, TypeError, ValueError):
        raise ScheduleError('Enter a passphrase for the backups.') from None
    if len(salt) != 16 or len(key) != 32:
        raise ScheduleError('Enter a passphrase for the backups.')
    return dict(salt=value['salt'], key=value['key'])


def _text(value, pattern, message):
    if not isinstance(value, str) or not pattern.fullmatch(value.strip()):
        raise ScheduleError(message)
    return value.strip()


def host_key(text):
    """The type and key of an SSH server, after a check that it is one."""
    words = text.split(' ') if isinstance(text, str) and len(text) <= 4096 else []
    try:
        if len(words) != 2 or words[0] not in KEY_TYPES or not base64.b64decode(words[1], validate=True)[4:].startswith(words[0].encode()):
            raise ValueError
    except ValueError:
        raise ScheduleError('Check the server first, and compare its fingerprint.') from None
    return text


def fingerprint(text):
    return 'SHA256:' + base64.b64encode(hashlib.sha256(base64.b64decode(text.split(' ')[1])).digest()).decode('ascii').rstrip('=')


def clean_target(value):
    if value is None:
        return None
    if not isinstance(value, dict) or value.get('kind') not in ('sftp', 'webdav'):
        raise ScheduleError('Choose where the backups go.')
    if value['kind'] == 'sftp':
        port = value.get('port')
        if type(port) is not int or not 1 <= port <= 65535:
            raise ScheduleError('Enter a port between 1 and 65535.')
        folder = _text(value.get('folder') or '.', FOLDER, 'Use letters, digits and slashes for the folder.')
        if folder.startswith('-'):
            raise ScheduleError('Use letters, digits and slashes for the folder.')
        return dict(kind='sftp', host=_text(value.get('host'), HOST, 'Enter the name of the backup server.'), port=port,
                    username=_text(value.get('username'), USERNAME, 'Enter the user name on the backup server.'), folder=folder,
                    hostKey=host_key(value.get('hostKey')))
    url = value.get('url').strip() if isinstance(value.get('url'), str) else ''
    try:
        parts = urlsplit(url)
        valid = (parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password and not parts.query and not parts.fragment
                 and parts.port != 0 and len(url) <= 1024 and url.isascii() and url.isprintable() and ' ' not in url)
    except ValueError:
        valid = False
    if not valid:
        raise ScheduleError('Use a complete https:// address of a folder, without a user name or password.')
    username, password = value.get('username'), value.get('password')
    if any(not isinstance(text, str) or not text or len(text) > 256 or not text.isprintable() for text in (username, password)) or ':' in username:
        raise ScheduleError('Enter the user name and password for the backup server.')
    return dict(kind='webdav', url=url.rstrip('/'), username=username, password=password)


def clean(value):
    if not isinstance(value, dict) or value.get('every') not in ('day', 'week'):
        raise ScheduleError('Choose how often a backup is made.')
    numbers = [value.get(name) for name in ('weekday', 'hour', 'keep')]
    if any(type(number) is not int for number in numbers) or not 0 <= numbers[0] <= 6 or not 0 <= numbers[1] <= 23:
        raise ScheduleError('Choose how often a backup is made.')
    if not 1 <= numbers[2] <= 90:
        raise ScheduleError('Keep between 1 and 90 backups on this server.')
    return dict(every=value['every'], weekday=numbers[0], hour=numbers[1], keep=numbers[2], protection=_key(value.get('protection')),
                target=clean_target(value.get('target')))


def read(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    return clean(value)


def read_state(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def planned(settings, now):
    """The last moment on or before now at which a backup was planned, and the next one. Local time of the server."""
    moment = datetime.fromtimestamp(now)
    last = moment.replace(hour=settings['hour'], minute=0, second=0, microsecond=0)
    step = 1
    if settings['every'] == 'week':
        step, last = 7, last - timedelta(days=(moment.weekday() - settings['weekday']) % 7)
    if last > moment:
        last -= timedelta(days=step)
    return last.timestamp(), (last + timedelta(days=step)).timestamp()


def due(settings, state, now):
    """Whether a backup has to be made or sent again now."""
    if state.get('error') and now - state.get('attempted', 0) < RETRY:
        return False
    return bool(state.get('error')) or planned(settings, now)[0] > max(state.get('made') or 0, state.get('since') or 0)


def stored(folder):
    """The backups on this server, newest first."""
    try:
        files = [path for path in Path(folder).iterdir() if FILE.fullmatch(path.name) and path.is_file() and not path.is_symlink()]
    except FileNotFoundError:
        return []
    return sorted(files, key=lambda path: (path.stat().st_mtime, path.name), reverse=True)


def prune(folder, keep):
    for path in stored(folder)[keep:]:
        path.unlink(missing_ok=True)


def key_pair(path):
    """The public key of this node for the backup server. The private key is made once and stays here."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    try:
        private = serialization.load_ssh_private_key(Path(path).read_bytes(), None)
    except (FileNotFoundError, ValueError):
        private = ed25519.Ed25519PrivateKey.generate()
        atomic_write(path, private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                                 serialization.NoEncryption()).decode('ascii'), 0o600)
    public = private.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    return public.decode('ascii') + ' proxypermit-backup'


def scan(host, port):
    """Ask an SSH server for its key. The administrator compares the fingerprint."""
    host = _text(host, HOST, 'Enter the name of the backup server.')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ScheduleError('Enter a port between 1 and 65535.')
    try:
        answer = subprocess.run(['ssh-keyscan', '-T', '8', '-p', str(port), '-t', 'ed25519,ecdsa,rsa', '--', host], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=30, check=False).stdout
    except FileNotFoundError:
        raise ScheduleError('Install the package openssh-client on this server first.') from None
    except subprocess.TimeoutExpired:
        answer = ''
    found = {words[1]: ' '.join(words[1:3]) for words in map(str.split, answer.splitlines()) if len(words) == 3 and not words[0].startswith('#')}
    for kind in KEY_TYPES:
        if kind in found:
            return host_key(found[kind])
    raise ScheduleError(probe(host, port, 'The backup server could not be reached.'))


SFTP_ERRORS = (('could not resolve hostname', NAME), ('connection timed out', SILENT), ('connection refused', REFUSED),
               ('host key verification failed', 'The backup server has another key than before. Check the server again and compare the fingerprint.'),
               ('identification has changed', 'The backup server has another key than before. Check the server again and compare the fingerprint.'),
               ('permission denied (', 'The backup server refused the key of this node. Add the public key to that account.'),
               ('no such file', 'The folder on the backup server does not exist.'),
               ('permission denied', 'The account may not write in the folder on the backup server.'))


def _sftp(target, path, key, known):
    atomic_write(known, f"{ALIAS} {target['hostKey']}\n", 0o600)
    command = ['sftp', '-b', '-', '-F', 'none', '-i', str(key), '-P', str(target['port'])]
    for option in ('LogLevel=ERROR', 'BatchMode=yes', 'IdentitiesOnly=yes', 'StrictHostKeyChecking=yes', f'UserKnownHostsFile={known}', 'GlobalKnownHostsFile=none',
                   f'HostKeyAlias={ALIAS}', f"HostKeyAlgorithms={KEY_TYPES[target['hostKey'].split(' ')[0]]}", 'ConnectTimeout=10',
                   'PreferredAuthentications=publickey', 'ServerAliveInterval=10', 'ServerAliveCountMax=2'):
        command += ['-o', option]
    host = f"[{target['host']}]" if ':' in target['host'] else target['host']
    # The other name keeps an unfinished file from looking like a backup.
    batch = f'cd "{target["folder"]}"\nput "{path.name}" "{path.name}.part"\nrename "{path.name}.part" "{path.name}"\n'
    try:
        result = subprocess.run([*command, '--', f"{target['username']}@{host}"], input=batch, cwd=path.parent, capture_output=True, text=True,
                                timeout=TIMEOUT, check=False)
    except FileNotFoundError:
        raise ScheduleError('Install the package openssh-client on this server first.') from None
    except subprocess.TimeoutExpired:
        raise ScheduleError('The backup server could not be reached.') from None
    if result.returncode:
        text = result.stderr.lower()
        raise ScheduleError(next((message for words, message in SFTP_ERRORS if words in text), 'The backup server could not be reached.'))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_arguments, **_named):
        return None  # A password never goes to another address.


def _webdav(target, path, opener=None):
    login = base64.b64encode(f"{target['username']}:{target['password']}".encode('utf-8')).decode('ascii')
    request = urllib.request.Request(f"{target['url']}/{path.name}", data=path.read_bytes(), method='PUT',
                                     headers={'Authorization': 'Basic ' + login, 'Content-Type': 'application/json', 'User-Agent': 'ProxyPermit'})
    try:
        with (opener or urllib.request.build_opener(_NoRedirect)).open(request, timeout=TIMEOUT) as answer:
            if answer.status in (200, 201, 204):
                return
            code = answer.status
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
    except (OSError, ValueError) as error:
        raise ScheduleError('The certificate of the backup server could not be verified.' if isinstance(getattr(error, 'reason', None), ssl.SSLCertVerificationError)
                            else explain(error, 'The backup server could not be reached.')) from None
    raise ScheduleError({401: 'The backup server refused the user name or password.', 403: 'The account may not write in the folder on the backup server.',
                         404: 'The folder on the backup server does not exist.', 409: 'The folder on the backup server does not exist.',
                         507: 'The backup server is full.'}.get(code, 'The backup server did not accept the file.'))


def send(target, path, key, known):
    """Copy one finished backup to the other system. Nothing is ever removed there."""
    if target['kind'] == 'sftp':
        _sftp(target, Path(path), key, known)
    else:
        _webdav(target, Path(path))


def public(value):
    """The settings for the browser, without the key and the password."""
    if value is None:
        return None
    target = value['target']
    if target:
        target = {name: item for name, item in target.items() if name != 'password'}
        if target['kind'] == 'sftp':
            target['fingerprint'] = fingerprint(target['hostKey'])
    return dict({name: item for name, item in value.items() if name != 'protection'}, target=target)
