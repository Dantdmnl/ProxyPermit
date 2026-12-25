"""Send new audit records to the log server. Runs every minute, after an administrator turned it on."""
import json
import logging
import os
import sys
import time
from pathlib import Path

from ..core import audit_forward
from ..core.files import file_lock
from ..core.tinyproxy import atomic_write

SETTINGS, STATE = 'audit-forward.json', 'audit-forward-state.json'
logger = logging.getLogger('proxypermit.audit-forward')


def folder():
    return Path(os.getenv('SESSION_STATE_FILE', '/var/lib/proxypermit/sessions.json')).parent


def audit_file():
    return os.getenv('AUDIT_LOG_PATH', '/var/log/proxypermit/audit.log')


def run(now=None, settings=None, wait=0.0, sender=audit_forward.send):
    """Returns whether delivery worked, or None when forwarding is off."""
    now, base = time.time() if now is None else now, folder()
    settings = settings or audit_forward.read(base / SETTINGS)
    if settings is None:
        return None
    with file_lock(str(base / STATE) + '.lock', timeout=wait):
        state = audit_forward.read_state(base / STATE)
        before = state.get('error'), state.get('lost')
        worked = audit_forward.deliver(settings, audit_file(), state, now, sender)
        atomic_write(base / STATE, json.dumps(state), 0o600)
    if state['error'] and state['error'] != before[0]:
        logger.warning('Audit records are waiting: %s', state['error'])
    elif worked and before[0]:
        logger.info('Audit records are being sent again.')
    if state.get('lost') != before[1]:
        logger.warning('Audit records expired or were removed before they could be sent.')
    return worked


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')
    try:
        run()
    except TimeoutError:
        return 0  # The previous delivery is still running.
    except (OSError, ValueError) as error:
        logger.error('Audit records could not be sent: %s', type(error).__name__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
