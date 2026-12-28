"""Sending the audit log to a central log server: the messages, the connection, what waits, and the setting."""
import datetime
import json
import os
import re
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from werkzeug.security import generate_password_hash

from app.core import audit_forward
from app.runtime import audit_forward as delivery, notify
from app.web import manager

PASSWORD = 'forward test passphrase'
HOME = 'https://proxy.example.com'
FRAME = re.compile(rb'(\d+) ')


def record(number, moment=None, **fields):
    stamp = datetime.datetime.fromtimestamp(moment or time.time(), datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    return dict(dict(id=f'id-{number}', timestamp=stamp, level='INFO', event='entry_added', node='node-a', message='event=entry_added'), **fields)


def frames(data):
    """Read messages with a length in front, as RFC 6587 describes them."""
    result = []
    while data:
        size = FRAME.match(data)
        start, length = size.end(), int(size[1])
        result.append(data[start:start + length])
        data = data[start + length:]
    return result


def certificate(folder, name='localhost'):
    key, subject = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    signed = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
              .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), False)
              .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False).sign(key, hashes.SHA256()))
    pem = signed.public_bytes(serialization.Encoding.PEM).decode()
    (folder / 'server.pem').write_text(pem + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode())
    return pem


class Receiver:
    """A log server that keeps what arrives."""
    def __init__(self, test, tls=None, close=False):
        self.received, self.done = [], threading.Event()
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        test.addCleanup(self.server.close)

        def serve():
            while True:
                try:
                    connection, _ = self.server.accept()
                except OSError:
                    return
                try:
                    if tls:
                        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                        context.load_cert_chain(tls)
                        connection = context.wrap_socket(connection, server_side=True)
                    with connection:
                        data = b''
                        while not close and (part := connection.recv(65536)):
                            data += part
                        self.received.append(data)
                        self.done.set()
                except OSError:
                    continue
        threading.Thread(target=serve, daemon=True).start()

    def data(self):
        self.done.wait(5)
        self.done.clear()
        return self.received[-1]


