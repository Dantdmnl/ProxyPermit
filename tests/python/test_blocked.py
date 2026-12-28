"""Destinations that the filter refused: reading, counting and the console API."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import filter_lists
from app.core.native_filter import matching_hosts
from app.web import blocked, logs, manager as main

NOW = int(time.time())


def record(host, age=10, message=None, identifier=None):
    raw = f'Proxying refused on filtered domain "{host}"'
    return dict(_raw=raw, message=message or raw, _time=NOW - age, _id=identifier or f'{host}-{age}')


class SummaryTests(unittest.TestCase):
    def test_requests_are_counted_per_destination(self):
        records = [record('CDN.example', 5), record('cdn.example', 50), record('cdn.example', 50), record('one.example', 1), record('tinyproxy.stats', 3),
                   dict(record('x.example'), _raw='Request (file descriptor 3): GET http://x.example/ HTTP/1.1'),
                   record('192.0.2.10', message='Proxying refused on filtered domain "192.0.2.0/24"')]
        self.assertEqual([(entry['host'], entry['count'], NOW - entry['first'], NOW - entry['last']) for entry in blocked.summarize(records, 'tinyproxy.stats')],
                         [('cdn.example', 2, 50, 5), ('one.example', 1, 1, 1), ('192.0.2.0/24', 1, 10, 10)])

    def test_many_hosts_are_compared_at_once(self):
        content = ''.join(f'^host{number}\\.example$  # {number}\n' for number in range(1200)) + '(^|\\.)tree\\.example$\n'
        self.assertEqual(matching_hosts(content, 'ere', ['host7.example', 'HOST1199.example', 'a.tree.example', 'none.example']),
                         {'host7.example', 'HOST1199.example', 'a.tree.example'})
        self.assertEqual(matching_hosts(content, 'ere', ['HOST7.example'], case_sensitive=True), set())
        self.assertEqual(matching_hosts('*.tree.example\n', 'fnmatch', ['a.tree.example', 'b.example']), {'a.tree.example'})
        self.assertEqual((matching_hosts('', 'ere', ['b.example']), matching_hosts(content, 'ere', [])), (set(), set()))
        with self.assertRaises(TimeoutError):
            matching_hosts(content, 'ere', ['none.example'], seconds=-1)


class BlockedApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config, self.rules = Path(temporary.name) / 'tinyproxy.conf', Path(temporary.name) / 'filter.txt'
        self.rules.write_text('^portal\\.example$\n' + filter_lists.block({'listed.example': filter_lists.TREE}), newline='')
        self.configure('Yes')
        self.records, self.since = [record('portal.example'), record('a.listed.example', 20), record('other.example', 30)], None
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main.whitelist_manager, 'whitelist_path', self.rules),
                        patch.object(blocked, 'refusals', self.read),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'

    def configure(self, deny, level='Notice'):
        self.config.write_text(f'Port 3128\nLogLevel {level}\nFilter "{self.rules.as_posix()}"\nFilterType ere\nFilterDefaultDeny {deny}\n')

    def read(self, since, until):
        self.since = until - since
        if isinstance(self.records, Exception):
            raise self.records
        return self.records, False

    def get(self, period='day', status=200):
        response = self.client.get('/api/filter/blocked?period=' + period)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def test_the_saved_rules_show_what_is_allowed_by_now(self):
        shown = self.get()
        self.assertEqual({entry['host']: entry['allowed'] for entry in shown['hosts']}, {'portal.example': True, 'a.listed.example': True, 'other.example': False})
        self.assertEqual((shown['total'], shown['requests'], shown['mode'], shown['silent']), (3, 3, 'allowlist', False))
        self.configure('No', 'Warning')
        shown = self.get()
        self.assertEqual({entry['host']: entry['allowed'] for entry in shown['hosts']}, {'portal.example': False, 'a.listed.example': False, 'other.example': True})
        self.assertEqual((shown['mode'], shown['silent']), ('blocklist', True))

    def test_the_period_stays_within_the_retention(self):
        self.get('hour')
        self.assertEqual(round(self.since), 3600)
        with patch.object(logs, 'policy', return_value=dict(trafficDays=2, managed=True)):
            self.get('week')
        self.assertEqual(round(self.since), 2 * 86400)
        self.get('year', 400)

    def test_a_masked_address_has_no_rule(self):
        self.records = [record('192.0.2.10', message='Proxying refused on filtered domain "192.0.2.0/24"'), record('192.0.2.11'), record('ab12cd34ef56')]
        self.assertEqual({entry['host']: entry['usable'] for entry in self.get()['hosts']}, {'192.0.2.0/24': False, '192.0.2.11': True, 'ab12cd34ef56': False})

    def test_failures_are_said(self):
        for error, text in ((OSError(), 'Cannot read logs'), (logs.QueryBusy(), 'still running')):
            self.records = error
            self.assertIn(text, self.get(status=503)['error'])
        with patch.object(main, 'ENABLE_AUTH', True):
            self.get(status=401)

    def test_only_refusals_are_asked_from_the_journal(self):
        with patch('app.web.blocked.sys.platform', 'linux'), patch.object(logs, 'policy', return_value=dict(managed=True)), \
                patch.object(logs, 'journal_records', return_value=([], True)) as journal, patch.object(logs, 'proxy_file_records', return_value=([], False, False)):
            self.assertEqual(REFUSALS(1, 2), ([], True))
        self.assertEqual([call.args[0] for call in journal.call_args_list], ['proxypermit-traffic', None])
        self.assertTrue(all(call.kwargs['units'] == ('tinyproxy.service',) for call in journal.call_args_list))


REFUSALS = blocked.refusals

if __name__ == '__main__':
    unittest.main()
