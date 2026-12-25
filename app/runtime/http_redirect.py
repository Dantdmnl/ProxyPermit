"""The redirect from http:// to https://. systemd starts it when an administrator turned it on."""
import asyncio
import errno
import logging
import os
import re
import sys
from pathlib import Path

from ..core import http_redirect

SETTINGS, STATE = 'http-redirect.json', 'http-redirect-state.json'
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


async def run(listen=http_redirect.PORT, pause=2.0):
    """Listen until the administrator turns it off."""
    enabled, state = folder() / SETTINGS, folder() / STATE
    server, reported, wait = None, None, 0.0
    try:
        while enabled.is_file():
            if server is None and wait <= 0:
                address, error = http_redirect.listener(environment())
                if address:
                    try:
                        server = await http_redirect.start(*address, listen=listen)
                    except OSError as problem:
                        error = reason(problem)
                if (error, bool(server)) != reported:
                    reported = error, bool(server)
                    http_redirect.write_state(state, listening=bool(server), error=error)
                    (logger.info if server else logger.warning)(error or 'The redirect to HTTPS is active.')
                wait = RETRY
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
        logger.error('The redirect stopped: %s', type(error).__name__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
