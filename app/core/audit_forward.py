"""Send the audit log to a central log server as syslog messages (RFC 5424) with the record as JSON."""
import json
import re
import socket
import ssl
from pathlib import Path

from .audit import audit_lock, audit_paths, open_audit, record_time
from .connection import explain
from .notifications import HOST
from .tinyproxy import atomic_write

PROTOCOLS = ('tls', 'tcp', 'udp')
TIMEOUT = 10
BATCH = 5000  # Records per delivery; the rest follows a minute later.
MAX_CA = 64 * 1024
MAX_DATAGRAM = 65000
FACILITY = 13  # Log audit.
SEVERITY = dict(ERROR=3, WARNING=4)
STAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z')


class ForwardError(ValueError):
    """The message is shown to the administrator."""


def _context(ca):
    """Trust the given CA only, or the certificates of the operating system."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if ca:
        context.load_verify_locations(cadata=ca)
    else:
        context.load_default_certs()
    return context


def clean(data):
    if not isinstance(data, dict):
        raise ForwardError('Invalid settings for the log server.')
    host, port, protocol = data.get('host'), data.get('port'), data.get('protocol')
    ca, newline = data.get('ca', ''), data.get('newline', False)
    if not isinstance(host, str) or not HOST.fullmatch(host.strip()):
        raise ForwardError('Enter the name of the log server.')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ForwardError('Enter a port between 1 and 65535.')
    if protocol not in PROTOCOLS:
        raise ForwardError('Choose how the audit log is sent.')
    if not isinstance(ca, str) or len(ca) > MAX_CA or type(newline) is not bool:
        raise ForwardError('Invalid settings for the log server.')
    ca = ca.strip() if protocol == 'tls' else ''
    if 'PRIVATE KEY' in ca:
        raise ForwardError('Leave out the private key. Paste the CA certificate only.')
    if ca:
        try:
            if not ca.isascii() or not _context(ca).get_ca_certs():
                raise ValueError
        except (ValueError, ssl.SSLError):
            raise ForwardError('This is not a valid CA certificate.') from None
    return dict(host=host.strip(), port=port, protocol=protocol, ca=ca, newline=newline and protocol != 'udp')


def read(path):
    """The saved settings with the time from which records are sent, or None when forwarding is off."""
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    since = value.get('since') if isinstance(value, dict) else None
    return dict(clean(value), since=float(since) if type(since) in (int, float) else 0.0)


def write(path, value):
    atomic_write(path, json.dumps(value), 0o600)


def read_state(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def syslog(record):
    """One RFC 5424 message. JSON in plain ASCII needs no byte order mark, which many receivers cannot read."""
    def header(value, maximum):
        return re.sub(r'[^!-~]', '', str(value or ''))[:maximum] or '-'
    stamp = str(record.get('timestamp'))
    # The field "message" repeats the other fields as text.
    body = json.dumps({key: value for key, value in record.items() if key != 'message'} if 'event' in record else record)
    priority = FACILITY * 8 + SEVERITY.get(record.get('level'), 6)
    return (f"<{priority}>1 {stamp if STAMP.fullmatch(stamp) else '-'} {header(record.get('node'), 255)} proxypermit - "
            f"{header(record.get('event'), 32)} - {body}").encode('ascii')


def send(settings, records, timeout=TIMEOUT):
    """Deliver every record or raise ForwardError. UDP gives no sign that a message was lost."""
    messages, address = [syslog(record) for record in records], (settings['host'], settings['port'])
    connected = False
    try:
        if settings['protocol'] == 'udp':
            family, kind, number, _, target = socket.getaddrinfo(*address, type=socket.SOCK_DGRAM)[0]
            with socket.socket(family, kind, number) as connection:
                for message in messages:
                    connection.sendto(message[:MAX_DATAGRAM], target)
            return
        with socket.create_connection(address, timeout=timeout) as plain:
            connected = True
            if settings['protocol'] == 'tls':
                with _context(settings['ca']).wrap_socket(plain, server_hostname=settings['host']) as secure:
                    _stream(secure, messages, settings['newline'])
            else:
                _stream(plain, messages, settings['newline'])
    except ssl.SSLCertVerificationError:
        raise ForwardError('The certificate of the log server could not be verified.') from None
    except (ssl.SSLError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
        raise ForwardError('The log server closed the connection. Check the port and the protocol, and whether it asks for a client certificate.') from None
    except (OSError, ValueError) as error:
        if connected and isinstance(error, TimeoutError):  # For example TLS to a port that expects plain text.
            raise ForwardError('The log server accepted the connection but does not answer. Check the port and the protocol.') from None
        raise ForwardError(explain(error, 'The log server could not be reached.')) from None


def _stream(connection, messages, newline):
    connection.sendall(b''.join(message + b'\n' if newline else b'%d %s' % (len(message), message) for message in messages))
    # Syslog has no receipt. A server that refuses the messages closes the connection, and that shows here.
    connection.settimeout(1)
    try:
        if not connection.recv(1):
            raise ConnectionResetError
    except TimeoutError:
        pass


def pending(path, last=None, since=0.0):
    """(records after the last one that was sent, whether that one was found), oldest first."""
    parts, found, marker = [], False, f'"id": "{last}"'.encode('ascii')
    with audit_lock(path):  # Rotation would move records between the files while they are read.
        for source in audit_paths(path):
            try:
                with open_audit(source) as handle:
                    data = handle.read()
            except FileNotFoundError:
                continue
            position = data.rfind(marker) if last else -1
            if position >= 0:
                end, found = data.find(b'\n', position), True
                parts.append(data[end + 1:] if end >= 0 else b'')
                break
            parts.append(data)
    result = []
    for line in b''.join(reversed(parts)).splitlines():
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(record, dict) and (found or (record_time(record.get('timestamp')) or 0) > since):
            result.append(record)
    return result, found


def deliver(settings, path, state, now, sender=send):
    """Send what is waiting and update the state. Returns whether that worked."""
    records, found = pending(path, state.get('last'), state.get('time', settings['since']))
    # An old record that was already sent may expire. One that still had to be sent may not go unnoticed.
    if state.get('last') and not found and state.get('waiting'):
        state['lost'] = int(now)
    batch = records[:BATCH]
    state['checked'] = int(now)
    try:
        if batch:
            sender(settings, batch)
            state.update(last=batch[-1].get('id'), time=record_time(batch[-1].get('timestamp')) or now, sent=int(now))
        elif state.get('failed'):
            sender(settings, [])
    except ForwardError as error:
        state.update(failed=state.get('failed') or int(now), error=str(error), waiting=len(records))
        return False
    state.update(failed=None, error=None, waiting=len(records) - len(batch))
    return True
