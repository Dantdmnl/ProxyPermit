"""Check a name and password with a RADIUS server, for example Microsoft NPS or FreeRADIUS.

An attribute in the answer decides the role. Every request and every answer carries
a Message-Authenticator, so nobody on the network can turn a refusal into access
(CVE-2024-3596). This module knows nothing about sessions: app.web.radius keeps those.
"""
import io
import ipaddress
import json
import math
import re
import socket
import threading
import time
from pathlib import Path

from .connection import explain
from .oidc import CompanyError, role_values
from .tinyproxy import atomic_write

ATTRIBUTES = {'Filter-Id': 11, 'Class': 25}
DICTIONARY = '''ATTRIBUTE User-Name 1 string
ATTRIBUTE User-Password 2 octets
ATTRIBUTE NAS-IP-Address 4 ipaddr
ATTRIBUTE Filter-Id 11 octets
ATTRIBUTE Class 25 octets
ATTRIBUTE Calling-Station-Id 31 string
ATTRIBUTE NAS-Identifier 32 string
ATTRIBUTE NAS-Port-Type 61 integer
ATTRIBUTE Message-Authenticator 80 octets
'''
ACCEPT, REJECT, CHALLENGE = 2, 3, 11
RESEND = 5  # Seconds before the same request is sent again; the server recognizes it.
DOWN = 60  # A server that did not answer goes last for this long.
WAIT = (3, 60)
NAME = re.compile(r'[^\s<>"\'`]{1,64}')
HOST = re.compile(r'(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*')
SECRET = re.compile(r'[!-~]{16,255}')

_down: dict[tuple[str, int], float] = {}
_waiting = threading.BoundedSemaphore(2)  # Other requests keep working while servers are slow.


class RadiusError(CompanyError):
    """No usable answer; reason is a short code for the sign-in page and the audit log."""
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def _host(value):
    value = value.strip() if isinstance(value, str) else ''
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        # Four numbers that are not an address are a typing error, not a name.
        if len(value) > 253 or not HOST.fullmatch(value) or re.fullmatch(r'[0-9.]+', value):
            raise CompanyError('Enter the name or IP address of the RADIUS server.') from None
    return value.lower()


def _server(data, saved):
    if not isinstance(data, dict):
        raise CompanyError('Invalid input.')
    address, port, secret = _host(data.get('address')), data.get('port'), data.get('secret')
    if type(port) is not int or not 1 <= port <= 65535:
        raise CompanyError('Enter a port between 1 and 65535.')
    if secret == '':
        # Never use a saved secret for another server.
        secret = next((item['secret'] for item in saved if (item['address'], item['port']) == (address, port)), '')
        if not secret:
            raise CompanyError('Enter the shared secret of each server.')
    if not isinstance(secret, str) or not SECRET.fullmatch(secret):
        raise CompanyError('Use a shared secret of 16 to 255 letters, digits and symbols, without spaces.')
    return dict(address=address, port=port, secret=secret)


def clean(data, previous=None):
    """Validated settings, or None when RADIUS is off. An empty secret keeps the saved one."""
    if not isinstance(data, dict) or type(data.get('enabled')) is not bool:
        raise CompanyError('Invalid input.')
    if not data['enabled']:
        return None
    given = data.get('servers')
    if not isinstance(given, list) or not 1 <= len(given) <= 2:
        raise CompanyError('Enter one or two RADIUS servers.')
    servers = [_server(item, previous['servers'] if previous else []) for item in given]
    if len({(item['address'], item['port']) for item in servers}) != len(servers):
        raise CompanyError('The backup server is the same as the first server.')
    if not isinstance(data.get('attribute'), str) or data['attribute'] not in ATTRIBUTES:
        raise CompanyError('Choose the attribute that contains the role.')
    wait = data.get('wait')
    if type(wait) is not int or not WAIT[0] <= wait <= WAIT[1]:
        raise CompanyError('Enter a waiting time between 3 and 60 seconds.')
    return dict(servers=servers, attribute=data['attribute'], wait=wait, roles=role_values(data.get('roles')))


def read(path):
    try:
        saved = json.loads(Path(path).read_text(encoding='utf-8'))
        return clean(dict(saved, enabled=True)) if isinstance(saved, dict) else None
    except (OSError, ValueError, TypeError):
        return None  # Off, or fail closed: local accounts still work.


