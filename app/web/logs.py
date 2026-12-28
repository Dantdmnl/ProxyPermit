"""Bounded, date-aware queries over retained journals and audit archives."""
import functools
import hashlib
import gzip
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
import threading
from collections import OrderedDict
from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from ..core import console_settings
from ..core.tinyproxy import parse
from ..core.proxy_health import HEALTH_PATH, probe_settings
from ..core.audit import audit_lock, audit_paths, bounded_setting, open_audit, record_time

FILTER_VERSION = re.compile(r'[0-9A-Za-z_]{1,64}')
SERVICES = ('manager', 'tinyproxy', 'proxy_traffic', 'keepalived', 'audit')
UNITS = ('proxypermit.service', 'proxypermit-ha-policy.service', 'proxypermit-ha-tls.service',
         'proxypermit-ha-setup.service', 'proxypermit-ha-retire.service', 'proxypermit-ha-cert-recover.service',
         'proxypermit-cluster-status.service', 'proxypermit-vip-return.service', 'proxypermit-survivor.service',
         'proxypermit-vip-release.service', 'tinyproxy.service', 'keepalived.service')
UNITS += ('proxypermit-management-tls-renew.service', 'proxypermit-management-tls-recover.service',
          'proxypermit-management-tls-web.service', 'proxypermit-console-update.service',
          'proxypermit-filter-lists.service', 'proxypermit-rule-expiry.service', 'proxypermit-rule-usage.service', 'proxypermit-audit-forward.service', 'proxypermit-http-redirect.service', 'proxypermit-backup.service', 'proxypermit-policy-writer.service', 'proxypermit-policy-handback.service')
SOURCE_UNITS = {
    'manager': tuple(unit for unit in UNITS if unit.startswith('proxypermit')),
    'tinyproxy': ('tinyproxy.service',),
    'proxy_traffic': ('tinyproxy.service',),
    'keepalived': ('keepalived.service',),
}
# Start and finish lines of frequent timer services; hidden unless routine records are requested.
ROUTINE_UNIT_LINES = {
    unit: (f'{unit}: Deactivated successfully.', f'Starting {unit} - {description}...', f'Finished {unit} - {description}.')
    for unit, description in (
        ('proxypermit-cluster-status.service', 'Export private ProxyPermit cluster status'),
        ('proxypermit-vip-return.service', 'Return the ProxyPermit VIP to node A when enabled'),
        ('proxypermit-survivor.service', 'Recover ProxyPermit quorum on a node running alone when enabled'))}
# The VIP return timer runs the proxy health check as the service account every minute.
ROUTINE_HEALTH_SESSION = re.compile(
    r'pam_unix\(runuser:session\): session (?:opened for user proxypermit\(uid=\d+\) by \(uid=0\)'
    r'|closed for user proxypermit)')
LEVELS = ('DEBUG', 'INFO', 'WARNING', 'ERROR')
LEVEL_NAMES = tuple(level.lower() for level in LEVELS)
# Journal priorities per displayed level, so a level filter narrows the journal scan itself.
LEVEL_PRIORITIES = {'ERROR': '0..3', 'WARNING': '4..4', 'INFO': '5..6', 'DEBUG': '7..7'}
# The console embeds warnings and errors in ordinary-priority messages; these raise the displayed level.
EMBEDDED_LEVEL = r'^\[[^\]\n]+\] \[\d+\] \[(WARNING|ERROR|CRITICAL)\] '
EMBEDDED_LEVEL_PATTERNS = {'WARNING': r'^\[[^\]\n]+\] \[\d+\] \[WARNING\] ',
                           'ERROR': r'^\[[^\]\n]+\] \[\d+\] \[(ERROR|CRITICAL)\] '}
RECENT_SCAN_LIMIT = 1000
LIVE_ANCHOR_MAX_AGE = 90
# One query may read journals this long in total, and a single journal this long.
JOURNAL_BUDGET_SECONDS = 4
JOURNAL_SOURCE_SECONDS = 3
WINDOW_ID = re.compile(r'[0-9a-f]{8,32}')
AUDIT_ARCHIVE_SPANS = OrderedDict()
AUDIT_ARCHIVE_SPANS_LOCK = threading.Lock()
MANAGEMENT_TLS_ALERT = re.compile(
    r'\[[^\]\n]+\] \[\d+\] \[(?:WARNING|ERROR|CRITICAL)\] Invalid request from ip=\S+: '
    r'\[SSL: ([A-Z0-9_]+)\] [^\n]+ \(_ssl\.c:\d+\)')
