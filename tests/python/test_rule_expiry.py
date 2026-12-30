"""Rules with an end time: notation, removal, the console API and the timer."""
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app.core import filter_lists, rule_expiry
from app.core.filter_history import FilterHistory
from app.core.filters import WhitelistManager
from app.runtime import notify, rule_expiry as timer
from app.web import manager as main
from app.web.rule_expiry import ExpiryError

NOON = int(datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc).timestamp())
KEPT = '# Office [until 2020-01-01 00:00 UTC]\n^portal\\.example$  # Portal\n'
OVER = '^printer\\.example$  # [until 2026-12-29 11:59 UTC] Printer\n'
LATER = '^later\\.example$  # [until 2026-12-29 12:01 UTC]\n'


class NotationTests(unittest.TestCase):
    def test_an_end_time_survives_reading_and_writing(self):
        text = rule_expiry.join('Printer', NOON - 30)
        self.assertEqual(text, '[until 2026-12-29 12:00 UTC] Printer')
        self.assertEqual(rule_expiry.split(text), (NOON, 'Printer'))
        self.assertEqual(rule_expiry.split(rule_expiry.join(None, NOON)), (NOON, None))
        self.assertEqual(rule_expiry.join(text, NOON + 3600), '[until 2026-12-29 13:00 UTC] Printer')
        self.assertEqual(rule_expiry.join(text, None), 'Printer')
        self.assertIsNone(rule_expiry.join(rule_expiry.join(None, NOON), None))

    def test_other_text_is_only_a_description(self):
        for text in (None, '', 'Printer', '[until tomorrow] Printer', '[until 2026-13-45 99:00 UTC] Printer'):
            self.assertEqual(rule_expiry.split(text), (None, text))

    def test_only_own_rules_whose_time_is_over_disappear(self):
        listed = filter_lists.block({'ads.example': filter_lists.TREE})
        updated, gone = rule_expiry.without_ended(KEPT + OVER + LATER + listed, NOON)
        self.assertEqual((updated, gone), (KEPT + LATER + listed, [OVER.strip()]))
        for content in (KEPT, KEPT + LATER, '', '#x  # [until 2020-01-01 00:00 UTC]\n', listed):
            self.assertEqual(rule_expiry.without_ended(content, NOON), (content, []))
        self.assertEqual(rule_expiry.without_ended(OVER.strip(), NOON), ('', [OVER.strip()]))

    def test_a_description_with_an_invisible_line_break_leaves_nothing_behind(self):
        """Tinyproxy would use what stays behind as a rule, and an allowlist would then permit more."""
        for mark in ('\u2028', '\u2029', '\x85', '\x0b', '\x0c', '\x1c', '\r'):
            with self.subTest(mark=mark):
                line = OVER.replace('Printer', f'Office{mark}bank')
                self.assertEqual(rule_expiry.without_ended(KEPT + line, NOON), (KEPT, [line.strip()]))

    def test_a_period_and_a_moment_have_limits(self):
        ask = lambda **data: rule_expiry.requested(data, NOON)
        self.assertEqual([ask(expires_in=3600), ask(expires_at=NOON + 60), ask(), ask(expires_in=None)], [NOON + 3600, NOON + 60, None, None])
        for data in (dict(expires_in=0), dict(expires_in=-3600), dict(expires_in=True), dict(expires_in='3600'), dict(expires_in=3600.5), dict(expires_in=10 ** 18),
                     dict(expires_at=NOON), dict(expires_at=NOON * 1000), dict(expires_in=3600, expires_at=NOON + 3600)):
            with self.assertRaises(ValueError, msg=data):
                ask(**data)


