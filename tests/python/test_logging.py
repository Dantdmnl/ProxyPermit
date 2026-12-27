"""Privacy, retention, archive-query and pagination regression tests."""
import json
import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.audit import SharedAuditHandler, audit_lock, audit_paths, open_audit, prune_audit
from app.runtime import log_retention
from app.web import logs
from scripts.deploy import journal_retention, logging_policy
from scripts.deploy.logging_policy import assets


class LoggingTests(unittest.TestCase):
    def test_routine_timer_lines_match_the_installed_unit_descriptions(self):
        from scripts.deploy.cluster_status import assets as cluster_assets
        units = {path.name: text for path, text in cluster_assets(Path('/opt/proxypermit/current')).items()}
        for unit, lines in logs.ROUTINE_UNIT_LINES.items():
            description = next(line.split('=', 1)[1] for line in units[unit].splitlines()
                               if line.startswith('Description='))
            self.assertEqual(lines[1], f'Starting {unit} - {description}...')
            self.assertEqual(lines[2], f'Finished {unit} - {description}.')
            self.assertIn(unit, logs.UNITS)
        for raw, hidden in (('pam_unix(runuser:session): session opened for user proxypermit(uid=999) by (uid=0)', True),
                            ('pam_unix(runuser:session): session closed for user proxypermit', True),
                            ('pam_unix(runuser:session): session opened for user root(uid=0) by (uid=0)', False)):
            with self.subTest(raw=raw):
                item = dict(level='INFO', _raw=raw, message=raw, _unit='proxypermit-vip-return.service', _time=1.0)
                self.assertEqual(not logs.presentation_records([item])[0], hidden)

    def test_tls_warning_priority_and_grouping_preserve_raw_search(self):
        raw = '[2026-11-17 11:12:44 +0000] [42] [WARNING] Invalid request from ip=10.0.0.4: [SSL: SSLV3_ALERT_CERTIFICATE_UNKNOWN] sslv3 alert certificate unknown (_ssl.c:2570)'
        timestamp = int(self.now // 60) * 60 - 59
        items = [dict(__REALTIME_TIMESTAMP=str(int((timestamp + index) * 1000000)), MESSAGE=message,
                      PRIORITY='6', _SYSTEMD_UNIT=unit, __CURSOR=str(index))
                 for index, (message, unit) in enumerate([
                     (raw, 'proxypermit.service'), (raw.replace('[42]', '[43]'), 'proxypermit.service'),
                     (raw.replace('SSLV3_ALERT_CERTIFICATE_UNKNOWN', 'UNSUPPORTED_PROTOCOL'), 'proxypermit.service'),
                     ('proxypermit-cluster-status.service: Deactivated successfully.', 'proxypermit-cluster-status.service'),
                     ('proxypermit-cluster-status.service: Failed with result timeout.', 'proxypermit-cluster-status.service')])]
        items[3].update(_SYSTEMD_UNIT='init.scope', UNIT='proxypermit-cluster-status.service')
        with patch.object(logs, 'journal_lines', return_value=([json.dumps(item) for item in items], False)):
            records, _ = logs.journal_records('proxypermit', timestamp - 1, timestamp + 10, 20)
        self.assertEqual(records[0]['level'], 'WARNING')
        with patch.object(logs.sys, 'platform', 'linux'), \
                patch.object(logs, 'journal_records', return_value=(records, False)):
            normal = logs.query_logs({'service': 'manager', 'until': logs.iso(timestamp + 10)}, self.path)
            raw_view = logs.query_logs({'service': 'manager', 'routine': 'include', 'until': logs.iso(timestamp + 10)}, self.path)
            search = logs.query_logs({'service': 'manager', 'q': 'certificate_unknown', 'until': logs.iso(timestamp + 10)}, self.path)
        self.assertEqual(len(normal['logs']), 3)
        self.assertEqual(normal['routineMessagesHidden'], 1)
        self.assertEqual(next(item for item in normal['logs'] if item.get('repetitions'))['repetitions'], 2)
        self.assertEqual(next(item for item in normal['logs'] if item.get('repetitions'))['kind'], 'client-certificate-trust')
        self.assertTrue(any('UNSUPPORTED_PROTOCOL' in item['message'] for item in normal['logs']))
        self.assertTrue(any('Failed' in item['message'] for item in normal['logs']))
        self.assertEqual(len(raw_view['logs']), 5)
        self.assertFalse(any(item.get('kind') == 'client-certificate-trust' for item in raw_view['logs']))
        self.assertEqual(len(search['logs']), 2)
        self.assertNotIn('10.0.0.4:', json.dumps(raw_view))
        self.assertNotIn('_raw', json.dumps(normal))
        self.assertNotIn('repetitions', records[0])

    def test_important_tls_failures_keep_individual_redacted_messages_and_severity(self):
        raw = '[2026-11-17 11:12:44 +0000] [42] [{}] Invalid request from ip=10.0.0.4: [SSL: {}] sample (_ssl.c:1000)'
        samples = [
            ('WARNING', 'TLSV1_ALERT_UNKNOWN_CA', 'proxypermit.service'),
            ('WARNING', 'SSLV3_ALERT_CERTIFICATE_EXPIRED', 'proxypermit.service'),
            ('WARNING', 'SSLV3_ALERT_CERTIFICATE_EXPIRED', 'proxypermit.service'),
            ('ERROR', 'CERTIFICATE_VERIFY_FAILED', 'proxypermit.service'),
            ('WARNING', 'TLSV1_ALERT_PROTOCOL_VERSION', 'proxypermit.service'),
            ('WARNING', 'SSLV3_ALERT_CERTIFICATE_EXPIRED', 'proxypermit-ha-tls.service'),
        ]
        items = [dict(__REALTIME_TIMESTAMP=str(int((self.now - index) * 1000000)),
                      MESSAGE=raw.format(level, reason), PRIORITY='6', _SYSTEMD_UNIT=unit, __CURSOR=str(index))
                 for index, (level, reason, unit) in enumerate(samples, 1)]
        with patch.object(logs, 'journal_lines', return_value=([json.dumps(item) for item in items], False)):
            records, _ = logs.journal_records('proxypermit', self.now - 10, self.now, 20)
        presented, hidden = logs.presentation_records(records)
        self.assertEqual(hidden, 0)
        self.assertEqual([item.get('kind') for item in presented], [
            'client-certificate-trust', 'tls-certificate-validity', 'tls-certificate-validity',
            'tls-certificate-verification', 'tls-negotiation-failure', None,
        ])
        self.assertEqual(presented[3]['level'], 'ERROR')
        self.assertNotIn('repetitions', presented[1])
        self.assertIn('SSLV3_ALERT_CERTIFICATE_EXPIRED', presented[1]['message'])
        self.assertNotIn('10.0.0.4:', presented[1]['message'])

    def test_embedded_warning_never_downgrades_native_error(self):
        item = dict(__REALTIME_TIMESTAMP=str(int(self.now * 1000000)),
                    MESSAGE='[2026-11-17 11:12:44 +0000] [42] [WARNING] example',
                    PRIORITY='3', _SYSTEMD_UNIT='proxypermit.service', __CURSOR='native-error')
        with patch.object(logs, 'journal_lines', return_value=([json.dumps(item)], False)):
            records, _ = logs.journal_records('proxypermit', self.now - 1, self.now, 20)
        self.assertEqual(records[0]['level'], 'ERROR')

    def test_health_visibility_preserves_raw_history_search_and_redaction(self):
        timestamp = time.time() - 1
        records = [dict(timestamp=logs.iso(timestamp), level='INFO', service='proxy_traffic',
                        message='recognized probe', healthCheck=True, _time=timestamp,
                        _id='probe', _raw='private raw metadata'),
                   dict(timestamp=logs.iso(timestamp), level='ERROR', service='tinyproxy',
                        message='real client failure', _time=timestamp, _id='error')]
        with patch.object(logs.sys, 'platform', 'linux'), \
                patch.object(logs, 'journal_records', return_value=(records, False)), \
                patch.object(logs, 'proxy_file_records', return_value=([], False, False)):
            normal = logs.query_logs({'service': 'all'}, self.path)
            included = logs.query_logs({'service': 'all', 'health': 'include'}, self.path)
            searched = logs.query_logs({'service': 'all', 'q': 'recognized probe'}, self.path)
        self.assertEqual([item['message'] for item in normal['logs']], ['real client failure'])
        self.assertEqual(len(included['logs']), 2)
        self.assertEqual(searched['logs'][0]['message'], 'recognized probe')
        self.assertNotIn('_raw', included['logs'][0])
        self.assertTrue(records[0]['healthCheck'])

    def test_health_log_identification_requires_local_matching_connection_and_preserves_errors(self):
        def row(raw, order, level='INFO', pid='42'):
            return dict(message=logs.scrub_message(raw), _raw=raw, _time=100 + order / 100,
                        level=level, service='proxy_traffic', _pid=pid, _origin='fixture')
        local = row('Connect (file descriptor 5): 127.0.0.1', 0)
        request = row('Request (file descriptor 5): GET http://tinyproxy.stats/__proxypermit_health__ HTTP/1.0', 1)
        error = row('read_request_line: Client (file descriptor: 5) closed socket before read.', 2, 'ERROR')
        remote = row('Connect (file descriptor 7): 198.51.100.1', 3)
        remote_request = row('Request (file descriptor 7): GET http://tinyproxy.stats/__proxypermit_health__ HTTP/1.0', 4)
        unrelated = row('Request (file descriptor 8): GET http://tinyproxy.stats/__proxypermit_health__ HTTP/1.0', 5)
        with patch.dict(os.environ, TINYPROXY_CONFIG_PATH='/missing-example-configuration'):
            logs.identify_health_checks([unrelated, remote_request, remote, error, request, local])
        self.assertTrue(local['healthCheck'])
        self.assertTrue(request['healthCheck'])
        for item in (error, remote, remote_request, unrelated):
            self.assertFalse(item.get('healthCheck', False))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'audit.log'
        self.now = time.time()
        environment = patch.dict(os.environ, AUDIT_LOG_RETENTION_DAYS='30', AUDIT_LOG_MAX_BYTES='65536',
                                 AUDIT_LOG_BACKUP_COUNT='5', LOG_RETENTION_DAYS='30', PROXY_TRAFFIC_RETENTION_DAYS='7',
                                 LOG_IP_MODE='masked', FLASK_SECRET_KEY='isolated-test-key')
        environment.start()
        self.addCleanup(environment.stop)

    def entry(self, identifier, age=0, message='AUDIT event=example, username=alice'):
        return dict(id=identifier, timestamp=logs.iso(self.now - age * 86400), level='INFO',
                    event='example', username='alice', message=message)

    def write(self, path, items):
        path.write_text(''.join(json.dumps(item) + '\n' for item in items), encoding='utf-8')

    def test_quiet_active_file_and_archives_expire_by_record_age(self):
        self.write(self.path, [self.entry('expired', 31), self.entry('kept', 29)])
        archive = self.path.with_name('audit.log.1')
        self.write(archive, [self.entry('archive-expired', 45), self.entry('archive-kept', 20)])
        empty = self.path.with_name('audit.log.2')
        self.write(empty, [self.entry('all-expired', 32)])
        self.assertEqual(prune_audit(self.path, now=self.now), 3)
        self.assertEqual([json.loads(line)['id'] for line in self.path.read_text().splitlines()], ['kept'])
        self.assertEqual([json.loads(line)['id'] for line in archive.read_text().splitlines()], ['archive-kept'])
        self.assertFalse(empty.exists())

    def test_retention_removes_malformed_records_and_enforces_storage_budget(self):
        self.write(self.path, [self.entry(str(number), message='x' * 2000) for number in range(60)])
        with self.path.open('a') as handle:
            handle.write('not json\n')
        excess = self.path.with_name('audit.log.9')
        self.write(excess, [self.entry('excess')])
        self.assertGreater(prune_audit(self.path, now=self.now), 1)
        self.assertLessEqual(self.path.stat().st_size, 65536)
        self.assertFalse(excess.exists())
        self.assertEqual(json.loads(self.path.read_text().splitlines()[-1])['id'], '59')

    def test_archive_search_uses_full_utc_dates_and_does_not_return_expired_records(self):
        self.write(self.path, [self.entry('new', 1)])
        self.write(self.path.with_name('audit.log.1'), [self.entry('old', 10), self.entry('expired', 40)])
        result = logs.query_logs(dict(service='audit', since=logs.iso(self.now - 11 * 86400),
                                      until=logs.iso(self.now - 9 * 86400)), self.path)
        self.assertEqual(len(result['logs']), 1)
        self.assertEqual(result['logs'][0]['audit']['username'], 'alice')
        self.assertEqual(result['logs'][0]['timestamp'], self.entry('old', 10)['timestamp'])
        self.assertFalse(result['coverage']['incomplete'])

    def test_old_date_search_is_not_exhausted_by_newer_records(self):
        self.write(self.path, [self.entry(str(number), 1) for number in range(1100)])
        self.write(self.path.with_name('audit.log.1'), [self.entry('historical', 10)])
        result = logs.query_logs(dict(service='audit', scan_limit=1000, until=logs.iso(self.now - 9 * 86400)), self.path)
        self.assertEqual(len(result['logs']), 1)
        self.assertFalse(result['pagination']['truncated'])

    def test_anchor_prevents_new_records_from_shifting_pages_and_rotation_does_not_duplicate(self):
        self.write(self.path, [self.entry('first', 3), self.entry('second', 2), self.entry('third', 1)])
        first = logs.query_logs(dict(service='audit', limit=1), self.path)
        self.path.rename(self.path.with_name('audit.log.1'))
        self.write(self.path, [dict(self.entry('new'), timestamp=logs.iso(self.now + 2))])
        second = logs.query_logs(dict(service='audit', limit=1, offset=1, anchor=first['pagination']['anchor']), self.path)
        self.assertEqual(first['logs'][0]['timestamp'], self.entry('third', 1)['timestamp'])
        self.assertEqual(second['logs'][0]['timestamp'], self.entry('second', 2)['timestamp'])

    def test_invalid_ranges_pagination_and_queries_are_rejected_before_reading(self):
        bad = [dict(since='yesterday'), dict(since='2026-01-01T12:00:00'), dict(offset='-1'),
               dict(since=logs.iso(self.now), until=logs.iso(self.now - 100)), dict(q='x' * 257)]
        with patch.object(logs, 'journal_records') as journal:
            for query in bad:
                with self.assertRaises(ValueError):
                    logs.query_logs(query, self.path)
            journal.assert_not_called()

    def test_scan_limit_is_explicit_and_repeated_distinct_events_are_kept(self):
        self.write(self.path, [self.entry(str(number)) for number in range(1005)])
        result = logs.query_logs(dict(service='audit', scan_limit=1000), self.path)
        self.assertEqual(len(result['logs']), 1000)
        self.assertTrue(result['pagination']['truncated'])
        self.assertTrue(result['coverage']['incomplete'])

    def test_redaction_covers_credentials_url_queries_ipv4_and_ipv6_and_is_idempotent(self):
        raw = 'https://user:password@example.com/path?token=sensitive 192.0.2.123 2001:db8::1234 secret=hidden'
        result = logs.scrub_message(raw)
        for secret in ('password', 'sensitive', '192.0.2.123', '2001:db8::1234', 'hidden'):
            self.assertNotIn(secret, result)
        self.assertIn('https://example.com/path', result)
        self.assertIn('192.0.2.0/24', result)
        self.assertEqual(logs.scrub_message(result), result)

    def test_audit_sink_errors_do_not_copy_the_record_to_operational_logs(self):
        previous = logging.root.manager.disable
        logging.disable(logging.NOTSET)
        self.addCleanup(logging.disable, previous)
        handler = SharedAuditHandler(self.path, delay=True)
        self.addCleanup(handler.close)
        record = logging.LogRecord('audit', logging.INFO, '', 0, 'private-record-fixture', (), None)
        with patch('app.core.audit.prune_audit', side_effect=PermissionError('private-path')):
            with self.assertLogs('proxypermit.audit', level='ERROR') as captured:
                handler.handle(record)
        self.assertNotIn('private-record-fixture', ' '.join(captured.output))
        self.assertNotIn('private-path', ' '.join(captured.output))

    def test_every_record_is_on_disk_before_the_request_ends(self):
        handler = SharedAuditHandler(self.path, delay=True)
        self.addCleanup(handler.close)
        synced = []
        with patch('app.core.audit.prune_audit'), \
                patch('app.core.audit.os.fsync', side_effect=lambda _: synced.append(self.path.read_text().splitlines())):
            for message in ('first', 'second'):
                handler.handle(logging.LogRecord('audit', logging.INFO, '', 0, message, (), None))
        self.assertEqual(synced, [['first'], ['first', 'second']])

    def test_multiple_writers_rotate_without_losing_or_duplicating_records(self):
        def writer(worker):
            handler = SharedAuditHandler(self.path, maxBytes=1024, backupCount=50, delay=True)
            handler.setFormatter(logging.Formatter('%(message)s'))
            try:
                for number in range(20):
                    handler.handle(logging.LogRecord('fixture', logging.INFO, '', 0,
                        json.dumps(self.entry(f'{worker}-{number}')), (), None))
            finally:
                handler.close()
        with patch.dict(os.environ, AUDIT_LOG_BACKUP_COUNT='50'):
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(writer, range(4)))
        identifiers = []
        for source in audit_paths(self.path):
            identifiers.extend(json.loads(line)['id'] for line in source.read_text().splitlines())
        self.assertEqual(len(identifiers), 80)
        self.assertEqual(len(set(identifiers)), 80)

    @unittest.skipIf(os.name == 'nt', 'Linux no-follow and FIFO checks.')
    def test_audit_reader_refuses_symlinks_and_fifos(self):
        target = self.path.with_name('protected')
        target.write_text('private fixture')
        self.path.symlink_to(target)
        with self.assertRaises(OSError):
            with open_audit(self.path):
                self.fail('A symlink was opened.')
        self.path.unlink()
        os.mkfifo(self.path)  # pylint: disable=no-member
        with self.assertRaises(ValueError):
            with open_audit(self.path):
                self.fail('A FIFO was opened.')
        self.assertEqual(target.read_text(), 'private fixture')

    def test_native_journal_dates_levels_and_cursors_are_used(self):
        item = dict(__REALTIME_TIMESTAMP=str(int(self.now * 1000000)), MESSAGE='proxy failed',
                    PRIORITY='3', _SYSTEMD_UNIT='tinyproxy.service', __CURSOR='cursor-fixture')
        with patch.object(logs, 'journal_lines', return_value=([json.dumps(item)], False)) as read:
            records, incomplete = logs.journal_records('proxypermit-traffic', self.now - 10, self.now, 20)
        self.assertEqual(records[0]['level'], 'ERROR')
        self.assertEqual(records[0]['service'], 'tinyproxy')
        self.assertEqual(records[0]['_id'], 'cursor-fixture')
        self.assertFalse(incomplete)
        command = read.call_args[0][0]
        self.assertIn('--namespace=proxypermit-traffic', command)
        self.assertTrue(any(value.startswith('--since=@') for value in command))
        self.assertTrue(any(value.startswith('--until=@') for value in command))
        self.assertNotIn('--directory', command)

    def test_single_source_does_not_spend_the_journal_budget_on_other_units(self):
        with patch.object(logs, 'journal_lines', return_value=([], False)) as read:
            for service, expected in (('tinyproxy', ['tinyproxy.service']), ('proxy_traffic', ['tinyproxy.service']),
                                      ('keepalived', ['keepalived.service']), ('manager', list(logs.SOURCE_UNITS['manager']))):
                logs.journal_records(None, self.now - 10, self.now, 20, service=service)
                command = read.call_args.args[0]
                selected = [command[index + 1] for index, arg in enumerate(command) if arg == '-u']
                self.assertEqual(selected, expected)

    def test_missing_sources_are_reported_without_disclosing_exception_text(self):
        with patch.object(logs.sys, 'platform', 'linux'), patch.object(logs, 'journal_records', side_effect=OSError('private path')), \
                patch.object(logs, 'proxy_file_records', return_value=([], False, False)):
            result = logs.query_logs(dict(service='manager'), self.path)
        self.assertTrue(result['coverage']['incomplete'])
        self.assertNotIn('private path', json.dumps(result))

    def test_search_finds_an_older_match_beyond_the_scan_limit(self):
        self.write(self.path.with_name('audit.log.1'), [self.entry('rare', age=10, message='Rarely seen event')])
        self.write(self.path, [self.entry(f'recent-{number}', message=f'Routine event {number}') for number in range(1500)])
        browse = logs.query_logs({'service': 'audit', 'scan_limit': '1000'}, self.path)
        self.assertTrue(browse['pagination']['truncated'])
        search = logs.query_logs({'service': 'audit', 'q': 'rarely seen', 'scan_limit': '1000'}, self.path)
        self.assertEqual([item['message'] for item in search['logs']], ['Rarely seen event'])
        self.assertFalse(search['pagination']['truncated'])
        self.assertFalse(search['coverage']['incomplete'])

    def test_level_filter_counts_only_matching_audit_records(self):
        self.write(self.path.with_name('audit.log.1'), [dict(self.entry('old-error', age=10, message='Old failure'), level='ERROR')])
        self.write(self.path, [self.entry(f'info-{number}') for number in range(1500)])
        result = logs.query_logs({'service': 'audit', 'level': 'ERROR', 'scan_limit': '1000'}, self.path)
        self.assertEqual([item['message'] for item in result['logs']], ['Old failure'])
        self.assertFalse(result['pagination']['truncated'])

    def fake_journal(self, entries):
        """Apply journalctl's --priority, -u, --grep and -n to fixture entries, newest first."""
        def read(command, no_match_status=False):
            selected = [item for item in sorted(entries, key=lambda item: -int(item['__REALTIME_TIMESTAMP']))]
            units = {command[index + 1] for index, arg in enumerate(command) if arg == '-u'}
            selected = [item for item in selected if item['_SYSTEMD_UNIT'] in units]
            for arg in command:
                if arg.startswith('--priority='):
                    low, high = map(int, arg.split('=', 1)[1].split('..'))
                    selected = [item for item in selected if low <= int(item['PRIORITY']) <= high]
                if arg.startswith('--grep='):
                    flags = 0 if '--case-sensitive=true' in command else logs.re.IGNORECASE
                    selected = [item for item in selected if logs.re.search(arg.split('=', 1)[1], item['MESSAGE'], flags)]
            limit = int(command[command.index('-n') + 1])
            return [json.dumps(item) for item in selected[:limit]], False
        return read

    def test_journal_level_filter_finds_older_warnings_beyond_the_scan_limit(self):
        def entry(index, message, priority, age):
            return dict(__REALTIME_TIMESTAMP=str(int((self.now - age) * 1000000)), MESSAGE=message, PRIORITY=str(priority),
                        _SYSTEMD_UNIT='proxypermit.service', __CURSOR=f'cursor-{index}')
        entries = [entry(index, f'GET /status {index}', 6, index / 100) for index in range(1500)]
        entries += [entry('embedded', '[2026-12-13 10:00:00 +0000] [42] [WARNING] Worker timeout', 6, 3600),
                    entry('priority', 'Certificate expires soon', 4, 7200),
                    entry('embedded-error', '[2026-12-13 09:00:00 +0000] [42] [ERROR] Worker failed', 4, 7300)]
        with patch.object(logs.sys, 'platform', 'linux'), patch.object(logs, 'journal_grep_supported', return_value=True), \
                patch.object(logs, 'journal_lines', side_effect=self.fake_journal(entries)):
            warnings = logs.query_logs({'service': 'manager', 'level': 'WARNING', 'scan_limit': '1000'}, self.path)
            errors = logs.query_logs({'service': 'manager', 'level': 'ERROR', 'scan_limit': '1000'}, self.path)
            browse = logs.query_logs({'service': 'manager', 'scan_limit': '1000'}, self.path)
        self.assertEqual(sorted(item['message'] for item in warnings['logs']),
                         ['Certificate expires soon', '[2026-12-13 10:00:00 +0000] [42] [WARNING] Worker timeout'])
        self.assertFalse(warnings['pagination']['truncated'])
        self.assertEqual([item['message'] for item in errors['logs']], ['[2026-12-13 09:00:00 +0000] [42] [ERROR] Worker failed'])
        self.assertTrue(browse['pagination']['truncated'])

    def test_journal_level_filter_keeps_embedded_levels_without_grep_support(self):
        calls = []
        def record(*args, **kwargs):
            calls.append(kwargs)
            return [], False
        with patch.object(logs.sys, 'platform', 'linux'), patch.object(logs, 'journal_records', side_effect=record):
            logs.query_logs({'service': 'manager', 'level': 'WARNING'}, self.path)
        priorities = {call.get('priority') for call in calls}
        self.assertEqual(priorities, {'4..4', None})
        embedded = [call for call in calls if call.get('units') == ('proxypermit.service',)]
        self.assertTrue(embedded and all(call['case_sensitive'] and 'WARNING' in call['pattern'] for call in embedded))
        for level, service in (('INFO', 'manager'), ('WARNING', 'tinyproxy'), ('', 'manager')):
            calls.clear()
            with patch.object(logs.sys, 'platform', 'linux'), patch.object(logs, 'journal_records', side_effect=record), \
                    patch.object(logs, 'proxy_file_records', return_value=([], False, False)):
                logs.query_logs({'service': service, 'level': level}, self.path)
            self.assertFalse(any(call.get('units') for call in calls), (level, service))
            self.assertEqual({call.get('priority') for call in calls}, {logs.LEVEL_PRIORITIES.get(level)})
        item = dict(__REALTIME_TIMESTAMP=str(int(self.now * 1000000)), MESSAGE='[x] [1] [WARNING] slow', PRIORITY='6',
                    _SYSTEMD_UNIT='proxypermit.service', __CURSOR='plain')
        with patch.object(logs, 'journal_grep_supported', return_value=False), \
                patch.object(logs, 'journal_lines', return_value=([json.dumps(item)], False)) as read:
            records, _ = logs.journal_records(None, self.now - 10, self.now, 20, units=('proxypermit.service',),
                                              pattern=logs.EMBEDDED_LEVEL_PATTERNS['WARNING'], case_sensitive=True)
        self.assertEqual(records[0]['level'], 'WARNING')
        self.assertFalse(any(arg.startswith(('--grep', '--priority')) for arg in read.call_args.args[0]))

    def test_journal_pattern_only_narrows_when_the_raw_message_must_contain_the_query(self):
        self.assertEqual(logs.journal_pattern('filtered domain'), logs.re.escape('filtered domain'))
        self.assertEqual(logs.journal_pattern('example.com'), r'example\.com')
        for query in ('', 'error', 'warn', 'audit', 'proxy_traffic', 'redacted', '2026-12-05', '10.0.0', 'fe80::1',
                      'http://example', 'token=', '[ssl', 'café'):
            self.assertIsNone(logs.journal_pattern(query), query)
        with patch.dict(os.environ, LOG_IP_MODE='hash'):
            self.assertIsNone(logs.journal_pattern('a3f9'))
            self.assertEqual(logs.journal_pattern('timeout'), 'timeout')

    def test_journal_search_uses_grep_only_when_journalctl_supports_it(self):
        item = dict(__REALTIME_TIMESTAMP=str(int(self.now * 1000000)), MESSAGE='upstream timeout',
                    PRIORITY='4', _SYSTEMD_UNIT='tinyproxy.service', __CURSOR='cursor-grep')
        with patch.object(logs, 'journal_grep_supported', return_value=True), \
                patch.object(logs, 'journal_lines', return_value=([json.dumps(item)], False)) as read:
            records, _ = logs.journal_records(None, self.now - 10, self.now, 20, pattern='timeout')
        self.assertEqual(records[0]['_id'], 'cursor-grep')
        self.assertIn('--grep=timeout', read.call_args.args[0])
        self.assertIn('--case-sensitive=false', read.call_args.args[0])
        self.assertTrue(read.call_args.kwargs['no_match_status'])
        with patch.object(logs, 'journal_grep_supported', return_value=False), \
                patch.object(logs, 'journal_lines', return_value=([json.dumps(item)], False)) as read:
            records, _ = logs.journal_records(None, self.now - 10, self.now, 20, pattern='timeout')
        self.assertEqual(len(records), 1)
        self.assertFalse(any(arg.startswith('--grep') for arg in read.call_args.args[0]))
        logs.journal_grep_supported.cache_clear()
        with patch.object(logs.subprocess, 'run', return_value=logs.subprocess.CompletedProcess([], 0, 'systemd 255\n+PAM +PCRE2 -BPF\n')):
            self.assertTrue(logs.journal_grep_supported())
        logs.journal_grep_supported.cache_clear()
        with patch.object(logs.subprocess, 'run', side_effect=OSError('missing')):
            self.assertFalse(logs.journal_grep_supported())
        logs.journal_grep_supported.cache_clear()

    def test_empty_grep_status_is_an_empty_result_but_other_failures_are_errors(self):
        script = 'import sys; sys.exit(int(sys.argv[1]))'
        self.assertEqual(logs.journal_lines([sys.executable, '-c', script, '1'], no_match_status=True), ([], False))
        with self.assertRaises(OSError):
            logs.journal_lines([sys.executable, '-c', script, '1'])
        with self.assertRaises(OSError):
            logs.journal_lines([sys.executable, '-c', script, '2'], no_match_status=True)
        with patch.object(logs.sys, 'platform', 'linux'), \
                patch.object(logs, 'journal_records', return_value=([], False)) as journal, \
                patch.object(logs, 'proxy_file_records', return_value=([], False, False)):
            logs.query_logs({'service': 'tinyproxy', 'q': 'Timeout'}, self.path)
            self.assertEqual(journal.call_args.kwargs['pattern'], 'timeout')
            logs.query_logs({'service': 'tinyproxy', 'q': 'warning'}, self.path)
            self.assertIsNone(journal.call_args.kwargs['pattern'])

    def test_a_slow_journal_returns_what_was_read_and_later_sources_share_the_time(self):
        script = 'import time; print("newest", flush=True); time.sleep(20)'
        with patch.object(logs, 'JOURNAL_SOURCE_SECONDS', 1.5):
            started = time.monotonic()
            lines, incomplete = logs.journal_lines([sys.executable, '-c', script])
        self.assertEqual([line.strip() for line in lines], ['newest'])
        self.assertTrue(incomplete)
        self.assertLess(time.monotonic() - started, 10)
        query = logs.LogQuery()
        query.journal_seconds = 0
        token = logs.ACTIVE_QUERY.set(query)
        try:
            with patch.object(logs.subprocess, 'Popen') as start:
                self.assertEqual(logs.journal_lines(['journalctl']), ([], True))
            start.assert_not_called()
        finally:
            logs.ACTIVE_QUERY.reset(token)

    def test_a_new_search_in_the_same_window_stops_the_previous_one(self):
        gate, started, outcome = logs.QueryGate(long_wait=10), threading.Event(), []

        def search():
            try:
                with gate.enter(True, ('admin', 'a')):
                    started.set()
                    logs.journal_lines([sys.executable, '-c', 'import time; time.sleep(20)'])
            except logs.QueryReplaced:
                outcome.append('replaced')
        thread = threading.Thread(target=search)
        with patch.object(logs, 'JOURNAL_SOURCE_SECONDS', 15), patch.object(logs, 'JOURNAL_BUDGET_SECONDS', 15):
            thread.start()
            self.assertTrue(started.wait(10))
            before = time.monotonic()
            with gate.enter(True, ('admin', 'a')):
                self.assertLess(time.monotonic() - before, 8)
            thread.join(10)
        self.assertEqual(outcome, ['replaced'])
        self.assertEqual(gate.windows, {})

    def test_searches_leave_room_for_the_live_view_and_other_pages(self):
        gate = logs.QueryGate(admitted=3, short_wait=0.05, long_wait=0.05)
        with gate.enter(True, ('admin', 'a')):
            with self.assertRaises(logs.QueryBusy):
                with gate.enter(True, ('other', 'a')):
                    self.fail('A second long search must not start.')
            with gate.enter(False):
                with self.assertRaises(logs.QueryBusy):
                    with gate.enter(False):
                        self.fail('A second short query must not start.')
        with gate.enter(True), gate.enter(False):
            pass
        with patch.object(logs, 'QUERY_GATE', gate), patch.object(logs, 'query_logs', side_effect=ValueError('wrong')) as read:
            with self.assertRaises(ValueError):
                logs.limited_query({'service': 'audit', 'window': 'ab' * 8}, self.path, 'admin')
            self.assertNotIn('window', read.call_args.args[0])
        with gate.enter(True), gate.enter(False):
            pass

    @unittest.skipIf(os.name == 'nt', 'Windows keeps the lock because open files cannot be replaced')
    def test_reading_the_audit_log_does_not_hold_up_a_writer(self):
        self.write(self.path, [self.entry('before', age=1)])
        with logs.audit_snapshot(self.path) as files:
            with audit_lock(self.path):
                self.path.rename(self.path.with_name(self.path.name + '.1'))
                self.write(self.path, [self.entry('after', age=0)])
            source, handle, info = files[0]
            self.assertEqual(source, self.path)
            self.assertIn(b'before', b''.join(logs.reverse_lines(handle, [65536], info.st_size)))

    def test_recent_budget_does_not_limit_explicit_history_search(self):
        self.write(self.path, [self.entry('history', age=1, message='history')])
        with patch.object(logs, 'audit_records', wraps=logs.audit_records) as read:
            recent = logs.query_logs({'service': 'audit', 'recent': '1', 'scan_limit': '12000'}, self.path)
            self.assertEqual(read.call_args.args[-1], 1000)
            self.assertTrue(recent['pagination']['recent'])
            search = logs.query_logs({'service': 'audit', 'recent': '1', 'q': 'history', 'scan_limit': '12000'}, self.path)
            self.assertEqual(read.call_args.args[-1], 12000)
            self.assertFalse(search['pagination']['recent'])
            self.assertEqual(search['logs'][0]['message'], 'history')

    def test_incremental_live_window_rechecks_recent_minute_buckets(self):
        anchor = int(self.now // 60) * 60 + 5
        boundary = int(anchor // 60) * 60 - 60
        archive = self.path.with_name('audit.log.1')
        self.write(archive, [dict(self.entry('older', message='Older entry'), timestamp=logs.iso(boundary - 1)),
                             dict(self.entry('edge', message='At the boundary'), timestamp=logs.iso(boundary))])
        self.write(self.path, [dict(self.entry('fresh', message='New entry'), timestamp=logs.iso(anchor + 1))])
        with patch.object(logs.time, 'time', return_value=anchor + 5):
            query = dict(service='audit', recent='1', after=logs.iso(anchor))
            result = logs.query_logs(query, self.path)
            self.assertEqual(result['pagination']['replaceSince'], logs.iso(boundary))
            self.assertEqual([log['message'] for log in result['logs']], ['New entry', 'At the boundary'])
            self.assertFalse(result['coverage']['incomplete'])
            for change in (dict(after=logs.iso(anchor - 120)), dict(after=logs.iso(anchor + 60)), dict(q='older'),
                           dict(anchor=logs.iso(anchor)), dict(offset='1')):
                self.assertNotIn('replaceSince', logs.query_logs({**query, **change}, self.path)['pagination'])
            with self.assertRaisesRegex(ValueError, 'timezone'):
                logs.query_logs({**query, 'after': '2026-11-27T21:00:00'}, self.path)

    def test_audit_archive_timestamp_bounds_are_reused_and_invalidated_after_replacement(self):
        archive = self.path.with_name('audit.log.1')
        archive.write_text(json.dumps(self.entry('historic', age=1)) + '\ninvalid record\n', encoding='utf-8')
        args = (self.path, self.now - 3600, self.now, 1000)
        with patch.object(logs, 'AUDIT_ARCHIVE_SPANS', logs.OrderedDict()), \
                patch.object(logs, 'reverse_lines', wraps=logs.reverse_lines) as read:
            self.assertEqual(logs.audit_records(*args), ([], False, 1))
            self.assertEqual(logs.audit_records(*args), ([], False, 1))
            self.assertEqual(read.call_count, 1)
            replacement = self.path.with_name('new-archive')
            entry = dict(self.entry('new', message='Recent archived entry'), timestamp=logs.iso(self.now - 5))
            self.write(replacement, [entry])
            os.replace(replacement, archive)
            items, partial, malformed = logs.audit_records(*args)
            self.assertEqual([item['message'] for item in items], ['Recent archived entry'])
            self.assertEqual((partial, malformed), (False, 0))
            self.assertEqual(read.call_count, 2)

    def test_malformed_journal_and_audit_records_report_incomplete_coverage(self):
        with patch.object(logs, 'journal_lines', return_value=(['invalid json'], False)):
            records, incomplete = logs.journal_records(None, self.now - 100, self.now, 100)
        self.assertFalse(records)
        self.assertTrue(incomplete)
        self.path.write_text('invalid json\n')
        result = logs.query_logs(dict(service='audit'), self.path)
        self.assertEqual(result['coverage']['malformed'], 1)
        self.assertTrue(result['coverage']['incomplete'])

    def test_custom_proxy_log_path_cannot_expose_arbitrary_host_files(self):
        config = self.path.with_name('tinyproxy.conf')
        config.write_text('Syslog Off\nLogFile "/etc/shadow"\n')
        with patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(config)):
            with self.assertRaisesRegex(ValueError, 'custom Tinyproxy logfile'):
                logs.proxy_file_records(self.now - 100, self.now, 100)

    def test_the_audit_cleanup_follows_the_console_and_stops_at_a_damaged_file(self):
        saved = self.path.with_name('console-settings.json')
        with patch.dict(os.environ, SESSION_STATE_FILE=str(self.path.with_name('session.json')), AUDIT_LOG_PATH=str(self.path)):
            self.assertEqual(log_retention.retention_days(), 30)
            saved.write_text('{"AUDIT_LOG_RETENTION_DAYS": "90"}')
            self.write(self.path, [self.entry('old', 100), self.entry('kept', 60)])
            with patch('builtins.print'):
                log_retention.main()
            self.assertEqual([json.loads(line)['id'] for line in self.path.read_text().splitlines()], ['kept'])
            # The console cleans up as well, when it writes a record.
            def write(text):
                handler = SharedAuditHandler(self.path, encoding='utf-8', delay=True)
                handler.emit(logging.makeLogRecord(dict(msg=json.dumps(self.entry(text)), levelno=logging.INFO, levelname='INFO')))
                return [json.loads(line)['id'] for line in self.path.read_text().splitlines()]
            self.assertEqual(write('new'), ['kept', 'new'])
            saved.write_text('{')
            before = self.path.read_text()
            with self.assertRaises(ValueError):
                log_retention.main()
            self.assertEqual(self.path.read_text(), before)
            with patch.object(logging.getLogger('proxypermit.audit'), 'error') as reported:
                self.assertEqual(write('newer'), ['kept', 'new', 'newer'])
            reported.assert_called_once()

    def test_journal_periods_from_the_console(self):
        policy = self.path.with_name('policy.conf')
        values = dict(LOG_RETENTION_DAYS='90', PROXY_TRAFFIC_RETENTION_DAYS='7')
        with patch.object(logging_policy, 'choices', side_effect=lambda _: dict(values)), patch.object(journal_retention.subprocess, 'run') as run, \
                patch.object(logging_policy, 'journal_policy', side_effect=lambda name, age, budget: (policy if name == 'proxypermit' else policy.with_name('absent'), logging_policy.MARKER + str(age))), \
                patch.object(logging_policy, 'write_asset', side_effect=lambda path, content: path.write_text(content)), patch('sys.stderr'):
            def commands():
                run.reset_mock()
                self.assertEqual(journal_retention.main(), 0)
                return [call.args[0] for call in run.call_args_list]
            clean = [['journalctl', '--namespace=proxypermit', '--rotate', '--vacuum-time=90d', '--vacuum-size=100M'],
                     ['journalctl', '--namespace=proxypermit-traffic', '--rotate', '--vacuum-time=7d', '--vacuum-size=32M']]
            policy.write_text(logging_policy.MARKER + '30')
            self.assertEqual(commands(), [['systemctl', 'restart', 'systemd-journald@proxypermit.service'], *clean])
            self.assertEqual(policy.read_text(), logging_policy.MARKER + '90')
            self.assertEqual(commands(), clean)
            policy.write_text('# Written by an administrator')
            self.assertEqual(commands(), clean)
            values['LOG_RETENTION_DAYS'] = '0'
            run.reset_mock()
            self.assertEqual(journal_retention.main(), 1)
            run.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'The service account is a POSIX account.')
    def test_the_installer_keeps_the_periods_from_the_console(self):
        import pwd  # pylint: disable=import-error
        saved, state = self.path.with_name('console-settings.json'), dict(SESSION_STATE_FILE=str(self.path.with_name('session.json')), LOG_RETENTION_DAYS='30')
        account = SimpleNamespace(pw_uid=os.getuid())  # pylint: disable=no-member
        with patch.object(pwd, 'getpwnam', return_value=account):
            self.assertEqual(logging_policy.choices(state), state)
            saved.write_text('{"LOG_RETENTION_DAYS": "365", "LOG_IP_MODE": "full"}')
            saved.chmod(0o600)
            self.assertEqual(logging_policy.choices(state), dict(state, LOG_RETENTION_DAYS='365'))
            account.pw_uid += 1
            with self.assertRaisesRegex(ValueError, 'nothing was removed'):
                logging_policy.choices(state)
        with patch.object(pwd, 'getpwnam', side_effect=KeyError):
            self.assertEqual(logging_policy.choices(state), state)

    def test_managed_policies_scope_journals_and_do_not_modify_global_retention(self):
        generated = assets('/opt/proxypermit/releases/fixture', {})
        for namespace in ('proxypermit', 'proxypermit-traffic'):
            limit = generated[Path(f'/etc/systemd/system/systemd-journald-sync@{namespace}.service.d/20-proxypermit.conf')]
            self.assertIn('[Unit]\nStartLimitIntervalSec=0\n', limit)
        self.assertNotIn(Path('/etc/systemd/journald.conf'), generated)
        self.assertNotIn(Path('/etc/systemd/system/keepalived.service.d/20-proxypermit-logging.conf'), generated)
        traffic = generated[Path('/etc/systemd/journald@proxypermit-traffic.conf.d/20-proxypermit.conf')]
        self.assertIn('MaxRetentionSec=7day', traffic)
        drop_in = '/etc/systemd/system/{}.service.d/20-proxypermit-logging.conf'
        self.assertIn('LogLevelMax=notice', generated[Path(drop_in.format('proxypermit-ha-policy'))])
        self.assertNotIn('LogLevelMax', generated[Path(drop_in.format('proxypermit'))])
        self.assertIn('ForwardToSyslog=no', traffic)
        audit = generated[Path('/etc/systemd/system/proxypermit-audit-retention.service')]
        self.assertIn('User=proxypermit', audit)
        self.assertNotIn('/current/', audit)
        with self.assertRaises(ValueError):
            assets('/opt/proxypermit/releases/fixture', dict(LOG_RETENTION_DAYS='0'))
