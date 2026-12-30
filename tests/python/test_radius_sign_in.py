"""RADIUS sign-in against a small RADIUS server on real UDP: answers, roles, failover, sessions and settings."""
import io
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pyrad import dictionary, packet
from werkzeug.security import generate_password_hash

from app.core import accounts, radius
from app.web import manager

SECRET = 'shared-secret-for-tests'
PASSWORD, LOCAL = 'pässword of ada', 'local test passphrase'
ROLES = dict(admin=['PP-Admin'], manager=['PP-Manager'], monitor=['PP-Monitor'])


class Server:
    """Answers like FreeRADIUS: a request that cannot be verified gets no answer."""
    def __init__(self, case, secret=SECRET, answers=True):
        self.secret, self.answers, self.requests = secret.encode(), answers, []
        self.users = {'ada': (PASSWORD, ['PP-Admin'])}
        self.signed, self.code, self.attribute, self.forged, self.delay = True, None, 11, False, 0
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(('127.0.0.1', 0))
        self.port = self.socket.getsockname()[1]
        case.addCleanup(self.socket.close)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        words = dictionary.Dictionary(io.StringIO(radius.DICTIONARY))
        while True:
            try:
                data, address = self.socket.recvfrom(4096)
            except ConnectionResetError:
                continue  # Windows reports a client that already stopped waiting.
            except OSError:
                return
            request = packet.AuthPacket(packet=data, dict=words, secret=self.secret)
            if not request.message_authenticator or not request.verify_message_authenticator():
                continue
            name, password = request['User-Name'][0], request.PwDecrypt(request['User-Password'][0])
            self.requests.append(dict(name=name, nas=request['NAS-Identifier'][0], client=request.get('Calling-Station-Id', [None])[0]))
            if not self.answers:
                continue
            time.sleep(self.delay)
            known, values = self.users.get(name, (None, []))
            reply = request.CreateReply(message_authenticator=self.signed)
            reply.code = self.code or (radius.ACCEPT if known == password else radius.REJECT)
            if values:
                reply[self.attribute] = [value.encode() for value in values]
            if self.forged:
                other = packet.AuthPacket(packet=data, dict=words, secret=b'another shared secret')
                fake = other.CreateReply(message_authenticator=True)
                fake.code = radius.ACCEPT
                self.socket.sendto(fake.ReplyPacket(), address)
            self.socket.sendto(reply.ReplyPacket(), address)


