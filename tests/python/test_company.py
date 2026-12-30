"""Company sign-in: token checks against real signatures, sessions, roles and the settings API."""
import base64
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from werkzeug.security import generate_password_hash

from app.core import accounts, oidc
from app.web import company, manager

ISSUER = 'https://login.example.com/tenant/v2.0'
SETTINGS = dict(enabled=True, issuer=ISSUER, clientId='client-1', clientSecret='s3cret', label='Example', claim='roles',
                roles=dict(admin=['PP.Admin'], manager=['PP.Manager'], monitor=['PP.Monitor']))
PASSWORD = 'company test passphrase'
RSA_KEY, OTHER_KEY = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
EC_KEY = ec.generate_private_key(ec.SECP256R1())


class Provider:
    """An identity provider at the level of HTTP answers. It checks the code exchange like a real one."""
    def __init__(self):
        self.claims, self.header, self.key = {}, dict(kid='one'), RSA_KEY
        self.algorithm, self.grant, self.requests = 'RS256', {}, []
        self.document = dict(issuer=ISSUER, authorization_endpoint=ISSUER + '/authorize', token_endpoint=ISSUER + '/token',
                             jwks_uri=ISSUER + '/keys', token_endpoint_auth_methods_supported=['client_secret_post'])
        algorithms = {'one': (RSA_KEY, jwt.algorithms.RSAAlgorithm), 'two': (EC_KEY, jwt.algorithms.ECAlgorithm)}
        self.keys = [dict(json.loads(kind.to_jwk(key.public_key())), kid=kid, use='sig') for kid, (key, kind) in algorithms.items()]

    def authorize(self, address, **claims):
        """What happens between the redirect to the provider and the redirect back."""
        query = {key: value[0] for key, value in parse_qs(urlsplit(address).query).items()}
        self.grant = dict(query, code='code-1')
        now = int(time.time())
        self.claims = dict(dict(iss=ISSUER, aud='client-1', sub='person-1', iat=now, exp=now + 300, nonce=query['nonce'],
                                preferred_username='Ada@Example.com', roles=['PP.Admin']), **claims)
        return '/auth/company/callback?code=code-1&state=' + query['state']

    def fetch(self, address, body=None, headers=None):
        self.requests.append(address)
        if address.endswith('/.well-known/openid-configuration'):
            return self.document
        if address == self.document['jwks_uri']:
            return dict(keys=self.keys)
        form = {key: value[0] for key, value in parse_qs(body.decode()).items()}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'].encode()).digest()).rstrip(b'=').decode()
        assert (form['code'], form['redirect_uri'], challenge) == (self.grant['code'], self.grant['redirect_uri'], self.grant['code_challenge'])
        assert form.get('client_secret') == 's3cret' or 'Authorization' in headers
        return dict(id_token=jwt.encode(self.claims, self.key, algorithm=self.algorithm, headers=self.header))


class CompanyCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.accounts, self.settings = self.root / 'accounts.json', self.root / 'company-sign-in.json'
        hashed = generate_password_hash(PASSWORD)
        self.accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role + '-v1', role=role) for role in ('admin', 'monitor')}))
        oidc.write(self.settings, oidc.clean(SETTINGS))
        self.provider = Provider()
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(self.accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=False,
                                       SESSION_STATE_FILE=str(self.root / 'session.json')),
                        patch.dict(os.environ, DEMO_MODE='true', DEPLOYMENT_MODE='standalone'),
                        patch.object(oidc, 'fetch', side_effect=self.provider.fetch), patch.object(company, 'DISCOVERY_AGE', -1)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def visitor(self):
        client = manager.app.test_client()
        client.get('/?lang=en', base_url='https://proxy.example.com')
        return client

    def saved(self):
        return json.loads(self.accounts.read_text(encoding='utf-8'))

    def sign_in(self, client=None, start='/auth/company/start?next=/settings', **claims):
        client = client or self.visitor()
        away = client.get(start, base_url='https://proxy.example.com')
        self.assertEqual(away.status_code, 302)
        return client, client.get(self.provider.authorize(away.location, **claims), base_url='https://proxy.example.com')

    def me(self, client):
        return client.get('/api/auth/me', base_url='https://proxy.example.com').json


