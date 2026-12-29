"""The weekly summary: when it is sent, what is in it, and what never is."""
import ast
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core import notifications as core, rule_usage
from app.runtime import notify, weekly_summary
from app.web import blocked, manager as main, notifications as routes

HOOK = dict(url='https://hooks.example.com/secret-path', format='json', key='k')
SETTINGS = dict(core.DEFAULT, webhook=HOOK, summary=0)
MONDAY = datetime(2026, 12, 28, 8, 0)
RULES = '^one\\.example$\n^two\\.example$  # Added later\n^soon\\.example$  # [until 2026-12-30 10:00 UTC] Trial\n#[off] ^off\\.example$\n'


def at(**change):
    return (MONDAY + timedelta(**change)).timestamp()


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config, self.rules, self.audit = self.folder / 'tinyproxy.conf', self.folder / 'rules.txt', self.folder / 'audit.log'
        self.config.write_text(f'Port 8888\nLogLevel Connect\nFilter "{self.rules}"\nFilterType ere\nFilterDefaultDeny Yes\n')
        self.rules.write_text(RULES)
        patcher = patch.dict(os.environ, SESSION_STATE_FILE=str(self.folder / 'session.json'), AUDIT_LOG_PATH=str(self.audit),
                             TINYPROXY_CONFIG_PATH=str(self.config), WHITELIST_PATH=str(self.rules))
        patcher.start()
        self.addCleanup(patcher.stop)


class ScheduleTests(Folder):
    def setUp(self):
        super().setUp()
        self.sent = []
        core.write(self.folder / notify.SETTINGS, SETTINGS)

    def run_at(self, moment, **observed):
        def send(_settings, item):
            self.sent.append(item)
        with patch.object(weekly_summary, 'lines', side_effect=lambda state, *_: weekly_summary.problems(state)):
            notify.run(moment, observed, dict(email=send, webhook=send))
        return [item['event'] for item in self.sent]

    def test_it_is_sent_once_a_week_from_the_first_planned_moment(self):
        self.assertEqual(self.run_at(at(minutes=30)), [])  # Just switched on: this morning has passed.
        self.assertEqual(self.run_at(at(days=7, minutes=-1)), [])
        self.assertEqual(self.run_at(at(days=7)), ['summary'])
        self.assertEqual(self.run_at(at(days=7, minutes=1)), ['summary'])
        self.assertEqual(self.run_at(at(days=13)), ['summary'])
        self.assertEqual(self.run_at(at(days=14, hours=3)), ['summary'] * 2)  # The server was off at eight.

    def test_another_day_or_a_long_time_off_never_gives_an_unexpected_summary(self):
        self.run_at(at(minutes=30))
        self.assertEqual(self.run_at(at(days=10)), [])  # Three days after the planned moment.
        self.assertEqual(self.run_at(at(days=14)), ['summary'])
        core.write(self.folder / notify.SETTINGS, dict(SETTINGS, summary=1))
        self.assertEqual(self.run_at(at(days=15, hours=1)), ['summary'])
        self.assertEqual(self.run_at(at(days=22)), ['summary'] * 2)
        core.write(self.folder / notify.SETTINGS, dict(SETTINGS, summary=None))
        self.assertEqual(self.run_at(at(days=29)), ['summary'] * 2)
        self.assertNotIn('summary', json.loads((self.folder / notify.STATE).read_text()))

    def test_it_can_be_requested_and_a_failure_does_not_repeat_it(self):
        (self.folder / notify.SUMMARY_REQUEST).touch()
        self.assertEqual(self.run_at(at(hours=5)), ['summary'])
        self.assertEqual(self.run_at(at(hours=6)), ['summary'])
        (self.folder / notify.SUMMARY_REQUEST).touch()
        with patch.object(weekly_summary, 'lines', side_effect=MemoryError), self.assertRaises(MemoryError):
            notify.run(at(hours=7), {}, {})
        self.assertEqual(self.run_at(at(hours=8)), ['summary'])

    def test_open_problems_come_first(self):
        self.run_at(at(minutes=30), proxy='down')
        self.run_at(at(minutes=31), proxy='down')
        self.run_at(at(days=7), proxy='down')
        self.assertEqual([item['event'] for item in self.sent], ['proxy', 'proxy', 'summary'])
        self.assertEqual(self.sent[-1]['text'], 'Needs attention now: 1.\nTinyproxy does not respond')

    def test_each_service_shows_the_lines_apart(self):
        item = core.summary_message(['There are no known problems on this node.', ['Refused requests: {0}, for {1} destinations.', '5', '2']],
                                    language='nl', node='proxy-1', version='1', now=0)
        self.assertEqual((item['title'], item['text'].split('\n')[1]), ('Weekoverzicht', 'Geweigerde verzoeken: 5, voor 2 bestemmingen.'))
        body = core.payload('teams', item)['attachments'][0]['content']['body']
        self.assertEqual([part['text'] for part in body], ['[proxy-1] Weekoverzicht', *item['text'].split('\n')])
        self.assertIn('\nGeweigerde', core.payload('slack', item)['text'])


