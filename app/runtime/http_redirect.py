"""The service on port 80: the redirect to https:// and the file for devices. systemd starts it when one of them is on."""
import asyncio
import errno
import logging
import os
import re
import sys
from pathlib import Path

from ..core import device_setup, http_redirect

SETTINGS, STATE, DEVICES = 'http-redirect.json', 'http-redirect-state.json', 'device-setup.json'
UNIT = Path('/etc/systemd/system/proxypermit.service')
RETRY = 30
logger = logging.getLogger('proxypermit.http-redirect')


def folder():
    return Path(os.getenv('SESSION_STATE_FILE', '/var/lib/proxypermit/sessions.json')).parent


def environment():
    """The settings of the console, with the address that its own service may add."""
    env = dict(os.environ)
    try:
        text = UNIT.read_text(encoding='utf-8')
    except OSError:
        return env
    for key in ('GUNICORN_BIND', 'GUNICORN_USE_TLS'):
        match = re.search(rf'^Environment={key}=([^\r\n]+)$', text, re.M)
        if match and key not in env:
            env[key] = match[1]
    return env


def reason(error):
    if error.errno == errno.EADDRINUSE:
        return 'Another program on this server already uses port 80.'
    return 'Port 80 could not be opened. Review the system log.'


def stamp(path):
    try:
        found = Path(path).stat()
        return found.st_mtime_ns, found.st_size, found.st_ino
    except OSError:
        return None


class Devices:
    """The file for devices. It is made again when its settings or the port of Tinyproxy change."""
    def __init__(self):
        self.seen: object = object()
        self.content = None

    def read(self):
        settings, proxy = folder() / DEVICES, os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf')
        now = stamp(settings), stamp(proxy)
        if now != self.seen:
            try:
                chosen = device_setup.read(settings)
                self.content = device_setup.script(chosen, device_setup.proxy_port(proxy)).encode('ascii') if chosen else None
            except (OSError, ValueError):
                logger.exception('The settings of the file for devices cannot be read.')
                self.content = None
            self.seen = now
        return self.content


async def run(listen=http_redirect.PORT, pause=2.0):
    """Listen until the administrator turns both functions off."""
    redirect, state, devices = folder() / SETTINGS, folder() / STATE, Devices()
    server, opened, reported, busy, wait = None, None, None, None, 0.0
    answers = dict(port=None, devices=None)
    try:
        while redirect.is_file() or (folder() / DEVICES).is_file():
            content, wanted = devices.read(), redirect.is_file()
            address, error = http_redirect.listener(environment()) if wanted else (None, None)
            answers.update(port=address[1] if address else None, devices=content)
            # Devices use every address of this server, also a virtual IP that arrives later.
            place = ('',) if content is not None else (address[0],) if address else None
            if server and place != opened:
                server.close()
                server, wait = None, 0.0
            if server is None and place and wait <= 0:
                try:
                    server = await http_redirect.start(place[0] or None, lambda: (answers['port'], answers['devices']), listen=listen)
                    opened, busy = place, None
                except OSError as problem:
                    busy = reason(problem)
                wait = RETRY
            elif place is None or server:
                busy = None
            found = dict(listening=bool(server and address), error=error or (busy if wanted else None),
                         devices=bool(server and content is not None), devicesError=busy if content is not None else None)
            if found != reported:
                reported = found
                http_redirect.write_state(state, **found)
                problem = error or busy
                (logger.warning if problem else logger.info)(problem or 'Port 80 is active: %s.', *([] if problem else [
                    ' and '.join(name for name, on in (('the redirect to HTTPS', found['listening']), ('the file for devices', found['devices'])) if on) or 'nothing to do']))
            await asyncio.sleep(pause)
            wait -= pause
    finally:
        if server:
            server.close()
        state.unlink(missing_ok=True)


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        logger.error('The service on port 80 stopped: %s', type(error).__name__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
