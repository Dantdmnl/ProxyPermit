"""Send visitors who type http:// to the secure address of the console. Nothing else is served there."""
import asyncio
import json
import re
from pathlib import Path

from .tinyproxy import atomic_write

PORT = 80
MAX_HEAD = 8192
HEAD_SECONDS = 5
CONNECTIONS = 100
HOST = re.compile(r'([A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]{2,45}\])(?::\d{1,5})?')
TARGET = re.compile(r'/[!-~]{0,2047}')
LOOPBACK = ('127.', 'localhost', '::1')


def listener(env):
    """(address, port) of the console when it answers over HTTPS itself, otherwise the reason why not."""
    override = env.get('GUNICORN_USE_TLS', '').lower()
    if not (override in ('true', '1', 'yes') or (not override and env.get('MANAGER_SCHEME', 'http').lower() == 'https')):
        return None, 'First let the console use HTTPS. Behind a reverse proxy, set the redirect on that proxy.'
    bind = env.get('APP_BIND') or env.get('GUNICORN_BIND') or f"{env.get('MANAGER_BIND', '127.0.0.1')}:{env.get('MANAGER_PORT', '8080')}"
    host, _, port = bind.rpartition(':')
    host = host.strip('[]')
    if not host or not port.isdigit() or not 1 <= int(port) <= 65535 or int(port) == PORT:
        return None, 'The address of the console does not allow a redirect.'
    if host.startswith(LOOPBACK):
        return None, 'The console can only be reached from the server itself, so nobody needs a redirect.'
    return (host, int(port)), None


def location(host, target, port):
    """The secure address for a request, or None when the request is not usable."""
    match = HOST.fullmatch(host)
    if not match or not TARGET.fullmatch(target):
        return None
    return f"https://{match[1]}{'' if port == 443 else f':{port}'}{target}"


def answer(head, port):
    """The complete response to the first part of a request."""
    lines = head.decode('latin-1').split('\r\n')
    words = lines[0].split(' ')
    hosts = [line.partition(':')[2].strip() for line in lines[1:] if line.lower().startswith('host:')]
    address = location(hosts[0], words[1], port) if len(words) == 3 and words[2].startswith('HTTP/1.') and len(hosts) == 1 else None
    if address is None:
        status, extra = '400 Bad Request', ''
    elif words[0] not in ('GET', 'HEAD'):
        # Something was already sent without encryption. Do not let it look as if that is fine.
        status, extra = '405 Method Not Allowed', 'Allow: GET, HEAD\r\n'
    else:
        # Temporary, so that a browser does not remember it after the redirect is turned off.
        status, extra = '302 Found', f'Location: {address}\r\n'
    return f'HTTP/1.1 {status}\r\n{extra}Cache-Control: no-store\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'.encode('ascii')


async def start(host, port, listen=PORT):
    """Listen and answer. A slow or silent client is dropped after a few seconds."""
    active = 0

    async def serve(reader, writer):
        nonlocal active
        active += 1
        try:
            if active <= CONNECTIONS:
                head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), HEAD_SECONDS)
                writer.write(answer(head, port))
                await asyncio.wait_for(writer.drain(), HEAD_SECONDS)
        except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            active -= 1
            writer.close()
    return await asyncio.start_server(serve, host, listen, limit=MAX_HEAD, reuse_address=True)


def read_state(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def write_state(path, **state):
    atomic_write(path, json.dumps(state), 0o600)
