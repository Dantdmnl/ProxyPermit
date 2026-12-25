import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import console_settings
from app.web import manager as main

PASSWORD = 'server settings passphrase'
HASH = generate_password_hash(PASSWORD)


class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / console_settings.NAME

    def test_only_known_settings_with_a_valid_value_are_kept(self):
        good = dict(AUTH_LOGIN_MAX_ATTEMPTS='3', LOG_IP_MODE='full', SIGNIN_IP_MODE='', PRIVACY_CONTACT='Zoë', PRIVACY_POLICY_URL='https://example.org/p')
        self.assertEqual(console_settings.clean(dict(good, FLASK_SECRET_KEY='x', ENABLE_AUTH='false')), good)
        for name, values in dict(AUTH_LOGIN_MAX_ATTEMPTS=('0', '101', '', '-1', '٣', '3.5', 3), AUTH_LOGIN_RATE_LIMIT_ENABLED=('yes', True),
                                 LOG_IP_MODE=('none', ''), PRIVACY_CONTACT=('a\nADMIN=1', 'x' * 301),
                                 PRIVACY_POLICY_URL=('http://example.org', 'javascript:alert(1)', 'https://u:p@example.org', 'https://[x')).items():
            for value in values:
                with self.subTest(name=name, value=value):
                    self.assertEqual(console_settings.clean({name: value}), {})
        self.assertEqual(console_settings.clean([]), {})

    def test_every_worker_notices_a_change(self):
        first, second = console_settings.Live(), console_settings.Live()
        with patch.dict(os.environ, LOG_IP_MODE='hash', AUTH_LOGIN_MAX_ATTEMPTS='500', AUTH_LOGIN_LOCKOUT_SECONDS='soon'):
            self.assertFalse(first.refresh(self.path))
            self.assertEqual([first.shown(name) for name in ('LOG_IP_MODE', 'AUTH_LOGIN_MAX_ATTEMPTS', 'AUTH_LOGIN_LOCKOUT_SECONDS')], ['hash', '100', '120'])
            console_settings.write(self.path, dict(LOG_IP_MODE='full', UPDATE_CHECK='false'))
            for worker in (first, second):
                self.assertTrue(worker.refresh(self.path))
                self.assertFalse(worker.refresh(self.path))
                self.assertEqual((worker.shown('LOG_IP_MODE'), worker.values), ('full', dict(LOG_IP_MODE='full')))
            console_settings.write(self.path, dict(LOG_IP_MODE='full', UPDATE_CHECK='true'))
            self.assertFalse(first.refresh(self.path))
            self.path.unlink()
            self.assertTrue(first.refresh(self.path))
            self.assertEqual(first.shown('LOG_IP_MODE'), 'hash')


class SettingsApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        accounts, self.path = root / 'accounts.json', root / console_settings.NAME
        accounts.write_text(json.dumps({role: dict(password_hash=HASH, revision=role, role=role) for role in ('admin', 'manager')}))
        self.events = []
        self.addCleanup(main.load_live_settings)
        for patcher in (patch.object(main, 'ENABLE_AUTH', True), patch.object(main, 'AUTH_ACCOUNTS_FILE', str(accounts)),
                        patch.object(main, 'SESSION_STATE_FILE', str(root / 'session.json')), patch.object(console_settings, 'live', console_settings.Live()),
                        patch.dict(os.environ, DEPLOYMENT_MODE='standalone', LOG_IP_MODE='masked', SIGNIN_IP_MODE='', UPDATE_CHECK='false'),
                        patch.object(main.audit_logger, 'info', side_effect=lambda message, *a, **k: self.events.append(json.loads(message))),
                        patch.object(main.audit_logger, 'warning', side_effect=lambda message, *a, **k: self.events.append(json.loads(message)))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = self.login('admin')

    def login(self, name, password=PASSWORD, status=200):
        client = main.app.test_client()
        client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=password)).status_code, status)
        with client.session_transaction() as session:
            session['settings_csrf'] = 'token'
        return client

    def save(self, status=200, client=None, password=PASSWORD, token='token', **changes):
        values = {**{name: console_settings.live.shown(name) for name in console_settings.LIVE}, **changes}
        response = (client or self.client).post('/api/settings/server', json=dict(values=values, password=password), headers={'X-CSRF-Token': token})
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def test_a_change_works_at_once_and_the_rest_follows_the_server(self):
        self.save(AUTH_LOGIN_MAX_ATTEMPTS='2', LOG_IP_MODE='full', PRIVACY_CONTACT='privacy@example.org')
        self.assertEqual(json.loads(self.path.read_text()), dict(AUTH_LOGIN_MAX_ATTEMPTS='2', LOG_IP_MODE='full', PRIVACY_CONTACT='privacy@example.org'))
        self.assertEqual((self.events[-1]['event'], self.events[-1]['settings']), ('server_settings_changed', 'AUTH_LOGIN_MAX_ATTEMPTS=2 LOG_IP_MODE=full'))
        self.assertIn('privacy@example.org', self.client.get('/privacy').get_data(as_text=True))
        self.assertEqual(self.events[-1]['ip'], '127.0.0.0/24')
        self.login('manager', 'wrong', 401)
        self.assertEqual(self.events[-1]['ip'], '127.0.0.1')
        self.login('manager', 'wrong', 429)
        page = self.client.get('/settings').get_data(as_text=True)
        self.assertIn('After 2 failed attempts in 5 minutes', page)
        self.assertNotIn('privacy@example.org', self.client.get('/').get_data(as_text=True))

    def test_a_shorter_retention_period_is_a_warning_in_the_audit_log(self):
        with patch.dict(os.environ, LOG_RETENTION_DAYS='60', AUDIT_LOG_RETENTION_DAYS='9999'):
            page = self.client.get('/settings').get_data(as_text=True)
            self.assertRegex(page, r'(?s)Beheerlogs|Management logs')
            self.assertEqual([console_settings.live.shown(name) for name in console_settings.RETENTION], ['30', '60', '7'])
            self.save(400, LOG_RETENTION_DAYS='0')
            with patch.object(main.audit_logger, 'warning', side_effect=lambda text, *_: self.events.append(dict(json.loads(text), warned=True))):
                self.save(LOG_RETENTION_DAYS='90')
                self.assertNotIn('warned', self.events[-1])
                self.client.get('/settings')
                self.save(AUDIT_LOG_RETENTION_DAYS='14')
                self.assertTrue(self.events[-1]['warned'])
            self.assertEqual(json.loads(self.path.read_text()), dict(AUDIT_LOG_RETENTION_DAYS='14', LOG_RETENTION_DAYS='90'))
            self.assertIn('<strong>90</strong>', self.client.get('/settings').get_data(as_text=True))

    def test_an_unchanged_form_saves_nothing(self):
        self.save()
        self.assertFalse(self.path.exists())
        self.assertNotIn('server_settings_changed', [event['event'] for event in self.events])

    def test_incomplete_or_unsafe_changes_are_refused(self):
        self.save(400, AUTH_LOGIN_MAX_ATTEMPTS='0')
        self.save(400, FLASK_SECRET_KEY='x')
        self.save(400, UPDATE_CHECK='true')
        self.assertIn('longest lockout', self.save(400, AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED='true', AUTH_LOGIN_LOCKOUT_SECONDS='1000')['error'])
        self.save(401, password='wrong')
        self.save(403, token='other')
        self.save(403, client=self.login('manager'))
        self.assertFalse(self.path.exists())
        self.assertNotIn('id="server-settings"', self.login('manager').get('/settings').get_data(as_text=True))

    def test_a_damaged_file_keeps_the_settings_in_use(self):
        self.save(LOG_IP_MODE='full')
        self.client.get('/settings')
        self.path.write_text('{"LOG_IP_MODE"')
        self.assertEqual(self.client.get('/settings').status_code, 200)
        self.assertEqual(main.LOG_IP_MODE, 'full')


if __name__ == '__main__':
    unittest.main()
