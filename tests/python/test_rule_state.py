"""Rules that are switched off, and rules that work only on certain days and hours."""
import json
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from app.core import rule_expiry, rule_state as state
from app.core.filter_history import FilterHistory
from app.core.filters import WhitelistManager
from app.runtime import notify, rule_expiry as timer
from app.web import manager as main
from app.web.rule_expiry import ExpiryError

ZONE = 'Europe/Amsterdam'
OFFICE = dict(days=[0, 1, 2, 3, 4], start='08:00', end='17:00', zone=ZONE)
MARKED = '[Mon,Tue,Wed,Thu,Fri 08:00-17:00 Europe/Amsterdam]'
KEPT = '# Office\n^portal\\.example$  # Portal\n'
GAMES = f'^games\\.example$  # {MARKED} Games\n'


def at(text):
    """A moment on the clock of the office. 28 December 2026 is a Monday."""
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(ZONE)).timestamp()


class HoursTests(unittest.TestCase):
    def test_hours_survive_reading_and_writing(self):
        self.assertEqual(state.join('Games', OFFICE), f'{MARKED} Games')
        self.assertEqual(state.hours(f'{MARKED} Games'), (OFFICE, 'Games'))
        self.assertEqual(state.hours('[Mon 8-17] Games [see plan]'), (None, '[Mon 8-17] Games [see plan]'))
        both = rule_expiry.join(state.join('Games', OFFICE), at('2026-12-31 12:00'))
        self.assertEqual(state.hours(rule_expiry.split(both)[1]), (OFFICE, 'Games'))
        self.assertEqual(state.join(f'{MARKED} Games', None), 'Games')

    def test_requested_hours_are_checked(self):
        self.assertEqual(state.clean(dict(OFFICE, days=[4, 0, 0])), dict(OFFICE, days=[0, 4]))
        self.assertIsNone(state.clean(None))
        for change in (dict(days=[]), dict(days=[7]), dict(days=[True]), dict(days='Mon'), dict(start='8:00'), dict(end='24:00'), dict(end=None), dict(zone='Mars/Base'),
                       dict(zone='../../etc/passwd'), dict(zone=1), dict(extra=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                state.clean(dict(OFFICE, **change))
        for value in ([], 'x', {}, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                state.clean(value)

    def test_a_rule_works_within_its_hours(self):
        night, whole = dict(OFFICE, days=[4], start='22:00', end='06:00'), dict(OFFICE, days=[5, 6], start='00:00', end='00:00')
        for value, moment, expected in (
                (OFFICE, '2026-12-28 07:59', False), (OFFICE, '2026-12-28 08:00', True), (OFFICE, '2026-12-28 16:59', True), (OFFICE, '2026-12-28 17:00', False), (OFFICE, '2026-12-27 12:00', False),
                (night, '2027-01-01 21:59', False), (night, '2027-01-01 22:00', True), (night, '2027-01-02 05:59', True), (night, '2027-01-02 06:00', False), (night, '2027-01-01 05:00', False),
                (whole, '2027-01-01 23:59', False), (whole, '2027-01-02 00:00', True), (whole, '2027-01-03 23:59', True), (whole, '2027-01-04 00:00', False),
                # The clock on the wall counts, also after the change to summer time.
                (OFFICE, '2027-03-29 08:00', True), (OFFICE, '2027-03-29 07:59', False)):
            with self.subTest(moment=moment, value=value):
                self.assertEqual(state.is_open(value, at(moment)), expected)
        self.assertIsNone(state.is_open(dict(OFFICE, zone='Mars/Base'), 0))

    def test_only_rules_with_hours_change(self):
        monday, evening = at('2026-12-28 12:00'), at('2026-12-28 20:00')
        fixed = KEPT + f'#[off] {GAMES}# {MARKED} only a comment\n#[waiting] ^old\\.example$  # no hours\n^mars\\.example$  # [Mon 08:00-17:00 Mars/Base]\n'
        self.assertEqual(state.settle(fixed, evening), (fixed, []))
        closed, changed = state.settle(fixed + GAMES, evening)
        self.assertEqual((closed, len(changed)), (fixed + f'#[waiting] {GAMES}', 1))
        self.assertEqual(state.settle(closed, monday)[0], fixed + GAMES)
        self.assertEqual(state.steady(closed), state.steady(fixed + GAMES))
        self.assertEqual([state.late(GAMES, at(f'2026-12-28 {clock}')) for clock in ('16:00', '17:01', '17:03')], [0, 0, 1])
        self.assertEqual(rule_expiry.without_ended('#[off] ^old\\.example$  # [until 2026-01-01 10:00 UTC]\n' + KEPT, monday), (KEPT, ['#[off] ^old\\.example$  # [until 2026-01-01 10:00 UTC]']))


class RuleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.path, self.config, self.events = root / 'filter.txt', root / 'tinyproxy.conf', []
        self.path.write_text(KEPT, newline='')
        self.config.write_text(f'Port 3128\nAllow 127.0.0.1\nFilter "{self.path.as_posix()}"\nFilterType ere\nFilterDefaultDeny Yes\n')
        self.manager = main.whitelist_manager
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'WHITELIST_PATH', str(self.path)),
                        patch.object(self.manager, 'whitelist_path', self.path), patch.object(self.manager, 'last_version', None),
                        patch.object(self.manager, 'history', FilterHistory(root / '.backups')), patch.object(main, 'restart_tinyproxy_async'),
                        patch.object(main.audit_logger, 'info', side_effect=lambda text, *a, **k: self.events.append(json.loads(text))),
                        patch('app.web.proxy.activation_supported', return_value=False),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), WHITELIST_PATH=str(self.path), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()

    def send(self, method, path, status=200, **data):
        response = getattr(self.client, method)(path, json=data)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def entries(self):
        return self.client.get('/api/entries').get_json()

    def switch(self, *ids, active, status=200):
        return self.send('post', '/api/entries/switch', status, entry_ids=list(ids), active=active, revision=self.entries()['revision'])

    def clock(self, text):
        patcher = patch.object(time, 'time', return_value=at(text))
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, host):
        return self.send('post', '/api/filter/check', address=host)

    def test_a_rule_is_switched_off_and_on(self):
        self.assertTrue(self.check('portal.example')['allowed'])
        self.switch(1, active=False)
        self.assertEqual(self.path.read_text(), KEPT.replace('^portal', '#[off] ^portal'))
        rule = self.entries()['entries'][1]
        self.assertEqual((rule['type'], rule['state'], rule['domain_hint'], rule['description']), ('regex', 'off', 'portal.example', 'Portal'))
        answer = self.check('portal.example')
        self.assertEqual((answer['allowed'], answer['rules'], [(item['text'], item['state']) for item in answer['idle']]), (False, [], [('portal.example', 'off')]))
        self.assertIn('uitgezet', self.send('post', '/api/entries', 400, content='portal.example')['error'])
        # Other changes keep it off, and it stays editable.
        self.send('put', '/api/entries/1', content='portal.example', description='Old portal')
        self.assertTrue(self.path.read_text().endswith('#[off] ^portal\\.example(:[0-9]+)?$  # Old portal\n'), self.path.read_text())
        self.switch(1, active=False)
        self.switch(1, active=True)
        self.assertEqual(self.entries()['entries'][1]['state'], 'on')
        self.assertTrue(self.check('portal.example')['allowed'])
        self.assertEqual([event['event'] for event in self.events if 'switch' in event['event']], ['whitelist_switch_off'] * 2 + ['whitelist_switch_on'])

    def test_a_wrong_choice_changes_nothing(self):
        for ids in ((0,), (), (2,), (-1,)):  # A comment, nothing, and rules that do not exist.
            self.switch(*ids, active=False, status=400)
        self.send('post', '/api/entries/switch', 400, entry_ids=[1], active='no', revision=self.entries()['revision'])
        self.send('post', '/api/entries/switch', 400, entry_ids=[1], active=False)
        self.send('post', '/api/entries/switch', 409, entry_ids=[1], active=False, revision='0' * 64)
        self.assertEqual(self.path.read_text(), KEPT)

    def test_a_rule_with_hours_waits_and_returns(self):
        self.clock('2026-12-28 20:00')
        self.send('post', '/api/entries', content='games.example', description='Games', hours=OFFICE)
        self.assertTrue(self.path.read_text().startswith(KEPT + '#[waiting] ^games'), self.path.read_text())
        rule = self.entries()['entries'][2]
        self.assertEqual((rule['state'], rule['hours'], rule['description']), ('waiting', OFFICE, 'Games'))
        versions = len(self.manager.history.versions())
        self.clock('2026-12-29 08:00')
        self.assertEqual(timer.main(), 0)
        self.assertEqual(self.entries()['entries'][2]['state'], 'on')
        self.clock('2026-12-29 17:00')
        self.assertEqual((timer.main(), timer.main()), (0, 0))
        self.assertEqual(self.entries()['entries'][2]['state'], 'waiting')
        self.assertEqual([(event['event'], event['count']) for event in self.events if event['event'] in ('rule_opened', 'rule_closed')], [('rule_opened', '1'), ('rule_closed', '1')])
        # Opening and closing leaves the history of real changes alone.
        self.assertEqual(len(self.manager.history.versions()), versions)
        self.assertTrue(self.manager.history.changes(self.manager.own_content())[0]['exact'])
        # Switched off by a person, it does not return by itself; switched on again, it waits for its hours.
        self.switch(2, active=False)
        self.clock('2026-12-30 09:00')
        timer.main()
        self.assertEqual(self.entries()['entries'][2]['state'], 'off')
        self.switch(2, active=True)
        self.assertEqual(self.entries()['entries'][2]['state'], 'on')
        self.clock('2026-12-30 18:00')
        self.switch(2, active=False)
        self.switch(2, active=True)
        self.assertEqual(self.entries()['entries'][2]['state'], 'waiting')

    def test_hours_change_stay_and_disappear(self):
        self.clock('2026-12-28 12:00')
        self.send('put', '/api/entries/1', content='portal.example', description='Portal', hours=OFFICE)
        self.assertEqual(self.entries()['entries'][1]['hours'], OFFICE)
        self.send('put', '/api/entries/1', content='portal.example', description='New', expires_in=3600)
        rule = self.entries()['entries'][1]
        self.assertEqual((rule['hours'], rule['description'], rule['expires'] is not None), (OFFICE, 'New', True))
        self.send('put', '/api/entries/1', content='portal.example', description='New', hours=dict(OFFICE, days=[6]))
        self.assertEqual(self.entries()['entries'][1]['state'], 'waiting')
        self.send('put', '/api/entries/1', content='portal.example', description='New', hours=None, expires_in=None)
        self.assertTrue(self.path.read_text().endswith('\n^portal\\.example(:[0-9]+)?$  # New\n'), self.path.read_text())
        self.send('put', '/api/entries/1', 400, content='portal.example', hours=dict(OFFICE, days=[]))
        self.send('post', '/api/entries', 400, content='Group', is_comment=True, hours=OFFICE)

    def test_a_draft_holds_the_change_and_someone_gets_a_message(self):
        self.clock('2026-12-28 17:05')
        self.path.write_text(KEPT + GAMES, newline='')
        self.assertEqual(notify.ended_rules(), ['Rules that do not follow their hours: {0}.', '1'])
        with patch('app.web.proxy.has_pending_changes', return_value=True), self.assertRaises(ExpiryError):
            main.app.extensions['expire_rules']()
        with patch('app.web.proxy.rules_obstacle', return_value='Node B'):
            self.assertEqual(main.app.extensions['expire_rules'](), [])
        self.assertEqual(self.path.read_text(), KEPT + GAMES)
        main.app.extensions['expire_rules']()
        self.assertEqual(notify.ended_rules(), '')

    def test_an_old_version_returns_in_the_right_state(self):
        self.clock('2026-12-28 12:00')
        self.path.write_text(KEPT + GAMES, newline='')
        self.manager.delete_entry(2)
        self.clock('2026-12-28 20:00')
        self.assertEqual(self.manager.restore_version(self.manager.history.versions()[0]['id']), (True, None))
        self.assertEqual(self.path.read_text(), KEPT + f'#[waiting] {GAMES}')

    def test_a_script_sees_and_sets_the_state(self):
        manager = WhitelistManager(str(self.path))
        pattern = manager.rule_pattern('portal.example')[0]
        self.assertEqual(manager.merge_rules([dict(pattern=pattern, enabled=False)], []), (None, ['changed']))
        self.assertEqual(manager.merge_rules([dict(pattern=pattern)], []), (None, ['unchanged']))
        self.assertEqual(manager.read_whitelist()[1]['state'], 'off')
        self.clock('2026-12-28 20:00')
        self.assertEqual(manager.merge_rules([dict(pattern=pattern, enabled=True, hours=OFFICE)], []), (None, ['changed']))
        self.assertEqual(manager.read_whitelist()[1]['state'], 'waiting')
        self.assertEqual(manager.merge_rules([dict(pattern=pattern, enabled=True, hours=OFFICE)], []), (None, ['unchanged']))


if __name__ == '__main__':
    unittest.main()