class LateAnswerTests(CompanyCase):
    """A status request that began before a change is answered after it, as in an open page or another tab."""
    BASE = 'https://proxy.example.com'

    def signed_in(self):
        client = self.visitor()
        self.assertEqual(client.post('/api/auth/login', json=dict(username='admin', password=PASSWORD), base_url=self.BASE).status_code, 200)
        return client

    def late(self, client, change):
        """The answer to a request with the cookie from before the change, received after it."""
        early = client.get_cookie('session', domain='proxy.example.com').value
        result = change()
        answer = manager.app.test_client(use_cookies=False).get('/api/auth/me', base_url=self.BASE, headers={'Cookie': 'session=' + early})
        self.assertTrue(answer.json['authenticated'])
        for value in answer.headers.getlist('Set-Cookie'):  # What a browser does with the answer.
            if value.startswith('session='):
                client.set_cookie('session', value.split(';')[0].split('=', 1)[1], domain='proxy.example.com')
        return result

    def test_a_late_answer_does_not_undo_a_sign_out(self):
        client = self.signed_in()
        self.late(client, lambda: self.assertEqual(client.post('/api/auth/logout', base_url=self.BASE, headers={'Origin': self.BASE}).status_code, 200))
        self.assertFalse(self.me(client)['authenticated'])

    def test_a_late_answer_does_not_stop_a_company_sign_in(self):
        client = self.signed_in()
        away = self.late(client, lambda: client.get('/auth/company/start?confirm=1', base_url=self.BASE))
        page = client.get(self.provider.authorize(away.location), base_url=self.BASE)
        self.assertEqual(page.status_code, 200)  # The small window shows the result; it was a redirect to the overview.
        self.assertIn('data-result="failed"', page.text)

    def test_an_active_session_stays_open_and_an_idle_one_ends(self):
        client, start = self.signed_in(), time.time()
        def at(minutes):
            with patch('time.time', return_value=start + minutes * 60):
                answer = client.get('/api/auth/me', base_url=self.BASE)
            return answer.json['authenticated'], any(value.startswith('session=') for value in answer.headers.getlist('Set-Cookie'))
        self.assertEqual(at(10), (True, False))
        self.assertEqual(at(20), (True, True))
        self.assertEqual(at(30), (True, False))
        self.assertEqual(at(20 + 7 * 60), (True, True))
        self.assertEqual(at(20 + 14 * 60), (True, True))
        self.assertFalse(at(20 + 23 * 60)[0])


