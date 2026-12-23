import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.web import logs, manager as main, signins

FIREFOX = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0'


class ClientTests(unittest.TestCase):
    def test_only_the_family_is_kept(self):
        chrome = 'Mozilla/5.0 ({}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 {}Safari/537.36{}'
        for agent, expected in ((FIREFOX, 'Firefox · Windows'), (chrome.format('Linux; Android 10; K', 'Mobile ', ''), 'Chrome · Android'),
                                (chrome.format('Windows NT 10.0', '', ' Edg/140.0.0.0'), 'Edge · Windows'),
                                ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile Safari/604.1', 'Safari · iOS'),
                                ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1.15', 'Safari · macOS'),
                                ('curl/8.5.0', 'curl'), ('<script>', ''), (None, '')):
            self.assertEqual(signins.describe_client(agent), expected)

    def test_address_mode_follows_the_general_setting_until_chosen(self):
        for general, own, expected in (('masked', '', 'masked'), ('hash', '', 'hash'), ('masked', 'full', 'full'),
                                       ('full', 'masked', 'masked'), ('full', 'typo', 'masked'), ('', '', 'masked')):
            with patch.dict(os.environ, LOG_IP_MODE=general, SIGNIN_IP_MODE=own):
                self.assertEqual(signins.address_mode(), expected)


class SignInTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.audit = Path(temporary.name) / 'audit.log'
        self.audit.write_text('')
        self.role, self.user = 'admin', 'alice'
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'audit_log_path', lambda: self.audit),
                        patch.object(main, 'AUTH_ACCOUNTS_FILE', 'accounts.json'),
                        patch.object(main, 'load_accounts', return_value={'alice': {}, 'bob': {}}),
                        patch.dict(main.app.extensions, has_permission=lambda needed: self.role == 'admin'),
                        patch.dict(os.environ, LOG_IP_MODE='masked', SIGNIN_IP_MODE='full', AUDIT_LOG_RETENTION_DAYS='30')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def record(self, event, user, address, age=0.0):
        lines = []
        with main.app.test_request_context('/api/auth/login', method='POST', environ_base={'REMOTE_ADDR': address},
                                           headers={'User-Agent': FIREFOX}), \
                patch.object(main.audit_logger, 'info', lines.append), patch.object(main.audit_logger, 'warning', lines.append):
            main._auth_audit(event, level='info' if event == 'login_success' else 'warning', username=user, auth_method='local')
        item = json.loads(lines[0])
        item['timestamp'] = logs.iso(time.time() - age * 86400)
        with self.audit.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(item) + '\n')

    def fetch(self):
        client = main.app.test_client()
        with client.session_transaction() as state:
            state['user'] = self.user
        response = client.get('/api/sign-ins')
        self.assertEqual(response.status_code, 200, response.data)
        return response.get_json()

    def test_administrator_sees_everyone_and_new_addresses(self):
        self.record('login_success', 'alice', '192.0.2.10', age=40)
        self.record('login_success', 'alice', '192.0.2.10', age=3)
        self.record('login_success', 'alice', '192.0.2.10', age=2)
        self.record('login_success', 'alice', '2001:db8::7', age=1)
        self.record('login_failed', 'my password', '198.51.100.9')
        data = self.fetch()
        self.assertEqual([(item['user'], item['address'], item['success'], item['newAddress']) for item in data['items']],
                         [(None, '198.51.100.9', False, False), ('alice', '2001:db8::7', True, True),
                          ('alice', '192.0.2.10', True, False), ('alice', '192.0.2.10', True, False)])
        self.assertEqual(data['items'][0]['client'], 'Firefox · Windows')
        self.assertNotIn('my password', json.dumps(data))
        self.assertTrue(data['everyone'])

    def test_removed_accounts_keep_their_name(self):
        self.record('login_failed', 'former', '192.0.2.10', age=2)
        self.record('login_success', 'former', '192.0.2.10', age=1)
        self.record('login_failed', 'my password', '192.0.2.10')
        self.assertEqual([(item['user'], item['removed']) for item in self.fetch()['items']], [(None, False), ('former', True), ('former', True)])

    def test_a_full_address_in_a_network_recorded_before_is_not_new(self):
        with patch.dict(os.environ, SIGNIN_IP_MODE='masked'):
            self.record('login_success', 'alice', '192.0.2.10', age=3)
        self.record('login_success', 'alice', '192.0.2.10', age=2)
        self.record('login_success', 'alice', '198.51.100.7', age=1)
        self.assertEqual([(item['address'], item['newAddress']) for item in self.fetch()['items']],
                         [('198.51.100.7', True), ('192.0.2.10', False), ('192.0.2.0/24', False)])

    def test_other_users_see_only_their_own(self):
        self.record('login_success', 'alice', '192.0.2.10')
        self.record('login_failed', 'bob', '192.0.2.11')
        self.role, self.user = 'monitor', 'bob'
        data = self.fetch()
        self.assertEqual([(item['user'], item['address']) for item in data['items']], [('bob', '192.0.2.11')])
        self.assertFalse(data['everyone'])
        self.user = None
        self.assertEqual(self.fetch()['items'], [])

    def test_full_addresses_stay_out_of_the_general_logs(self):
        self.record('login_success', 'alice', '192.0.2.10')
        self.assertIn('192.0.2.10', self.audit.read_text())
        result = main.app.test_client().get('/api/logs?service=audit').get_json()
        self.assertEqual(len(result['logs']), 1)
        self.assertNotIn('192.0.2.10', json.dumps(result))
        self.assertNotIn('fields', result['logs'][0])

    def test_other_audit_events_keep_the_general_address_mode(self):
        self.record('logout', 'alice', '192.0.2.10')
        self.assertNotIn('192.0.2.10', self.audit.read_text())
        self.assertNotIn('Firefox', self.audit.read_text())

    def test_masked_sign_ins_record_only_the_network(self):
        with patch.dict(os.environ, SIGNIN_IP_MODE=''):
            self.record('login_success', 'alice', '192.0.2.10')
            self.assertEqual(self.fetch()['items'][0]['address'], '192.0.2.0/24')


if __name__ == '__main__':
    unittest.main()
