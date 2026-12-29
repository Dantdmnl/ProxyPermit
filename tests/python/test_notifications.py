"""Notifications: what is sent when, delivery over real local connections, and the settings API."""
import base64
import hashlib
import hmac
import http.server
import ipaddress
import json
import os
import socketserver
import ssl
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.core import notifications as core
from app.runtime import notify
from app.web import manager as main

EMAIL = dict(host='smtp.example.com', port=587, security='starttls', username='', password='', sender='proxy@example.com', recipients=['it@example.com'])
HOOK = dict(url='https://hooks.example.com/secret-path', format='json')
SETTINGS = dict(language='en', topics=list(core.TOPICS), email=EMAIL, webhook=HOOK)


class Mail(socketserver.StreamRequestHandler):
    """Just enough SMTP to receive one message."""
    def handle(self):
        self.wfile.write(b'220 test\r\n')
        self.accept()

    def accept(self):
        while line := self.rfile.readline():
            word = line[:4].upper()
            if word == b'DATA':
                self.wfile.write(b'354 go\r\n')
                text = b''
                while (part := self.rfile.readline()) != b'.\r\n':
                    text += part
                self.server.received.append(text.decode())
            elif word == b'RCPT' and (b'refused@' in line or b'later@' in line):
                self.wfile.write(b'550 no\r\n' if b'refused@' in line else b'451 later\r\n')
                continue
            elif word == b'QUIT':
                self.wfile.write(b'221 bye\r\n')
                return
            self.wfile.write(b'250 ok\r\n')


class SecureMail(Mail):
    """A mail server that wants encryption and a sign-in before it accepts a message."""
    def encrypt(self):
        self.request = self.server.context.wrap_socket(self.request, server_side=True)
        self.setup()

    def handle(self):
        encrypted = self.server.implicit
        if encrypted:
            self.encrypt()
        self.wfile.write(b'220 test\r\n')
        while line := self.rfile.readline():
            word = line.split()[0].upper()
            if word == b'EHLO':
                self.wfile.write(b'250-test\r\n250 ' + (b'AUTH PLAIN' if encrypted else b'STARTTLS') + b'\r\n')
            elif word == b'STARTTLS':
                self.wfile.write(b'220 go\r\n')
                self.encrypt()
                encrypted = True
            elif word == b'AUTH' and encrypted:
                if base64.b64decode(line.split()[2]) != b'\0mailer\0hunter2':
                    self.wfile.write(b'535 no\r\n')
                    continue
                self.wfile.write(b'235 ok\r\n')
                self.accept()
                return
            elif word == b'QUIT':
                self.wfile.write(b'221 bye\r\n')
                return
            else:
                self.wfile.write(b'530 sign in first\r\n')


