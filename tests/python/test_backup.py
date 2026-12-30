import json
import os
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import accounts as account_store, audit_forward, backup, branding, device_setup, console_settings, filter_lists, metrics, notifications, oidc, radius
from app.core.filter_history import FilterHistory
from app.core.filter_sources import FilterSources
from app.web import manager as main

EVERYTHING = list(backup.PARTS)
PASSWORD, PASSPHRASE = 'correct-horse-battery', 'a long backup passphrase'
HASH = generate_password_hash(PASSWORD)
RULES = '# Office\n^one\\.example(:[0-9]+)?$  # Portal\n'
ALERTS = dict(notifications.DEFAULT, webhook=dict(url='https://hooks.example.com/hidden-part', format='slack', key='k'))
LISTS = dict(limit=20000, night=True, exclusions=[dict(name='good.example', parents=None)], sources=[
    dict(id='0123456789ab', name='Ads', url='https://lists.example/ads.txt', kind='block', hours=24, enabled=True, subdomains=True, automatic=True)])
STYLE = dict(branding.DEFAULT, name='Voorbeeld')
ROLES_BY_VALUE = dict(admin=['PP-Admin'], manager=[], monitor=[])
CONNECTIONS = dict(company=None, radius=dict(servers=[dict(address='192.0.2.5', port=1812, secret='a-shared-secret-value')], attribute='Class', wait=5, roles=ROLES_BY_VALUE),
                   metrics=dict(token='a' * 64, created=1766660000), forward=dict(host='logs.example.com', port=6514, protocol='tls', ca='', newline=False),
                   devices=dict(address='proxy.example.com', direct=['10.0.0.0/8'], fallback=False))


def config(path, extra='', listen='127.0.0.1', mode='Yes'):
    return (f'Port 3128\nListen {listen}\nTimeout 600\nAllow 10.1.0.0/16\n{extra}ConnectPort 443\nLogLevel Notice\n'
            f'Filter "{Path(path).as_posix()}"\nFilterType ere\nFilterDefaultDeny {mode}\n')


def document(secret=True, extra='', **changes):
    values = dict(config=config('/etc/tinyproxy/whitelist.txt', extra), rules=RULES, lists=LISTS, style=STYLE, alerts=ALERTS, connections=CONNECTIONS, node='proxy-01', version='1.4.4',
                  settings=dict(AUTH_LOGIN_MAX_ATTEMPTS='3', FLASK_SECRET_KEY='never-export'), secret=secret,
                  accounts=dict(admin=dict(password_hash=HASH, role='admin'), old=dict(password_hash=HASH, role='monitor')))
    return backup.create(**{**values, **changes})