class ContentTests(Folder):
    def refusals(self, *hosts):
        """The same requests on two of the seven days, as Tinyproxy records them."""
        def read(since, until):
            days = [day for day in (1, 3) if since <= at(days=-day, hours=1) <= until]
            return [dict(_raw=f'Proxying refused on filtered domain "{host}"', message=f'Proxying refused on filtered domain "{host}"', _id=f'{day}-{number}', _time=since)
                    for day in days for number, host in enumerate(hosts)], False
        return patch.object(blocked, 'refusals', side_effect=read)

    def lines(self, now=None, update=lambda _now: ''):
        words = core.translations('en')
        return [core.render(words, detail) for detail in weekly_summary.lines({}, self.folder, update, at() if now is None else now)]

    def test_a_week_in_a_few_lines(self):
        manager = weekly_summary.WhitelistManager(str(self.rules))
        manager.history.record('^one\\.example$\n', RULES)
        now = datetime.now().timestamp()
        days = [int(now // 86400) - day for day in range(35, 0, -1)]
        used = {rule_usage.key(weekly_summary.native_pattern('^one\\.example$')): [days[0] - 1, days[-1]],
                rule_usage.key(weekly_summary.native_pattern('^two\\.example$')): [days[0] - 1, None]}
        rule_usage.save(self.folder, dict(read=int(now), days=days, rules=used))
        self.rules.write_text(RULES.replace('2026-12-30 10:00', datetime.fromtimestamp(now + 86400, timezone.utc).strftime('%Y-%m-%d %H:%M')))
        manager.history.record(RULES, self.rules.read_text())

        def record(event, age, **fields):
            stamp = datetime.fromtimestamp(now - age, timezone.utc).isoformat().replace('+00:00', 'Z')
            return json.dumps(dict(timestamp=stamp, event=event, username='alice', ip='192.0.2.7', **fields)) + '\n'
        self.audit.write_text(record('login_failed', 8 * 86400) + record('login_failed', 90) + record('login_blocked', 60) + record('login_success', 30))
        with patch.object(blocked, 'refusals', return_value=([], False)):
            found = self.lines(now, lambda _now: ['Version {0} is available. This node runs {1}.', '9.0.0', '1.5.0'])
        self.assertEqual(found, ['There are no known problems on this node.', 'No requests were refused.',
                                 'Changes to the filter rules: 2, with 4 added and 1 removed.', 'Temporary rules that end within a week: 1.',
                                 'Rules that nobody used on 30 days with traffic: 1.', 'Failed sign-ins: 1. Blocked after repeated failures: 1.',
                                 'Version 9.0.0 is available. This node runs 1.5.0.'])
        self.assertNotRegex('\n'.join(found), 'alice|192')

    def test_the_week_is_added_up_and_names_are_not_links(self):
        with self.refusals('ads.example.com', 'ads.example.com', 'b.example', 'c.example', 'd.example', 'e.example', 'f.example', 'tinyproxy.stats'):
            found = self.lines()
        self.assertEqual(found[1:3], ['Refused requests: 14, for 6 destinations.',
                                      'Refused most: ads[.]example[.]com (4), b[.]example (2), c[.]example (2), d[.]example (2), e[.]example (2).'])

    def test_what_the_proxy_does_not_record_is_said(self):
        text = self.config.read_text()
        with self.refusals('a.example'):
            self.config.write_text(text.replace('Connect', 'Warning'))
            self.assertIn('Refused requests are not counted: the proxy records them only from log level Notice.', self.lines())
            self.config.write_text('Port 8888\n')
            self.assertIn('The filter is off.', self.lines())
        self.config.write_text(text)
        with patch.object(blocked, 'refusals', return_value=([], True)):
            self.assertIn('The refused requests could not be read completely.', self.lines())

    def test_every_line_is_translated(self):
        words = core.translations('nl')
        tree = ast.parse(Path(weekly_summary.__file__).read_text(encoding='utf-8'))
        texts = {node.value for function in tree.body if isinstance(function, ast.FunctionDef) for part in function.body[bool(ast.get_docstring(function)):]
                 for node in ast.walk(part) if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value[:1].isupper() and node.value.endswith('.')}
        self.assertEqual(len(texts), 14)
        for text in texts | {'Weekly summary'}:
            self.assertNotEqual(words.get(text, text), text)

    def test_one_unreadable_source_does_not_cost_the_rest(self):
        self.audit.mkdir()
        self.config.unlink()
        with patch.object(weekly_summary.logger, 'warning') as warned:
            found = self.lines()
        self.assertEqual(found[0], 'There are no known problems on this node.')
        self.assertGreaterEqual(warned.call_count, 2)


class SettingsTests(Folder):
    def setUp(self):
        super().setUp()
        self.events = []
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'SESSION_STATE_FILE', str(self.folder / 'session.json')),
                        patch.object(main.audit_logger, 'info', side_effect=lambda text, *a, **k: self.events.append(text))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        with self.client.session_transaction() as session:
            session['settings_csrf'] = 'token'

    def post(self, path, data):
        return self.client.post('/api/settings/notifications' + path, json=data, headers={'X-CSRF-Token': 'token'})

    def test_the_day_is_checked_kept_and_shown(self):
        revision = self.client.get('/api/settings/notifications').json['revision']
        for wrong in (7, -1, '0', True, 1.0):
            self.assertEqual(self.post('', dict(SETTINGS, summary=wrong, revision=revision)).status_code, 400, wrong)
        data = self.post('', dict(SETTINGS, summary=2, revision=revision)).json
        self.assertEqual((data['settings']['summary'], datetime.fromtimestamp(data['nextSummary']).strftime('%a %H:%M')), (2, 'Wed 08:00'))
        self.assertIn('Wed', self.events[-1])
        # Settings and backups of an earlier version have no day.
        old = {key: value for key, value in SETTINGS.items() if key != 'summary'}
        data = self.post('', dict(old, revision=data['revision'])).json
        self.assertEqual((data['settings']['summary'], data['nextSummary']), (None, None))

    def test_the_settings_say_when_refusals_are_not_recorded(self):
        config = self.folder / 'level.conf'
        with patch.object(routes, 'config_store', return_value=SimpleNamespace(path=config)):
            for text, expected in (('LogLevel Warning\n', False), ('LogLevel Notice\n', True), ('Port 8888\n', True), (None, None)):
                config.write_text(text, encoding='utf-8') if text else config.unlink()
                self.assertIs(self.client.get('/api/settings/notifications').json['refusalsRecorded'], expected, text)

    def test_a_summary_on_request_is_left_to_the_timer(self):
        self.assertEqual(self.client.post('/api/settings/notifications/summary', json={}).status_code, 403)
        self.assertEqual(self.post('/summary', {}).status_code, 409)
        core.write(self.folder / notify.SETTINGS, SETTINGS)
        with patch.object(routes, 'TIMER', self.folder / 'missing'):
            self.assertEqual(self.post('/summary', {}).status_code, 409)
        with patch.object(routes, 'TIMER', self.config):
            self.assertTrue(self.post('/summary', {}).json['summaryRequested'])
        self.assertTrue((self.folder / notify.SUMMARY_REQUEST).is_file())


if __name__ == '__main__':
    unittest.main()