class MessageTests(unittest.TestCase):
    def test_a_record_becomes_one_syslog_message_with_json(self):
        text = audit_forward.syslog(record(1, 1766660000.25, username='Zoë\nadmin', level='WARNING')).decode('ascii')
        head, body = text.split(' - {', 1)
        self.assertRegex(head, r'^<108>1 2025-12-25T[0-9:]{8}\.250Z node-a proxypermit - entry_added$')
        self.assertNotIn('\n', text)
        self.assertEqual(json.loads('{' + body)['username'], 'Zoë\nadmin')
        self.assertNotIn('"message"', text)

    def test_unusual_fields_cannot_change_the_header(self):
        text = audit_forward.syslog(record(1, node='a b\n<1>', event='x' * 99, timestamp='yesterday')).decode('ascii')
        self.assertTrue(text.startswith('<110>1 - ab<1> proxypermit - ' + 'x' * 32 + ' - {'))
        self.assertIn('older text', audit_forward.syslog(dict(message='older text')).decode())

    def test_only_complete_settings_are_accepted(self):
        good = dict(host=' logs.example.com ', port=6514, protocol='tls')
        self.assertEqual(audit_forward.clean(good), dict(host='logs.example.com', port=6514, protocol='tls', ca='', newline=False))
        for change in (dict(host=''), dict(host='a b'), dict(host='https://x'), dict(port=0), dict(port='514'), dict(port=True), dict(protocol='http'),
                       dict(newline=1), dict(ca='text'), dict(ca='-----BEGIN PRIVATE KEY-----'), dict(ca=None)):
            with self.subTest(change=change), self.assertRaises(audit_forward.ForwardError):
                audit_forward.clean(dict(good, **change))
        self.assertFalse(audit_forward.clean(dict(good, protocol='udp', newline=True))['newline'])


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def settings(self, port, **changes):
        return dict(dict(host='127.0.0.1', port=port, protocol='tcp', ca='', newline=False), **changes)

    def test_tcp_with_a_length_or_a_new_line(self):
        server, records = Receiver(self), [record(1), record(2, username='é')]
        audit_forward.send(self.settings(server.port), records)
        self.assertEqual(frames(server.data()), [audit_forward.syslog(item) for item in records])
        audit_forward.send(self.settings(server.port, newline=True), records)
        self.assertEqual(server.data().splitlines(), [audit_forward.syslog(item) for item in records])

    def test_udp_sends_one_message_per_packet(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.bind(('127.0.0.1', 0))
            server.settimeout(5)
            audit_forward.send(self.settings(server.getsockname()[1], protocol='udp'), [record(1), record(2)])
            self.assertEqual([server.recv(65536), server.recv(65536)][1].count(b'id-2'), 1)

    def test_tls_checks_the_certificate_and_the_name(self):
        ca = certificate(self.root)
        server = Receiver(self, self.root / 'server.pem')
        audit_forward.send(self.settings(server.port, protocol='tls', host='localhost', ca=ca), [record(1)])
        self.assertEqual(len(frames(server.data())), 1)
        for changes in (dict(host='localhost'), dict(host='127.0.0.1', ca=ca)):
            with self.subTest(changes=changes), self.assertRaisesRegex(audit_forward.ForwardError, 'could not be verified'):
                audit_forward.send(self.settings(server.port, protocol='tls', **changes), [record(2)])
        self.assertNotIn(b'id-2', b''.join(server.received))

    def test_a_server_that_hangs_up_or_is_absent_is_reported(self):
        with self.assertRaisesRegex(audit_forward.ForwardError, 'closed the connection'):
            audit_forward.send(self.settings(Receiver(self, close=True).port), [record(1)])
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        with self.assertRaisesRegex(audit_forward.ForwardError, 'refused the connection|did not answer'):
            audit_forward.send(self.settings(port), [record(1)], timeout=2)
        with self.assertRaisesRegex(audit_forward.ForwardError, 'does not answer'):
            audit_forward.send(self.settings(Receiver(self).port, protocol='tls'), [record(1)], timeout=0.5)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.log = self.root / 'audit.log'
        self.settings = dict(host='logs.example.com', port=6514, protocol='tls', ca='', newline=False, since=1000.0)
        self.sent, self.state, self.broken = [], {}, False

    def add(self, *numbers, path=None):
        with (path or self.log).open('a', encoding='utf-8', newline='\n') as handle:
            for number in numbers:
                handle.write(json.dumps(record(number, 1000 + number)) + '\n')

    def deliver(self):
        def sender(_settings, records):
            if self.broken:
                raise audit_forward.ForwardError('The log server could not be reached.')
            self.sent += [item['id'] for item in records]
        return audit_forward.deliver(self.settings, self.log, self.state, 5000, sender)

    def test_every_record_after_enabling_is_sent_once(self):
        self.add(-5, 1, 2)
        self.assertTrue(self.deliver())
        self.assertTrue(self.deliver())
        self.add(3)
        self.deliver()
        self.assertEqual(self.sent, ['id-1', 'id-2', 'id-3'])

    def test_records_wait_for_a_server_that_returns(self):
        self.add(1)
        self.broken = True
        self.assertFalse(self.deliver())
        self.add(2)
        self.deliver()
        self.assertEqual((self.state['waiting'], self.state['failed'], self.state['error']), (2, 5000, 'The log server could not be reached.'))
        self.broken = False
        self.assertTrue(self.deliver())
        self.assertEqual((self.sent, self.state['waiting'], self.state['error']), (['id-1', 'id-2'], 0, None))

    def test_rotation_between_two_deliveries_loses_nothing(self):
        self.add(1, 2)
        self.deliver()
        self.add(3)
        self.log.replace(self.root / 'audit.log.1')
        self.add(4)
        self.deliver()
        self.assertEqual(self.sent, ['id-1', 'id-2', 'id-3', 'id-4'])
        self.assertNotIn('lost', self.state)

    def test_expired_records_are_reported_only_when_some_were_waiting(self):
        self.add(1)
        self.deliver()
        self.log.unlink()
        self.add(5)
        self.deliver()
        self.assertNotIn('lost', self.state)
        self.broken = True
        self.add(6)
        self.deliver()
        self.log.unlink()
        self.broken = False
        self.add(9)
        self.deliver()
        self.assertEqual(self.state['lost'], 5000)
        self.assertEqual(self.sent, ['id-1', 'id-5', 'id-9'])

    def test_a_long_backlog_goes_in_parts(self):
        self.add(1, 2, 3, 4, 5)
        with patch.object(audit_forward, 'BATCH', 2):
            self.deliver()
            self.assertEqual((self.sent, self.state['waiting']), (['id-1', 'id-2'], 3))
            self.deliver()
            self.deliver()
        self.assertEqual((len(self.sent), self.state['waiting']), (5, 0))


class SettingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        accounts, hashed = self.root / 'accounts.json', generate_password_hash(PASSWORD)
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'monitor')}))
        self.path, self.log, self.number = self.root / 'audit-forward.json', self.root / 'audit.log', 0
        self.server = Receiver(self)

        def audit(text, *_):
            self.number += 1
            with self.log.open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(record(self.number, message=str(text), event=str(text).split('event=')[-1].split()[0])) + '\n')
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=False,
                                       SESSION_STATE_FILE=str(self.root / 'session.json')),
                        patch.dict(os.environ, SESSION_STATE_FILE=str(self.root / 'session.json'), DEPLOYMENT_MODE='standalone', AUDIT_LOG_PATH=str(self.log)),
                        patch('app.web.audit_forward.TEST_INTERVAL', 0), patch.object(manager.audit_logger, 'info', side_effect=audit)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def client(self, name='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def post(self, client, path='', **body):
        with client.session_transaction(base_url=HOME) as session:
            token = session['settings_csrf']
        return client.post('/api/settings/audit-forward' + path, json=body, headers={'X-CSRF-Token': token}, base_url=HOME)

    def values(self, **changes):
        return dict(dict(host='127.0.0.1', port=self.server.port, protocol='tcp', ca='', newline=False), **changes)

    def current(self, client):
        return client.get('/api/settings/audit-forward', base_url=HOME).get_json()

    def save(self, client, settings, **changes):
        return self.post(client, **dict(dict(settings=settings, revision=self.current(client)['revision'], password=PASSWORD), **changes))

    def test_the_server_receives_everything_from_enabling_to_removal(self):
        admin = self.client()
        self.assertIsNone(self.current(admin)['settings'])
        self.assertEqual(self.save(admin, self.values(), password='wrong').status_code, 401)
        self.assertFalse(self.path.exists())
        answer = self.save(admin, self.values())
        self.assertEqual((answer.status_code, answer.get_json()['settings']), (200, self.values()))
        self.assertTrue(delivery.run())
        first = frames(self.server.data())
        self.assertIn(b'audit_forward_changed', first[0])
        self.assertTrue(self.current(admin)['state']['sent'])
        self.assertEqual(self.save(admin, None).status_code, 200)
        self.assertIn(b'audit_forward_changed', frames(self.server.data())[-1])
        self.assertIsNone(delivery.run())
        self.assertEqual([self.path.exists(), (self.root / delivery.STATE).exists()], [False, False])

    def test_an_unreachable_server_does_not_block_the_change(self):
        admin = self.client()
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        self.save(admin, self.values(port=port))
        self.assertFalse(delivery.run())
        self.assertRegex(notify.forwarding(), 'refused the connection|did not answer')
        waiting = self.current(admin)['state']['waiting']
        self.assertGreaterEqual(waiting, 1)
        self.assertEqual(self.save(admin, self.values()).status_code, 200)
        self.assertTrue(delivery.run())
        self.assertGreater(len(frames(self.server.data())), waiting)
        self.assertEqual(notify.forwarding(), '')

    def test_records_from_a_period_without_forwarding_stay_here(self):
        admin = self.client()
        self.save(admin, self.values())
        delivery.run()
        self.server.data()
        self.save(admin, None)
        self.server.data()
        manager.audit_logger.info('event=in_between')
        time.sleep(0.01)
        self.save(admin, self.values())
        delivery.run()
        self.assertNotIn(b'in_between', self.server.data())

    def test_the_test_message_saves_nothing(self):
        admin = self.client()
        self.assertIsNone(self.post(admin, '/test', settings=self.values()).get_json()['error'])
        self.assertIn(b'audit_forward_test', self.server.data())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.post(admin, '/test', settings=self.values(host='')).status_code, 400)

    def test_an_older_form_does_not_overwrite_a_change(self):
        admin = self.client()
        old = self.current(admin)['revision']
        self.save(admin, self.values())
        self.assertEqual(self.save(admin, self.values(newline=True), revision=old).status_code, 409)
        self.assertFalse(self.current(admin)['settings']['newline'])

    def test_other_roles_have_no_access(self):
        monitor = self.client('monitor')
        self.assertEqual(monitor.get('/api/settings/audit-forward', base_url=HOME).status_code, 403)
        self.assertEqual(self.post(monitor, '/test', settings=self.values()).status_code, 403)
        self.assertEqual(self.post(monitor, settings=self.values(), revision='', password=PASSWORD).status_code, 403)


if __name__ == '__main__':
    unittest.main()
