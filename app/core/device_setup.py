"""The file with which browsers and devices set up the proxy themselves (PAC): its settings, contents and address."""
import ipaddress
import json
import re
from pathlib import Path

from .proxy_health import probe_settings
from .tinyproxy import atomic_write

PATHS = ('/proxy.pac', '/wpad.dat')  # The second name is what a device looks for by itself (WPAD).
TYPE = 'application/x-ns-proxy-autoconfig'
PRIVATE = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
MAX_DIRECT = 200
NAME = re.compile(r'(?=.{1,253}\Z)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)*[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?')

# Written for the oldest engine that still reads such a file: the one of Windows itself (WinHTTP).
SCRIPT = '''// Made by ProxyPermit. Change it in the console.
function FindProxyForURL(url, host) {
  var names = %(names)s;
  var networks = %(networks)s;
  var i, end;
  host = host.toLowerCase().replace(/\\.$/, "");
  if (host.indexOf(":") < 0 && isPlainHostName(host)) return "DIRECT";
  if (/^\\d+\\.\\d+\\.\\d+\\.\\d+$/.test(host)) {
    for (i = 0; i < networks.length; i++) {
      if (isInNet(host, networks[i][0], networks[i][1])) return "DIRECT";
    }
  }
  for (i = 0; i < names.length; i++) {
    end = "." + names[i];
    if (host === names[i] || (host.length > end.length && host.substring(host.length - end.length) === end)) return "DIRECT";
  }
  return "%(proxy)s";
}
'''


def _host(text):
    """A name or address as it appears in a URL, or None."""
    try:
        address = ipaddress.ip_address(text.strip('[]') if text.startswith('[') and text.endswith(']') else text)
        return None if address.is_unspecified or address.is_loopback or getattr(address, 'scope_id', None) else \
            f'[{address}]' if address.version == 6 else str(address)
    except ValueError:
        pass
    text = text.lower().rstrip('.')
    # Only digits and dots is a mistyped address, not a name.
    return text if NAME.fullmatch(text) and not re.fullmatch(r'[0-9.]+', text) and text != 'localhost' else None


def address(text):
    """(host, port) of the proxy; the port is None when it follows Tinyproxy."""
    text = text.strip()
    match = re.fullmatch(r'(\[[^\]]+\]|[^:]+)(?::(\d{1,5}))?', text)
    host = _host(match[1]) if match else _host(text)
    port = int(match[2]) if match and match[2] else None
    if host is None or (port is not None and not 1 <= port <= 65535):
        raise ValueError('Enter the address of the proxy as devices reach it, for example proxy.example.com or 192.0.2.10.')
    return host, port


def exception(text):
    """One destination that devices reach without the proxy: a domain with its subdomains, or an IPv4 network."""
    text = text.strip().lower()
    if re.fullmatch(r'[0-9./]+', text):
        try:
            return str(ipaddress.IPv4Network(text, strict=False))
        except ValueError:
            return None
    name = re.sub(r'^\*?\.', '', text).rstrip('.')
    if not name.isascii():
        try:
            name = name.encode('idna').decode('ascii')
        except UnicodeError:
            return None
    return name if NAME.fullmatch(name) else None


class ExceptionError(ValueError):
    def __init__(self, line):
        super().__init__('Line {0} is not a domain or an IPv4 network.')
        self.line = line


def clean(value):
    if (not isinstance(value, dict) or not isinstance(value.get('address'), str) or len(value['address']) > 300
            or not isinstance(value.get('direct'), list) or any(not isinstance(item, str) or len(item) > 300 for item in value['direct'])
            or type(value.get('fallback')) is not bool):
        raise ValueError('Invalid input.')
    host, port = address(value['address'])
    direct: list[str] = []
    for number, item in enumerate(value['direct'], 1):
        if item.strip():
            entry = exception(item)
            if entry is None:
                raise ExceptionError(number)
            if entry not in direct:
                direct.append(entry)
    if len(direct) > MAX_DIRECT:
        raise ValueError('Use at most 200 exceptions.')
    return dict(address=host + (f':{port}' if port else ''), direct=direct, fallback=value['fallback'])


def read(path):
    """The settings, or None when no file is offered."""
    try:
        return clean(json.loads(Path(path).read_text(encoding='utf-8')))
    except FileNotFoundError:
        return None


def write(path, value):
    if value is None:
        Path(path).unlink(missing_ok=True)
    else:
        atomic_write(path, json.dumps(clean(value)), 0o600)


def proxy_port(configuration):
    try:
        return probe_settings(configuration)[0]
    except (OSError, ValueError):
        return 3128


def script(settings, port):
    """The file itself. Every value was checked, so nothing in it can become code."""
    host, chosen = address(settings['address'])
    networks = [ipaddress.IPv4Network(item) for item in settings['direct'] if '/' in item]
    return SCRIPT % dict(names=json.dumps([item for item in settings['direct'] if '/' not in item]),
                         networks=json.dumps([[str(network.network_address), str(network.netmask)] for network in networks]),
                         proxy=f'PROXY {host}:{chosen or port}' + ('; DIRECT' if settings['fallback'] else ''))
