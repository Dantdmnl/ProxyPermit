"""The redirect from http:// to https://: what it answers, when it listens, and the setting."""
import asyncio
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import http_redirect
from app.runtime import http_redirect as service
from app.web import manager

PASSWORD = 'redirect test passphrase'
HOME = 'https://proxy.example.com'
SECURE = dict(MANAGER_SCHEME='https', GUNICORN_USE_TLS='', GUNICORN_BIND='0.0.0.0:8444')


def request(line='GET /settings?tab=1 HTTP/1.1', *headers, host='proxy.example.com'):
    return '\r\n'.join([line, *([f'Host: {host}'] if host is not None else []), *headers, '', '']).encode('latin-1')


class AnswerTests(unittest.TestCase):
    def head(self, data, port=8444):
        text = http_redirect.answer(data, port).decode('ascii')
        self.assertTrue(text.endswith('\r\n\r\n'))
        return text.split('\r\n')

    def test_a_visitor_goes_to_the_same_page_over_https(self):
        for host, port, expected in (('proxy.example.com', 8444, 'https://proxy.example.com:8444'), ('10.0.0.1:80', 443, 'https://10.0.0.1'),
                                     ('[2001:db8::1]:80', 8444, 'https://[2001:db8::1]:8444')):
            with self.subTest(host=host):
                lines = self.head(request(host=host), port)
                self.assertEqual(lines[0], 'HTTP/1.1 302 Found')
                self.assertIn(f'Location: {expected}/settings?tab=1', lines)

    def test_unusable_requests_get_no_address(self):
        for data in (request(host=None), request(host='a b'), request(host='user@evil.example'), request(host='evil.example/x'), request(host=''),
                     request('GET http://evil.example/ HTTP/1.1'), request('GET //evil.example HTTP/1.1 x'), request('GET / HTTP/2'), request('nonsense'),
                     request('GET / HTTP/1.1', 'Host: other.example'), request('GET /\x00 HTTP/1.1'), request('GET /\xe9 HTTP/1.1'), b'\r\n\r\n'):
            with self.subTest(data=data):
                lines = self.head(data)
                self.assertEqual(lines[0], 'HTTP/1.1 400 Bad Request')
                self.assertNotIn('Location', ''.join(lines))
        # Two slashes stay on this host.
        self.assertIn('Location: https://proxy.example.com:8444//evil.example', self.head(request('GET //evil.example HTTP/1.1')))

    def test_a_form_that_was_sent_without_encryption_is_refused(self):
        self.assertEqual(self.head(request('POST /api/auth/login HTTP/1.1'))[0], 'HTTP/1.1 405 Method Not Allowed')

    def test_only_a_console_with_its_own_https_has_a_redirect(self):
        self.assertEqual(http_redirect.listener(SECURE), (('0.0.0.0', 8444), None))
        self.assertEqual(http_redirect.listener(dict(MANAGER_SCHEME='https', MANAGER_BIND='10.0.0.1', MANAGER_PORT='443')), (('10.0.0.1', 443), None))
        self.assertEqual(http_redirect.listener(dict(SECURE, GUNICORN_BIND='[::]:8444'))[0], ('::', 8444))
        for env in ({}, dict(SECURE, GUNICORN_USE_TLS='false'), dict(SECURE, GUNICORN_BIND='127.0.0.1:8444'), dict(SECURE, APP_BIND='unix:/run/x.sock'),
                    dict(SECURE, GUNICORN_BIND='0.0.0.0:80')):
            with self.subTest(env=env):
                address, obstacle = http_redirect.listener(env)
                self.assertIsNone(address)
                self.assertTrue(obstacle)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enabled, self.state = self.root / service.SETTINGS, self.root / service.STATE
        self.enabled.write_text('{}')
        with socket.create_server(('127.0.0.1', 0)) as free:
            self.port = free.getsockname()[1]
        for patcher in (patch.dict(os.environ, SESSION_STATE_FILE=str(self.root / 'session.json')), patch.object(service, 'environment', return_value=SECURE),
                        patch.object(http_redirect, 'listener', return_value=(('127.0.0.1', 8444), None))):
            patcher.start()
            self.addCleanup(patcher.stop)

    async def ask(self, data):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
        writer.write(data)
        try:
            return await asyncio.wait_for(reader.read(), 5)
        except ConnectionError:
            return b''
        finally:
            writer.close()

    async def until(self, condition):
        for _ in range(100):
            if condition():
                return
            await asyncio.sleep(0.05)
        self.fail('This did not happen in time.')

    def test_it_answers_until_it_is_turned_off(self):
        async def scenario():
            task = asyncio.create_task(service.run(self.port, 0.05))
            await self.until(lambda: http_redirect.read_state(self.state).get('listening'))
            answers = await asyncio.gather(*(self.ask(request()) for _ in range(20)))
            self.assertTrue(all(answer.startswith(b'HTTP/1.1 302') for answer in answers))
            self.assertEqual(await self.ask(b'GET / HTTP/1.1\r\nX: ' + b'a' * 20000), b'')
            with patch.object(http_redirect, 'HEAD_SECONDS', 0.2):
                self.assertEqual(await self.ask(b'GET / HT'), b'')
            self.enabled.unlink()
            await asyncio.wait_for(task, 5)
            with self.assertRaises(OSError):
                await self.ask(request())
        asyncio.run(scenario())
        self.assertFalse(self.state.exists())

    def test_a_port_in_use_is_reported_and_tried_again(self):
        async def scenario():
            other = await asyncio.start_server(lambda *_: None, '127.0.0.1', self.port, reuse_address=os.name != 'nt')
            with patch.object(service, 'RETRY', 0.1), patch.object(http_redirect, 'start', wraps=http_redirect.start) as start:
                if os.name == 'nt':  # Windows lets two programs share a port with this option.
                    start.side_effect = [OSError(service.errno.EADDRINUSE, 'busy'), OSError(service.errno.EADDRINUSE, 'busy')] + [unittest.mock.DEFAULT] * 50
                task = asyncio.create_task(service.run(self.port, 0.05))
                await self.until(lambda: http_redirect.read_state(self.state).get('error') or start.call_count > 2)
                other.close()
                await self.until(lambda: http_redirect.read_state(self.state).get('listening'))
                self.enabled.unlink()
                await asyncio.wait_for(task, 5)
        asyncio.run(scenario())

    def test_the_address_from_the_service_of_the_console_counts(self):
        unit = self.root / 'proxypermit.service'
        unit.write_text('[Service]\nEnvironment=GUNICORN_BIND=10.0.0.1:9443\nEnvironment=GUNICORN_USE_TLS=true\n')
        patch.stopall()
        with patch.object(service, 'UNIT', unit), patch.dict(os.environ, clear=True):
            self.assertEqual(http_redirect.listener(service.environment()), (('10.0.0.1', 9443), None))


class SettingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.records = Path(folder.name), []
        accounts, hashed = self.root / 'accounts.json', generate_password_hash(PASSWORD)
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'monitor')}))
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=False,
                                       SESSION_STATE_FILE=str(self.root / 'session.json')),
                        patch.dict(os.environ, SECURE, DEPLOYMENT_MODE='standalone', AUDIT_LOG_PATH=str(self.root / 'audit.log')),
                        patch.object(manager.audit_logger, 'info', side_effect=lambda text, *_: self.records.append(str(text)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def client(self, name='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def save(self, client, enabled, password=PASSWORD):
        with client.session_transaction(base_url=HOME) as session:
            token = session['settings_csrf']
        return client.post('/api/settings/http-redirect', json=dict(enabled=enabled, password=password), headers={'X-CSRF-Token': token}, base_url=HOME)

    def test_an_administrator_turns_it_on_and_off(self):
        admin, path = self.client(), self.root / service.SETTINGS
        self.assertEqual(self.save(admin, True, 'wrong').status_code, 401)
        self.assertFalse(path.exists())
        answer = self.save(admin, True).get_json()
        self.assertEqual((answer['enabled'], answer['listening'], answer['port']), (True, False, 8444))
        self.assertTrue(path.exists())
        http_redirect.write_state(self.root / service.STATE, listening=True, error=None)
        self.assertTrue(admin.get('/api/settings/http-redirect', base_url=HOME).get_json()['listening'])
        self.assertFalse(self.save(admin, False).get_json()['enabled'])
        self.assertFalse(path.exists())
        self.assertEqual(sum('http_redirect_changed' in text for text in self.records), 2)

    def test_it_needs_https_and_the_right_role(self):
        self.assertEqual(self.save(self.client('monitor'), True).status_code, 403)
        with patch.dict(os.environ, MANAGER_SCHEME='http', GUNICORN_USE_TLS='false'):
            self.assertEqual(self.save(self.client(), True).status_code, 409)
        self.assertFalse((self.root / service.SETTINGS).exists())


if __name__ == '__main__':
    unittest.main()