class ExpiryTests(unittest.TestCase):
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
                        patch.object(main.audit_logger, 'info', side_effect=lambda text, *a, **k: self.events.append(text)),
                        patch('app.web.proxy.activation_supported', return_value=False),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), WHITELIST_PATH=str(self.path), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()

    def send(self, method, path, status=200, **data):
        response = getattr(self.client, method)(path, json=data)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def rule(self, name):
        return next(entry for entry in self.client.get('/api/entries').get_json()['entries'] if entry.get('domain_hint') == name)

    def test_a_rule_gets_keeps_changes_and_loses_its_end_time(self):
        self.send('post', '/api/entries', content='printer.example', description='Printer', expires_in=3600)
        rule = self.rule('printer.example')
        self.assertEqual(rule['description'], 'Printer')
        self.assertTrue(3540 <= rule['expires'] - time.time() <= 3661)
        path = f"/api/entries/{rule['id']}"
        self.send('put', path, content='printer.example', description='New printer')
        self.assertEqual((self.rule('printer.example')['description'], self.rule('printer.example')['expires']), ('New printer', rule['expires']))
        self.send('put', path, content='printer.example', description='New printer', expires_in=86400)
        self.assertGreater(self.rule('printer.example')['expires'], rule['expires'])
        self.send('put', path, content='printer.example', description='New printer', expires_in=None)
        self.assertIsNone(self.rule('printer.example')['expires'])
        self.assertNotIn('until 2', self.path.read_text().splitlines()[-1])

    def test_a_wrong_end_time_changes_nothing(self):
        self.send('post', '/api/entries', 400, content='printer.example', expires_in=5)
        self.send('post', '/api/entries', 400, content='Printers', is_comment=True, expires_in=3600)
        self.send('put', f"/api/entries/{self.rule('portal.example')['id']}", 400, content='portal.example', expires_at=1)
        self.assertEqual(self.path.read_text(), KEPT)

    def test_an_ended_rule_is_removed_recorded_and_can_be_restored(self):
        self.path.write_text(KEPT + OVER + LATER, newline='')
        self.assertEqual(main.app.extensions['expire_rules'](NOON), [OVER.strip()])
        self.assertEqual(self.path.read_text(), KEPT + LATER)
        change = self.manager.history.changes(self.manager.own_content())[0]
        self.assertEqual((change['removed'], change['added']), ([OVER.strip()], []))
        self.assertTrue(any('rule_expired' in event and change['id'] in event for event in self.events), self.events)
        self.assertEqual(main.app.extensions['expire_rules'](NOON), [])

    def test_a_linux_installation_uses_the_safe_activation(self):
        self.path.write_text(KEPT + OVER, newline='')
        with patch('app.web.proxy.activation_supported', return_value=True), \
                patch.object(self.manager, 'reload_tinyproxy', return_value=(False, 'no')), patch.object(self.manager, 'restart_tinyproxy', return_value=(False, 'no')):
            with self.assertRaises(ExpiryError):
                main.app.extensions['expire_rules'](NOON)
            self.assertIn('printer', self.path.read_text())
        # The failed attempt could not confirm the return either; that checkpoint now asks for recovery.
        for item in (self.path.parent / '.proxypermit-config-backups').glob('pending-*'):
            item.unlink()
        with patch('app.web.proxy.activation_supported', return_value=True), \
                patch.object(self.manager, 'reload_tinyproxy', return_value=(True, None)) as reload, patch.object(self.manager, 'restart_tinyproxy', return_value=(True, None)) as restart:
            self.assertEqual(main.app.extensions['expire_rules'](NOON), [OVER.strip()])
        self.assertEqual((self.path.read_text(), reload.call_count + restart.call_count), (KEPT, 1))
        self.assertEqual(self.manager.history.changes(KEPT)[0]['removed'], [OVER.strip()])

    def test_a_draft_or_another_node_holds_the_removal(self):
        self.path.write_text(KEPT + OVER, newline='')
        with patch('app.web.proxy.has_pending_changes', return_value=True), self.assertRaises(ExpiryError):
            main.app.extensions['expire_rules'](NOON)
        with patch('app.web.proxy.rules_obstacle', return_value='Node B'):
            self.assertEqual(main.app.extensions['expire_rules'](NOON), [])
        self.assertEqual(self.path.read_text(), KEPT + OVER)

    def test_the_timer_and_the_notification(self):
        self.assertEqual((timer.main(), notify.ended_rules()), (0, ''))
        past = datetime.fromtimestamp(time.time() - 600, timezone.utc).strftime(rule_expiry.FORMAT)
        self.path.write_text(KEPT + f'^old\\.example$  # [until {past} UTC]\n', newline='')
        self.assertEqual(notify.ended_rules(), ['Rules past their end time: {0}.', '1'])
        with patch('app.web.proxy.has_pending_changes', return_value=True):
            for moment, lines in ((2 * 3600 + 10, 1), (2 * 3600 + 70, 0)):
                with patch.object(timer.time, 'time', return_value=time.time() // 3600 * 3600 + moment), patch.object(main.app.logger, 'warning') as warning:
                    self.assertEqual((timer.main(), warning.call_count), (0, lines))
        self.assertEqual((timer.main(), notify.ended_rules(), self.path.read_text()), (0, '', KEPT))
        self.path.unlink()
        self.assertEqual((timer.main(), notify.ended_rules()), (0, ''))

    def test_import_keeps_the_end_time(self):
        manager = WhitelistManager(str(self.path))
        self.send('post', '/api/import', content='printer.example  # [until 2026-12-29 11:59 UTC] Printer', mode='append')
        self.assertEqual([entry['expires'] for entry in manager.read_whitelist() if entry['type'] != 'comment'], [None, NOON - 60])
        self.assertIn('printer.example # [until 2026-12-29 11:59 UTC] Printer', manager.render_export_content(prefer_readable=True))


if __name__ == '__main__':
    unittest.main()
