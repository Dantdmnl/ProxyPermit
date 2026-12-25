"""Read-only measurements of this node in the text format of Prometheus, and the token that gives access to them."""
import hashlib
import json
import re
import secrets
import socket
import time
from pathlib import Path

from .proxy_health import probe_settings
from .tinyproxy import atomic_write

PREFIX = 'proxypermit_'
TOKEN = re.compile(r'ppm_[A-Za-z0-9_-]{43}')
# Name: (type, explanation).
FAMILIES = {
    'build_info': ('gauge', 'Version and role of this node; the value is always 1.'),
    'check_ok': ('gauge', 'Whether a health check passes: 1 is good, 0 needs attention. A check without a result is left out.'),
    'filter_rules': ('gauge', 'Number of active rules in the filter list.'),
    'filter_changed_timestamp_seconds': ('gauge', 'When the filter list last changed.'),
    'filter_list_domains': ('gauge', 'Domains from subscribed filter lists that are active.'),
    'certificate_expires_timestamp_seconds': ('gauge', 'When a certificate expires.'),
    'disk_free_ratio': ('gauge', 'Free part of the fullest disk that ProxyPermit writes to.'),
    'virtual_ip_active': ('gauge', 'Whether this node has the virtual IP address.'),
    'tinyproxy_open_connections': ('gauge', 'Connections that are open now.'),
    'tinyproxy_requests_total': ('counter', 'Requests since Tinyproxy started.'),
    'tinyproxy_denied_connections_total': ('counter', 'Requests blocked by the filter or the access list, since Tinyproxy started.'),
    'tinyproxy_refused_connections_total': ('counter', 'Connections refused because of high load, since Tinyproxy started.'),
    'tinyproxy_bad_connections_total': ('counter', 'Connections that failed, since Tinyproxy started.'),
}
STATISTICS = {'tinyproxy_open_connections': r'open connections', 'tinyproxy_requests_total': r'(?:total|number of) requests',
              'tinyproxy_denied_connections_total': r'denied connections', 'tinyproxy_refused_connections_total': r'refused(?: connections)?(?: \(high load\)| due to high load)?',
              'tinyproxy_bad_connections_total': r'bad connections'}


def statistics(configuration, timeout=2):
    """Tinyproxy's own counters. Empty when the filter does not allow its statistics page."""
    try:
        port, host = probe_settings(configuration)
        with socket.create_connection(('127.0.0.1', port), timeout=timeout) as connection:
            connection.sendall(f'GET http://{host}/ HTTP/1.0\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode('ascii'))
            received, until = bytearray(), time.monotonic() + timeout
            while len(received) < 256 * 1024 and time.monotonic() < until and (chunk := connection.recv(16384)):
                received.extend(chunk)
    except (OSError, ValueError, UnicodeError):
        return {}
    page = received.decode('utf-8', 'replace')
    if not re.match(r'HTTP/1\.[01] 200 ', page):
        return {}
    text = re.sub(r'\s+', ' ', re.sub(r'<style.*?</style>|<[^>]*>', ' ', page, flags=re.DOTALL))
    found = {name: re.search(rf'\b{label}\s*:?\s*(\d{{1,18}})\b', text, re.IGNORECASE) for name, label in STATISTICS.items()}
    return {name: int(match[1]) for name, match in found.items() if match}


def _label(value):
    return str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


def render(samples):
    """samples: (name, labels, value) with a name from FAMILIES. Unknown values (None) are left out."""
    lines = []
    for name, (kind, explanation) in FAMILIES.items():
        rows = [(labels, value) for item, labels, value in samples if item == name and value is not None]
        if rows:
            lines += [f'# HELP {PREFIX}{name} {explanation}', f'# TYPE {PREFIX}{name} {kind}']
            for labels, value in rows:
                inside = ','.join(f'{key}="{_label(text)}"' for key, text in labels.items())
                lines.append(PREFIX + name + (f'{{{inside}}}' if inside else '') + f' {value}')
    return '\n'.join(lines) + '\n'


def _digest(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()  # A long random token needs no slow hash.


def clean(value):
    if (not isinstance(value, dict) or not isinstance(value.get('token'), str) or not re.fullmatch(r'[0-9a-f]{64}', value['token'])
            or type(value.get('created')) is not int):
        raise ValueError('Invalid access to measurements.')
    return dict(token=value['token'], created=value['created'])


def read(path):
    """The saved access, or None when measurements are off or the file is damaged."""
    try:
        return clean(json.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return None


def create(path):
    """Replace the token. Only its digest is saved, so it can be shown just once."""
    token = 'ppm_' + secrets.token_urlsafe(32)
    write(path, dict(token=_digest(token), created=int(time.time())))
    return token


def write(path, value):
    atomic_write(path, json.dumps(value), 0o600)


def remove(path):
    Path(path).unlink(missing_ok=True)


def allowed(saved, header):
    """Whether an Authorization header holds the token."""
    kind, _, token = (header or '').partition(' ')
    return bool(saved and kind.lower() == 'bearer' and TOKEN.fullmatch(token.strip())
                and secrets.compare_digest(saved['token'], _digest(token.strip())))
