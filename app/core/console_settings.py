"""Server settings that system administrators change in the console.

A value saved here goes before the same name in .env, which only root can write.
Everything that is not listed in VALID stays a matter of .env.
"""
import json
import os
import stat
from pathlib import Path
from urllib.parse import urlsplit

from . import update_check
from .tinyproxy import atomic_write

NAME = 'console-settings.json'
MAX_SIZE = 16384


def _source(value):
    return not value or not update_check.settings({'UPDATE_SOURCE': value})['invalid']


def _one_of(*choices):
    return lambda value: value in choices


def _number(name):
    low, high = RANGES[name]
    return lambda value: value.isascii() and value.isdecimal() and len(value) <= 9 and low <= int(value) <= high


def _contact(value):
    return len(value) <= 300 and (not value or value.isprintable())


def _link(value):
    if not value:
        return True
    try:
        parts = urlsplit(value)
        return bool(len(value) <= 512 and value.isascii() and value.isprintable() and ' ' not in value and parts.scheme == 'https'
                    and parts.hostname and not parts.username and not parts.password)
    except ValueError:
        return False


RANGES = {
    'AUTH_LOGIN_MAX_ATTEMPTS': (1, 100),
    'AUTH_LOGIN_WINDOW_SECONDS': (10, 86400),
    'AUTH_LOGIN_LOCKOUT_SECONDS': (10, 86400),
    'AUTH_LOGIN_MAX_LOCKOUT_SECONDS': (10, 604800),
    'AUDIT_LOG_RETENTION_DAYS': (1, 3650),
    'LOG_RETENTION_DAYS': (1, 3650),
    'PROXY_TRAFFIC_RETENTION_DAYS': (1, 3650),
}
RETENTION = ('AUDIT_LOG_RETENTION_DAYS', 'LOG_RETENTION_DAYS', 'PROXY_TRAFFIC_RETENTION_DAYS')
SWITCH = _one_of('true', 'false')
# Settings that a running console applies at once, with their default value.
LIVE = {
    'AUTH_LOGIN_RATE_LIMIT_ENABLED': (SWITCH, 'true'),
    'AUTH_LOGIN_MAX_ATTEMPTS': (_number('AUTH_LOGIN_MAX_ATTEMPTS'), '5'),
    'AUTH_LOGIN_WINDOW_SECONDS': (_number('AUTH_LOGIN_WINDOW_SECONDS'), '300'),
    'AUTH_LOGIN_LOCKOUT_SECONDS': (_number('AUTH_LOGIN_LOCKOUT_SECONDS'), '120'),
    'AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED': (SWITCH, 'false'),
    'AUTH_LOGIN_MAX_LOCKOUT_SECONDS': (_number('AUTH_LOGIN_MAX_LOCKOUT_SECONDS'), '900'),
    'LOG_IP_MODE': (_one_of('masked', 'hash', 'full'), 'masked'),
    'SIGNIN_IP_MODE': (_one_of('', 'masked', 'hash', 'full'), ''),
    'AUDIT_ENTRY_MODE': (_one_of('hash', 'preview', 'full'), 'hash'),
    'PRIVACY_CONTACT': (_contact, ''),
    'PRIVACY_POLICY_URL': (_link, ''),
    # Applied by the hourly retention services, not by the console itself.
    'AUDIT_LOG_RETENTION_DAYS': (_number('AUDIT_LOG_RETENTION_DAYS'), '30'),
    'LOG_RETENTION_DAYS': (_number('LOG_RETENTION_DAYS'), '30'),
    'PROXY_TRAFFIC_RETENTION_DAYS': (_number('PROXY_TRAFFIC_RETENTION_DAYS'), '7'),
}
VALID = {'UPDATE_CHECK': SWITCH, 'UPDATE_SOURCE': _source, **{name: valid for name, (valid, _) in LIVE.items()}}


def clean(values):
    """The known settings with a valid value; anything else falls back to .env."""
    if not isinstance(values, dict):
        return {}
    return {key: value for key, value in values.items()
            if key in VALID and isinstance(value, str) and VALID[key](value)}


def location(session_state):
    return Path(session_state).with_name(NAME)


def read(path, owner=None):
    """Read the saved settings; root also passes the only account that may have written them."""
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    except FileNotFoundError:
        return {}
    with os.fdopen(descriptor, encoding='utf-8') as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE
                or (owner is not None and (info.st_uid != owner or info.st_nlink != 1 or info.st_mode & 0o022))):
            raise ValueError('The saved console settings are not a private file.')
        return clean(json.load(source))


def write(path, values):
    atomic_write(path, json.dumps(clean(values), indent=2), 0o600)


def effective(environment, path, owner=None):
    return {**environment, **read(path, owner)}


class Live:
    """The saved values in this process; every worker notices a change at its next request."""

    def __init__(self):
        self.values, self.seen = {}, None

    def refresh(self, path):
        """Read the file again after it changed. Returns whether a value is different now."""
        try:
            info = os.stat(path)
            seen = str(path), info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            seen = None
        if seen == self.seen:
            return False
        try:
            values = {name: value for name, value in read(path).items() if name in LIVE}
        except ValueError:
            self.seen = seen  # A damaged file is reported once, not at every request.
            raise
        changed = values != self.values
        self.values, self.seen = values, seen
        return changed

    def get(self, name, default=''):
        return self.values[name] if name in self.values else os.getenv(name, default)

    def shown(self, name):
        """The value in use, as the console shows it; an unusable value in .env means the default."""
        valid, default = LIVE[name]
        value = self.get(name, default).strip()
        if name in RANGES and name not in RETENTION:
            try:
                return str(min(max(int(value), RANGES[name][0]), RANGES[name][1]))
            except ValueError:
                return default
        value = value if name.startswith('PRIVACY_') else value.lower()
        return value if valid(value) else default


live = Live()
