"""On which day each own filter rule was last used.

Only that day is kept. There are no destinations, clients or numbers of requests in this record, and
it counts days with traffic: a standby node or a quiet weekend never makes a rule look unused.
"""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .filter_lists import own_part
from .native_filter import native_patterns, used_patterns
from .tinyproxy import atomic_write

NAME = 'rule-usage.json'
DAY, CATCH_UP, KEPT = 86400, 8, 400
REQUEST = re.compile(r'Request \(file descriptor \d+\): ([A-Z]+) (\S+)(?: HTTP/\d\.\d)?')
REFUSED = re.compile(r'Proxying refused on filtered domain "([^"\s]{1,255})"')
# An allowlist rule is used by an allowed request, a blocklist rule by a refused one. Tinyproxy records them at these levels.
LEVELS = {'allowlist': ('connect', 'info'), 'blocklist': ('notice', 'connect', 'info')}


def obstacle(mode, level):
    """Why the use of rules cannot be seen with this proxy configuration, or None."""
    if mode['filterMode'] == 'disabled':
        return 'disabled'
    if mode['filterURLs']:
        return 'urls'
    return None if level in LEVELS[mode['filterMode']] else 'silent'


def host_in(message, kind):
    """The destination in one line of Tinyproxy that can say something about the rules, or None."""
    if kind == 'blocklist':
        match = REFUSED.fullmatch(message)
        return match[1].lower() if match else None
    match = REQUEST.fullmatch(message)
    if not match:
        return None
    try:
        return (urlsplit('//' + match[2] if match[1] == 'CONNECT' else match[2]).hostname or '').lower() or None
    except ValueError:
        return None


def key(pattern):
    return hashlib.sha256(pattern.encode('utf-8')).hexdigest()[:32]


def load(folder):
    """The stored record, or an empty one when it is absent or damaged."""
    try:
        value = json.loads((Path(folder) / NAME).read_text(encoding='utf-8'))
        if (value['schema'] == 1 and type(value['read']) in (int, type(None)) and all(type(day) is int for day in value['days'])
                and all(isinstance(name, str) and len(row) == 2 and type(row[0]) is int and type(row[1]) in (int, type(None))
                        for name, row in value['rules'].items())):
            return dict(read=value['read'], days=value['days'], rules=value['rules'])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return dict(read=None, days=[], rules={})


def save(folder, state):
    atomic_write(Path(folder) / NAME, json.dumps(dict(schema=1, **state), separators=(',', ':')), 0o600)


def windows(read, now):
    """Periods within one day (UTC) that were not read yet; after a long pause only the last days."""
    now = int(now)
    start = now - now % DAY if read is None or read > now else max(read, now - CATCH_UP * DAY)
    while start < now:
        end = min(now, start - start % DAY + DAY)
        yield start, end
        start = end


def update(state, content, kind, hosts, moment, *, complete=True, case_sensitive=False, seconds=60):
    """The record after these destinations were asked for, and whether all rules could be compared in time."""
    today = moment // DAY
    rules = {key(pattern): pattern for pattern in native_patterns(own_part(content))}
    known = {name: state['rules'].get(name) or [today, None] for name in rules}
    open_ = [pattern for name, pattern in rules.items() if known[name][1] is None or known[name][1] < today]
    used, finished = used_patterns(open_, kind, hosts, case_sensitive=case_sensitive, seconds=seconds)
    for pattern in used:
        known[key(pattern)] = [known[key(pattern)][0], today]
    days = state['days']
    # A day only counts against a rule when everything that was asked for has been compared.
    if hosts and complete and finished and today not in days:
        days = sorted([*days, today])[-KEPT:]
    return dict(read=state['read'], days=days, rules=known), finished


def unused_days(state, pattern):
    """The first day a rule was seen, the last day it was used, and the days with traffic since then."""
    seen, used = state['rules'].get(key(pattern)) or (None, None)
    since = seen if used is None else max(seen, used)
    return seen, used, sum(day > since for day in state['days']) if since is not None else 0
