"""Check this node once and send the notifications that are due. Started every minute by a systemd timer.

It runs apart from the console, so it can also report that the console stopped.
"""
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from .. import __version__
from ..core import api_tokens, cluster, ha_certificates, management_tls, notifications, rule_expiry, rule_state, update_check
from ..core.accounts import load_accounts
from ..core.audit import open_audit, record_time
from ..core.files import file_lock
from ..core.filter_sources import FilterSources
from ..core.proxy_health import proxy_responsive
from ..core.tinyproxy import atomic_write
from . import audit_forward

logger = logging.getLogger('proxypermit.notify')
FOLDER = Path('/var/lib/proxypermit')
SETTINGS, STATE = 'notifications.json', 'notification-state.json'
CONTACT_WINDOW = 90  # The same window as the cluster overview.
MINIMUM_FREE = 0.05
SUMMARY_REQUEST = 'notification-summary-now'  # An administrator asked for the weekly summary.
AUDIT_TAIL = 512 * 1024
BLOCKED_WINDOW = CRASH_WINDOW = 15 * 60


def folder():
    path = os.getenv('SESSION_STATE_FILE')
    return Path(path).parent if path else FOLDER


def proxy():
    path = os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf')
    # A second attempt, so that a short restart is not a failure.
    return '' if proxy_responsive(path, 3) or proxy_responsive(path, 3) else 'There was no answer on the local proxy port.'


def crash():
    """systemd starts Tinyproxy again after a crash. It counts those starts until the next normal start or restart."""
    result = subprocess.run(('/usr/bin/systemctl', 'show', 'tinyproxy.service', '--property=NRestarts,ActiveEnterTimestampMonotonic'),
                            capture_output=True, text=True, timeout=5, check=True)
    values = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    recent = time.monotonic() - int(values['ActiveEnterTimestampMonotonic']) / 1e6 <= CRASH_WINDOW
    return ['Automatic restarts since the last normal start: {0}.', values['NRestarts']] if int(values['NRestarts']) and recent else ''


def console():
    result = subprocess.run(('/usr/bin/systemctl', 'is-active', 'proxypermit.service'), capture_output=True, text=True, timeout=5, check=False)
    return '' if result.stdout.strip() in ('active', 'reloading', 'activating') else 'The service proxypermit is not active.'


def disk():
    paths = {folder(), Path(os.getenv('AUDIT_LOG_PATH', '/var/log/proxypermit/audit.log')).parent}
    free = min(usage.free / usage.total for usage in map(shutil.disk_usage, paths))
    return ['Less than {0} percent is free.', str(int(MINIMUM_FREE * 100))] if free < MINIMUM_FREE else ''


def filter_lists():
    """Only what someone has to look at: a waiting version, or a list that fails for longer than a day."""
    sources = FilterSources(folder())
    if not sources.settings_path.is_file():
        return ''
    settings, state, now = sources.settings(), sources.state(), time.time()
    if state['applied'].get('error'):
        return 'The lists could not be applied to the proxy.'
    for source in settings['sources']:
        entry = state['sources'].get(source['id'], {})
        if source['enabled'] and entry.get('waiting'):
            return ['Changes of the list {0} wait for a review.', source['name']]
        if source['enabled'] and entry.get('error') and now - (entry.get('failing') or now) > 24 * 3600:
            return ['The list {0} could not be refreshed for a day.', source['name']]
    return ''


def ended_rules():
    """Rules that should have been removed, opened or closed: a draft or a failed publication holds them."""
    try:
        text = Path(os.getenv('WHITELIST_PATH', '/etc/tinyproxy/whitelist.txt')).read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        return ''
    now = time.time()
    count, late = len(rule_expiry.without_ended(text, now - 60)[1]), rule_state.late(text, now)
    if count:
        return ['Rules past their end time: {0}.', str(count)]
    return ['Rules that do not follow their hours: {0}.', str(late)] if late else ''


def forwarding():
    """Records that wait because the log server does not take them."""
    if not (folder() / audit_forward.SETTINGS).is_file():
        return ''
    return read_state(folder() / audit_forward.STATE).get('error') or ''


def backup_failure():
    """The reason why the last automatic backup was not made or sent."""
    if not (folder() / 'backup-schedule.json').is_file():
        return ''
    return read_state(folder() / 'backup-schedule-state.json').get('error') or ''


def protection():
    status = cluster.read_status()
    if status['state'] in ('not-configured', 'unknown'):
        return '' if status['state'] == 'not-configured' else 'The cluster status is not available.'
    if status.get('ownerLost'):
        return 'The node with the virtual IP has failed, and fencing has not confirmed that it is off. The other node does not take over yet, so clients may have no proxy.'
    return '' if status['state'] in ('protected', 'degraded') and all(status[key] for key in (
        'quorate', 'witnessConnected', 'fencingReady', 'policySafe')) else 'The other node may not be able to take over safely.'


def standby():
    status = cluster.read_status()
    if status['state'] not in ('protected', 'degraded') or 'standby' not in status:
        return '' if status['state'] == 'not-configured' else None
    return '' if status['standby'] == 'available' else 'The other node is off, in maintenance or excluded.'