class SignInTests(CompanyCase):
    def test_a_directory_role_opens_a_session_with_that_role(self):
        client, answer = self.sign_in()
        self.assertEqual((answer.status_code, answer.location), (302, '/settings'))
        self.assertEqual(self.me(client), dict(authenticated=True, username='ada@example.com', role='admin'))
        grant = self.provider.grant
        self.assertEqual((grant['redirect_uri'], grant['code_challenge_method'], grant['scope']),
                         ('https://proxy.example.com/auth/company/callback', 'S256', 'openid profile email'))
        self.assertEqual(self.saved()['ada@example.com']['company'], dict(issuer=ISSUER, subject='person-1'))
        # The highest role wins, and a second sign-in with the same role leaves the other session open.
        other, _ = self.sign_in(roles=['PP.Monitor', 'PP.Admin', 'something else'])
        self.assertTrue(self.me(client)['authenticated'] and self.me(other)['authenticated'])

    def test_changed_and_lost_roles_end_earlier_sessions(self):
        first, _ = self.sign_in()
        second, _ = self.sign_in(roles='PP.Monitor')
        self.assertEqual((self.me(first)['authenticated'], self.me(second)['role']), (False, 'monitor'))
        third, answer = self.sign_in(roles=['Other'])
        self.assertEqual(answer.location, '/settings?company=role')
        self.assertFalse(self.me(second)['authenticated'] or self.me(third)['authenticated'])
        self.assertNotIn('ada@example.com', self.saved())
        self.assertIn('Your company account has no access', third.get(answer.location + '&lang=en', base_url='https://proxy.example.com').text)

    def test_the_directory_is_asked_again_after_the_session_time(self):
        client, _ = self.sign_in()
        now = time.time()
        with patch.object(manager.time, 'time', return_value=now + company.SESSION_HOURS * 3600 + 1):
            self.assertFalse(self.me(client)['authenticated'])

    def test_forged_and_foreign_tokens_are_refused(self):
        hour = int(time.time()) - 3600
        for reason, claims in (('token', dict(aud='another-app')), ('token', dict(iss='https://evil.example/')), ('token', dict(nonce='replayed')),
                               ('clock', dict(exp=hour)), ('clock', dict(iat=int(time.time()) + 3600, nbf=int(time.time()) + 3600)),
                               ('token', dict(aud=['client-1', 'x'], azp='x')), ('token', dict(sub=None))):
            with self.subTest(claims):
                client, answer = self.sign_in(**claims)
                self.assertEqual(answer.location, '/settings?company=' + reason)
                self.assertFalse(self.me(client)['authenticated'])
        for key, algorithm, header in ((OTHER_KEY, 'RS256', dict(kid='one')), (RSA_KEY, 'RS256', dict(kid='unknown')),
                                       ('s3cret' * 8, 'HS256', dict(kid='one')), (None, 'none', dict(kid='one'))):
            with self.subTest(algorithm=algorithm, header=header):
                self.provider.key, self.provider.algorithm, self.provider.header = key, algorithm, header
                self.assertEqual(self.sign_in()[1].location, '/settings?company=token')
        self.assertEqual(set(self.saved()), {'admin', 'monitor'})
        self.provider.key, self.provider.algorithm, self.provider.header = EC_KEY, 'ES256', dict(kid='two')
        self.assertEqual(self.sign_in()[1].location, '/settings')

    def test_an_answer_belongs_to_one_attempt_in_one_browser(self):
        client = manager.app.test_client()
        away = client.get('/auth/company/start', base_url='https://proxy.example.com')
        back = self.provider.authorize(away.location)
        stranger = manager.app.test_client()
        self.assertEqual(stranger.get(back, base_url='https://proxy.example.com').location, '/?company=expired')
        self.assertEqual(client.get(back.replace('state=', 'state=x'), base_url='https://proxy.example.com').location, '/?company=expired')
        self.assertEqual(client.get(back, base_url='https://proxy.example.com').location, '/?company=expired', 'a failed attempt is spent')
        away = client.get('/auth/company/start?next=https://evil.example', base_url='https://proxy.example.com')
        back = self.provider.authorize(away.location)
        denied = back.replace('code=code-1', 'error=access_denied')
        self.assertEqual(client.get(denied, base_url='https://proxy.example.com').location, '/?company=denied')

    def test_company_sign_in_needs_https_and_settings(self):
        client = manager.app.test_client()
        page = client.get('/?lang=en', base_url='https://proxy.example.com').text
        self.assertIn('Sign in with Example', page)
        plain = dict(base_url='http://proxy.example.com', environ_base=dict(REMOTE_ADDR='192.0.2.9'))
        self.assertNotIn('companyLogin', client.get('/', **plain).text)
        self.assertEqual(client.get('/auth/company/start', **plain).location, '/?company=secure')
        self.settings.unlink()
        self.assertNotIn('companyLogin', client.get('/', base_url='https://proxy.example.com').text)
        self.assertEqual(client.get('/auth/company/start', base_url='https://proxy.example.com').location, '/')

    def test_a_company_account_never_accepts_a_password(self):
        self.sign_in()
        client = manager.app.test_client()
        for password in (accounts.COMPANY_HASH, 'anything', 'company'):
            self.assertEqual(client.post('/api/auth/login', json=dict(username='ada@example.com', password=password)).status_code, 401)

    def test_sensitive_changes_need_a_fresh_sign_in_by_the_same_person(self):
        client, _ = self.sign_in()
        with client.session_transaction(base_url='https://proxy.example.com') as session:
            token = session['settings_csrf']

        def create(name):
            return client.post('/api/settings/accounts', base_url='https://proxy.example.com', headers={'X-CSRF-Token': token},
                               json=dict(action='create', username=name, role='monitor', newPassword='a long new password', password=''))
        refused = create('new-user')
        self.assertEqual((refused.status_code, refused.json['companyConfirm']), (401, True))
        for claims in (dict(sub='person-2'), dict(auth_time=int(time.time()) - 900)):
            _, answer = self.sign_in(client, '/auth/company/start?confirm=1', **claims)
            self.assertIn('data-result="failed"', answer.text)
            self.assertEqual(create('new-user').status_code, 401)
        _, answer = self.sign_in(client, '/auth/company/start?confirm=1', auth_time=int(time.time()))
        self.assertIn('data-result="confirmed"', answer.text)
        self.assertEqual((self.provider.grant['prompt'], self.provider.grant['max_age'], self.provider.grant['login_hint']), ('login', '0', 'ada@example.com'))
        self.assertEqual(create('new-user').status_code, 200)
        with client.session_transaction(base_url='https://proxy.example.com') as session:
            session['company_confirmed'] -= oidc.CONFIRM_AGE + 1
        self.assertEqual(create('later-user').status_code, 401)
        stranger = manager.app.test_client().get('/auth/company/start?confirm=1', base_url='https://proxy.example.com')
        self.assertEqual(stranger.location, '/')