def write(path, value):
    if value is None:
        Path(path).unlink(missing_ok=True)
    else:
        atomic_write(path, json.dumps(value, indent=2), 0o600)


def public(value):
    """The settings for the browser, without the secrets."""
    return None if value is None else dict(value, servers=[dict(address=item['address'], port=item['port']) for item in value['servers']])


def _exchange(server, name, password, wait, client):
    """One request to one server. Returns the verified answer."""
    from pyrad import dictionary, packet
    try:
        family, _, _, _, address = socket.getaddrinfo(server['address'], server['port'], type=socket.SOCK_DGRAM)[0]
    except (OSError, UnicodeError):
        raise RadiusError('unavailable', 'The name of the RADIUS server could not be resolved.') from None
    problem = ('unavailable', 'The RADIUS server did not answer. Check the address, the port, the shared secret '
                              'and whether this node is registered as a client.')
    with socket.socket(family, socket.SOCK_DGRAM) as link:
        try:
            link.connect(address)  # Only accept datagrams from this server.
            source = link.getsockname()[0]
            request = packet.AuthPacket(code=packet.AccessRequest, secret=server['secret'].encode('ascii'),
                                        dict=dictionary.Dictionary(io.StringIO(DICTIONARY)), message_authenticator=True)
            request['User-Name'] = name
            request['User-Password'] = request.PwCrypt(password)
            request['NAS-Identifier'] = 'proxypermit'
            request['NAS-Port-Type'] = 5  # Virtual
            if family == socket.AF_INET:
                request['NAS-IP-Address'] = source
            if client:
                request['Calling-Station-Id'] = client
            data = request.RequestPacket()
            attempts = math.ceil(wait / RESEND)
            for _ in range(attempts):
                link.send(data)
                until = time.monotonic() + wait / attempts
                while (left := until - time.monotonic()) > 0:
                    link.settimeout(left)
                    try:
                        raw = link.recv(4096)
                    except TimeoutError:
                        break
                    try:
                        answer = request.CreateReply(packet=raw)
                        if request.VerifyReply(answer, raw, enforce_ma=True):
                            return answer
                        unsigned = request.VerifyReply(answer, raw)
                    except Exception:  # noqa: BLE001 - pyrad raises several types for a malformed datagram.
                        continue
                    # Keep listening: a forged datagram may arrive before the real answer.
                    problem = (('unsigned', 'The RADIUS server answered without a Message-Authenticator. Install its security updates.')
                               if unsigned else ('secret', 'The answer of the RADIUS server could not be verified. Check the shared secret.'))
        except OSError as error:
            problem = ('unavailable', explain(error, 'The RADIUS server could not be reached.'))
    raise RadiusError(*problem)


def ask(settings, name, password, client=''):
    """Whether the server accepts this password, the values of the role attribute, and which server answered.

    The backup server is only asked when the first one gives no usable answer: a refusal is final.
    """
    if not NAME.fullmatch(name) or not name.isprintable() or not password or '\0' in password or len(password.encode('utf-8')) > 128:
        return dict(accepted=False, values=[], server='-')
    if not _waiting.acquire(blocking=False):
        raise RadiusError('busy', 'Too many sign-ins are waiting for the RADIUS server. Try again in a moment.')
    try:
        now, failure = time.monotonic(), None
        for server in sorted(settings['servers'], key=lambda item: now < _down.get((item['address'], item['port']), 0)):
            key = (server['address'], server['port'])
            try:
                answer = _exchange(server, name, password, settings['wait'], client)
            except RadiusError as error:
                _down[key] = time.monotonic() + DOWN
                failure = failure or error
                continue
            _down.pop(key, None)
            if answer.code == CHALLENGE:
                raise RadiusError('challenge', 'The RADIUS server asked for an extra code. Use approval on a phone, or add the code to the password.')
            if answer.code not in (ACCEPT, REJECT):
                raise RadiusError('unavailable', 'The RADIUS server returned an unusable answer.')
            values = [value.decode('utf-8', 'replace') for value in answer.get(ATTRIBUTES[settings['attribute']], [])]
            return dict(accepted=answer.code == ACCEPT, values=values if answer.code == ACCEPT else [], server=server['address'])
        raise failure
    finally:
        _waiting.release()


def role_of(settings, values):
    """The highest role that one of the values gives, or None."""
    return next((role for role, wanted in settings['roles'].items() if set(wanted) & set(values)), None)
