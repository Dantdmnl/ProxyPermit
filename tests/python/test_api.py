"""Access for scripts: tokens, the interface at /api/v1, and the settings in the console."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import api_tokens as tokens
from app.core.backup import CONNECTIONS
from app.core.filter_history import FilterHistory
from app.core.filters import WhitelistManager
from app.runtime import notify
from app.web import manager as main

PASSWORD = 'script test passphrase'
HOME = 'https://proxy.example.com'
KEPT = '# Office\n^portal\\.example$  # Portal\n^mirror[0-9]+\\.example$\n'


class TokenTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'api-tokens.json'

    def test_only_the_digest_is_saved(self):
        token, item = tokens.create(self.path, 'ansible', 'rules', 30, [' 192.0.2.7 ', '10.1.2.3/8', ''], 'admin', now=1000)
        self.assertNotIn(token, self.path.read_text())
        self.assertEqual((item['networks'], item['expires']), (['192.0.2.7/32', '10.0.0.0/8'], 1000 + 30 * 86400))
        saved = tokens.read(self.path)
        for header, address, now, expected in (
                (f'Bearer {token}', '192.0.2.7', 2000, None), (f'bearer  {token}', '10.9.9.9', 2000, None), (f'Bearer {token}', '::ffff:10.9.9.9', 2000, None),
                (f'Bearer {token}', '192.0.2.8', 2000, 'address'), (f'Bearer {token}', '-', 2000, 'address'), (f'Bearer {token}', '192.0.2.7', item['expires'], 'expired'),
                (None, '192.0.2.7', 2000, 'missing'), (f'Basic {token}', '192.0.2.7', 2000, 'invalid'), (f'Bearer {token}x', '192.0.2.7', 2000, 'invalid'),
                ('Bearer ppa_' + 'a' * 43, '192.0.2.7', 2000, 'invalid'), ('Bearer é', '192.0.2.7', 2000, 'invalid')):
            with self.subTest(header=header, address=address, now=now):
                found, reason = tokens.find(saved, header, address, now)
                self.assertEqual((reason, found is not None), (expected, expected in (None, 'address', 'expired')))
        self.assertEqual(tokens.remove(self.path, item['id'])['name'], 'ansible')
        self.assertIsNone(tokens.remove(self.path, item['id']))
        self.assertFalse(self.path.exists())

    def test_wrong_input_and_damaged_files_give_nobody_access(self):
        for name, access, days, networks in (('', 'read', 1, []), ('a\nb', 'read', 1, []), ('x' * 41, 'read', 1, []), ('a', 'admin', 1, []), ('a', 'read', 0, []),
                                             ('a', 'read', True, []), ('a', 'read', 1, 'x'), ('a', 'read', 1, ['x']), ('a', 'read', 1, ['192.0.2.1'] * 11), (None, 'read', 1, [])):
            with self.subTest(name=name, access=access, days=days, networks=networks), self.assertRaises(ValueError):
                tokens.create(self.path, name, access, days, networks, 'admin')
        self.assertFalse(self.path.exists())
        tokens.create(self.path, 'one', 'read', None, [], 'admin')
        with self.assertRaisesRegex(ValueError, 'already has this name'):
            tokens.create(self.path, 'ONE', 'read', None, [], 'admin')
        for number in range(19):
            tokens.create(self.path, f't{number}', 'read', None, [], 'admin')
        with self.assertRaisesRegex(ValueError, '20 tokens already'):
            tokens.create(self.path, 'more', 'read', None, [], 'admin')
        value = json.loads(self.path.read_text())
        for damage in (dict(digest='x'), dict(access='all'), dict(expires='never'), dict(networks=['x']), dict(id=value['tokens'][1]['id']), dict(name='T0')):
            with self.subTest(damage=damage), self.assertRaises(ValueError):
                tokens.clean(dict(tokens=[dict(value['tokens'][0], **damage), *value['tokens'][1:]]))

    def test_a_token_that_ends_soon_gives_a_message(self):
        now = time.time()
        with patch.dict(os.environ, SESSION_STATE_FILE=str(self.path.with_name('session.json'))):
            for name, days, expected in (('never', None, ''), ('later', 30, ''), ('soon', 10, 'soon'), ('sooner', 3, 'sooner')):
                tokens.create(self.path, name, 'read', days, [], 'admin', now=now)
                found = notify.observe(now, ['certificates'])['token']
                self.assertEqual(found and found[1], expected)
            self.assertEqual(notify.observe(now + 5 * 86400, ['certificates'])['token'][1], 'sooner')

    def test_the_date_of_last_use_is_written_sparingly(self):
        tokens.note_use(self.path, 'a', {'a', 'b'}, now=1000)
        tokens.note_use(self.path, 'a', {'a', 'b'}, now=1200)
        self.assertEqual(tokens.last_used(self.path), dict(a=1000))
        tokens.note_use(self.path, 'b', {'b'}, now=2000)
        self.assertEqual(tokens.last_used(self.path), dict(b=2000))
        self.path.write_text('[')
        self.assertEqual(tokens.last_used(self.path), {})


class RuleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'filter.txt'
        self.path.write_text(KEPT, newline='')
        self.manager = WhitelistManager(str(self.path))

    def test_a_description_never_becomes_a_rule(self):
        for text in ('Printer\n.*', 'Printer\r\n.*', 'Printer\r.*'):
            with self.subTest(text=text):
                self.manager.add_entry('printer.example', description=text)
                self.manager.update_entry(1, 'portal.example', description=text)
                self.assertNotIn('.*', self.path.read_text().splitlines())
                self.assertEqual(len([entry for entry in self.manager.read_whitelist() if entry['type'] != 'comment']), 2)

    def test_older_notations_count_as_the_same_rule(self):
        self.path.write_text('^printer\\.example$ # Old\n' + KEPT + '^printer\\.example(:[0-9]+)?$\n', newline='')
        pattern = self.manager.rule_pattern('printer.example')[0]
        self.assertEqual(self.manager.merge_rules([dict(pattern=pattern)], []), (None, ['unchanged']))
        self.assertEqual(self.manager.merge_rules([], [pattern]), (None, ['removed']))
        self.assertEqual(self.path.read_text(), KEPT)

    def test_a_change_leaves_no_second_copy_of_the_rule_at_work(self):
        self.path.write_text('^printer\\.example$ # Old\n' + KEPT + '^printer\\.example(:[0-9]+)?$\n', newline='')
        pattern = self.manager.rule_pattern('printer.example')[0]
        self.assertEqual(self.manager.merge_rules([dict(pattern=pattern, enabled=False)], []), (None, ['changed']))
        self.assertEqual(self.path.read_text(), '#[off] ^printer\\.example$  # Old\n' + KEPT)
        # Also when only the second copy differs from what was asked for.
        self.path.write_text('#[off] ^printer\\.example$  # Old\n' + KEPT + '^printer\\.example(:[0-9]+)?$  # Old\n', newline='')
        self.assertEqual(self.manager.merge_rules([dict(pattern=pattern, enabled=False)], []), (None, ['changed']))
        self.assertEqual(self.path.read_text(), '#[off] ^printer\\.example$  # Old\n' + KEPT)

    def test_editing_does_not_make_a_second_copy_of_another_rule(self):
        self.path.write_text('^portal\\.example$\n^printer\\.example$\n^printer\\.example(:[0-9]+)?$\n', newline='')
        self.assertEqual(self.manager.update_entry(0, 'printer.example'), (False, 'This rule is already in the filter list.'))
        # A copy that is already there does not stop a change of its description.
        self.assertEqual(self.manager.update_entry(2, 'printer.example', 'Copy'), (True, None))

    def test_an_invisible_line_break_becomes_a_space(self):
        self.manager.add_entry('printer.example', description='Office\u2028bank\x85second\u2029floor')
        self.assertEqual(self.manager.read_whitelist()[-1]['description'], 'Office bank second floor')


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.records = Path(folder.name), []
        self.path, self.tokens, config = self.root / 'filter.txt', self.root / 'api-tokens.json', self.root / 'tinyproxy.conf'
        self.path.write_text(KEPT, newline='')
        config.write_text(f'Port 3128\nAllow 127.0.0.1\nFilter "{self.path.as_posix()}"\nFilterType ere\nFilterDefaultDeny Yes\n')
        hashed = generate_password_hash(PASSWORD)
        (self.root / 'accounts.json').write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'manager', 'monitor')}))
        rules = main.whitelist_manager
        for patcher in (patch.multiple(main, ENABLE_AUTH=True, AUTH_LOGIN_RATE_LIMIT_ENABLED=False, AUTH_ACCOUNTS_FILE=str(self.root / 'accounts.json'),
                                       SESSION_STATE_FILE=str(self.root / 'session.json'), WHITELIST_PATH=str(self.path)),
                        patch.object(rules, 'whitelist_path', self.path), patch.object(rules, 'last_version', None), patch.object(rules, 'history', FilterHistory(self.root / '.backups')),
                        patch('app.web.proxy.activation_supported', return_value=False),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(config), WHITELIST_PATH=str(self.path), DEPLOYMENT_MODE='standalone',
                                   SESSION_STATE_FILE=str(self.root / 'session.json'), AUDIT_LOG_PATH=str(self.root / 'audit.log')),
                        *(patch.object(main.audit_logger, level, side_effect=lambda text, *_: self.records.append(str(text))) for level in ('info', 'warning'))):
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(main, 'restart_tinyproxy_async')
        self.activated = patcher.start()
        self.addCleanup(patcher.stop)
        self.script = main.app.test_client()
        self.token = tokens.create(self.tokens, 'ansible', 'rules', None, [], 'admin')[0]

    def ask(self, method, path, status=200, token=None, base=HOME, **options):
        response = self.script.open('/api/v1' + path, method=method, base_url=base, headers={'Authorization': f'Bearer {token or self.token}'}, **options)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        self.assertNotIn('Set-Cookie', response.headers)
        return response.get_json()

    def recorded(self, event):
        return [text for text in self.records if f'event={event}' in text or f'"{event}"' in text]

    def test_a_script_adds_changes_and_removes_rules(self):
        self.assertEqual([rule['address'] for rule in self.ask('GET', '/rules')['rules']], ['portal.example', None])
        answer = self.ask('POST', '/rules', json=dict(address='Printer.example', description='Printer'))
        self.assertEqual(answer, dict(rules=[dict(rule='printer.example', result='added')], changed=1))
        self.activated.assert_called_once()
        self.assertEqual(self.ask('POST', '/rules', json=dict(address='printer.example', description='Printer'))['changed'], 0)
        self.assertEqual(self.ask('POST', '/rules', json=dict(address='printer.example'))['rules'][0]['result'], 'unchanged')
        self.activated.assert_called_once()
        end = time.strftime('%Y-%m-%dT%H:%M:00Z', time.gmtime(time.time() + 7200))
        self.assertEqual(self.ask('POST', '/rules', json=dict(address='printer.example', expires=end))['rules'][0]['result'], 'changed')
        rule = self.ask('GET', '/rules')['rules'][-1]
        self.assertEqual((rule['address'], rule['description'], rule['expires']), ('printer.example', 'Printer', end))
        self.ask('POST', '/rules', json=dict(address='printer.example', expires=None))
        self.assertIsNone(self.ask('GET', '/rules')['rules'][-1]['expires'])
        self.assertEqual(self.ask('DELETE', '/rules?address=printer.example')['rules'][0]['result'], 'removed')
        self.assertEqual(self.ask('DELETE', '/rules?address=printer.example')['rules'][0]['result'], 'absent')
        self.assertEqual(self.path.read_text(), KEPT)
        changes = self.recorded('whitelist_script_change')
        self.assertEqual(len(changes), 4)
        self.assertTrue(all('token:ansible' in text for text in changes), changes)

    def test_several_rules_are_one_change(self):
        answer = self.ask('POST', '/rules', json=dict(rules=[dict(address='a.example'), dict(address='*.b.example', expires_in=3600), dict(pattern='^c[0-9]\\.example$'), dict(address='portal.example', description='Intranet')]))
        self.assertEqual([rule['result'] for rule in answer['rules']], ['added', 'added', 'added', 'changed'])
        self.activated.assert_called_once()
        self.assertEqual(len(main.whitelist_manager.history.changes(main.whitelist_manager.own_content())), 1)
        self.assertEqual(self.ask('DELETE', '/rules', query_string=dict(pattern='^c[0-9]\\.example$'))['changed'], 1)

    def test_wrong_input_changes_nothing(self):
        for body in (None, [], dict(), dict(rules=[]), dict(rules='x'), dict(rules=[1]), dict(rules=[dict(address='a.example')] * 1001), dict(address='a.example', pattern='x'),
                     dict(address='a b'), dict(address='^.*$'), dict(address='.*'), dict(address=1), dict(pattern='(broken'), dict(address='a.example', name='x'),
                     dict(address='a.example', description=1), dict(address='a.example', description='x' * 501), dict(address='a.example', expires='tomorrow'),
                     dict(address='a.example', expires='2020-01-01T00:00:00Z'), dict(address='a.example', expires='2027-13-41T00:00:00Z'), dict(address='a.example', expires_in='1'),
                     dict(address='a.example', expires_in=1), dict(rules=[dict(address='a.example'), dict(address='A.example')]), dict(address='# comment'), dict(pattern='# comment')):
            with self.subTest(body=str(body)[:80]):
                self.assertTrue(self.ask('POST', '/rules', 400, json=body)['error'])
        for query in ('', '?address=', '?address=a&pattern=b'):
            self.ask('DELETE', '/rules' + query, 400)
        self.assertEqual(self.path.read_text(), KEPT)
        self.activated.assert_not_called()

    def test_a_line_break_in_a_description_becomes_a_space(self):
        self.ask('POST', '/rules', json=dict(address='a.example', description='One\n.*'))
        self.assertTrue(self.path.read_text().endswith('# One .*\n'), self.path.read_text())

    def test_a_token_that_only_reads(self):
        token = tokens.create(self.tokens, 'dashboard', 'read', 30, [], 'admin')[0]
        self.assertEqual(self.ask('GET', '/check?address=portal.example', token=token)['allowed'], True)
        self.assertEqual(self.ask('GET', '/check?address=other.example', token=token)['allowed'], False)
        self.ask('GET', '/check', 400, token=token)
        status = self.ask('GET', '/status', token=token)
        self.assertEqual((status['node'], status['mode'], status['canChangeRules'], status['obstacle']), ('standalone', 'allowlist', True, None))
        self.ask('POST', '/rules', 403, token=token, json=dict(address='a.example'))
        self.ask('DELETE', '/rules?address=portal.example', 403, token=token)
        self.assertEqual(self.path.read_text(), KEPT)

    def test_no_access_without_a_valid_token(self):
        for _ in range(3):
            self.assertEqual(self.ask('GET', '/rules', 401, token='ppa_' + 'a' * 43, environ_base=dict(REMOTE_ADDR='192.0.2.50'))['error'], 'This token is not known.')
        self.assertEqual(len(self.recorded('api_access_refused')), 1)
        self.assertNotIn('ppa_', ''.join(self.records))
        self.assertEqual(self.script.get('/api/v1/rules', base_url=HOME).headers['WWW-Authenticate'], 'Bearer')
        self.ask('GET', '/rules', 403, base='http://proxy.example.com', environ_base=dict(REMOTE_ADDR='192.0.2.9'))
        for rule in main.app.url_map.iter_rules():
            for method in rule.methods - {'OPTIONS'} if rule.endpoint.startswith('api.') else ():
                self.assertEqual(self.script.open(str(rule), method=method, base_url=HOME, json={}).status_code, 401, f'{method} {rule}')
        browser = self.client()
        self.assertEqual(browser.get('/api/v1/rules', base_url=HOME).status_code, 401)  # A browser session does not count here.
        self.assertEqual(self.script.get('/api/entries', base_url=HOME, headers={'Authorization': f'Bearer {self.token}'}).status_code, 401)
        self.assertEqual(self.script.get('/api/v1/unknown', base_url=HOME, headers={'Authorization': f'Bearer {self.token}'}).status_code, 404)
        self.tokens.write_text('{')
        self.ask('GET', '/rules', 500)
        self.tokens.unlink()
        self.assertEqual(self.ask('GET', '/rules', 404)['error'], 'Access for scripts is off.')

    def test_a_draft_or_another_node_holds_a_change(self):
        with patch('app.web.manager.has_pending_changes', return_value=True):
            self.ask('POST', '/rules', 409, json=dict(address='a.example'))
        with patch('app.web.manager.rules_obstacle', return_value='Node B is on standby.'):
            self.assertEqual(self.ask('POST', '/rules', 409, json=dict(address='a.example'))['error'], 'Node B is on standby.')
        self.assertEqual(self.path.read_text(), KEPT)

    # ----- Console -----

    def client(self, name='admin'):
        client = main.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def save(self, client, status=200, password=PASSWORD, base=HOME, csrf=None, **body):
        with client.session_transaction(base_url=HOME) as session:
            csrf = csrf or session['settings_csrf']
        response = client.post('/api/settings/tokens', json=dict(body, password=password), headers={'X-CSRF-Token': csrf}, base_url=base)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def test_an_administrator_makes_and_removes_tokens(self):
        admin, new = self.client(), dict(action='create', name='tickets', access='read', days=90, networks=['127.0.0.1'])
        self.save(admin, 401, password='wrong', **new)
        self.save(admin, 403, csrf='x', **new)
        self.save(admin, 400, action='other')
        self.save(admin, 400, **(new | dict(name='')))
        answer = self.save(admin, **new)
        self.assertEqual(answer['address'], HOME + '/api/v1')
        self.ask('GET', '/rules', token=answer['token'])
        listed = admin.get('/api/settings/tokens', base_url=HOME).get_json()
        self.assertEqual([(item['name'], item['by'], bool(item['used'])) for item in listed['tokens']], [('ansible', 'admin', False), ('tickets', 'admin', True)])
        self.assertNotIn('digest', json.dumps(listed))
        self.assertNotIn('token', listed)
        self.assertEqual(len(self.save(admin, action='remove', id=listed['tokens'][1]['id'])['tokens']), 1)
        self.ask('GET', '/rules', 401, token=answer['token'])
        self.assertEqual([len(self.recorded(event)) for event in ('api_token_created', 'api_token_removed')], [1, 1])
        self.assertNotIn(answer['token'], ''.join(self.records))
        for role in ('manager', 'monitor'):
            client = self.client(role)
            self.assertEqual(client.get('/api/settings/tokens', base_url=HOME).status_code, 403)
            self.save(client, 403, **new)

    def test_a_backup_keeps_the_tokens(self):
        read, restore = main.app.extensions['connections']['scripts']
        value = CONNECTIONS['scripts'](read())
        self.tokens.unlink()
        self.assertIsNone(read())
        restore(value)
        self.ask('GET', '/rules')


if __name__ == '__main__':
    unittest.main()