class AccountTests(CompanyCase):
    def test_names_follow_the_directory_and_never_touch_local_accounts(self):
        path, one, two = self.accounts, dict(issuer=ISSUER, subject='1'), dict(issuer=ISSUER, subject='2')
        first = accounts.save_company(path, 'ada@x.example', one, 'admin', now=1000)
        renamed = accounts.save_company(path, 'ada.b@x.example', one, 'admin', now=1000)
        self.assertNotEqual(first['revision'], renamed['revision'])
        self.assertNotIn('ada@x.example', self.saved())
        reused = accounts.save_company(path, 'ada.b@x.example', two, 'monitor', now=1000)
        self.assertEqual((reused['company'], reused['role']), (two, 'monitor'))
        with self.assertRaises(ValueError):
            accounts.save_company(path, 'admin', one, 'admin')
        accounts.save_company(path, 'eve@x.example', one, 'admin', now=1000 + accounts.COMPANY_KEEP)
        self.assertEqual(set(self.saved()), {'admin', 'monitor', 'eve@x.example'})
        self.assertEqual(accounts.admin_count(self.saved()), 1, 'only the local administrator counts')
        self.assertEqual(accounts.remove_company(path), 1)

    def test_names_and_roles_from_different_providers(self):
        def claims(**values):
            return dict(dict(iss=ISSUER, sub='x'), **values)
        self.assertEqual(oidc.person(claims(preferred_username='ada', email='ada@mail.example')), 'ada@mail.example')
        self.assertEqual(oidc.person(claims(preferred_username='ada')), 'ada@login.example.com')
        self.assertRegex(oidc.person(claims(preferred_username='<b>', email=7)), r'^[0-9a-f]{12}@login\.example\.com$')
        nested = dict(SETTINGS, claim='realm_access.roles')
        self.assertEqual(oidc.role_of(nested, claims(realm_access=dict(roles=['PP.Manager']))), 'manager')
        self.assertIsNone(oidc.role_of(nested, claims(realm_access='PP.Manager')))
        with self.assertRaises(oidc.SignInError) as caught:
            oidc.role_of(dict(SETTINGS, claim='groups'), claims(_claim_names=dict(groups='src1')))
        self.assertEqual(caught.exception.reason, 'groups')

    def test_a_backup_leaves_company_accounts_to_the_directory(self):
        from app.core import backup
        self.sign_in()
        current = self.saved()
        merged = backup.merge_accounts(current, dict(admin=dict(password_hash='x', role='admin')), 'monitor')
        self.assertEqual(set(merged), {'admin', 'monitor', 'ada@example.com'})


