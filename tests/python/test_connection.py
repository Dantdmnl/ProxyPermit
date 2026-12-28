"""Someone who sets up a connection learns whether the name, the port or a firewall is the problem."""
import http.client
import json
from pathlib import Path
import smtplib
import socket
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from app.core import backup_schedule, connection, filter_sources, notifications, oidc, update_check
from scripts.deploy import release_package


class ConnectionTests(unittest.TestCase):
    def test_every_cause_has_its_own_message_also_when_urllib_wraps_it(self):
        for error, message in ((socket.gaierror(-2, 'unknown'), connection.NAME), (TimeoutError(), connection.SILENT),
                               (ConnectionRefusedError(), connection.REFUSED), (PermissionError(1, 'not permitted'), connection.BLOCKED),
                               (http.client.BadStatusLine('220 mail'), connection.UNUSABLE),
                               (OSError(113, 'no route'), 'fallback'), (ValueError(), 'fallback')):
            with self.subTest(error=error):
                self.assertEqual(connection.explain(error, 'fallback'), message)
                self.assertEqual(connection.explain(urllib.error.URLError(error), 'fallback'), message)

    def test_every_cause_is_translated(self):
        dutch = json.loads((Path(notifications.CATALOGS) / 'nl.json').read_text(encoding='utf-8'))
        for _, message in connection.CAUSES:
            self.assertNotEqual(dutch[message], message)

    def test_a_probe_explains_a_silent_program(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen()
            self.assertEqual(connection.probe('127.0.0.1', listener.getsockname()[1], 'fallback'), 'fallback')
        with patch.object(connection.socket, 'create_connection', side_effect=TimeoutError):
            self.assertEqual(connection.probe('192.0.2.1', 22, 'fallback'), connection.SILENT)

    def test_the_mail_form_shows_the_cause(self):
        settings = dict(host='mail.example', port=587, security='starttls', username='', password='', sender='a@example.com', recipients=['b@example.com'])
        item = notifications.message('test', 'test', language='en', node='node', version='1')
        with patch.object(smtplib, 'SMTP', side_effect=TimeoutError), self.assertRaisesRegex(notifications.NotificationError, 'did not answer'):
            notifications.send_email(settings, item)

    def test_a_failed_update_check_can_be_repeated_soon(self):
        saved = dict(checked=1000, error='unreachable')
        self.assertFalse(update_check.due(saved, 1000 + update_check.MANUAL_RETRY - 1, True))
        self.assertTrue(update_check.due(saved, 1000 + update_check.MANUAL_RETRY, True))
        self.assertFalse(update_check.due(dict(saved, error=None), 1000 + update_check.MANUAL_RETRY, True))



class AnswerTests(unittest.TestCase):
    """Real connections to servers that behave badly. Only the check for HTTPS is left out."""
    def serve(self, *parts, pause=0.0):
        listener = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(listener.close)

        def answer():
            try:
                connection_, _ = listener.accept()
                with connection_:
                    connection_.recv(65536)
                    for part in parts:
                        connection_.sendall(part)
                        time.sleep(pause)
                    connection_.shutdown(socket.SHUT_WR)
                    while connection_.recv(65536):
                        pass  # Closing with unread data would reset the connection.
            except OSError:
                pass  # The client had enough of it.
        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        return f'http://127.0.0.1:{listener.getsockname()[1]}/file'

    def receive(self, *parts, limit=100, seconds=5.0, pause=0.0):
        with urllib.request.urlopen(self.serve(*parts, pause=pause), timeout=5) as response:
            return connection.receive(response, limit, seconds)

    def test_an_answer_is_read_up_to_the_limit(self):
        start = b'HTTP/1.1 200 OK\r\n'
        self.assertEqual(self.receive(start + b'Content-Length: 4\r\n\r\n', b'ab', b'cd', pause=0.05), b'abcd')
        self.assertEqual(self.receive(start + b'Transfer-Encoding: chunked\r\n\r\n2\r\nab\r\n2\r\ncd\r\n0\r\n\r\n'), b'abcd')
        self.assertEqual(self.receive(start + b'\r\nabcd'), b'abcd')
        self.assertEqual(self.receive(start + b'\r\nabcd', limit=2), b'abc')

    def test_an_answer_that_ends_too_early_is_not_used(self):
        for answer in (b'Content-Length: 9\r\n\r\nabcd', b'Transfer-Encoding: chunked\r\n\r\n9\r\nabcd'):
            with self.subTest(answer=answer), self.assertRaises(http.client.IncompleteRead):
                self.receive(b'HTTP/1.1 200 OK\r\n' + answer)

    def test_a_server_that_keeps_sending_slowly_is_a_timeout(self):
        started = time.monotonic()
        with self.assertRaises(TimeoutError):
            self.receive(b'HTTP/1.1 200 OK\r\nContent-Length: 90\r\n\r\n', *[b'a'] * 90, seconds=0.2, pause=0.05)
        self.assertLess(time.monotonic() - started, 2)

    def test_every_function_explains_an_answer_that_is_not_http(self):
        def address():
            return self.serve(b'220 mail.example.com ESMTP\r\n')
        item = notifications.message('test', 'test', language='en', node='node', version='1')
        target = dict(username='a', password='b')
        with patch.object(oidc, 'https_address', return_value=True), self.assertRaisesRegex(oidc.CompanyError, 'usable answer'):
            oidc.fetch(address())
        with self.assertRaisesRegex(notifications.NotificationError, 'usable answer'):
            notifications.send_webhook(dict(url=address(), format='slack'), item)
        with self.assertRaisesRegex(backup_schedule.ScheduleError, 'usable answer'):
            backup_schedule._webdav(dict(target, url=address()), Path(__file__))
        with self.assertRaisesRegex(filter_sources.ListError, 'usable answer'):
            filter_sources.download(address(), '1')
        with self.assertRaises(update_check.SourceError):
            update_check.read_json(address(), '1', 5, 100)
        with patch.object(release_package, 'urlsplit') as parts, self.assertRaisesRegex(OSError, 'completely'):
            parts.return_value.scheme = 'https'
            release_package.download(address(), 100, '1')


if __name__ == '__main__':
    unittest.main()