class BackupFileTests(unittest.TestCase):
    def test_encrypted_file_reveals_nothing_and_returns_everything(self):
        text = backup.seal(document(extra='BasicAuth client hunter2\n'), PASSPHRASE)
        # Characters that base64 does not have, so that the random text can never match by accident.
        for secret in ('client hunter2', HASH, '.example', 'proxy-01', '"admin"'):
            self.assertNotIn(secret, text)
        with self.assertRaises(backup.PassphraseRequired):
            backup.unseal(text)
        with self.assertRaisesRegex(backup.BackupError, 'passphrase is incorrect'):
            backup.unseal(text, 'another passphrase')
        parts = backup.unseal(text, PASSPHRASE)['parts']
        self.assertEqual((parts['rules'], parts['branding'], sorted(parts['accounts'])), (RULES, STYLE, ['admin', 'old']))
        self.assertIn('BasicAuth client hunter2', parts['proxy'])
        self.assertEqual(parts['settings'], dict(AUTH_LOGIN_MAX_ATTEMPTS='3'))

    def test_host_settings_and_secrets_stay_out(self):
        plain = backup.seal(document(secret=False, extra='BasicAuth client hunter2\nUpstream http user:pw@10.0.0.9:3128\n'))
        for secret in ('hunter2', 'user:pw', HASH, 'hidden-part', 'never-export', 'Listen', 'Port 3128', 'whitelist.txt', '"accounts"'):
            self.assertNotIn(secret, plain)
        self.assertEqual(backup.unseal(plain)['omitted'], ['basicauth', 'upstream'])

    def test_changed_or_foreign_files_are_refused(self):
        text = backup.seal(document(), PASSPHRASE)
        envelope = json.loads(text)
        for change in (dict(data=envelope['data'][:-8] + 'AAAAAAA='), dict(nonce='AAAAAAAAAAAAAAAA'), dict(salt=''), dict(encrypted='none'), dict(data=7)):
            with self.subTest(change=list(change)), self.assertRaises(backup.BackupError):
                backup.unseal(json.dumps({**envelope, **change}), PASSPHRASE)
        with self.assertRaisesRegex(backup.BackupError, 'newer version'):
            backup.unseal(json.dumps({**envelope, 'schema': 2}), PASSPHRASE)
        for foreign in ('', '[]', 'null', '{}', '[' * 5000, '<pfsense/>'):
            with self.assertRaisesRegex(backup.BackupError, 'not a ProxyPermit backup'):
                backup.unseal(foreign)

    def test_every_part_of_a_file_is_checked(self):
        for part, value in (('proxy', 'Listen 0.0.0.0'), ('proxy', 'User root'), ('proxy', 'Allow nonsense!'), ('proxy', None), ('rules', 5), ('lists', []), ('lists', dict(LISTS, limit=1)), ('lists', dict(LISTS, sources=[dict(LISTS['sources'][0], id='../../x')])),
                            ('branding', dict(STYLE, accent='red')), ('settings', []), ('notifications', {}), ('connections', dict(radius={})), ('connections', dict(metrics=dict(token='x', created=1))), ('connections', dict(forward=dict(host='a b'))), ('notifications', dict(ALERTS, webhook=dict(url='http://x', format='json'))), ('accounts', {}), ('accounts', {'../x': dict(password_hash=HASH, role='admin')}),
                            ('accounts', dict(admin=dict(password_hash='plain', role='admin'))), ('accounts', dict(admin=dict(password_hash=HASH, role='root'))),
                            ('accounts', dict(admin=dict(password_hash=HASH, role='admin', totp_secret='x')))):
            damaged = document()
            damaged['parts'][part] = value
            with self.subTest(part=part, value=value), self.assertRaisesRegex(backup.BackupError, 'damaged'):
                backup.unseal(json.dumps(damaged))
        extra = document()
        extra['parts']['settings'].update(FLASK_SECRET_KEY='x', LOG_IP_MODE='full\nADMIN=1')
        self.assertEqual(list(backup.unseal(json.dumps(extra))['parts']['settings']), ['AUTH_LOGIN_MAX_ATTEMPTS'])

    def test_a_backup_holds_only_the_chosen_parts(self):
        kept = [part for part in EVERYTHING if part != 'rules']
        self.assertEqual(sorted(backup.unseal(backup.seal(document(parts=kept)))['parts']), sorted(kept))
        plain = backup.seal(document(secret=False, extra='BasicAuth client hunter2\n', parts=['settings']))
        for hidden in ('hunter2', 'one', '10.1.0.0', 'Voorbeeld'):
            self.assertNotIn(hidden, plain)
        self.assertEqual(backup.unseal(plain)['omitted'], [])
        for parts in ({}, dict(unknown='x'), []):
            with self.subTest(parts=parts), self.assertRaisesRegex(backup.BackupError, 'damaged'):
                backup.unseal(json.dumps(dict(document(), parts=parts)))

    def test_large_content_is_limited_after_decompression(self):
        with patch.object(backup, 'MAX_TEXT', 200), self.assertRaisesRegex(backup.BackupError, 'too large'):
            backup.unseal(backup.seal(document(), PASSPHRASE), PASSPHRASE)

    def test_encrypted_content_that_cannot_be_unpacked_is_damaged(self):
        for packed in (b'not compressed', b'', zlib.compress(b'{"parts": {}}')[:-9]):
            with self.subTest(packed=packed), patch.object(backup.zlib, 'compress', return_value=packed):
                text = backup.seal({}, PASSPHRASE)
            with self.subTest(packed=packed), self.assertRaisesRegex(backup.BackupError, 'damaged'):
                backup.unseal(text, PASSPHRASE)

    def test_the_restoring_account_and_unchanged_accounts_keep_their_session(self):
        same = dict(password_hash=HASH, revision='r1')
        current = dict(me=dict(password_hash='mine', revision='r0', role='admin'), same=same, gone=dict(same), role=dict(same))
        restored = dict(me=dict(password_hash=HASH, role='monitor'), same=dict(password_hash=HASH, role='admin'),
                        role=dict(password_hash=HASH, role='monitor'), new=dict(password_hash=HASH, role='manager'))
        merged = backup.merge_accounts(current, restored, 'me')
        self.assertEqual((merged['me'], merged['same']), (current['me'], same))
        self.assertNotEqual(merged['role']['revision'], 'r1')
        self.assertEqual(backup.account_changes(current, merged), dict(added=['new'], removed=['gone'], changed=['role']))


class BackupApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.accounts, self.rules, self.config = root / 'accounts.json', root / 'filter.txt', root / 'tinyproxy.conf'
        self.style, self.alerts = root / 'branding.json', root / 'notifications.json'
        self.settings = root / console_settings.NAME
        self.accounts.write_text(json.dumps(dict(me=dict(password_hash=HASH, revision='mine', role='admin'),
                                                 left=dict(password_hash=HASH, revision='l', role='monitor'))))
        self.rules.write_text('^two\\.example(:[0-9]+)?$\n', newline='')
        self.config.write_text(config(self.rules, listen='192.0.2.1'), newline='')
        manager = main.whitelist_manager
        self.events, self.activations = [], []

        def restart():
            self.activations.append((self.config.read_text(), self.rules.read_text()))
            return self.outcome, None
        self.outcome = True
        self.addCleanup(main.load_live_settings)
        for patcher in (patch.object(console_settings, 'live', console_settings.Live()),
                        patch.object(main, 'ENABLE_AUTH', True), patch.object(main, 'AUTH_ACCOUNTS_FILE', str(self.accounts)),
                        patch.object(main, 'SESSION_STATE_FILE', str(root / 'session.json')), patch.object(main, 'WHITELIST_PATH', str(self.rules)),
                        patch.object(manager, 'whitelist_path', self.rules), patch.object(manager, 'last_version', None),
                        patch.object(manager, 'history', FilterHistory(root / '.backups')), patch.object(manager, 'restart_tinyproxy', restart),
                        patch.object(main.audit_logger, 'info', side_effect=lambda message, *a, **k: self.events.append(json.loads(message))),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), DEPLOYMENT_MODE='standalone', TINYPROXY_RELOAD_ENABLED='false')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'
        self.assertEqual(self.client.post('/api/auth/login', json=dict(username='me', password=PASSWORD)).status_code, 200)
        with self.client.session_transaction() as session:
            session['settings_csrf'] = 'token'

    def post(self, path='', status=200, headers=None, **body):
        response = self.client.post('/api/settings/backup' + path, json=body, headers={'X-CSRF-Token': 'token'} if headers is None else headers)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True)[:300])
        return response

    def restore(self, content, parts, status=200, **body):
        review = self.post('/inspect', content=content, passphrase=PASSPHRASE).json['review']
        return self.post('/restore', status, **{**dict(content=content, passphrase=PASSPHRASE, review=review, parts=parts,
                                                       confirmed=True, password=PASSWORD), **body}).json

    def state(self):
        return [path.read_bytes() if path.exists() else None for path in (self.accounts, self.rules, self.config, self.style)]

    def test_a_complete_backup_restores_itself_without_changes(self):
        self.post(status=400, encrypted=True, parts=EVERYTHING, passphrase='short', password=PASSWORD)
        self.post(status=401, encrypted=True, parts=EVERYTHING, passphrase=PASSPHRASE, password='wrong')
        response = self.post(encrypted=True, parts=EVERYTHING, passphrase=PASSPHRASE, password=PASSWORD)
        self.assertRegex(response.headers['Content-Disposition'], r'^attachment; filename="proxypermit-[A-Za-z0-9-]+-\d{4}-\d\d-\d\d-\d{4}\.json"$')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        parts = self.post('/inspect', content=response.get_data(as_text=True), passphrase=PASSPHRASE).json['parts']
        self.assertEqual({name: part['changed'] for name, part in parts.items()}, dict.fromkeys(backup.PARTS, False))
        self.assertEqual([event['event'] for event in self.events][-1], 'backup_created')

    def test_accounts_that_others_manage_stay_out_and_survive_a_restore(self):
        account_store.save_company(self.accounts, 'eve@example.com', dict(issuer='https://login.example.com', subject='1'), 'monitor')
        present = json.loads(self.accounts.read_text())
        present['from-a'] = dict(password_hash=HASH, role='manager', revision='a', shared=True)
        self.accounts.write_text(json.dumps(present))
        response = self.post(encrypted=True, parts=list(backup.PARTS), passphrase=PASSPHRASE, password=PASSWORD)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        content = response.get_data(as_text=True)
        self.assertEqual(sorted(backup.unseal(content, PASSPHRASE)['parts']['accounts']), ['left', 'me'])
        self.restore(content, ['accounts'])
        self.assertEqual(json.loads(self.accounts.read_text()), present)

    def test_connections_return_and_absent_ones_stay(self):
        folder = self.accounts.parent
        oidc.write(folder / 'company-sign-in.json', dict(issuer='https://login.example.com', clientId='c', clientSecret='s', label='Work', claim='roles', roles=ROLES_BY_VALUE))
        content = backup.seal(document(), PASSPHRASE)
        review = self.post('/inspect', content=content, passphrase=PASSPHRASE)
        self.assertEqual(review.json['parts']['connections'], dict(changed=True, items=['radius', 'metrics', 'forward', 'devices'], blocked=None))
        for secret in ('a-shared-secret-value', 'a' * 64):
            self.assertNotIn(secret, review.get_data(as_text=True))
        account_store.save_company(self.accounts, 'eve', dict(radius=True, subject='eve'), 'monitor')
        self.restore(content, ['connections'])
        self.assertEqual(radius.read(folder / 'radius.json'), CONNECTIONS['radius'])
        self.assertEqual(metrics.read(folder / 'metrics.json'), CONNECTIONS['metrics'])
        self.assertEqual(device_setup.read(folder / 'device-setup.json'), CONNECTIONS['devices'])
        saved = audit_forward.read(folder / 'audit-forward.json')
        self.assertEqual({key: saved[key] for key in CONNECTIONS['forward']}, CONNECTIONS['forward'])
        self.assertAlmostEqual(saved['since'], time.time(), delta=60)
        self.assertEqual(oidc.read(folder / 'company-sign-in.json')['label'], 'Work')
        self.assertNotIn('eve', json.loads(self.accounts.read_text()))
        self.assertLessEqual({'radius_changed', 'metrics_changed', 'audit_forward_changed', 'backup_restored'}, {event['event'] for event in self.events})
        self.assertFalse(self.post('/inspect', content=content, passphrase=PASSPHRASE).json['parts']['connections']['changed'])

    def test_a_connection_that_cannot_be_saved_is_reported(self):
        content = backup.seal(document(), PASSPHRASE)
        with patch.object(metrics, 'write', side_effect=OSError('full')):
            self.assertIn('except for some connections', self.restore(content, ['connections', 'branding'], 500)['error'])
        self.assertEqual(branding.read(self.style)['name'], 'Voorbeeld')
        self.assertIsNotNone(radius.read(self.accounts.parent / 'radius.json'))

    def test_only_a_local_administrator_restores_connections(self):
        accounts = json.loads(self.accounts.read_text())
        content, review = backup.seal(document(), PASSPHRASE), None
        with patch('app.web.backup.is_company', return_value=True):
            review = self.post('/inspect', content=content, passphrase=PASSPHRASE).json
            self.assertIn('local administrator', review['parts']['connections']['blocked'])
            self.restore(content, ['connections'], 409)
        self.assertEqual(json.loads(self.accounts.read_text()), accounts)
        self.assertFalse((self.accounts.parent / 'radius.json').exists())

    def test_a_restore_keeps_a_local_administrator(self):
        saved, present = document(), self.accounts.read_text()
        saved['parts']['accounts'] = dict(old=dict(password_hash=HASH, role='monitor'))
        content = backup.seal(saved, PASSPHRASE)
        self.assertIsNone(self.post('/inspect', content=content, passphrase=PASSPHRASE).json['parts']['accounts']['blocked'])
        # The account that restores can come from the directory, which may be out of reach tomorrow.
        with patch.object(account_store, 'is_company', side_effect=lambda account: account.get('revision') == 'mine'):
            blocked = self.post('/inspect', content=content, passphrase=PASSPHRASE).json['parts']['accounts']['blocked']
            self.assertEqual(blocked, 'Keep at least one system administrator.')
        with patch('app.web.backup.admin_count', return_value=0):
            self.restore(content, ['accounts'], 409)
        self.assertEqual(self.accounts.read_text(), present)

    def test_restore_replaces_the_chosen_parts_and_keeps_the_host(self):
        content = backup.seal(document(extra='BasicAuth client hunter2\n'), PASSPHRASE)
        review = self.post('/inspect', content=content, passphrase=PASSPHRASE)
        self.assertNotIn('hunter2', review.get_data(as_text=True))
        self.assertNotIn(HASH, review.get_data(as_text=True))
        self.assertNotIn('hidden-part', review.get_data(as_text=True))
        listed = review.json['parts']['accounts']
        self.assertEqual((listed['added'], listed['removed'], listed['kept']), (['admin', 'old'], ['left'], 'me'))
        self.assertEqual(review.json['parts']['settings']['own'], ['AUTH_LOGIN_MAX_ATTEMPTS=3'])
        self.restore(content, ['rules', 'proxy', 'branding', 'notifications', 'accounts'])
        self.assertEqual(notifications.read(self.alerts), ALERTS)
        text = self.config.read_text()
        self.assertIn('Listen 192.0.2.1', text)
        self.assertIn('BasicAuth client hunter2', text)
        self.assertEqual(self.rules.read_text(), RULES)
        self.assertEqual(branding.read(self.style)['name'], 'Voorbeeld')
        accounts = json.loads(self.accounts.read_text())
        self.assertEqual((sorted(accounts), accounts['me']['revision']), (['admin', 'me', 'old'], 'mine'))
        self.assertEqual(len(self.activations), 1)
        self.assertEqual(self.client.get('/api/entries/history').json['changes'][0]['added'], 2)
        self.assertEqual([event['event'] for event in self.events][-2:], ['backup_policy_activated', 'backup_restored'])

    def test_download_with_a_choice_of_parts(self):
        for body in (dict(), dict(encrypted=False), dict(encrypted=False, parts=[]), dict(encrypted=False, parts=['keys']), dict(encrypted=False, parts=[[]]),
                     dict(encrypted='yes', parts=['rules']), dict(encrypted=False, parts=['rules', 'accounts']),
                     dict(encrypted=False, parts=['rules', 'notifications'])):
            with self.subTest(body=body):
                self.post(status=400, **body)
        without = [part for part in EVERYTHING if part not in ('rules', 'notifications', 'connections', 'accounts')]
        for parts, suffix in ((without, '-partial'), ([*without, 'rules'], '-without-accounts')):
            response = self.post(encrypted=False, parts=parts)
            self.assertIn(suffix + '.json', response.headers['Content-Disposition'])
            self.assertEqual(sorted(json.loads(response.get_data())['parts']), sorted(parts))
        self.assertEqual(self.events[-2]['parts'], 'lists proxy settings branding')
        before = self.state()
        content = backup.seal(document(parts=['branding']))
        self.assertEqual(list(self.post('/inspect', content=content).json['parts']), ['branding'])
        self.restore(content, ['rules'], 409)
        self.restore(content, ['branding'])
        self.assertEqual(self.state()[:3], before[:3])

    def test_filter_lists_return_with_their_exclusions_but_not_their_domains(self):
        store = FilterSources(self.accounts.parent)
        content = backup.seal(document())
        shown = self.post('/inspect', content=content).json['parts']['lists']
        self.assertEqual((shown['changed'], shown['blocked'], shown['added'], shown['exclusions']), (True, None, ['Ads'], 1))
        self.restore(content, ['lists'])
        self.assertEqual((store.settings(), self.rules.read_text()), (LISTS, '^two\\.example(:[0-9]+)?$\n'))
        # A version this node accepted stays in use after a restore, and its rules never go into a backup.
        store.write_versions(LISTS['sources'][0], dict(accepted={'ads.example': 'tree'}, previous=None, candidate=None))
        self.config.write_text(config(self.rules, listen='192.0.2.1', mode='No'), newline='')
        store.write(dict(LISTS, exclusions=[]))
        with patch('app.web.proxy.activation_supported', return_value=True):
            self.restore(content, ['lists'])
        self.assertIn('ads', filter_lists.generated_part(self.rules.read_text()))
        saved = json.loads(self.post(encrypted=False, parts=['rules', 'lists']).get_data(as_text=True))['parts']
        self.assertEqual((saved['lists'], saved['rules']), (LISTS, '^two\\.example(:[0-9]+)?$\n'))
        # Restoring own rules leaves the rules of the lists where they are.
        self.restore(backup.seal(document(rules='^new\\.example$\n', config=config('/x', mode='No'))), ['rules'])
        self.assertEqual(filter_lists.own_part(self.rules.read_text()), '^new\\.example$\n')
        self.assertIn('ads', filter_lists.generated_part(self.rules.read_text()))
        # Another mode would give the rules of the lists the opposite meaning.
        self.assertIn('opposite meaning', self.restore(backup.seal(document()), ['rules', 'proxy'], 409)['error'])
        # An address with a key stays out of a readable file.
        store.write(dict(LISTS, sources=[dict(LISTS['sources'][0], url='https://lists.example/ads.txt?key=1')]))
        self.assertIn('may hold a key', self.post(status=400, encrypted=False, parts=['lists']).json['error'])
        self.assertEqual(self.post(encrypted=False, parts=['rules']).status_code, 200)

    def test_the_console_restores_the_settings_it_can_change(self):
        fork = 'https://git.example.org/api/v1/repos/team/proxypermit/releases/latest'
        values = dict(UPDATE_SOURCE=fork, UPDATE_CHECK='true', AUTH_LOGIN_MAX_ATTEMPTS='3', HTTP_ACCESS_LOGS='true')
        own = {name: value for name, value in values.items() if name != 'HTTP_ACCESS_LOGS'}
        content = backup.seal(document(settings=values))
        self.settings.write_text(json.dumps(dict(UPDATE_CHECK='false')))
        shown = self.post('/inspect', content=content).json['parts']['settings']
        self.assertEqual((shown['own'], shown['lines'], shown['manual']),
                         (['AUTH_LOGIN_MAX_ATTEMPTS=3', 'UPDATE_CHECK=true', f'UPDATE_SOURCE={fork}'], ['HTTP_ACCESS_LOGS=true'], False))
        with patch.object(branding, 'write', side_effect=OSError('disk full')):
            self.restore(content, ['settings', 'branding'], 500)
        self.assertEqual(console_settings.read(self.settings), dict(UPDATE_CHECK='false'))
        self.restore(content, ['settings'])
        self.assertEqual(console_settings.read(self.settings), own)
        self.client.get('/settings')
        self.assertEqual(main.AUTH_LOGIN_MAX_ATTEMPTS, 3)
        self.assertIn(fork, self.post(encrypted=False, parts=['settings']).get_data(as_text=True))
        self.assertTrue(self.post('/inspect', content=content).json['parts']['settings']['manual'])

    def test_a_failed_activation_returns_every_part(self):
        before, self.outcome = self.state(), False
        self.assertIn('previous configuration was restored', self.restore(backup.seal(document(), PASSPHRASE), ['rules', 'proxy', 'branding', 'notifications', 'accounts'], 409)['error'])
        after = self.state()
        self.assertEqual(notifications.read(self.alerts), notifications.DEFAULT)
        self.assertEqual((json.loads(after[0]), after[1:3], branding.read(self.style)), (json.loads(before[0]), before[1:3], branding.DEFAULT))

    def test_only_the_chosen_parts_change(self):
        before = self.state()
        self.restore(backup.seal(document(), PASSPHRASE), ['branding'])
        self.assertEqual((self.state()[:3], self.activations), (before[:3], []))

    def test_a_change_after_the_review_or_a_wrong_password_stops_the_restore(self):
        content = backup.seal(document(), PASSPHRASE)
        self.restore(content, ['rules'], 401, password='wrong')
        self.restore(content, ['rules'], 400, confirmed=False)
        self.restore(backup.seal(document(settings=dict(HTTP_ACCESS_LOGS='true'))), ['settings'], 400)
        self.restore(content, ['rules'], 409, review='0' * 64)
        self.post('/inspect', 403, headers={}, content=content)
        self.assertEqual(self.rules.read_text(), '^two\\.example(:[0-9]+)?$\n')

    def test_rules_for_the_other_mode_need_the_proxy_settings(self):
        content = backup.seal(document(config=config('/x', mode='No')), PASSPHRASE)
        self.assertIn('another filter mode', self.restore(content, ['rules'], 409)['error'])
        alone = backup.seal(document(config=config('/x', mode='No'), parts=['rules']), PASSPHRASE)
        self.assertIn('Set the same mode', self.restore(alone, ['rules'], 409)['error'])
        self.restore(content, ['rules', 'proxy'])
        self.assertIn('FilterDefaultDeny No', self.config.read_text())

    def test_missing_proxy_passwords_never_open_the_proxy(self):
        content = backup.seal(document(secret=False, extra='BasicAuth client hunter2\n'))
        self.assertIn('without the proxy passwords', self.restore(content, ['proxy'], 409)['error'])
        self.config.write_text(config(self.rules, 'BasicAuth local kept\n').replace('600', '900'), newline='')
        self.restore(content, ['proxy'])
        self.assertIn('BasicAuth local kept', self.config.read_text())
        self.assertIn('Timeout 600', self.config.read_text())

    def test_a_standby_restores_its_own_parts_but_not_shared_policy(self):
        content = backup.seal(document(), PASSPHRASE)
        with patch('app.web.proxy.policy_obstacle', return_value='Managed on node A.'):
            self.assertEqual(self.restore(content, ['rules'], 409)['error'], 'Managed on node A.')
            self.restore(content, ['accounts', 'branding'])

    def test_a_console_without_sign_in_has_no_account_to_keep(self):
        with patch.object(main, 'ENABLE_AUTH', False), self.client.session_transaction() as session:
            del session['user']
        with patch.object(main, 'ENABLE_AUTH', False):
            self.assertIn('local user accounts', self.post('/inspect', 409, content='{}').json['error'])

    def test_other_roles_are_refused(self):
        accounts = json.loads(self.accounts.read_text())
        accounts['me']['role'] = 'manager'
        self.accounts.write_text(json.dumps(accounts))
        self.post(status=403)


if __name__ == '__main__':
    unittest.main()
