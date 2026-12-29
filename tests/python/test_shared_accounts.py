"""Two consoles: node A offers its accounts and node B uses them without losing its own."""
import json
import logging
import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import accounts as store, shared_accounts as sharing
from app.core.files import LockTimeout
from app.runtime import ha_reconcile, ha_wsgi
from app.web import ha_replication as replication, manager as main

PASSWORD = 'correct horse battery'
HASH = generate_password_hash(PASSWORD)
TOTP = 'A' * 32
KEY = 'b' * 64


def local(role='admin', **values):
    return dict(password_hash=HASH, revision='r-' + role, role=role, **values)


class SharedAccountsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder, self.records = Path(temp.name), []
        self.starts = dict(a=dict(root=local(), Anna=local('manager', totp_secret=TOTP), eve=dict(password_hash=store.COMPANY_HASH, role='monitor', revision='c', company=dict(subject='eve'))),
                           b=dict(local=local()))
        for name, accounts in self.starts.items():
            (self.folder / name).mkdir()
            (self.folder / name / 'accounts.json').write_text(json.dumps(accounts))
        self.asked = 0
        for item in (patch.object(replication, 'fetch_primary', side_effect=self.fetch),
                     patch('app.web.proxy.activation_supported', return_value=True),
                     patch.object(main.audit_logger, 'info', side_effect=lambda text, *_, **__: self.records.append(str(text)))):
            item.start()
            self.addCleanup(item.stop)
        for name in ('a', 'b'):
            with self.on(name):
                replication.write_state('peer', dict(key=KEY, pin='c' * 64))

    @contextmanager
    def on(self, name):
        folder = self.folder / name
        with patch.dict(os.environ, DEPLOYMENT_MODE='ha', PROXYPERMIT_MANAGED_HA='true', PROXYPERMIT_HA_NODE=name,
                        NODE0_ADDRESS='192.0.2.11', NODE1_ADDRESS='192.0.2.12', VIP_ADDRESS='192.0.2.10', SESSION_STATE_FILE=str(folder / 'session.json')), \
                patch.object(main, 'SESSION_STATE_FILE', str(folder / 'session.json')), \
                patch.object(main, 'ENABLE_AUTH', True), patch.object(main, 'AUTH_ACCOUNTS_FILE', str(folder / 'accounts.json')):
            yield folder

    def fetch(self, _pins, key, action, **_):
        """The request of B, answered by the real endpoint of A."""
        self.assertEqual(action, 'accounts')
        self.asked += 1
        with self.on('a'):
            response = main.app.test_client().get('/internal/ha/accounts', headers={'Authorization': 'Bearer ' + key})
            if response.status_code != 200:
                raise replication.ConfigError('The primary HA node refused the request.')
            return response.get_json()

    def accounts(self, name):
        return json.loads((self.folder / name / 'accounts.json').read_text())

    def change(self, name, **values):
        path = self.folder / name / 'accounts.json'
        path.write_text(json.dumps({key: value for key, value in {**self.accounts(name), **values}.items() if value}))

    def client(self, name, user):
        client = main.app.test_client()
        with client.session_transaction() as session:
            session.update(user=user, session_version=main._get_session_version(), account_revision=self.accounts(name)[user]['revision'], settings_csrf='csrf')
        return client

    def save(self, name, enabled, user=None, status=200, password=PASSWORD, **values):
        with self.on(name):
            client = self.client(name, user or dict(a='root', b='local')[name])
            response = client.post('/api/settings/shared-accounts', json=dict(enabled=enabled, password=password, otp='', **values),
                                   headers={'X-CSRF-Token': 'csrf', 'Origin': 'https://localhost'}, base_url='https://localhost')
            self.assertEqual(response.status_code, status, response.get_data(as_text=True))
            return response.get_json()

    def receive(self, force=True):
        with self.on('b'), main.app.app_context():
            main.app.extensions['receive_accounts'](force=force)

    def test_both_nodes_have_to_allow_it(self):
        self.assertEqual(self.save('b', True)['state'], 'not-shared')
        self.assertEqual(self.accounts('b'), self.starts['b'])
        self.save('a', True)
        self.receive()
        received = self.accounts('b')
        self.assertEqual(sorted(received), ['Anna', 'local', 'root'])
        self.assertEqual((received['Anna']['role'], received['Anna']['totp_secret'], received['Anna']['shared']), ('manager', TOTP, True))
        self.assertTrue(store.verify_password(received['root'], PASSWORD))
        self.assertNotIn('r-manager', json.dumps(received['Anna']))

    def test_everything_from_a_stays_read_only_on_b(self):
        self.save('a', True)
        self.save('b', True)
        with self.on('b'):
            self.assertEqual(self.client('b', 'root').post('/api/settings/shared-accounts', json=dict(enabled=False, password=PASSWORD), base_url='https://localhost',
                                                          headers={'X-CSRF-Token': 'csrf', 'Origin': 'https://localhost'}).status_code, 403)
            for body in (dict(action='remove', username='Anna'), dict(action='role', username='Anna', role='admin'), dict(action='remove', username='local')):
                user = 'root' if body['username'] == 'local' else 'local'
                response = self.client('b', user).post('/api/settings/accounts', json=dict(body, password=PASSWORD), base_url='https://localhost',
                                                       headers={'X-CSRF-Token': 'csrf', 'Origin': 'https://localhost'})
                self.assertEqual(response.status_code, 409, response.get_data(as_text=True))
                self.assertIn('ten minste' if body['username'] == 'local' else 'Node A beheert', response.get_json()['error'])

    def test_changes_follow_and_end_sessions_only_when_needed(self):
        self.save('a', True)
        self.save('b', True)
        before = self.accounts('b')
        self.receive()
        self.assertEqual(self.accounts('b'), before)
        self.change('a', Anna=dict(self.accounts('a')['Anna'], role='monitor'), root=None, new=local())
        self.receive()
        after = self.accounts('b')
        self.assertEqual(sorted(after), ['Anna', 'local', 'new'])
        self.assertNotEqual(after['Anna']['revision'], before['Anna']['revision'])
        self.assertEqual(after['local'], before['local'])

    def test_own_accounts_of_b_win(self):
        self.change('b', ANNA=local('monitor'))
        self.save('a', True)
        shown = self.save('b', True)
        self.assertEqual((shown['count'], shown['conflicts']), (1, ['Anna']))
        self.assertEqual(self.accounts('b')['ANNA'], local('monitor'))

    def test_accounts_keep_working_while_a_is_down(self):
        self.save('a', True)
        self.save('b', True)
        before = self.accounts('b')
        for problem in (OSError('down'), replication.ConfigError('refused'), TimeoutError()):
            with patch.object(replication, 'fetch_primary', side_effect=problem):
                self.receive()
            self.assertEqual(self.accounts('b'), before)
        with self.on('b') as folder:
            state = sharing.read_state(folder)
            self.assertEqual((state['state'], state['count']), ('unreachable', 2))
        for reply in ({}, dict(shared=True), dict(shared=True, accounts={}), dict(shared=True, accounts={'x': dict(password_hash='plain', role='admin')}),
                      dict(shared=True, accounts={'../x': local()}), dict(shared=True, accounts=dict(x=dict(local(), role='owner')))):
            with patch.object(replication, 'fetch_primary', side_effect=None, return_value=reply):
                self.receive()
            self.assertEqual(self.accounts('b'), before)

    def test_turning_off(self):
        for keep in (True, False):
            self.save('a', True)
            self.save('b', True)
            self.save('b', False, keep=keep)
            result = self.accounts('b')
            self.assertEqual(sorted(result), ['Anna', 'local', 'root'] if keep else ['local'])
            self.assertFalse(any(map(store.is_shared, result.values())))
            (self.folder / 'b' / 'accounts.json').write_text(json.dumps(self.starts['b']))
        self.save('b', True)
        self.save('a', False)
        self.receive()
        self.assertEqual(self.accounts('b'), self.starts['b'])

    def test_refusals(self):
        self.assertIn('error', self.save('a', True, password='wrong password', status=401))
        with self.on('b'):
            replication.delete_state('peer')
        self.save('b', True, status=409)
        with self.on('a'):
            for key in ('', 'd' * 64):
                self.assertEqual(main.app.test_client().get('/internal/ha/accounts', headers={'Authorization': 'Bearer ' + key}).status_code, 403)
        with self.on('b'):
            self.assertEqual(main.app.test_client().get('/internal/ha/accounts', headers={'Authorization': 'Bearer ' + KEY}).status_code, 404)
        calls = []
        ha_wsgi.application(dict(PATH_INFO='/internal/ha/accounts', REQUEST_METHOD='POST'), lambda status, _: calls.append(status))
        self.assertEqual(calls, ['404 Not Found'])

    def test_the_timer_asks_once_a_minute_and_after_the_rules(self):
        self.save('a', True)
        self.save('b', True)
        asked = self.asked
        self.receive(force=False)
        self.assertEqual(self.asked, asked)
        order = []
        with patch.dict(main.app.extensions, ha_policy_reconcile=lambda: order.append('rules') or (_ for _ in ()).throw(OSError('down')),
                        receive_accounts=lambda: order.append('accounts')):
            with self.on('b'):
                self.assertEqual(ha_reconcile.main(), 0)
        with patch.dict(main.app.extensions, ha_policy_reconcile=lambda: None, receive_accounts=lambda: (_ for _ in ()).throw(OSError('full'))), self.on('b'):
            self.assertEqual(ha_reconcile.main(), 0)
        self.assertEqual(order, ['rules', 'accounts'])

    def test_waiting_for_an_upgrade_is_not_a_failure(self):
        self.addCleanup(logging.disable, logging.root.manager.disable)
        logging.disable(logging.NOTSET)
        def refuse(error):
            def step():
                raise error
            return step
        for error, level in ((LockTimeout('busy'), 'INFO'), (TimeoutError('slow'), 'WARNING'), (OSError('down'), 'WARNING')):
            with self.subTest(error=error), self.on('b'), patch.dict(main.app.extensions, ha_policy_reconcile=refuse(error)), \
                    self.assertLogs(main.app.logger, 'INFO') as log:
                ha_reconcile.reconcile_policy()
                self.assertEqual(log.records[0].levelname, level)
                self.assertNotIn(str(error), log.output[0])

    def test_a_lasting_problem_is_logged_at_the_start_every_hour_and_at_the_end(self):
        self.addCleanup(logging.disable, logging.root.manager.disable)
        logging.disable(logging.NOTSET)
        start = 1_800_000_000

        def run(seconds, problem):
            with patch.object(ha_reconcile.time, 'time', return_value=start + seconds), \
                    self.assertLogs(main.app.logger, 'INFO') as log:
                main.app.logger.info('-')
                ha_reconcile.report('policy', problem)
            return log.output[1:]

        with self.on('b') as folder:
            state = folder / 'ha-problem-policy.json'
            self.assertEqual(run(0, None), [])
            self.assertEqual(len(run(0, 'Down.')), 1)
            self.assertEqual([line for second in range(15, 3600, 15) for line in run(second, 'Down.')], [])
            self.assertEqual(len(run(3600, 'Down.')), 1)
            self.assertEqual(len(run(3615, 'Other.')), 1)
            self.assertEqual(run(3630, 'Other.'), [])
            self.assertEqual(len(run(-60, 'Other.')), 1)  # The clock was set back.
            line, = run(13 * 3600, None)
            self.assertIn('Policy synchronization with node A works again after 780 minutes.', line)
            self.assertFalse(state.exists())
            self.assertEqual(run(13 * 3600, None), [])
            for damaged in ('{', '[]', '{"since": "x", "reported": 1}'):
                state.write_text(damaged)
                self.assertEqual(len(run(0, 'Down.')), 1, damaged)
                self.assertEqual(run(15, 'Down.'), [], damaged)
            state.unlink()
            with patch.object(replication, 'write_state', side_effect=OSError('full')):
                self.assertEqual([len(run(second, 'Down.')) for second in (0, 15)], [1, 1])

    def test_records_hold_names_and_never_secrets(self):
        self.save('a', True)
        self.save('b', True)
        text = '\n'.join(self.records)
        self.assertIn('shared_accounts_updated', text)
        self.assertIn('Anna', text)
        for secret in (HASH, TOTP, KEY, PASSWORD):
            self.assertNotIn(secret, text)


if __name__ == '__main__':
    unittest.main()
