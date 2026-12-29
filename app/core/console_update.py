"""Shared state between the console and the root job that installs a signed release."""
import json
from pathlib import Path
import re
import subprocess

from . import cluster
from .management_https import root_text

CAPABILITY = Path('/etc/proxypermit/console-update.json')
REQUEST = Path('/var/lib/proxypermit/console-update-request.json')
RESULT_FOLDER = Path('/run/proxypermit-console-update')
RESULT = RESULT_FOLDER / 'result.json'
UNIT = 'proxypermit-console-update.service'
COMMAND = ['sudo', '-n', '/usr/bin/systemctl', 'start', '--no-block', UNIT]
SIGNERS = Path(__file__).resolve().parents[2] / 'deploy/release-signers'
PHASES = ('running', 'prepared', 'complete', 'failed')
PLAN_LIFETIME = 1800
# The unit stops a job after this time; the console then reports it as interrupted.
JOB_TIMEOUT = 3600


def available():
    try:
        return json.loads(root_text(CAPABILITY)) == {'version': 1}
    except (OSError, ValueError):
        return False


def signing_key():
    try:
        return any(line.strip() and not line.lstrip().startswith('#')
                   for line in SIGNERS.read_text(encoding='utf-8').splitlines())
    except (OSError, UnicodeError):
        return False


def obstacle():
    """Why this node cannot update from the console, or None."""
    if cluster.reserved():
        return 'protected-cluster'
    if not available():
        return 'unavailable'
    return None if signing_key() else 'no-signing-key'


def unit_busy():
    try:
        result = subprocess.run(['/usr/bin/systemctl', 'show', '--property=ActiveState', '--value', UNIT],
                                check=True, capture_output=True, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        return True  # A server that is this busy is most likely still working on it.
    return result.stdout.strip() not in ('inactive', 'failed')


def result():
    try:
        value = json.loads(root_text(RESULT, 65536))
    except FileNotFoundError:
        return None
    if (not isinstance(value, dict) or not re.fullmatch(r'[0-9a-f]{32}', str(value.get('id', '')))
            or value.get('phase') not in PHASES or value.get('action') not in ('prepare', 'install')
            or not isinstance(value.get('version'), str) or type(value.get('created')) is not int):
        raise ValueError('Invalid console update status.')
    return value


def job():
    """The last job; one that stopped without a result is shown as interrupted."""
    value = result()
    if value and value['phase'] == 'running' and not unit_busy():
        value = result() or value  # It may have finished between the two reads.
        if value['phase'] == 'running':
            value = {**value, 'phase': 'failed', 'error': 'interrupted'}
    return value
