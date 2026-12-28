"""Someone who sets up a connection learns whether the name, the port or a firewall is the problem."""
import json
from pathlib import Path
import smtplib
import socket
import unittest
from unittest.mock import patch
import urllib.error

from app.core import connection, notifications, update_check


class ConnectionTests(unittest.TestCase):
    def test_every_cause_has_its_own_message_also_when_urllib_wraps_it(self):
        for error, message in ((socket.gaierror(-2, 'unknown'), connection.NAME), (TimeoutError(), connection.SILENT),
                               (ConnectionRefusedError(), connection.REFUSED), (PermissionError(1, 'not permitted'), connection.BLOCKED),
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


if __name__ == '__main__':
    unittest.main()