TLS_TRUST_ALERTS = {'SSLV3_ALERT_CERTIFICATE_UNKNOWN', 'TLSV1_ALERT_UNKNOWN_CA'}
TLS_ATTENTION_ALERTS = {
    'SSLV3_ALERT_CERTIFICATE_EXPIRED': 'tls-certificate-validity',
    'CERTIFICATE_VERIFY_FAILED': 'tls-certificate-verification',
    'SSLV3_ALERT_BAD_CERTIFICATE': 'tls-certificate-verification',
    'SSLV3_ALERT_CERTIFICATE_REVOKED': 'tls-certificate-verification',
    'SSLV3_ALERT_HANDSHAKE_FAILURE': 'tls-negotiation-failure',
    'TLSV1_ALERT_PROTOCOL_VERSION': 'tls-negotiation-failure',
    'UNSUPPORTED_PROTOCOL': 'tls-negotiation-failure',
    'WRONG_VERSION_NUMBER': 'tls-negotiation-failure',
}


class QueryBusy(Exception):
    """Other log queries use the capacity that logs may take from the console."""


class QueryReplaced(Exception):
    """The same log window asked for something else, so nobody waits for this answer."""


class LogQuery:
    """The journal time left for one query, and a way for a later query to stop it."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.replaced = False
        self.journal_seconds = JOURNAL_BUDGET_SECONDS

    def check(self):
        if self.replaced:
            raise QueryReplaced

    def reading(self, process):
        with self.lock:
            self.process = process
            if self.replaced and process is not None:
                process.kill()

    def replace(self):
        with self.lock:
            self.replaced = True
            if self.process is not None:
                self.process.kill()


ACTIVE_QUERY = ContextVar('active_log_query', default=None)


class QueryGate:
    """Keep log queries from taking every thread of a web worker.

    One short query (live view, audit) and one long query (search, history) run at
    the same time. A few more wait briefly; after that the browser tries again.
    """

    def __init__(self, admitted=3, short_wait=2, long_wait=0.5):
        self.admitted = threading.BoundedSemaphore(admitted)
        self.slots = {False: (threading.BoundedSemaphore(1), short_wait), True: (threading.BoundedSemaphore(1), long_wait)}
        self.lock = threading.Lock()
        self.windows = {}

    @contextmanager
    def enter(self, long, window=None):
        query = LogQuery()
        if window:
            with self.lock:
                previous, self.windows[window] = self.windows.get(window), query
            if previous:
                previous.replace()
        try:
            if not self.admitted.acquire(blocking=False):  # pylint: disable=consider-using-with
                raise QueryBusy
            try:
                slot, wait = self.slots[long]
                if not slot.acquire(timeout=wait):  # pylint: disable=consider-using-with
                    raise QueryBusy
                token = ACTIVE_QUERY.set(query)
                try:
                    query.check()
                    yield query
                finally:
                    ACTIVE_QUERY.reset(token)
                    slot.release()
            finally:
                self.admitted.release()
        finally:
            if window:
                with self.lock:
                    if self.windows.get(window) is query:
                        del self.windows[window]


QUERY_GATE = QueryGate()


def limited_query(arguments, audit_path, owner):
    """Answer a log request of the console without holding up its other pages."""
    arguments = dict(arguments)
    window = arguments.pop('window', '')
    long = arguments.get('recent') != '1' and arguments.get('service') != 'audit'
    with QUERY_GATE.enter(long, (owner, window) if WINDOW_ID.fullmatch(window) else None):
        return query_logs(arguments, audit_path)


def presentation_records(records, include_routine=False):
    """Collapse only known client trust alerts; leave retained journals untouched."""
    result, groups, hidden = [], {}, 0
    for source in records:
        item = dict(source)
        raw = item.get('_raw', '')
        unit = item.get('_unit', '')
        if not include_routine and item['level'] in ('DEBUG', 'INFO') and (
                raw in ROUTINE_UNIT_LINES.get(unit, ())
                or (unit == 'proxypermit-vip-return.service' and ROUTINE_HEALTH_SESSION.fullmatch(raw))):
            hidden += 1
            continue
        alert = MANAGEMENT_TLS_ALERT.fullmatch(raw) if unit == 'proxypermit.service' else None
        reason = alert[1] if alert else None
        if not include_routine and reason in TLS_TRUST_ALERTS and item['level'] == 'WARNING':
            key = (unit, int(item['_time'] // 60))
            if key in groups:
                groups[key]['repetitions'] += 1
                continue
            item['repetitions'] = 1
            item['kind'] = 'client-certificate-trust'
            groups[key] = item
        elif reason in TLS_ATTENTION_ALERTS:
            item['kind'] = TLS_ATTENTION_ALERTS[reason]
        result.append(item)
    return result, hidden


def identify_health_checks(records):
    """Recognize complete, local probe connections before IP redaction.

    Never suppress warnings/errors, remote requests or an unmatched descriptor.
    Raw metadata stays private and is removed from the returned API objects.
    """
    try:
        _, host = probe_settings(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))
    except (OSError, ValueError):
        host = 'tinyproxy.stats'
    connections, recent = {}, {}
    for _, item in sorted(enumerate(records), key=lambda row: (row[1]['_time'], -row[0])):
        if item['service'] not in ('tinyproxy', 'proxy_traffic'):
            continue
        raw = item.get('_raw', '')
        process = (item.get('_origin'), item.get('_pid'))
        if not isinstance(process[1], (str, int)) or not process[1]:
            continue
        connect = re.fullmatch(r'Connect \(file descriptor (\d+)\): (\S+)', raw)
        if connect:
            try:
                local = ipaddress.ip_address(connect[2]).is_loopback
            except ValueError:
                local = False
            connections[(*process, connect[1])] = (local, item)
            recent.pop(process, None)
            continue
        request_line = re.fullmatch(r'Request \(file descriptor (\d+)\): GET (http://\S+) HTTP/1\.[01]', raw)
        if request_line:
            previous = connections.pop((*process, request_line[1]), None)
            try:
                target = urlsplit(request_line[2])
                target_host = target.hostname
            except ValueError:
                recent.pop(process, None)
                continue
            if (previous and previous[0] and 0 <= item['_time'] - previous[1]['_time'] <= 1
                    and target_host == host.lower() and target.path == HEALTH_PATH and not target.query
                    and item['level'] in ('DEBUG', 'INFO') and previous[1]['level'] in ('DEBUG', 'INFO')):
                item['healthCheck'] = previous[1]['healthCheck'] = True
                recent[process] = item['_time']
            else:
                recent.pop(process, None)
        elif raw in ('Request for the stathost.', f'Proxying refused on filtered domain "{host}"') and item['level'] in ('DEBUG', 'INFO'):
            if 0 <= item['_time'] - recent.get(process, -10) <= 1:
                item['healthCheck'] = True
            recent.pop(process, None)
        else:
            recent.pop(process, None)


def policy():
    audit, management, traffic = (int(console_settings.live.shown(name)) for name in console_settings.RETENTION)
    return dict(auditDays=audit, managementDays=management, trafficDays=traffic,
                auditMaxBytes=bounded_setting('AUDIT_LOG_MAX_BYTES', 2097152, 65536, 104857600),
                auditBackups=bounded_setting('AUDIT_LOG_BACKUP_COUNT', 5, 1, 50),
                managed=os.getenv('PROXYPERMIT_MANAGED_LOGGING') == 'true')


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat().replace('+00:00', 'Z')


def scrub_message(message):
    """Defense in depth for historic records and downloads; not storage erasure."""
    def clean_url(match):
        try:
            value = urlsplit(match.group())
            host = value.hostname or ''
            if ':' in host:
                host = '[' + host + ']'
            if value.port:
                host += ':' + str(value.port)
            return urlunsplit((value.scheme, host, value.path, '', ''))
        except ValueError:
            return '[redacted URL]'
    text = re.sub(r'https?://[^\s\"<>]+', clean_url, str(message))
    text = re.sub(r'(?i)\b(authorization|cookie|set-cookie)\s*[:=][^\r\n]*', r'\1=[redacted]', text)
    text = re.sub(r'(?i)\b(password|passwd|secret|token|otp|totp|code)\s*[:=]\s*[^\s,;]+', r'\1=[redacted]', text)
    mode = console_settings.live.get('LOG_IP_MODE', 'masked')
    if mode != 'full':
        def mask(match):
            try:
                address = ipaddress.ip_address(match.group().split('/')[0])
                if mode == 'hash':
                    import hmac
                    return hmac.new(os.getenv('FLASK_SECRET_KEY', '').encode(), str(address).encode(), hashlib.sha256).hexdigest()[:12]
                network = ipaddress.ip_network(f'{address}/{24 if address.version == 4 else 64}', strict=False)
                return str(network)
            except ValueError:
                return match.group()
        text = re.sub(r'(?<![\w:])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?:/[0-9]{1,2})?(?![\w.])|(?<![\w:])(?:[a-fA-F0-9]{0,4}:){2,7}[a-fA-F0-9]{0,4}(?:/[0-9]{1,3})?(?![\w:])', mask, text)
    return text[:16384]


def matches_query(item, query):
    """The single definition of a text match, used by sources and the final filter."""
    return query in ' '.join(str(item.get(key, '')) for key in ('message', 'timestamp', 'level', 'service', 'audit')).casefold()


REDACTION_TEXT = ('=[redacted]', '[redacted url]')


def journal_pattern(query):
    """Return a case-insensitive journal pattern that only narrows the scan.

    Return None when a record could match through metadata or through text that
    redaction or IP masking adds, because the raw journal message lacks that text.
    """
    if not query or not query.isascii() or any(char in query for char in '[]/:='):
        return None
    if any(query in name for name in (*LEVEL_NAMES, *SERVICES)) or any(query in text for text in REDACTION_TEXT):
        return None
    if re.fullmatch(r'[0-9tz:+.\- ]+', query) or re.search(r'\d', query) and re.search(r'[.:]', query):
        return None
    if console_settings.live.get('LOG_IP_MODE', 'masked') == 'hash' and re.fullmatch(r'[0-9a-f]+', query):
        return None
    return re.escape(query)


def reverse_lines(handle, budget, end=None):
    position = handle.seek(0, os.SEEK_END) if end is None else end
    pending = b''
    while position > 0 and budget[0] > 0:
        size = min(65536, position, budget[0])
        position -= size
        handle.seek(position)
        pending = handle.read(size) + pending
        budget[0] -= size
        lines = pending.split(b'\n')
        pending = lines.pop(0)
        for line in reversed(lines):
            if line:
                yield line
        if len(pending) > 65536:
            pending = b''
    if pending and position == 0:
        yield pending


@contextmanager
def audit_snapshot(path):
    """Open all audit files under the writer lock and release it before reading.

    Rotation and retention rename or replace files, which leaves an open file
    intact, so a long search does not hold up sign-ins and changes that must be
    recorded. Windows refuses to replace an open file; there the lock stays.
    """
    keep_lock = os.name == 'nt'
    with ExitStack() as opened:
        if keep_lock:
            opened.enter_context(audit_lock(path))
        with nullcontext() if keep_lock else audit_lock(path):
            files = []
            for source in audit_paths(path):
                try:
                    handle = opened.enter_context(open_audit(source))
                except FileNotFoundError:
                    continue
                files.append((source, handle, os.fstat(handle.fileno())))
        yield files


def audit_records(path, since, until, maximum, accept=None, fields=()):
    """Matching records; ``fields`` adds unredacted values that the caller must authorize."""
    path = Path(path)
    records, scanned, malformed = [], 0, 0
    truncated = False
    budget = [64 * 1024 * 1024]
    query = ACTIVE_QUERY.get()
    with audit_snapshot(path) as files:
        for source, handle, info in files:
            identity = None
            if source != path:
                identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                with AUDIT_ARCHIVE_SPANS_LOCK:
                    span = AUDIT_ARCHIVE_SPANS.get(identity)
                if span and (span[1] < since or span[0] > until):
                    malformed += span[2]
                    continue
            first, last, invalid = float('inf'), float('-inf'), 0
            for line in reverse_lines(handle, budget, info.st_size):
                if query:
                    query.check()
                try:
                    item = json.loads(line)
                    timestamp = record_time(item.get('timestamp')) if isinstance(item, dict) else None
                    if timestamp is None:
                        raise ValueError('Missing timestamp')
                except (ValueError, UnicodeDecodeError, RecursionError):
                    invalid += 1
                    continue
                first, last = min(first, timestamp), max(last, timestamp)
                if since <= timestamp <= until:
                    message = scrub_message(item.get('message') or item.get('event', ''))
                    entry = dict(timestamp=iso(timestamp), level=item.get('level', 'INFO'), service='audit',
                                 message=message, _time=timestamp,
                                 _id=item['id'] if isinstance(item.get('id'), str) else hashlib.sha256(line).hexdigest())
                    if isinstance(item.get('event'), str) and isinstance(item.get('username'), str):
                        entry['audit'] = dict(event=item['event'][:100], username=scrub_message(item['username'])[:200])
                        if isinstance(item.get('filter_version'), str) and FILTER_VERSION.fullmatch(item['filter_version']):
                            entry['audit']['filterVersion'] = item['filter_version']
                    if fields:
                        entry['fields'] = {name: item[name][:200] if isinstance(item.get(name), str) else '' for name in fields}
                    if accept and not accept(entry):
                        continue
                    scanned += 1
                    if scanned > maximum:
                        truncated = True
                        break
                    records.append(entry)
            malformed += invalid
            if budget[0] <= 0:
                truncated = True
            if identity is not None and not truncated:
                with AUDIT_ARCHIVE_SPANS_LOCK:
                    AUDIT_ARCHIVE_SPANS[identity] = (first, last, invalid)
                    AUDIT_ARCHIVE_SPANS.move_to_end(identity)
                    if len(AUDIT_ARCHIVE_SPANS) > 64:
                        AUDIT_ARCHIVE_SPANS.popitem(last=False)
            if truncated:
                break
    return records, truncated, malformed


@functools.lru_cache(maxsize=1)
def journal_grep_supported():
    """journalctl matches messages only when systemd was built with PCRE2."""
    try:
        result = subprocess.run(['journalctl', '--version'], capture_output=True, text=True, timeout=2, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return '+PCRE2' in result.stdout


def lower_priority(process):
    """Let the proxy and the console go first on a busy server."""
    if hasattr(os, 'setpriority'):
        try:
            os.setpriority(os.PRIO_PROCESS, process.pid, 10)
        except OSError:
            pass


def journal_lines(command, *, no_match_status=False):
    """Bound output bytes and wall time independently of the record limit.

    With --grep, journalctl can exit with status 1 when nothing matches; the
    caller enables no_match_status to read that as an empty result.
    """
    output, size, truncated = [], 0, False
    query = ACTIVE_QUERY.get()
    seconds = min(JOURNAL_SOURCE_SECONDS, query.journal_seconds) if query else JOURNAL_SOURCE_SECONDS
    if query:
        query.check()
    if seconds <= 0:
        return [], True
    expired = threading.Event()
    started = time.monotonic()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        def expire():
            expired.set()
            process.kill()
        timer = threading.Timer(seconds, expire)
        timer.start()
        try:
            if query:
                query.reading(process)
            lower_priority(process)
            while True:
                line = process.stdout.readline(65537)
                if not line:
                    break
                size += len(line) + 1
                if len(line) > 65536 or size > 16 * 1024 * 1024:
                    truncated = True
                    process.kill()
                    break
                if expired.is_set() and not line.endswith(b'\n'):
                    break
                output.append(line.decode('utf-8', errors='replace'))
            process.wait(timeout=1)
            if query:
                query.check()
            if expired.is_set():
                # Newest records come first, so what was read is a usable answer.
                return output, True
            if no_match_status and process.returncode == 1 and not output:
                return [], False
            if process.returncode and not truncated:
                raise OSError('Journal query failed.')
        finally:
            timer.cancel()
            if query:
                query.reading(None)
                query.journal_seconds -= time.monotonic() - started
            if process.poll() is None:
                process.kill()
                process.wait(timeout=1)
    return output, truncated


def journal_records(namespace, since, until, maximum, *, service='all', pattern=None, priority=None, units=None,
                    case_sensitive=False):
    """Read journal records; pattern and priority only narrow the scan, callers still filter the result."""
    command = ['journalctl', '--no-pager', '--quiet', '-o', 'json', '--reverse', '-n', str(maximum + 1),
               '--output-fields=MESSAGE,PRIORITY,_SYSTEMD_UNIT,UNIT,SYSLOG_IDENTIFIER,_PID',
               '--since=@' + str(since), '--until=@' + str(until)]
    if namespace:
        command.append('--namespace=' + namespace)
    if priority:
        command.append('--priority=' + priority)
    for unit in units or SOURCE_UNITS.get(service, UNITS):
        command.extend(['-u', unit])
    if pattern and journal_grep_supported():
        # Only matching messages count toward the limit.
        case = '--case-sensitive=true' if case_sensitive else '--case-sensitive=false'
        lines, incomplete = journal_lines([*command, case, '--grep=' + pattern], no_match_status=True)
    else:
        lines, incomplete = journal_lines(command)
    records = []
    for line in lines[:maximum]:
        try:
            item = json.loads(line)
            timestamp = int(item['__REALTIME_TIMESTAMP']) / 1000000
            raw = item.get('MESSAGE', '')
            if not isinstance(raw, str):
                incomplete = True
                continue
            if re.search(r'\b(?:AUTH_AUDIT|AUDIT)\s+[^\n]*\bevent=', raw):
                continue
            unit = item['UNIT'] if item.get('UNIT') in UNITS else item.get('_SYSTEMD_UNIT', '')
            identifier = item.get('SYSLOG_IDENTIFIER', '')
            service = 'keepalived' if 'keepalived' in unit or identifier == 'Keepalived' else 'manager'
            if 'tinyproxy' in unit or identifier == 'tinyproxy':
                service = 'proxy_traffic' if re.search(r'(?i)request \(|connect \(|filtered domain|unauthorized connection|established connection|opensock:', raw) else 'tinyproxy'
            priority = int(item.get('PRIORITY', 6))
            level = 'ERROR' if priority <= 3 else 'WARNING' if priority == 4 else 'DEBUG' if priority == 7 else 'INFO'
            embedded = re.match(EMBEDDED_LEVEL, raw)
            if unit == 'proxypermit.service' and embedded and level != 'ERROR':
                level = 'WARNING' if embedded[1] == 'WARNING' else 'ERROR'
            records.append(dict(timestamp=iso(timestamp), level=level, service=service, message=scrub_message(raw),
                                _raw=raw, _unit=unit, _pid=item.get('_PID'), _origin=namespace or 'host',
                                _time=timestamp, _id=item['__CURSOR'] if isinstance(item.get('__CURSOR'), str) else hashlib.sha256(line.encode()).hexdigest()))
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            incomplete = True
            continue
    return records, incomplete or len(lines) > maximum


def traffic_message(message):
    return bool(re.search(r'(?i)request \(|connect \(|filtered domain|unauthorized connection|established connection|opensock:', message))


def proxy_file_records(since, until, maximum, accept=None):
    """Support the standard Tinyproxy logfile without exposing arbitrary paths."""
    configuration = Path(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))
    if not configuration.exists():
        return [], False, False
    with open_audit(configuration) as handle:
        if os.fstat(handle.fileno()).st_size > 2 * 1024 * 1024:
            raise ValueError('Tinyproxy configuration is too large.')
        rows = parse(handle.read().decode('utf-8-sig'))
    logfile = next((row['args'][0] for row in rows if row['name'].lower() == 'logfile'), None)
    syslog = next((row['args'][0].lower() for row in rows if row['name'].lower() == 'syslog'), 'off')
    if not logfile or syslog == 'on':
        return [], False, False
    path = Path(logfile)
    if path != Path('/var/log/tinyproxy/tinyproxy.log'):
        raise ValueError('A custom Tinyproxy logfile requires an operator-managed reader and retention policy.')
    paths = [path]
    for number in range(1, 32):
        paths.extend((Path(str(path) + '.' + str(number)), Path(str(path) + '.' + str(number) + '.gz')))
    records, scanned, size, incomplete = [], 0, 0, False
    query = ACTIVE_QUERY.get()
    for source in paths:
        try:
            with open_audit(source) as handle:
                year = datetime.fromtimestamp(os.fstat(handle.fileno()).st_mtime).year
                stream = gzip.GzipFile(fileobj=handle) if source.suffix == '.gz' else handle
                try:
                    if stream is handle:
                        lines = reverse_lines(handle, [32 * 1024 * 1024 - size])
                    else:
                        data = stream.read(32 * 1024 * 1024 - size + 1)
                        if len(data) + size > 32 * 1024 * 1024:
                            return records, True, True
                        lines = reversed(data.splitlines())
                    for line in lines:
                        if query:
                            query.check()
                        size += len(line) + 1
                        if len(line) > 65536 or size > 32 * 1024 * 1024:
                            return records, True, True
                        text = line.decode('utf-8', errors='replace').strip()
                        match = re.match(r'^(DEBUG|INFO|NOTICE|WARNING|ERROR|CRITICAL|CONNECT)\s+([A-Za-z]{3}\s+\d+\s+[\d:.]+)\s+\[\d+\]:\s*(.*)', text)
                        if not match:
                            incomplete = True
                            continue
                        try:
                            date = datetime.strptime(f'{year} {match[2]}', '%Y %b %d %H:%M:%S.%f' if '.' in match[2] else '%Y %b %d %H:%M:%S')
                            timestamp = date.astimezone(timezone.utc).timestamp()
                            if timestamp > until + 86400:
                                timestamp = date.replace(year=year - 1).astimezone(timezone.utc).timestamp()
                        except ValueError:
                            incomplete = True
                            continue
                        if not since <= timestamp <= until:
                            continue
                        message = scrub_message(match[3])
                        level = match[1] if match[1] in LEVELS else 'ERROR' if match[1] == 'CRITICAL' else 'INFO'
                        entry = dict(timestamp=iso(timestamp), level=level,
                            service='proxy_traffic' if traffic_message(match[3]) else 'tinyproxy', message=message,
                            _raw=match[3], _pid=re.search(r'\[(\d+)\]', text)[1], _origin='tinyproxy-file',
                            _time=timestamp, _id=hashlib.sha256(line).hexdigest())
                        if accept and not accept(entry):
                            continue
                        scanned += 1
                        if scanned > maximum:
                            return records, True, True
                        records.append(entry)
                finally:
                    if stream is not handle:
                        stream.close()
        except FileNotFoundError:
            continue
    return records, incomplete, True


def query_logs(arguments, audit_path):
    now = time.time()
    configuration = policy()
    service = arguments.get('service', 'all')
    if service not in (*SERVICES, 'all'):
        raise ValueError('Choose a valid log source.')
    level = arguments.get('level', '').upper()
    if level and level not in LEVELS:
        raise ValueError('Choose a valid log level.')
    try:
        limit = min(max(int(arguments.get('limit', 1000)), 1), bounded_setting('LOG_API_MAX_PAGE_LIMIT', 5000, 1, 5000))
        offset = int(arguments.get('offset', 0))
        maximum = min(max(int(arguments.get('scan_limit', 12000)), 1000), bounded_setting('LOG_API_MAX_SCAN_LIMIT', 120000, 1000, 120000))
    except (ValueError, TypeError):
        raise ValueError('Invalid log pagination.') from None
    if not 0 <= offset <= 120000:
        raise ValueError('Invalid log pagination.')
    until = now
    for key in ('until', 'anchor'):
        if arguments.get(key):
            value = record_time(arguments[key])
            if value is None or value > now + 60:
                raise ValueError('Use a valid date and time with a timezone.')
            until = min(until, value)
    cutoff = now - max(configuration['auditDays'], configuration['managementDays'], configuration['trafficDays']) * 86400
    since = cutoff
    if arguments.get('since'):
        value = record_time(arguments['since'])
        if value is None:
            raise ValueError('Use a valid date and time with a timezone.')
        since = max(cutoff, value)
    if since > until:
        raise ValueError('The start date must be before the end date and within the retention period.')
    query = str(arguments.get('q', '')).strip().casefold()
    if len(query) > 256:
        raise ValueError('Use a search query of at most 256 characters.')
    recent = arguments.get('recent') == '1' and not (query or arguments.get('since') or arguments.get('until'))
    replace_since = None
    if recent:
        maximum = min(maximum, RECENT_SCAN_LIMIT)
        if offset == 0 and not arguments.get('anchor') and arguments.get('after'):
            after = record_time(arguments['after'])
            if after is None:
                raise ValueError('Use a valid date and time with a timezone.')
            if 0 <= now - after <= LIVE_ANCHOR_MAX_AGE:
                # Recompute complete minute buckets and recent late arrivals.
                replace_since = max(since, (int(after // 60) - 1) * 60)
                since = replace_since
    # A health probe may open just before the first displayed minute.
    source_since = since - 1 if replace_since is not None else since
    records, errors, truncated, malformed = [], [], False, 0
    # A search counts only matching records toward each source's scan limit, so an
    # older match is found instead of the scan ending among recent non-matches.
    text_match = (lambda item: matches_query(item, query)) if query else None
    audit_match = None
    if query or level:
        audit_match = lambda item: (not level or item['level'] == level) and (not query or matches_query(item, query))
    if service in ('all', 'audit'):
        try:
            items, partial, malformed = audit_records(audit_path, max(since, now - configuration['auditDays'] * 86400), until, maximum,
                                                      accept=audit_match)
            records.extend(items)
            truncated |= partial
        except (OSError, ValueError, TimeoutError):
            errors.append('audit')
    if service != 'audit' and sys.platform != 'win32':
        namespaces = ['proxypermit', 'proxypermit-traffic', None] if configuration['managed'] else [None]
        days = {'manager': configuration['managementDays'], 'keepalived': configuration['managementDays'],
                'tinyproxy': configuration['trafficDays'], 'proxy_traffic': configuration['trafficDays']}
        for namespace in namespaces:
            if namespace == 'proxypermit' and service in ('tinyproxy', 'proxy_traffic'):
                continue
            if namespace == 'proxypermit-traffic' and service in ('manager', 'keepalived'):
                continue
            journal_since = max(source_since, now - days.get(service, max(days.values())) * 86400)
            if journal_since > until:
                continue
            try:
                items, partial = journal_records(namespace, journal_since, until, maximum, service=service,
                                                 pattern=journal_pattern(query), priority=LEVEL_PRIORITIES.get(level))
                records.extend(items)
                truncated |= partial
                # Console warnings and errors can carry an ordinary priority; read them by their embedded level.
                if level in EMBEDDED_LEVEL_PATTERNS and 'proxypermit.service' in SOURCE_UNITS.get(service, UNITS):
                    items, partial = journal_records(namespace, journal_since, until, maximum, units=('proxypermit.service',),
                                                     pattern=EMBEDDED_LEVEL_PATTERNS[level], case_sensitive=True)
                    records.extend(items)
                    truncated |= partial
            except (OSError, subprocess.SubprocessError):
                errors.append(namespace or 'host journal')
    external_file = False
    if service in ('all', 'tinyproxy', 'proxy_traffic') and sys.platform != 'win32':
        try:
            items, partial, external_file = proxy_file_records(max(source_since, now - configuration['trafficDays'] * 86400), until, maximum,
                                                               accept=text_match)
            records.extend(items)
            truncated |= partial
        except (OSError, ValueError, EOFError):
            errors.append('Tinyproxy file logging')
    configuration['externalFileLogging'] = external_file
    if service in ('all', 'tinyproxy', 'proxy_traffic'):
        identify_health_checks(records)
    include_health = arguments.get('health') == 'include' or bool(query)
    hidden_health = 0
    seen, filtered = set(), []
    for item in records:
        days = configuration['auditDays'] if item['service'] == 'audit' else configuration['trafficDays'] if item['service'] in ('tinyproxy', 'proxy_traffic') else configuration['managementDays']
        if not max(since, now - days * 86400) <= item['_time'] <= until:
            continue
        if service != 'all' and item['service'] != service or level and item['level'] != level:
            continue
        if query and not matches_query(item, query):
            continue
        if item.get('healthCheck') and not include_health:
            hidden_health += 1
            continue
        if item['_id'] in seen:
            continue
        seen.add(item['_id'])
        filtered.append(item)
    filtered.sort(key=lambda item: (item['_time'], item['_id']), reverse=True)
    filtered, hidden_routine = presentation_records(filtered, arguments.get('routine') == 'include' or bool(query))
    page = [{key: value for key, value in item.items() if not key.startswith('_')} for item in filtered[offset:offset + limit]]
    pagination = dict(offset=offset, limit=limit, total=len(filtered), returned=len(page),
                      hasMore=offset + len(page) < len(filtered), query=query, anchor=iso(until), truncated=truncated, recent=recent)
    if replace_since is not None:
        pagination['replaceSince'] = iso(replace_since)
    return dict(success=True, logs=page, healthChecksHidden=hidden_health, routineMessagesHidden=hidden_routine, pagination=pagination,
                serviceCounts={name: sum(item['service'] == name for item in filtered) for name in SERVICES},
                coverage=dict(since=iso(since), until=iso(until), incomplete=bool(truncated or errors or malformed),
                              unavailable=errors, malformed=malformed), retention=configuration)
