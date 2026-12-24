"""Monitoring: the text format, Tinyproxy's counters, access with a token and the setting."""
import json
import os
import re
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import metrics
from app.web import manager, metrics as web

PASSWORD = 'metrics test passphrase'
HOME = 'https://proxy.example.com'
LINE = re.compile(r'proxypermit_[a-z_]+(\{[a-z]+="(\\.|[^"\\])*"(,[a-z]+="(\\.|[^"\\])*")*\})? -?[0-9.]+')
# As served by Tinyproxy 1.11.
PAGE = '''<html><head><style>td { width: 99 }</style></head><body><table><tr><td class="right">Open connections</td>
<td class="center">3</td></tr><tr><td>Bad connections</td><td>4</td></tr><tr><td>Denied connections</td><td>5</td></tr>
<tr><td>Refused (high load)</td><td>6</td></tr><tr><td>Total requests</td><td>12345</td></tr></table></body></html>'''


class FormatTests(unittest.TestCase):
    def test_samples_become_valid_lines_with_escaped_labels(self):
        text = metrics.render([('check_ok', dict(check='proxy'), 1), ('build_info', dict(version='1"\\\n', node='a'), 1), ('filter_rules', {}, None), ('check_ok', dict(check='disk'), 0)])
        self.assertIn('# TYPE proxypermit_check_ok gauge\nproxypermit_check_ok{check="proxy"} 1\nproxypermit_check_ok{check="disk"} 0\n', text)
        self.assertIn(r'version="1\"\\\n"', text)
        self.assertNotIn('filter_rules', text)
        for line in text.splitlines():
            if not line.startswith('#'):
                self.assertRegex(line, '^' + LINE.pattern + '$')

    def tinyproxy(self, answer):
        server = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(server.close)
        asked = []

        def serve():
            connection, _ = server.accept()
            with connection:
                asked.append(connection.recv(4096))
                connection.sendall(answer)
        threading.Thread(target=serve, daemon=True).start()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'tinyproxy.conf'
        path.write_text(f'Port {server.getsockname()[1]}\nStatHost "stats.internal"\n')
        return path, asked

    def test_counters_of_tinyproxy(self):
        path, asked = self.tinyproxy(b'HTTP/1.0 200 OK\r\nContent-Type: text/html\r\n\r\n' + PAGE.encode())
        self.assertEqual(metrics.statistics(path), dict(tinyproxy_open_connections=3, tinyproxy_requests_total=12345, tinyproxy_denied_connections_total=5,
                                                       tinyproxy_refused_connections_total=6, tinyproxy_bad_connections_total=4))
        self.assertIn(b'Host: stats.internal', asked[0])

    def test_a_filtered_statistics_page_gives_no_counters(self):
        path, _ = self.tinyproxy(b'HTTP/1.1 403 Filtered\r\n\r\n' + PAGE.encode())
        self.assertEqual(metrics.statistics(path), {})
        self.assertEqual(metrics.statistics('/does/not/exist'), {})


class AccessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path, accounts = self.root / 'metrics.json', self.root / 'accounts.json'
        hashed = generate_password_hash(PASSWORD)
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'monitor')}))
        filters = self.root / 'filters'
        filters.write_text('^one\\.example$\n# a comment\n^two\\.example$\n')
        self.records = []
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=False,
                                       SESSION_STATE_FILE=str(self.root / 'session.json')),
                        patch.object(manager.whitelist_manager, 'whitelist_path', filters),
                        patch.dict(os.environ, DEMO_MODE='true', DEPLOYMENT_MODE='standalone', AUDIT_LOG_PATH=str(self.root / 'audit.log')),
                        patch.object(web.notify, 'observe', side_effect=lambda *_: dict(proxy='', console='x', disk='Almost full', standby=None)),
                        patch.object(web, 'KEEP', -1),
                        patch.object(manager.audit_logger, 'info', side_effect=lambda text, *_: self.records.append(str(text)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def scrape(self, token=None, base=HOME, **named):
        return manager.app.test_client().get('/metrics', base_url=base, headers={'Authorization': token} if token else {}, **named)

    def client(self, name='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def change(self, client, **body):
        with client.session_transaction(base_url=HOME) as session:
            token = session['settings_csrf']
        return client.post('/api/settings/metrics', json=dict(dict(password=PASSWORD), **body), headers={'X-CSRF-Token': token}, base_url=HOME)

    def test_measurements_are_off_until_there_is_a_token(self):
        self.assertEqual(self.scrape().status_code, 404)
        self.assertEqual(self.scrape('Bearer ppm_' + 'a' * 43).status_code, 404)
        self.path.write_text('{"token": "damaged"}')
        self.assertEqual(self.scrape().status_code, 404)

    def test_only_the_token_gives_access_and_only_to_measurements(self):
        token = metrics.create(self.path)
        self.assertNotIn(token, self.path.read_text())
        for header in (None, 'Bearer', 'Bearer ppm_' + 'a' * 43, 'Basic ' + token, 'Bearer ' + token + 'x', 'Bearer t\u00e9st'):
            with self.subTest(header=header):
                self.assertEqual(self.scrape(header).status_code, 401)
        answer = self.scrape('Bearer ' + token)
        self.assertEqual(answer.status_code, 200)
        self.assertTrue(answer.content_type.startswith('text/plain; version=0.0.4'))
        text = answer.get_data(as_text=True)
        for line in ('proxypermit_filter_rules 2', 'proxypermit_check_ok{check="proxy"} 1', 'proxypermit_check_ok{check="disk"} 0'):
            self.assertIn(line + '\n', text)
        for word in ('standby', 'console', 'Almost full', 'one.example', 'admin'):
            self.assertNotIn(word, text)
        self.assertIsNone(answer.headers.get('Set-Cookie'))
        other = manager.app.test_client().get('/api/entries', base_url=HOME, headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(other.status_code, 401)
        self.assertEqual(self.scrape('Bearer ' + token, base='http://proxy.example.com', environ_base={'REMOTE_ADDR': '192.0.2.9'}).status_code, 403)

    def test_an_administrator_creates_replaces_and_removes_the_token(self):
        admin = self.client()
        self.assertIsNone(admin.get('/api/settings/metrics', base_url=HOME).get_json()['created'])
        self.assertEqual(self.change(admin, action='create', password='wrong').status_code, 401)
        self.assertFalse(self.path.exists())
        first = self.change(admin, action='create').get_json()
        self.assertEqual(first['address'], HOME + '/metrics')
        self.assertEqual(self.scrape('Bearer ' + first['token']).status_code, 200)
        self.assertNotIn('token', admin.get('/api/settings/metrics', base_url=HOME).get_json())
        second = self.change(admin, action='create').get_json()
        self.assertEqual([self.scrape('Bearer ' + item['token']).status_code for item in (first, second)], [401, 200])
        self.assertNotIn(second['token'], ''.join(self.records))
        self.assertEqual(self.change(admin, action='other').status_code, 400)
        self.assertEqual(self.change(admin, action='remove').status_code, 200)
        self.assertEqual(self.scrape('Bearer ' + second['token']).status_code, 404)

    def test_other_roles_cannot_read_or_change_the_setting(self):
        monitor = self.client('monitor')
        self.assertEqual(monitor.get('/api/settings/metrics', base_url=HOME).status_code, 403)
        self.assertEqual(self.change(monitor, action='create').status_code, 403)
        self.assertFalse(self.path.exists())

    def test_several_readers_share_one_round_of_checks(self):
        token = metrics.create(self.path)
        with patch.object(web, 'KEEP', 60), patch.object(web, 'gather', return_value=[('filter_rules', {}, 7)]) as gather:
            web_answers = [self.scrape('Bearer ' + token).get_data(as_text=True) for _ in range(3)]
        self.assertLessEqual(gather.call_count, 1)
        self.assertEqual(len(set(web_answers)), 1)


if __name__ == '__main__':
    unittest.main()