class Hook(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.received.append((self.path, dict(self.headers), self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(dict(moved=302, broken=500).get(self.path.strip('/'), 200))
        self.send_header('Location', '/elsewhere')
        self.end_headers()

    def log_message(self, *_arguments):
        pass


class MailServer(socketserver.ThreadingTCPServer):
    received: list[str] = []
    implicit = False
    context: ssl.SSLContext

    def handle_error(self, request, client_address):
        pass  # A client that refuses the certificate ends the handshake.


class HookServer(http.server.ThreadingHTTPServer):
    received: list[tuple] = []


class DeliveryTests(unittest.TestCase):
    def serve(self, server):
        server.received = []
        thread = threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.02), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def item(self, **changes):
        return core.message('proxy', 'problem', **{**dict(language='en', node='proxy-01', version='1.4.4'), **changes})

    def test_mail_arrives_and_refusals_are_reported(self):
        server = self.serve(MailServer(('127.0.0.1', 0), Mail))
        settings = {**EMAIL, 'host': '127.0.0.1', 'port': server.server_address[1], 'security': 'none'}
        core.send_email(settings, self.item())
        self.assertIn('Subject: [ProxyPermit proxy-01] Tinyproxy does not respond', server.received[0])
        self.assertIn('Auto-Submitted: auto-generated', server.received[0])
        with self.assertRaisesRegex(core.NotificationError, 'refused the sender or the recipients'):
            core.send_email({**settings, 'recipients': ['refused@example.com']}, self.item())
        with self.assertRaisesRegex(core.NotificationError, 'does not support this encryption'):
            core.send_email({**settings, 'security': 'starttls'}, self.item())
        self.assertEqual(len(server.received), 1)

    def test_a_partly_refused_mail_names_only_the_addresses_worth_another_attempt(self):
        server = self.serve(MailServer(('127.0.0.1', 0), Mail))
        settings = {**EMAIL, 'host': '127.0.0.1', 'port': server.server_address[1], 'security': 'none',
                    'recipients': ['admin@example.com', 'refused@example.com', 'later@example.com']}
        with self.assertRaisesRegex(core.PartlyDelivered, 'some of the recipients') as caught:
            core.send_email(settings, self.item())
        self.assertEqual((caught.exception.recipients, len(server.received)), (['later@example.com'], 1))

    def certificate(self):
        """A certificate for 127.0.0.1 that signs itself, and the file a client needs to trust it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name, 'mail.pem')
        key, now = ec.generate_private_key(ec.SECP256R1()), datetime.now(timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'mail test')])
        built = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                 .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(hours=1))
                 .not_valid_after(now + timedelta(hours=1))
                 .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), critical=False)
                 .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                 .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                 .sign(key, hashes.SHA256()))
        path.write_bytes(built.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        return context, path

    def test_encrypted_mail_needs_a_trusted_certificate_and_a_correct_sign_in(self):
        context, path = self.certificate()
        for security in ('starttls', 'tls'):
            with self.subTest(security):
                server = MailServer(('127.0.0.1', 0), SecureMail)
                server.context, server.implicit = context, security == 'tls'
                self.serve(server)
                settings = {**EMAIL, 'host': '127.0.0.1', 'port': server.server_address[1], 'security': security,
                            'username': 'mailer', 'password': 'hunter2'}
                with self.assertRaisesRegex(core.NotificationError, 'certificate of the mail server could not be verified'):
                    core.send_email(settings, self.item())
                trusting = ssl.create_default_context(cafile=str(path))
                with patch.object(core.ssl, 'create_default_context', return_value=trusting):
                    with self.assertRaisesRegex(core.NotificationError, 'refused the user name or password'):
                        core.send_email({**settings, 'password': 'wrong'}, self.item())
                    self.assertEqual(server.received, [])
                    core.send_email(settings, self.item())
                self.assertIn('Tinyproxy does not respond', server.received[0])

    def test_webhook_is_signed_and_redirects_are_not_followed(self):
        server = self.serve(HookServer(('127.0.0.1', 0), Hook))
        base = f'http://127.0.0.1:{server.server_address[1]}/'
        core.send_webhook(dict(url=base, format='json', key='k'), self.item())
        _path, headers, body = server.received[0]
        headers = {key.lower(): value for key, value in headers.items()}
        signed = headers['x-proxypermit-timestamp'].encode() + b'.' + body
        self.assertEqual(headers['x-proxypermit-signature'], 'sha256=' + hmac.new(b'k', signed, hashlib.sha256).hexdigest())
        self.assertEqual(json.loads(body)['event'], 'proxy')
        for path, status in (('moved', 302), ('broken', 500)):
            with self.assertRaisesRegex(core.NotificationError, f'status {status}'):
                core.send_webhook(dict(url=base + path, format='slack', key='k'), self.item())
        self.assertEqual([entry[0] for entry in server.received], ['/', '/moved', '/broken'])
        server.shutdown()
        server.server_close()
        with self.assertRaisesRegex(core.NotificationError, 'refused the connection|did not answer'):
            core.send_webhook(dict(url=base, format='slack', key='k'), self.item())

    def test_each_service_gets_its_own_format(self):
        item = self.item(node='<!channel>')
        self.assertIn('&lt;!channel&gt;', core.payload('slack', item)['text'])
        self.assertEqual(core.payload('discord', item)['allowed_mentions'], dict(parse=[]))
        self.assertEqual(core.payload('teams', item)['attachments'][0]['content']['type'], 'AdaptiveCard')

    def test_every_text_is_translated(self):
        words = core.translations('nl')
        for key, (_topic, _after, _days, start, over, advice) in core.CONDITIONS.items():
            for text in filter(None, (start, over, advice)):
                self.assertNotEqual(words.get(text, text), text, key)
        item = self.item(language='nl', detail=['Management HTTPS: valid until {0}.', '2027-01-01'])
        self.assertIn('2027-01-01', item['text'])
        self.assertNotIn('valid until', item['text'])


class ConditionTests(unittest.TestCase):
    def setUp(self):
        self.state, self.now = {}, 1_800_000_000

    def check(self, minutes=1, topics=core.TOPICS, **observed):
        self.now += minutes * 60
        return [(key, state) for key, state, _detail in core.evaluate(self.state, observed, topics, self.now)]

    def test_a_problem_is_reported_once_and_its_end_once(self):
        self.assertEqual(self.check(proxy='down'), [])
        self.assertEqual(self.check(proxy='down'), [('proxy', 'problem')])
        self.assertEqual(self.check(proxy='down'), [])
        self.assertEqual(self.check(proxy=''), [])
        self.assertEqual(self.check(proxy='down'), [])
        self.assertEqual(self.check(proxy=''), [])
        self.assertEqual(self.check(proxy=''), [('proxy', 'resolved')])
        self.assertEqual(self.check(proxy=''), [])

    def test_short_failures_and_unknown_results_say_nothing(self):
        for value in ('down', '', 'down', None, '', None):
            self.assertEqual(self.check(proxy=value), [])
        self.assertEqual(self.state['conditions'], {})

    def test_reminders_and_new_details(self):
        self.check(proxy='down'), self.check(proxy='down', signins=['x', 'a'], update='1.5')
        self.assertEqual(self.check(23 * 60, proxy='down', signins=['x', 'a'], update='1.5'), [])
        self.assertEqual(self.check(61, proxy='down', signins=['x', 'b'], update='1.6'),
                         [('proxy', 'reminder'), ('signins', 'problem'), ('update', 'problem')])
        self.assertEqual(self.check(proxy='down', signins=['x', 'c'], update='1.6'), [])
        self.assertEqual(self.check(proxy='down', signins='', update=''), [])

    def test_a_topic_that_is_switched_off_is_forgotten(self):
        self.check(proxy='down'), self.check(proxy='down')
        self.assertEqual(self.check(topics=['ha'], proxy='down'), [])
        self.assertEqual(self.state['conditions'], {})


class RunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        patcher = patch.dict(os.environ, SESSION_STATE_FILE=str(self.folder / 'session.json'), AUDIT_LOG_PATH=str(self.folder / 'audit.log'))
        patcher.start()
        self.addCleanup(patcher.stop)
        core.write(self.folder / notify.SETTINGS, SETTINGS)
        self.sent, self.failing, self.now = [], set(), 1_800_000_000

    def run_once(self, minutes=1, **observed):
        self.now += minutes * 60

        def sender(channel):
            def send(_settings, item):
                if channel in self.failing:
                    raise core.NotificationError('The webhook could not be reached.')
                self.sent.append((channel, item['event'], item['state']))
            return send
        notify.run(self.now, observed, {channel: sender(channel) for channel in core.CHANNELS})
        return json.loads((self.folder / notify.STATE).read_text())

    def test_a_failed_channel_is_retried_in_order_without_repeating_the_other(self):
        self.failing = {'webhook'}
        self.run_once(proxy='down'), self.run_once(proxy='down')
        self.assertEqual(self.sent, [('email', 'proxy', 'problem')])
        state = self.run_once(proxy='')
        state = self.run_once(proxy='')
        self.assertEqual([entry['item']['state'] for entry in state['outbox']], ['problem', 'resolved'])
        self.assertIn('reached', state['delivery']['webhook']['error'])
        self.failing = set()
        state = self.run_once(30, proxy='')
        self.assertEqual(self.sent[-2:], [('webhook', 'proxy', 'problem'), ('webhook', 'proxy', 'resolved')])
        self.assertEqual((state['outbox'], state['delivery']['webhook']['error']), ([], None))

    def test_a_refused_address_does_not_repeat_or_delay_the_mail_of_the_others(self):
        sent, refused = [], {'gone': 550, 'later': 451}

        def email(settings, item):
            sent.append((item['title'], settings['recipients']))
            left = {name: refused[name] for name in settings['recipients'] if name in refused}
            if len(left) == len(settings['recipients']):
                raise core.NotificationError('refused')
            if left:
                raise core.PartlyDelivered([name for name, code in left.items() if code < 500])
        settings = {**core.DEFAULT, 'email': dict(recipients=['a', 'gone', 'later'])}
        state = {}
        core.queue(state, [dict(title='one')], ['email'], 0)
        core.deliver(state, settings, 0, dict(email=email))
        core.queue(state, [dict(title='two')], ['email'], 1)
        core.deliver(state, settings, 1, dict(email=email))
        self.assertEqual(sent, [('one', ['a', 'gone', 'later']), ('two', ['a', 'gone', 'later'])])
        core.deliver(state, settings, 100, dict(email=email))
        self.assertEqual(sent[2:], [('one', ['later']), ('two', ['later'])])
        del refused['later']
        core.deliver(state, settings, 1000, dict(email=email))
        self.assertEqual((sent[4:], state['outbox']), ([('one', ['later']), ('two', ['later'])], []))
        refused['later'] = 550
        core.queue(state, [dict(title='three')], ['email'], 2000)
        core.deliver(state, settings, 2000, dict(email=email))
        self.assertEqual(state['outbox'], [])

    def test_an_interruption_does_not_send_a_message_again(self):
        saved, sent, state = [], [], {}
        core.queue(state, [dict(title='one'), dict(title='two')], ['email', 'webhook'], 0)

        def webhook(_settings, _item):
            raise KeyboardInterrupt  # systemd ends the service with this signal.
        senders = dict(email=lambda _settings, item: sent.append(item['title']), webhook=webhook)
        settings = {**core.DEFAULT, 'email': dict(recipients=['a']), 'webhook': dict(url='-')}
        with self.assertRaises(KeyboardInterrupt):
            core.deliver(state, settings, 0, senders, save=lambda: saved.append(json.dumps(state)))
        self.assertEqual([(entry['channel'], entry['item']['title']) for entry in json.loads(saved[-1])['outbox']],
                         [('webhook', 'one'), ('email', 'two'), ('webhook', 'two')])

    def test_old_messages_and_removed_channels_are_dropped(self):
        self.failing = {'webhook', 'email'}
        self.run_once(proxy='down'), self.run_once(proxy='down')
        core.write(self.folder / notify.SETTINGS, {**SETTINGS, 'webhook': None})
        self.assertEqual([entry['channel'] for entry in self.run_once(proxy='down')['outbox']], ['email'])
        self.assertEqual(self.run_once(25 * 60, proxy=None)['outbox'], [])

    def test_a_damaged_state_starts_again(self):
        (self.folder / notify.STATE).write_text('{broken')
        with patch.object(notify.logger, 'warning') as warned:
            self.run_once(proxy='down')
        warned.assert_called_once()
        self.run_once(proxy='down')
        self.assertEqual(len(self.sent), 2)

    def test_nothing_runs_without_a_channel(self):
        core.write(self.folder / notify.SETTINGS, {**SETTINGS, 'webhook': None, 'email': None})
        with patch.object(notify, 'observe', side_effect=AssertionError):
            notify.run()

    def test_lockouts_never_repeat_a_typed_password(self):
        accounts = self.folder / 'accounts.json'
        accounts.write_text('{"alice": {}}')
        def record(user, age):
            stamp = datetime.fromtimestamp(self.now - age, timezone.utc).isoformat().replace('+00:00', 'Z')
            with (self.folder / 'audit.log').open('a') as handle:
                handle.write(json.dumps(dict(timestamp=stamp, event='login_blocked', username=user, ip='192.0.2.1')) + '\n')
        with patch.dict(os.environ, AUTH_ACCOUNTS_FILE=str(accounts)):
            self.assertEqual(notify.signins(self.now), '')
            record('alice', 3600)
            self.assertEqual(notify.signins(self.now), '')
            record('alice', 60)
            self.assertEqual(notify.signins(self.now)[1:], ['alice', '192.0.2.1'])
            record('hunter2', 30)
            self.assertNotIn('hunter2', json.dumps(notify.signins(self.now)))

    def test_shared_policy_is_checked_only_on_a_paired_node(self):
        with patch.dict(os.environ, PROXYPERMIT_HA_NODE='b'):
            self.assertEqual(notify.sync(self.now), '')
            (self.folder / 'ha-peer.json').write_text('{"key": "x"}')
            self.assertTrue(notify.sync(self.now))
            status = self.folder / 'ha-replication-status.json'
            status.write_text(json.dumps(dict(state='synchronized', checked=self.now - 10)))
            self.assertEqual(notify.sync(self.now), '')
            status.write_text(json.dumps(dict(state='pending', checked=self.now - 10)))
            self.assertTrue(notify.sync(self.now))

    def test_cluster_states(self):
        good = dict.fromkeys(('quorate', 'witnessConnected', 'fencingConfigured', 'fencingReady', 'policySafe'), True)
        for status, protection, standby in ((dict(state='not-configured'), False, False), (dict(state='unknown'), True, None),
                                            (dict(state='protected', standby='available', **good), False, False),
                                            (dict(state='degraded', standby='offline', **good), False, True),
                                            (dict(state='degraded', ownerLost=True, **good), True, None),
                                            (dict(state='degraded', **{**good, 'witnessConnected': False}), True, None)):
            with self.subTest(status=status), patch.object(notify.cluster, 'read_status', return_value=status):
                self.assertEqual(bool(notify.protection()), protection)
                result = notify.standby()
                self.assertEqual(None if result is None else bool(result), standby)

    def test_a_crash_is_reported_and_a_rule_change_is_not(self):
        for restarts, age, reported in (('0', 5, False), ('1', 5, True), ('3', 600, True), ('1', 3600, False)):
            answer = f'NRestarts={restarts}\nActiveEnterTimestampMonotonic={int((time.monotonic() - age) * 1e6)}\n'
            with self.subTest(restarts=restarts, age=age), patch.object(notify.subprocess, 'run', return_value=Mock(stdout=answer)):
                self.assertEqual(notify.crash()[1:], [restarts] if reported else '')

    def test_one_failing_check_does_not_stop_the_others(self):
        with patch.object(notify, 'proxy', side_effect=OSError), patch.object(notify, 'console', return_value=''), patch.object(notify, 'crash', return_value=''), \
                patch.object(notify, 'disk', return_value=''), patch.object(notify, 'filter_lists', return_value=''), \
                patch.object(notify, 'backup_failure', return_value=''), patch.object(notify.logger, 'warning') as warned:
            self.assertEqual(notify.observe(self.now, ['service']), dict(proxy=None, crash='', console='', disk='', lists='', rules='', backup=''))
            warned.assert_called_once()


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder, self.events = Path(temporary.name), []
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'SESSION_STATE_FILE', str(self.folder / 'session.json')),
                        patch.object(main.audit_logger, 'info', side_effect=lambda text, *a, **k: self.events.append(text))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'
        with self.client.session_transaction() as session:
            session['settings_csrf'] = 'token'

    def save(self, status=200, **changes):
        revision = self.client.get('/api/settings/notifications').json['revision']
        response = self.client.post('/api/settings/notifications', json={**SETTINGS, 'revision': revision, **changes}, headers={'X-CSRF-Token': 'token'})
        self.assertEqual(response.status_code, status, response.data)
        return response

    def stored(self):
        return json.loads((self.folder / 'notifications.json').read_text())

    def test_secrets_are_kept_but_never_returned(self):
        login = {**EMAIL, 'username': 'mailer', 'password': 'hunter2'}
        self.save(email=login)
        key = self.stored()['webhook']['key']
        shown = self.client.get('/api/settings/notifications').get_data(as_text=True)
        for secret in ('hunter2', 'secret-path', key):
            self.assertNotIn(secret, shown + ''.join(self.events))
        self.save(email={**login, 'password': '', 'recipients': ['new@example.com']}, webhook=dict(url='', format='slack'))
        stored = self.stored()
        self.assertEqual((stored['email']['password'], stored['webhook']), ('hunter2', dict(HOOK, format='slack', key=key)))
        # A saved password never goes to another server.
        error = self.save(400, email={**login, 'password': '', 'host': 'attacker.example'}).json['error']
        self.assertIn('Enter the password', error)
        self.assertEqual(self.stored(), stored)

    def test_invalid_settings_are_refused(self):
        for email in (dict(host='mail server'), dict(port='587'), dict(port=0), dict(security='maybe'), dict(sender='x'), dict(recipients=[]),
                      dict(recipients=['a@example.com\nBcc: b@example.com']), dict(recipients=['a@example.com'] * 11), dict(username='u'),
                      dict(username='u', password='p', security='none')):
            with self.subTest(email=email):
                self.save(400, email={**EMAIL, **email})
        for url in ('http://hooks.example.com/', 'https://user:pw@hooks.example.com/', 'file:///etc/passwd', 'https://', '', 'https://a b/'):
            with self.subTest(url=url):
                self.save(400, webhook=dict(HOOK, url=url))
        self.save(400, topics=['everything'])
        self.save(409, revision='old')
        self.assertFalse((self.folder / 'notifications.json').exists())
        self.assertEqual(self.client.post('/api/settings/notifications', json=SETTINGS).status_code, 403)

    def test_test_message_reports_each_channel(self):
        def test():
            return self.client.post('/api/settings/notifications/test', json={}, headers={'X-CSRF-Token': 'token'})
        self.assertEqual(test().status_code, 409)
        self.save()
        with patch.object(time, 'monotonic', return_value=time.monotonic() + 60), patch.dict(core.SENDERS, email=lambda *_: None, webhook=self.refuse):
            self.assertEqual(test().json['results'], dict(email=None, webhook='The webhook answered with status 404.'))
            self.assertEqual(test().status_code, 429)

    @staticmethod
    def refuse(*_arguments):
        raise core.NotificationError('The webhook answered with status 404.')

    def test_problems_and_delivery_are_shown(self):
        self.save()
        (self.folder / 'notification-state.json').write_text(json.dumps(dict(
            conditions=dict(proxy=dict(since=1, told=1), disk=dict(since=None)), checked=5, outbox=[{}], delivery=dict(email=dict(time=4, error=None)))))
        data = self.client.get('/api/settings/notifications').json
        self.assertEqual((data['problems'], data['waiting'], data['checked'], list(data['delivery'])), (['Tinyproxy does not respond'], 1, 5, ['email']))


if __name__ == '__main__':
    unittest.main()