class RadiusCase(unittest.TestCase):
    def setUp(self):
        radius._down.clear()
        for name, value in (('RESEND', .3), ('WAIT', (0, 60))):
            patcher = patch.object(radius, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def settings(self, *servers, wait=1, attribute='Filter-Id'):
        return dict(servers=[dict(address='127.0.0.1', port=item.port, secret=SECRET) for item in servers], attribute=attribute, wait=wait, roles=ROLES)


class ExchangeTests(RadiusCase):
    def ask(self, server, password=PASSWORD, **named):
        return radius.ask(self.settings(server, **named), 'ada', password, '192.0.2.7')

    def reason(self, *arguments, **named):
        with self.assertRaises(radius.RadiusError) as caught:
            self.ask(*arguments, **named)
        return caught.exception.reason

    def test_accept_and_refusal(self):
        server = Server(self)
        self.assertEqual(self.ask(server), dict(accepted=True, values=['PP-Admin'], server='127.0.0.1'))
        self.assertEqual(self.ask(server, 'something else'), dict(accepted=False, values=[], server='127.0.0.1'))
        self.assertEqual(server.requests[0], dict(name='ada', nas='proxypermit', client='192.0.2.7'))

    def test_a_password_of_several_blocks_arrives_intact(self):
        server = Server(self)
        for length in (15, 16, 17, 128):
            server.users['ada'] = ('x' * length, [])
            self.assertTrue(self.ask(server, 'x' * length)['accepted'], length)
        self.assertFalse(self.ask(server, 'x' * 129)['accepted'])
        self.assertEqual(len(server.requests), 4)  # A longer password is never sent.

    def test_the_class_attribute_can_hold_the_role(self):
        server = Server(self)
        server.attribute = 25
        server.users['ada'] = (PASSWORD, ['\x00binary of NPS', 'PP-Monitor'])
        self.assertEqual(self.ask(server)['values'], [])
        values = self.ask(server, attribute='Class')['values']
        self.assertEqual(radius.role_of(self.settings(server), values), 'monitor')

    def test_an_answer_without_message_authenticator_never_gives_access(self):
        server = Server(self)
        server.signed = False
        self.assertEqual(self.reason(server), 'unsigned')

    def test_a_forged_answer_is_ignored_and_the_real_one_counts(self):
        server = Server(self)
        server.forged = True
        self.assertFalse(self.ask(server, 'wrong')['accepted'])
        self.assertTrue(self.ask(server)['accepted'])

    def test_another_secret_or_a_silent_server_gives_no_answer(self):
        self.assertEqual(self.reason(Server(self, secret='another-secret-of-the-server')), 'unavailable')
        silent = Server(self, answers=False)
        self.assertEqual(self.reason(silent), 'unavailable')
        self.assertGreater(len(silent.requests), 1)  # It was sent again.

    def test_a_challenge_or_unknown_answer_gives_no_access(self):
        server = Server(self)
        server.code = radius.CHALLENGE
        self.assertEqual(self.reason(server), 'challenge')
        server.code = 5
        self.assertEqual(self.reason(server), 'unavailable')

    def test_the_backup_server_answers_only_when_the_first_does_not(self):
        silent, second = Server(self, answers=False), Server(self)
        settings = self.settings(silent, second)
        self.assertTrue(radius.ask(settings, 'ada', PASSWORD)['accepted'])
        count = len(silent.requests)
        self.assertTrue(radius.ask(settings, 'ada', PASSWORD)['accepted'])
        self.assertEqual(len(silent.requests), count)  # It is not tried first again for a minute.
        first, other = Server(self), Server(self)
        first.users = {}
        self.assertFalse(radius.ask(self.settings(first, other), 'ada', PASSWORD)['accepted'])
        self.assertEqual(other.requests, [])  # A refusal is final.

    def test_waiting_sign_ins_are_limited(self):
        slow = Server(self)
        slow.delay = .6
        results = []

        def one():
            try:
                results.append(self.ask(slow, wait=3)['accepted'])
            except radius.RadiusError as error:
                results.append(error.reason)
        threads = [threading.Thread(target=one) for _ in range(3)]
        for thread in threads:
            thread.start()
            time.sleep(.05)
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(map(str, results)), ['True', 'True', 'busy'])
        slow.delay = 0
        self.assertTrue(self.ask(slow)['accepted'])

    def test_settings_are_validated_and_secrets_stay_with_their_server(self):
        given = dict(enabled=True, servers=[dict(address='Radius.Example.com ', port=1812, secret=SECRET)], attribute='Class', wait=5, roles=ROLES)
        saved = radius.clean(given)
        self.assertEqual(saved['servers'][0]['address'], 'radius.example.com')
        self.assertNotIn(SECRET, json.dumps(radius.public(saved)))
        self.assertIsNone(radius.clean(dict(enabled=False)))
        keep = dict(given, servers=[dict(address='radius.example.com', port=1812, secret='')])
        self.assertEqual(radius.clean(keep, saved), saved)
        for server in (dict(address='other.example.com', port=1812, secret=''), dict(address='radius.example.com', port=1645, secret=''),
                       dict(address='https://radius.example.com', port=1812, secret=SECRET), dict(address='10.0.0', port=1812, secret=SECRET),
                       dict(address='10.0.0.5', port=0, secret=SECRET), dict(address='10.0.0.5', port=1812, secret='too short'), 'text'):
            with self.subTest(server=server), self.assertRaises(radius.CompanyError):
                radius.clean(dict(given, servers=[server]), saved)
        for change in (dict(servers=[]), dict(servers=given['servers'] * 2), dict(servers=given['servers'] * 3), dict(attribute='User-Name'), dict(attribute=[]),
                       dict(wait=61), dict(wait=True), dict(roles={}), dict(enabled='yes')):
            with self.subTest(change=change), self.assertRaises(radius.CompanyError):
                radius.clean(dict(given, **change))


