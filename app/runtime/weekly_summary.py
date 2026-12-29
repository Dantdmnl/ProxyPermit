"""What happened on this node in the past week, as short lines for one message.

It names destinations that were refused, never a device or an account. Every part is read on its own,
so one source that cannot be read does not cost the rest of the summary.
"""
import logging
import os
import time
from collections import Counter
from pathlib import Path

from ..core import notifications, rule_usage
from ..core.filter_history import KEEP
from ..core.filter_lists import own_part
from ..core.filters import WhitelistManager
from ..core.native_filter import native_pattern
from ..core.proxy_health import probe_settings
from ..core.tinyproxy import log_level, summary as proxy_summary
from ..web import blocked, logs
from ..web.signins import FAILED

logger = logging.getLogger('proxypermit.weekly_summary')
DAY = 86400
WEEK, UNUSED_DAYS, NAMED = 7 * DAY, 30, 5
LOCKED = ('login_blocked', 'totp_blocked')


def proxy_path():
    return Path(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))


def rules_path():
    return Path(os.getenv('WHITELIST_PATH', '/etc/tinyproxy/whitelist.txt'))


def not_a_link(host):
    """Mail programs make a link of a name, and a mail server can refuse a message with a malicious one."""
    return host.replace('.', '[.]')


def refused(now):
    config = proxy_path().read_text(encoding='utf-8-sig')
    if proxy_summary(config)['filterMode'] == 'disabled':
        return ['The filter is off.']
    if log_level(config) in blocked.SILENT:
        return ['Refused requests are not counted: the proxy records them only from log level Notice.']
    ignored, hosts, incomplete = probe_settings(str(proxy_path()))[1].lower(), Counter(), False
    # A day at a time: a busy proxy records more in a week than one search reads.
    for day in range(7):
        until = now - day * DAY
        records, partial = blocked.refusals(until - DAY + 0.001, until)
        incomplete = incomplete or partial
        for entry in blocked.summarize(records, ignored):
            hosts[entry['host']] += entry['count']
    if not hosts:
        return ['The refused requests could not be read completely.' if incomplete else 'No requests were refused.']
    text = 'At least {0} requests were refused, for {1} destinations.' if incomplete else 'Refused requests: {0}, for {1} destinations.'
    named = ', '.join(f'{not_a_link(host)} ({count})' for host, count in hosts.most_common(NAMED))
    return [[text, str(sum(hosts.values())), str(len(hosts))], ['Refused most: {0}.', named]]


def changes(manager, now):
    found = [item for item in manager.history.changes(own_part(rules_path().read_text(encoding='utf-8-sig')))
             if now - item['time'].timestamp() <= WEEK]
    # The history keeps a limited number, so a busy week can have had more.
    text = 'Changes to the filter rules: at least {0}, with {1} added and {2} removed.' if len(found) >= KEEP else 'Changes to the filter rules: {0}, with {1} added and {2} removed.'
    return [[text, str(len(found)),
             str(sum(len(item['added']) for item in found)), str(sum(len(item['removed']) for item in found))]] if found else []


def rules(manager, folder, now):
    entries = [entry for entry in manager.read_whitelist() if entry['type'] in ('regex', 'domain')]
    ending = sum(bool(entry.get('expires')) and entry['expires'] - now <= WEEK for entry in entries)
    config = proxy_path().read_text(encoding='utf-8-sig')
    unused = 0
    if not rule_usage.obstacle(proxy_summary(config), log_level(config)):
        state = rule_usage.load(folder)
        # The same rules as the window that finds unused rules.
        unused = sum(rule_usage.unused_days(state, native_pattern(entry['original']))[2] >= UNUSED_DAYS for entry in entries
                     if not entry.get('expires') and entry['state'] == 'on' and not entry['hours'])
    return [[text, str(number)] for text, number in (('Temporary rules that end within a week: {0}.', ending),
                                                     ('Rules that nobody used on 30 days with traffic: {0}.', unused)) if number]


def signins(now):
    path = os.getenv('AUDIT_LOG_PATH', '/var/log/proxypermit/audit.log')
    events = Counter()

    def count(record):
        event = record.get('audit', {}).get('event')
        if event in FAILED:
            events['blocked' if event in LOCKED else 'failed'] += 1
        return False  # Only the numbers are needed.
    try:
        logs.audit_records(path, now - WEEK, now, 1, accept=count)
    except FileNotFoundError:
        return []
    return [['Failed sign-ins: {0}. Blocked after repeated failures: {1}.', str(events['failed']), str(events['blocked'])]] if events else []


def problems(state):
    """The problems of this moment, by the same titles as their own messages."""
    known = [notifications.CONDITIONS[key][3] for key, entry in state.get('conditions', {}).items()
             if key in notifications.CONDITIONS and entry.get('since') is not None and key not in ('update', 'signins')]
    return [['Needs attention now: {0}.', str(len(known))], *known] if known else ['There are no known problems on this node.']


def lines(state, folder, update, now=None):
    """All lines, as details that notifications.render() puts in the language of the reader."""
    now, result = time.time() if now is None else now, problems(state)
    manager = WhitelistManager(str(rules_path()))
    for name, part in (('refused', lambda: refused(now)), ('changes', lambda: changes(manager, now)), ('rules', lambda: rules(manager, folder, now)),
                       ('signins', lambda: signins(now)), ('update', lambda: [update(now)])):
        try:
            result += part()
        except (OSError, ValueError, KeyError, TypeError, EOFError, TimeoutError) as error:
            logger.warning('The part %s of the weekly summary could not be read: %s', name, type(error).__name__)
    return [line for line in result if line]