def replication(name):
    try:
        return json.loads((folder() / f'ha-{name}.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None


def sync(now):
    role = os.getenv('PROXYPERMIT_HA_NODE')
    if role not in ('a', 'b') or not replication('peer'):
        return ''
    status = replication('replication-status') or {}
    if now - status.get('checked', 0) >= CONTACT_WINDOW or role == 'b' and status.get('state') != 'synchronized':
        return ['Last contact with the other node failed or is older than {0} seconds.', str(CONTACT_WINDOW)]
    return ''


def certificate(now):
    """The first certificate that needs attention, with its date."""
    console_certificate = management_tls.status(now=now)
    if console_certificate and console_certificate['state'] in ('due', 'expired'):
        return ['Management HTTPS: valid until {0}.', console_certificate['expires']]
    if os.getenv('PROXYPERMIT_HA_NODE') == 'a':
        expires = ha_certificates.file_expires(Path('/etc/proxypermit/ha-tls/cert.pem'))
    else:
        expires = (replication('replication-status') or {}).get('certificateExpires')
    if type(expires) is int and expires - now <= ha_certificates.EXPIRY_WARNING:
        return ['Internal HA certificate: valid until {0}.', time.strftime('%Y-%m-%d', time.gmtime(expires))]
    if cluster.read_status().get('localFencingCredential') in ('expiring', 'expired'):
        return 'The fencing credential of this node expires soon or has expired.'
    return ''


def token(now):
    """The first token for a script that ends soon, with its date."""
    item = api_tokens.expiring(api_tokens.read(folder() / api_tokens.FILE), now)
    return ['Token {0}: valid until {1}.', item['name'], time.strftime('%Y-%m-%d', time.gmtime(item['expires']))] if item else ''


def signins(now):
    """Recent lockouts. A typed name is shown only when it is an account: it can be a password."""
    path = os.getenv('AUDIT_LOG_PATH', '/var/log/proxypermit/audit.log')
    accounts = os.getenv('AUTH_ACCOUNTS_FILE')
    known = load_accounts(accounts) if accounts else {}
    latest = None
    try:
        with open_audit(path) as handle:
            handle.seek(max(0, os.fstat(handle.fileno()).st_size - AUDIT_TAIL))
            for line in handle.read(AUDIT_TAIL).splitlines():
                if b'"login_blocked"' not in line and b'"totp_blocked"' not in line:
                    continue
                try:
                    item = json.loads(line)
                    if item['event'] in ('login_blocked', 'totp_blocked') and now - record_time(item['timestamp']) <= BLOCKED_WINDOW:
                        latest = item
                except (ValueError, KeyError, TypeError, RecursionError):
                    continue
    except FileNotFoundError:
        return ''
    if latest is None:
        return ''
    name, address = latest.get('username'), str(latest.get('ip') or '-')[:64]
    return ['Account {0}, IP address {1}.', name, address] if name in known else ['Unknown username, IP address {0}.', address]


def update(now):
    status = update_check.status(__version__, cache=os.getenv('UPDATE_CHECK_CACHE') or None, now=now)
    return ['Version {0} is available. This node runs {1}.', status['latest'], __version__] if status['newer'] else ''


def observe(now, topics):
    checks = dict(proxy=proxy, crash=crash, console=console, disk=disk, protection=protection, standby=standby, sync=lambda: sync(now), lists=filter_lists, rules=ended_rules, forward=forwarding, backup=backup_failure,
                  certificate=lambda: certificate(now), token=lambda: token(now), signins=lambda: signins(now), update=lambda: update(now))
    result = {}
    for key, check in checks.items():
        if notifications.CONDITIONS[key][0] in topics:
            try:
                result[key] = check()
            except (OSError, ValueError, KeyError, TypeError, TimeoutError, subprocess.SubprocessError) as error:
                logger.warning('Check %s could not be completed: %s', key, type(error).__name__)
                result[key] = None
    return result


def read_state(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}
    except (ValueError, UnicodeError):
        logger.warning('The notification state was damaged and starts again.')
        return {}


def run(now=None, observed=None, senders=None):
    now, base = time.time() if now is None else now, folder()
    settings = notifications.read(base / SETTINGS)
    channels = [channel for channel in notifications.CHANNELS if settings[channel]]
    if not channels:
        return
    observed = observe(now, settings['topics']) if observed is None else observed
    with file_lock(str(base / STATE) + '.lock', timeout=0):
        state = read_state(base / STATE)
        items = [notifications.message(key, kind, language=settings['language'], node=socket.gethostname(), version=__version__, detail=detail, now=now)
                 for key, kind, detail in notifications.evaluate(state, observed, settings['topics'], now)]
        notifications.queue(state, items, channels, now)
        if items:
            atomic_write(base / STATE, json.dumps(state))  # A crash during delivery must not lose the message.
        notifications.deliver(state, settings, now, senders, save=lambda: atomic_write(base / STATE, json.dumps(state)))
        state['checked'] = int(now)
        due = notifications.summary_due(state, settings['summary'], now) | (base / SUMMARY_REQUEST).exists()
        if due:
            # Before the work: a summary that cannot be made must not start again every minute.
            state['summary'] = dict(day=settings['summary'], after=int(now))
            (base / SUMMARY_REQUEST).unlink(missing_ok=True)
        atomic_write(base / STATE, json.dumps(state))
        if due:
            # The other messages have been sent by now, and do not wait for this one.
            from . import weekly_summary
            details = weekly_summary.lines(state, base, update, now)
            notifications.queue(state, [notifications.summary_message(details, language=settings['language'], node=socket.gethostname(), version=__version__, now=now)], channels, now)
            atomic_write(base / STATE, json.dumps(state))
            notifications.deliver(state, settings, now, senders, save=lambda: atomic_write(base / STATE, json.dumps(state)))
            atomic_write(base / STATE, json.dumps(state))
    for channel, result in state.get('delivery', {}).items():
        if result['error'] and result['time'] == int(now):
            logger.warning('Notification by %s failed: %s', channel, result['error'])


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')
    try:
        run()
    except TimeoutError:
        return 0  # The previous check is still sending.
    except (OSError, ValueError) as error:
        logger.error('Notifications could not be checked: %s', type(error).__name__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
