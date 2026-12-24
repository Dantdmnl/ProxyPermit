"""Server settings that system administrators change in the console.

A value saved here goes before the same name in .env, which only root can write.
Everything that is not listed in VALID stays a matter of .env.
"""
import json
import os
import stat
from pathlib import Path

from . import update_check
from .tinyproxy import atomic_write

NAME = 'console-settings.json'
MAX_SIZE = 16384


def _source(value):
    return not value or not update_check.settings({'UPDATE_SOURCE': value})['invalid']


VALID = {'UPDATE_CHECK': lambda value: value in ('true', 'false'), 'UPDATE_SOURCE': _source}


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
