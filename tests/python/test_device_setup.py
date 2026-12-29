"""The file with which devices set up the proxy themselves: contents, address, setting, and the same file on both HA nodes."""
import asyncio
import json
import logging
import os
import socket
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import device_setup as setup, http_redirect
from app.runtime import http_redirect as service
from app.web import ha_replication as replication, manager

PASSWORD = 'device test passphrase'
HOME = 'https://proxy.example.com'
CHOSEN = dict(address='proxy.example.com', direct=['intranet.example.com', '10.0.0.0/8'], fallback=False)


class SettingsTests(unittest.TestCase):
    def test_addresses_are_written_as_devices_use_them(self):
        for text, expected in (('Proxy.Example.com.', ('proxy.example.com', None)), ('192.0.2.10', ('192.0.2.10', None)), (' 192.0.2.10:8888 ', ('192.0.2.10', 8888)),
                               ('2001:DB8::1', ('[2001:db8::1]', None)), ('[2001:db8::1]:3128', ('[2001:db8::1]', 3128)), ('proxy', ('proxy', None))):
            with self.subTest(text=text):
                self.assertEqual(setup.address(text), expected)
        for text in ('', 'http://proxy', 'proxy:0', 'proxy:70000', 'proxy:', '192.0.2.300', '192.0.2', 'a b', 'a"b', 'proxy/x', '127.0.0.1', '::1', 'localhost',
                     '0.0.0.0', 'fe80::1%eth0', '-a.example', 'é.example', 'a;DIRECT', '[proxy]'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                setup.address(text)

    def test_exceptions_are_domains_and_networks(self):
        value = setup.clean(dict(CHOSEN, direct=['*.Example.com', '.example.com', '', '10.1.2.3/8', '192.0.2.7', 'münchen.example', '  ']))
        self.assertEqual(value['direct'], ['example.com', '10.0.0.0/8', '192.0.2.7/32', 'xn--mnchen-3ya.example'])
        for line, text in enumerate(('a b', '10.0.0.0/33', '300.1.1.1', 'https://x.example', 'a*b.example', '"];alert(1)', '2001:db8::/32'), 1):
            with self.subTest(text=text), self.assertRaises(setup.ExceptionError) as caught:
                setup.clean(dict(CHOSEN, direct=['ok.example'] * (line - 1) + [text]))
            self.assertEqual(caught.exception.line, line)
        with self.assertRaisesRegex(ValueError, 'at most 200'):
            setup.clean(dict(CHOSEN, direct=[f'h{number}.example' for number in range(201)]))

    def test_other_input_is_refused(self):
        for value in (None, [], {}, dict(CHOSEN, address=1), dict(CHOSEN, direct='x'), dict(CHOSEN, direct=[1]), dict(CHOSEN, fallback='no'), dict(CHOSEN, address='a' * 400)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                setup.clean(value)

    def test_the_file_names_the_proxy_and_the_exceptions(self):
        text = setup.script(CHOSEN, 3128)
        self.assertIn('return "PROXY proxy.example.com:3128";', text)
        self.assertIn('var names = ["intranet.example.com"];', text)
        self.assertIn('var networks = [["10.0.0.0", "255.0.0.0"]];', text)
        self.assertTrue(text.isascii())
        self.assertIn('return "PROXY [2001:db8::1]:8888; DIRECT";', setup.script(dict(CHOSEN, address='[2001:db8::1]:8888', fallback=True), 3128))


class ServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.proxy = self.root / 'tinyproxy.conf'
        self.proxy.write_text('Port 3128\n')
        with socket.create_server(('127.0.0.1', 0)) as free:
            self.port = free.getsockname()[1]
        for patcher in (patch.dict(os.environ, SESSION_STATE_FILE=str(self.root / 'session.json'), TINYPROXY_CONFIG_PATH=str(self.proxy)),
                        patch.object(service, 'environment', return_value={})):
            patcher.start()
            self.addCleanup(patcher.stop)

    async def ask(self, line, *headers):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
        writer.write('\r\n'.join([line, *headers, '', '']).encode())
        try:
            head, _, body = (await asyncio.wait_for(reader.read(), 5)).partition(b'\r\n\r\n')
            return head.decode(), body.decode()
        finally:
            writer.close()

    async def until(self, condition):
        for _ in range(100):
            if condition():
                return
            await asyncio.sleep(0.05)
        self.fail('This did not happen in time.')

    def state(self):
        return http_redirect.read_state(self.root / service.STATE)

    def test_it_offers_the_file_without_a_redirect(self):
        async def scenario():
            setup.write(self.root / service.DEVICES, CHOSEN)
            task = asyncio.create_task(service.run(self.port, 0.05))
            await self.until(lambda: self.state().get('devices'))
            self.assertEqual(self.state(), dict(listening=False, error=None, devices=True, devicesError=None))
            for line in ('GET /proxy.pac HTTP/1.1', 'GET /wpad.dat HTTP/1.0', 'GET /proxy.pac?x=1 HTTP/1.1'):
                head, body = await self.ask(line)
                self.assertTrue(head.startswith('HTTP/1.1 200 OK'), head)
                self.assertIn('Content-Type: application/x-ns-proxy-autoconfig', head)
                self.assertEqual(body, setup.script(CHOSEN, 3128))
            head, body = await self.ask('HEAD /proxy.pac HTTP/1.1')
            self.assertIn(f'Content-Length: {len(setup.script(CHOSEN, 3128))}', head)
            self.assertEqual(body, '')
            self.assertIn(' 405 ', (await self.ask('POST /proxy.pac HTTP/1.1'))[0])
            for line in ('GET / HTTP/1.1', 'GET /settings HTTP/1.1', 'GET /../proxy.pac HTTP/1.1'):
                head, body = await self.ask(line, 'Host: proxy.example.com')
                self.assertTrue(head.startswith('HTTP/1.1 404 Not Found'), head)
                self.assertEqual(body, '')
            # The file follows a new port of Tinyproxy.
            self.proxy.write_text('Port 8888\n# longer\n')
            for _ in range(100):
                if 'proxy.example.com:8888' in (await self.ask('GET /proxy.pac HTTP/1.1'))[1]:
                    break
                await asyncio.sleep(0.05)
            else:
                self.fail('The new port did not arrive.')
            (self.root / service.DEVICES).unlink()
            await asyncio.wait_for(task, 5)
        asyncio.run(scenario())
        self.assertEqual(self.state(), {})

    def test_the_redirect_and_the_file_share_the_port(self):
        async def scenario():
            (self.root / service.SETTINGS).write_text('{}')
            with patch.object(http_redirect, 'listener', return_value=(('127.0.0.1', 8444), None)):
                task = asyncio.create_task(service.run(self.port, 0.05))
                await self.until(lambda: self.state().get('listening'))
                self.assertIn(' 302 ', (await self.ask('GET /proxy.pac HTTP/1.1', 'Host: proxy.example.com'))[0])
                setup.write(self.root / service.DEVICES, CHOSEN)
                await self.until(lambda: self.state().get('devices'))
                self.assertTrue(self.state()['listening'])
                self.assertIn(' 200 ', (await self.ask('GET /proxy.pac HTTP/1.1', 'Host: proxy.example.com'))[0])
                self.assertIn('Location: https://proxy.example.com:8444/settings', (await self.ask('GET /settings HTTP/1.1', 'Host: proxy.example.com'))[0])
                (self.root / service.SETTINGS).unlink()
                await self.until(lambda: not self.state().get('listening'))
                self.assertIn(' 404 ', (await self.ask('GET / HTTP/1.1', 'Host: proxy.example.com'))[0])
                (self.root / service.DEVICES).unlink()
                await asyncio.wait_for(task, 5)
        asyncio.run(scenario())

    def test_damaged_settings_and_a_port_in_use_are_reported(self):
        self.addCleanup(logging.disable, logging.root.manager.disable)
        logging.disable(logging.NOTSET)

        async def scenario():
            (self.root / service.DEVICES).write_text('{')
            with self.assertLogs('proxypermit.http-redirect', 'ERROR') as log, \
                    patch.object(http_redirect, 'start', side_effect=OSError(service.errno.EADDRINUSE, 'busy')):
                task = asyncio.create_task(service.run(self.port, 0.05))
                await self.until(lambda: self.state().get('devices') is False)
                await asyncio.sleep(0.2)
                self.assertEqual(len(log.output), 1)
                setup.write(self.root / service.DEVICES, CHOSEN)
                await self.until(lambda: self.state().get('devicesError'))
                self.assertIn('already uses port 80', self.state()['devicesError'])
                (self.root / service.DEVICES).unlink()
                await asyncio.wait_for(task, 5)
        asyncio.run(scenario())


class SettingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.records = Path(folder.name), []
        hashed = generate_password_hash(PASSWORD)
        for name in ('a', 'b'):
            (self.root / name).mkdir()
            (self.root / name / 'accounts.json').write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'manager', 'monitor')}))
        proxy = self.root / 'tinyproxy.conf'
        proxy.write_text('Port 3128\n')
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_LOGIN_RATE_LIMIT_ENABLED=False),
                        patch.dict(os.environ, DEPLOYMENT_MODE='standalone', TINYPROXY_CONFIG_PATH=str(proxy), AUDIT_LOG_PATH=str(self.root / 'audit.log'), VIP_ADDRESS=''),
                        patch.object(manager.audit_logger, 'info', side_effect=lambda text, *_: self.records.append(str(text)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    @contextmanager
    def on(self, name='a', **env):
        folder = self.root / name
        with patch.multiple(manager, AUTH_ACCOUNTS_FILE=str(folder / 'accounts.json'), SESSION_STATE_FILE=str(folder / 'session.json')), \
                patch.dict(os.environ, SESSION_STATE_FILE=str(folder / 'session.json'), **env):
            yield folder / service.DEVICES

    def client(self, name='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def save(self, client, settings, password=PASSWORD, **headers):
        with client.session_transaction(base_url=HOME) as session:
            token = session['settings_csrf']
        return client.post('/api/settings/device-setup', json=dict(settings=settings, password=password), headers={'X-CSRF-Token': token, **headers}, base_url=HOME)

    def test_an_administrator_turns_it_on_changes_it_and_turns_it_off(self):
        with self.on() as path:
            admin = self.client()
            answer = admin.get('/api/settings/device-setup', base_url=HOME).get_json()
            self.assertEqual((answer['settings'], answer['address'], answer['port'], answer['followed']), (None, None, 3128, False))
            self.assertEqual(answer['suggestion'], dict(address='proxy.example.com', direct=list(setup.PRIVATE), fallback=False))
            self.assertEqual(admin.get('/api/settings/device-setup/file', base_url=HOME).status_code, 404)
            self.assertEqual(self.save(admin, CHOSEN, 'wrong').status_code, 401)
            self.assertEqual(self.save(admin, CHOSEN, **{'X-CSRF-Token': 'x'}).status_code, 403)
            self.assertFalse(path.exists())
            answer = self.save(admin, dict(CHOSEN, address='192.0.2.10:8888')).get_json()
            self.assertEqual((answer['address'], answer['listening']), ('http://192.0.2.10/proxy.pac', False))
            http_redirect.write_state(path.with_name(service.STATE), devices=True, devicesError=None)
            self.assertTrue(admin.get('/api/settings/device-setup', base_url=HOME).get_json()['listening'])
            download = admin.get('/api/settings/device-setup/file', base_url=HOME)
            self.assertEqual(download.get_data(as_text=True), setup.script(setup.read(path), 3128))
            self.assertIn('proxy.pac', download.headers['Content-Disposition'])
            self.save(admin, dict(CHOSEN, address='192.0.2.10:8888'))  # Nothing changed.
            wrong = self.save(admin, dict(CHOSEN, direct=['ok.example', 'a b']))
            self.assertEqual((wrong.status_code, wrong.get_json()['line']), (400, 2))
            self.assertIsNone(self.save(admin, None).get_json()['settings'])
            self.assertFalse(path.exists())
        self.assertEqual(sum('device_setup_changed' in text for text in self.records), 2)

    def test_other_roles_have_no_access(self):
        with self.on() as path:
            for role in ('manager', 'monitor'):
                client = self.client(role)
                for address in ('', '/file'):
                    self.assertEqual(client.get('/api/settings/device-setup' + address, base_url=HOME).status_code, 403)
                self.assertEqual(self.save(client, CHOSEN).status_code, 403)
            self.assertFalse(path.exists())

    def test_the_virtual_ip_is_suggested(self):
        with self.on(VIP_ADDRESS='192.0.2.10'):
            self.assertEqual(self.client().get('/api/settings/device-setup', base_url=HOME).get_json()['suggestion']['address'], '192.0.2.10')

    def test_node_b_offers_the_same_file_as_node_a(self):
        tools = manager.app.extensions['device_setup']
        ha = dict(DEPLOYMENT_MODE='ha', PROXYPERMIT_MANAGED_HA='true', NODE0_ADDRESS='192.0.2.11', NODE1_ADDRESS='192.0.2.12', VIP_ADDRESS='192.0.2.10')
        with self.on('b', PROXYPERMIT_HA_NODE='b', **ha) as path, manager.app.app_context():
            tools['follow'](CHOSEN)
            self.assertEqual(setup.read(path), CHOSEN)
            tools['follow'](CHOSEN)
            with self.assertRaises(ValueError):
                tools['follow'](dict(CHOSEN, address='a"b'))
            self.assertEqual(setup.read(path), CHOSEN)
        with self.on('b', PROXYPERMIT_HA_NODE='b', **ha):
            replication.write_state('peer', dict(key='b' * 64, pin='c' * 64))
            admin = self.client()
            self.assertTrue(admin.get('/api/settings/device-setup', base_url=HOME).get_json()['followed'])
            self.assertEqual(self.save(admin, None).status_code, 409)
        with self.on('b', PROXYPERMIT_HA_NODE='b', **ha) as path, manager.app.app_context():
            tools['follow'](None)
            self.assertFalse(path.exists())
        self.assertEqual(sum('device_setup_changed' in text for text in self.records), 2)


if __name__ == '__main__':
    unittest.main()