class SignInTests(RadiusCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.accounts, self.path = root / 'accounts.json', root / 'radius.json'
        hashed = generate_password_hash(LOCAL)
        self.accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role + '-v1', role=role) for role in ('admin', 'monitor')}))
        self.server = Server(self)
        radius.write(self.path, self.settings(self.server))
        self.records = []
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(self.accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=True,
                                       SESSION_STATE_FILE=str(root / 'session.json')),
                        patch.dict(os.environ, DEMO_MODE='true', DEPLOYMENT_MODE='standalone'),
                        patch.object(manager.audit_logger, 'info', side_effect=lambda text, *_: self.records.append(str(text)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def login(self, name='ada', password=PASSWORD):
        client = manager.app.test_client()
        answer = client.post('/api/auth/login', json=dict(username=name, password=password), base_url='https://proxy.example.com')
        return client, answer

    def call(self, client, path, body=None, **changes):
        page = client.get('/settings?lang=en', base_url='https://proxy.example.com')
        self.assertEqual(page.status_code, 200)
        with client.session_transaction(base_url='https://proxy.example.com') as session:
            token = session['settings_csrf']
        return client.post(path, json=dict(body or {}, **changes), headers={'X-CSRF-Token': token}, base_url='https://proxy.example.com')

    def signed_in(self, client):
        return client.get('/api/auth/me', base_url='https://proxy.example.com').get_json()['authenticated']

    def test_a_radius_user_gets_the_role_of_the_attribute(self):
        client, answer = self.login('ADA')
        self.assertEqual(answer.status_code, 200, answer.get_json())
        self.assertTrue(self.signed_in(client))
        saved = accounts.load_accounts(self.accounts)['ada']
        self.assertEqual((saved['role'], saved['company']), ('admin', dict(radius=True, subject='ada')))
        self.assertNotIn(PASSWORD, self.accounts.read_text(encoding='utf-8') + ''.join(self.records))
        self.assertTrue(any('login_success' in item and 'RADIUS' in item for item in self.records))
        page = client.get('/settings?lang=en', base_url='https://proxy.example.com').get_data(as_text=True)
        self.assertIn('name="radius-wait"', page)
        self.assertNotIn('name="company-user"', page)
        self.assertNotIn('id="radiusForm"', page)

    def test_refusal_missing_role_and_silence_give_no_session(self):
        client, answer = self.login(password='wrong')
        self.assertEqual((answer.status_code, self.signed_in(client)), (401, False))
        self.server.users['ada'] = (PASSWORD, ['Something'])
        self.assertEqual(self.login()[1].status_code, 403)
        self.server.answers = False
        client, answer = self.login()
        self.assertEqual((answer.status_code, self.signed_in(client)), (503, False))
        self.assertNotIn('ada', accounts.load_accounts(self.accounts))

    def test_a_local_password_never_leaves_the_node(self):
        for name in ('admin', 'Admin', 'monitor'):
            self.login(name, 'wrong password')
        self.assertEqual(self.server.requests, [])
        self.server.answers = False
        self.assertEqual(self.login('admin', LOCAL)[1].status_code, 200)

    def test_wrong_passwords_count_towards_the_lockout(self):
        for _ in range(manager.AUTH_LOGIN_MAX_ATTEMPTS):
            answer = self.login(password='wrong')[1]
        self.assertEqual(answer.status_code, 429)
        count = len(self.server.requests)
        self.assertEqual(self.login()[1].status_code, 429)
        self.assertEqual(len(self.server.requests), count)

    def test_the_session_ends_with_the_role_and_after_eight_hours(self):
        client, _ = self.login()
        self.server.users['ada'] = (PASSWORD, ['PP-Monitor'])
        self.assertTrue(self.signed_in(client))
        self.login()
        self.assertFalse(self.signed_in(client))
        client, _ = self.login()
        with patch.object(manager.time, 'time', return_value=time.time() + 8 * 3600 + 5):
            self.assertFalse(self.signed_in(client))

    def test_a_sensitive_change_asks_the_server_again_without_holding_the_accounts(self):
        client, _ = self.login()
        locked = []
        original = radius.ask

        def take():  # In another thread, because a thread may take its own lock again.
            with manager.file_lock(str(self.accounts) + '.lock', timeout=0):
                locked.append(True)

        def ask(*arguments):
            thread = threading.Thread(target=take)
            thread.start()
            thread.join()
            return original(*arguments)
        create = dict(action='create', username='new', newPassword='a new long passphrase', role='monitor', otp='')
        with patch.object(radius, 'ask', side_effect=ask):
            self.assertEqual(self.call(client, '/api/settings/accounts', create, password='wrong').status_code, 401)
            self.assertNotIn('new', accounts.load_accounts(self.accounts))
            answer = self.call(client, '/api/settings/accounts', create, password=PASSWORD)
        self.assertEqual((answer.status_code, len(locked)), (200, 2), answer.get_json())
        self.assertIn('new', accounts.load_accounts(self.accounts))
        self.server.answers = False
        self.assertEqual(self.call(client, '/api/settings/accounts', create, password=PASSWORD, username='other').status_code, 503)
        self.server.answers, self.server.users['ada'] = True, (PASSWORD, ['PP-Monitor'])
        self.assertEqual(self.call(client, '/api/settings/accounts', create, password=PASSWORD, username='other').status_code, 401)
        self.assertNotIn('other', accounts.load_accounts(self.accounts))

    def test_the_console_does_not_change_the_role_that_the_directory_gives(self):
        self.login()
        admin, _ = self.login('admin', LOCAL)
        before = accounts.load_accounts(self.accounts)
        answer = self.call(admin, '/api/settings/accounts', action='role', username='ada', role='monitor', password=LOCAL)
        self.assertEqual((answer.status_code, answer.get_json()['error']), (409, 'Your organization manages this account.'))
        self.assertEqual(accounts.load_accounts(self.accounts), before)

    def test_only_a_local_administrator_changes_or_tests_radius(self):
        body = dict(self.settings(self.server), enabled=True, testName='Ada', testPassword=PASSWORD)
        client, _ = self.login()
        for path in ('/api/settings/radius', '/api/settings/radius/test', '/api/settings/company'):
            self.assertEqual(self.call(client, path, body, password=PASSWORD, revision='x').status_code, 403 if 'radius' in path else 400, path)
        monitor, _ = self.login('monitor', LOCAL)
        for path in ('/api/settings/radius', '/api/settings/radius/test'):
            self.assertEqual(self.call(monitor, path, body).status_code, 403)
        self.assertEqual(monitor.get('/api/settings/radius', base_url='https://proxy.example.com').status_code, 403)
        admin, _ = self.login('admin', LOCAL)
        self.assertEqual(admin.post('/api/settings/radius', json=body, base_url='https://proxy.example.com').status_code, 403)

    def test_testing_uses_the_form_and_saves_nothing(self):
        admin, _ = self.login('admin', LOCAL)
        before = self.path.read_text(), self.accounts.read_text()
        silent = Server(self, answers=False)
        body = dict(self.settings(silent, self.server), enabled=True, testName='Ada', testPassword=PASSWORD)
        with patch('app.web.radius.TEST_INTERVAL', 0):
            results = self.call(admin, '/api/settings/radius/test', body).get_json()['results']
            self.assertIn('did not answer', results[0]['error'])
            self.assertEqual((results[1]['accepted'], results[1]['role'], results[1]['values']), (True, 'admin', ['PP-Admin']))
            self.assertEqual(self.call(admin, '/api/settings/radius/test', body, testPassword='').status_code, 400)
        self.assertEqual(before, (self.path.read_text(), self.accounts.read_text()))
        self.assertNotIn(PASSWORD, ''.join(self.records))

    def test_a_change_needs_the_password_and_signs_radius_users_out(self):
        client, _ = self.login()
        admin, _ = self.login('admin', LOCAL)
        state = admin.get('/api/settings/radius', base_url='https://proxy.example.com').get_json()
        self.assertNotIn(SECRET, json.dumps(state))
        body = dict(state['settings'], enabled=True, revision=state['revision'], password=LOCAL, wait=9)
        for item in body['servers']:
            item['secret'] = ''
        self.assertEqual(self.call(admin, '/api/settings/radius', body, password='wrong').status_code, 401)
        self.assertEqual(self.call(admin, '/api/settings/radius', body, revision='old').status_code, 409)
        self.assertTrue(self.signed_in(client))
        self.assertEqual(self.call(admin, '/api/settings/radius', body).status_code, 200)
        saved = radius.read(self.path)
        self.assertEqual((saved['wait'], saved['servers'][0]['secret']), (9, SECRET))
        self.assertFalse(self.signed_in(client))
        self.assertTrue(self.signed_in(admin))
        self.assertNotIn(SECRET, ''.join(self.records))
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        off = self.call(admin, '/api/settings/radius', dict(enabled=False, password=LOCAL, revision=admin.get(
            '/api/settings/radius', base_url='https://proxy.example.com').get_json()['revision']))
        self.assertEqual((off.status_code, self.path.exists()), (200, False))
        self.assertEqual(self.login()[1].status_code, 401)

    def test_directories_do_not_remove_each_others_accounts(self):
        self.login()
        accounts.save_company(self.accounts, 'eve@example.com', dict(issuer='https://login.example.com', subject='1'), 'monitor')
        self.assertEqual(accounts.remove_company(self.accounts), 1)
        self.assertIn('ada', accounts.load_accounts(self.accounts))
        self.assertEqual(accounts.remove_company(self.accounts, radius=True), 1)
        self.assertEqual(sorted(accounts.load_accounts(self.accounts)), ['admin', 'monitor'])

    def test_damaged_settings_leave_local_accounts_working(self):
        self.path.write_text('{"servers": [')
        self.assertEqual(self.login()[1].status_code, 401)
        self.assertEqual(self.login('admin', LOCAL)[1].status_code, 200)


if __name__ == '__main__':
    unittest.main()