class SettingsTests(CompanyCase):
    def client(self, role='admin'):
        client = self.visitor()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=role, password=PASSWORD), base_url='https://proxy.example.com').status_code, 200)
        with client.session_transaction(base_url='https://proxy.example.com') as session:
            client.token = session['settings_csrf']
        return client

    def save(self, client, status=200, **changes):
        shown = client.get('/api/settings/company', base_url='https://proxy.example.com').json
        answer = client.post('/api/settings/company', base_url='https://proxy.example.com', headers={'X-CSRF-Token': client.token},
                             json={**SETTINGS, 'revision': shown['revision'], 'password': PASSWORD, **changes})
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json

    def test_the_secret_stays_on_the_server_and_belongs_to_one_provider(self):
        client = self.client()
        shown = client.get('/api/settings/company', base_url='https://proxy.example.com')
        self.assertNotIn('s3cret', shown.text)
        self.assertEqual(shown.json['redirect'], 'https://proxy.example.com/auth/company/callback')
        self.save(client, clientSecret='', label='Work')
        self.assertEqual(oidc.read(self.settings)['clientSecret'], 's3cret')
        self.assertEqual(self.save(client, 400, clientSecret='', issuer='https://other.example')['error'], 'Enter the client secret.')
        if os.name == 'posix':
            self.assertEqual(self.settings.stat().st_mode & 0o777, 0o600)

    def test_changes_need_a_local_administrator_with_a_password(self):
        self.assertEqual(self.client('monitor').get('/api/settings/company', base_url='https://proxy.example.com').status_code, 403)
        client = self.client()
        self.assertEqual(self.save(client, 401, password='wrong')['error'], 'The password or authenticator code is incorrect.')
        colleague, _ = self.sign_in()
        with colleague.session_transaction(base_url='https://proxy.example.com') as session:
            colleague.token = session['settings_csrf']
        self.assertIn('local administrator', self.save(colleague, 403)['error'])
        page = colleague.get('/settings?lang=en', base_url='https://proxy.example.com').text
        self.assertIn('name="company-user"', page)
        self.assertIn('Your organization manages your password', page)
        self.save(client, claim='groups')
        self.assertFalse(self.me(colleague)['authenticated'], 'roles may mean something else now')
        self.save(client, enabled=False)
        self.assertFalse(self.settings.exists())

    def test_settings_that_cannot_work_are_refused(self):
        client = self.client()
        for error, changes in (('HTTPS address', dict(issuer='http://login.example.com')), ('client ID', dict(clientId=' ')),
                               ('name for the button', dict(label='<b>')), ('at least one value', dict(roles=dict(admin=[], manager=[], monitor=[]))),
                               ('one role only', dict(roles=dict(admin=['a'], manager=['a'], monitor=[])))):
            self.assertIn(error, self.save(client, 400, **changes)['error'])
        self.provider.document = dict(self.provider.document, issuer='https://login.example.com/{tenantid}/v2.0')
        self.assertIn('tenant ID', self.save(client, 400, claim='groups')['error'])
        self.provider.document = dict(self.provider.document, issuer=ISSUER, token_endpoint='http://login.example.com/token')
        self.assertIn('unusable', self.save(client, 400, claim='groups')['error'])

    def test_a_company_account_can_be_removed_but_not_edited(self):
        colleague, _ = self.sign_in()
        client = self.client()

        def change(**body):
            return client.post('/api/settings/accounts', base_url='https://proxy.example.com', headers={'X-CSRF-Token': client.token},
                               json=dict(body, username='ada@example.com', password=PASSWORD)).status_code
        self.assertEqual(change(action='role', role='monitor'), 400)
        self.assertEqual(change(action='remove'), 200)
        self.assertFalse(self.me(colleague)['authenticated'])


if __name__ == '__main__':
    unittest.main()
