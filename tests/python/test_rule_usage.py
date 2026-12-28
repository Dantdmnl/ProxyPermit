"""Which own rules were used: reading the log, counting days with traffic, and the console API."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import filter_lists, rule_usage as core
from app.core.native_filter import native_patterns, used_patterns
from app.runtime import rule_usage as job
from app.web import manager as main

DAY = core.DAY
MONDAY = 20800 * DAY  # Midnight UTC.
RULES = '# Office\n^portal\\.example$  # Portal\n(^|\\.)tree\\.example$\n^unused\\.example$\n^soon\\.example$  # [until 2099-01-01 10:00 UTC] Visitor\n'


class CountingTests(unittest.TestCase):
    def test_destinations_in_the_messages_of_tinyproxy(self):
        for message, kind, expected in (
                ('Request (file descriptor 7): CONNECT WWW.example.com:443 HTTP/1.1', 'allowlist', 'www.example.com'),
                ('Request (file descriptor 7): CONNECT [2001:db8::1]:443 HTTP/1.1', 'allowlist', '2001:db8::1'),
                ('Request (file descriptor 12): GET http://example.com:8080/a?b=c HTTP/1.1', 'allowlist', 'example.com'),
                ('Request (file descriptor 12): GET / HTTP/1.1', 'allowlist', None),
                ('Request (file descriptor 12): GET http://[broken/ HTTP/1.1', 'allowlist', None),
                ('Proxying refused on filtered domain "ads.example"', 'allowlist', None),
                ('Proxying refused on filtered domain "Ads.example"', 'blocklist', 'ads.example'),
                ('Request (file descriptor 7): CONNECT ads.example:443 HTTP/1.1', 'blocklist', None)):
            with self.subTest(message=message, kind=kind):
                self.assertEqual(core.host_in(message, kind), expected)

    def test_the_level_decides_what_can_be_seen(self):
        for mode, level, expected in (('allowlist', 'connect', None), ('allowlist', 'notice', 'silent'), ('blocklist', 'notice', None), ('blocklist', 'warning', 'silent'), ('disabled', 'info', 'disabled')):
            with self.subTest(mode=mode, level=level):
                self.assertEqual(core.obstacle(dict(filterMode=mode, filterURLs=False), level), expected)
        self.assertEqual(core.obstacle(dict(filterMode='allowlist', filterURLs=True), 'info'), 'urls')

    def test_every_rule_that_matches_counts_as_used(self):
        patterns = [f'^host{number}\\.example$' for number in range(1200)] + ['(^|\\.)host7\\.example$']
        self.assertEqual(used_patterns(patterns, 'ere', {'host7.example', 'host1199.example', 'none.example'}),
                         ({patterns[7], patterns[1199], patterns[1200]}, True))
        self.assertEqual((used_patterns(patterns, 'ere', set()), used_patterns(patterns, 'ere', {'host7.example'}, seconds=-1)), ((set(), True), (set(), False)))

    def test_only_days_with_traffic_count(self):
        state = core.load('/nowhere')
        portal, unused = '^portal\\.example$', '^unused\\.example$'
        for day, hosts in ((0, {'portal.example'}), (1, {'a.tree.example'}), (2, set()), (3, {'other.example'}), (3, {'other.example'}), (4, {'portal.example'}), (5, {'x.example'})):
            state, finished = core.update(state, RULES, 'ere', hosts, MONDAY + day * DAY)
            self.assertTrue(finished)
        first = MONDAY // DAY
        self.assertEqual(state['days'], [first, first + 1, first + 3, first + 4, first + 5])
        self.assertEqual(core.unused_days(state, portal), (first, first + 4, 1))
        self.assertEqual(core.unused_days(state, unused), (first, None, 4))
        # A new rule starts at zero, a removed one leaves nothing behind, and a rule that was not seen yet never looks unused.
        state, _ = core.update(state, RULES.replace('unused', 'fresh'), 'ere', {'x.example'}, MONDAY + 6 * DAY)
        self.assertEqual(core.unused_days(state, '^fresh\\.example$'), (first + 6, None, 0))
        self.assertEqual(core.unused_days(state, unused), (None, None, 0))
        self.assertEqual(len(state['rules']), len(native_patterns(RULES)))
        self.assertNotIn('example', json.dumps(state))

    def test_an_incomplete_day_never_counts_against_a_rule(self):
        for options in (dict(complete=False), dict(seconds=-1)):
            with self.subTest(options=options):
                self.assertEqual(core.update(core.load('/nowhere'), RULES, 'ere', {'portal.example'}, MONDAY, **options)[0]['days'], [])

    def test_periods_stay_within_one_day(self):
        now = MONDAY + 2 * DAY + 100
        self.assertEqual(list(core.windows(None, now)), [(MONDAY + 2 * DAY, now)])
        self.assertEqual(list(core.windows(MONDAY + DAY - 50, now)), [(MONDAY + DAY - 50, MONDAY + DAY), (MONDAY + DAY, MONDAY + 2 * DAY), (MONDAY + 2 * DAY, now)])
        self.assertEqual(len(list(core.windows(1, now))), core.CATCH_UP + 1)
        self.assertEqual(list(core.windows(now, now)), [])
        self.assertEqual(list(core.windows(now + DAY, now)), [(MONDAY + 2 * DAY, now)])  # The clock was set back.


class JobTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config, self.rules = self.folder / 'tinyproxy.conf', self.folder / 'filter.txt'
        self.rules.write_text(RULES + filter_lists.block({'listed.example': filter_lists.TREE}), newline='')
        self.configure()
        environment = patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), WHITELIST_PATH=str(self.rules), SESSION_STATE_FILE=str(self.folder / 'session.json'),
                                 DEPLOYMENT_MODE='standalone')
        environment.start()
        self.addCleanup(environment.stop)

    def configure(self, deny='Yes', level='Connect'):
        self.config.write_text(f'Port 3128\nLogLevel {level}\nFilter "{self.rules}"\nFilterType ere\nFilterDefaultDeny {deny}\n'.replace('\\', '/'))

    def count(self, hosts, now, complete=True):
        with patch.object(job, 'destinations', return_value=(hosts, complete)) as reading:
            job.count(now)
        return reading

    def test_the_job_continues_where_it_stopped(self):
        self.count({'portal.example'}, MONDAY + 600)
        self.assertEqual(self.count({'a.tree.example'}, MONDAY + 1500).call_args.args, ('allowlist', MONDAY + 600, MONDAY + 1500, 'tinyproxy.stats'))
        state = core.load(self.folder)
        self.assertEqual((state['read'], state['days']), (MONDAY + 1500, [MONDAY // DAY]))
        self.assertEqual(sum(used is not None for _seen, used in state['rules'].values()), 2)
        self.assertNotIn('listed', self.rules.read_text().partition(filter_lists.BEGIN)[0])

    def test_without_time_the_same_period_is_read_again(self):
        with patch.object(core, 'used_patterns', return_value=({'^portal\\.example$'}, False)):
            self.count({'portal.example'}, MONDAY + 600)
        state = core.load(self.folder)
        self.assertEqual((state['read'], state['days'], core.unused_days(state, '^portal\\.example$')[1]), (None, [], MONDAY // DAY))
        self.count({'portal.example'}, MONDAY + 900)
        self.assertEqual(core.load(self.folder)['days'], [MONDAY // DAY])

    def test_nothing_is_read_or_stored_when_the_use_cannot_be_seen(self):
        for options in (dict(level='Warning'), dict(level='Notice')):
            self.configure(**options)
            self.count({'portal.example'}, MONDAY + 600).assert_not_called()
        self.assertFalse((self.folder / core.NAME).exists())
        self.config.unlink()
        self.assertEqual(job.main(), 0)

    def test_the_messages_are_read_once_from_each_journal(self):
        def journal(_namespace, _since, _until, take):
            for message in ('Request (file descriptor 1): CONNECT portal.example:443 HTTP/1.1', 'Request (file descriptor 1): GET http://tinyproxy.stats/ HTTP/1.0', 'Established connection to host "x"'):
                take(message)
            return True
        with patch.object(job, 'journal', side_effect=journal) as reading, patch.dict(os.environ, PROXYPERMIT_MANAGED_LOGGING='true'):
            self.assertEqual(job.destinations('allowlist', 1, 2, 'tinyproxy.stats'), ({'portal.example'}, True))
            self.assertEqual([call.args[0] for call in reading.call_args_list], ['proxypermit-traffic', None])
        with patch.object(job, 'journal', return_value=False):
            self.assertEqual(job.destinations('allowlist', 1, 2, 'tinyproxy.stats'), (set(), False))

    def test_a_damaged_record_starts_again(self):
        for text in ('', '[]', '{"schema":2}', '{"schema":1,"read":1,"days":["x"],"rules":{}}', '{"schema":1,"read":1,"days":[],"rules":{"a":[1]}}'):
            (self.folder / core.NAME).write_text(text)
            with self.subTest(text=text):
                self.assertEqual(core.load(self.folder), dict(read=None, days=[], rules={}))

    def test_the_console_shows_own_rules_without_temporary_ones(self):
        for day in range(3):
            self.count({'portal.example'}, MONDAY + day * DAY + 600)
        with patch.object(main, 'ENABLE_AUTH', False), patch.object(main.whitelist_manager, 'whitelist_path', self.rules), \
                patch.object(main, 'SESSION_STATE_FILE', str(self.folder / 'session.json')):
            client = main.app.test_client()
            shown = client.get('/api/filter/usage').get_json()
            listed = client.get('/api/entries')
            self.configure(level='Warning')
            silent = client.get('/api/filter/usage').get_json()
            self.configure(deny='No', level='Notice')
            blocklist = client.get('/api/filter/usage').get_json()
        first = MONDAY // DAY
        self.assertEqual([(rule['seen'], rule['used'], rule['days']) for rule in shown['rules']], [(first, first + 2, 0), (first, None, 2), (first, None, 2)])
        self.assertEqual((shown['mode'], shown['obstacle'], shown['counted']), ('allowlist', None, 3))
        self.assertEqual((silent['obstacle'], len(silent['rules']), blocklist['mode'], blocklist['obstacle']), ('silent', 3, 'blocklist', None))
        self.assertEqual(len(shown['revision']), 64)
        self.assertEqual(listed.status_code, 200)


if __name__ == '__main__':
    unittest.main()
