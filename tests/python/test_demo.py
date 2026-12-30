import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.dev import demo  # noqa: E402


class DemoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / 'console'

    def test_every_file_setting_of_the_console_stays_in_the_demo_folder(self):
        source = '\n'.join(path.read_text(encoding='utf-8') for path in (ROOT / 'app').rglob('*.py'))
        names = set(re.findall(r'''(?:getenv|environ\.get)\(['"]([A-Z_]+_(?:FILE|PATH|LOGFILE|CACHE))['"]''', source))
        # An optional map of addresses, and an older name for SYNC_SECRET_FILE. Without a value they are not used.
        names -= {'CLIENT_IP_MAP_PATH', 'SYNC_SECRET_PATH'}
        values = demo.environment(self.state)
        self.assertEqual(sorted(name for name in names if not values.get(name, '').startswith(str(self.state))), [])
        self.assertEqual((values['ENABLE_AUTH'], values['DEMO_MODE'], values['UPDATE_CHECK']), ('true', 'true', 'false'))

    def test_a_restart_keeps_the_data_and_replaces_the_password(self):
        demo.prepare(self.state, 'first', str.upper)
        rules, accounts = self.state / 'whitelist.txt', self.state / 'accounts.json'
        self.assertFalse(rules.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\r', rules.read_bytes())
        rules.write_text('^kept\\.example$\n', encoding='utf-8')
        saved = json.loads(accounts.read_text(encoding='utf-8'))
        before = saved['admin']
        self.assertEqual((before['password_hash'], before['role']), ('FIRST', 'admin'))
        saved['colleague'] = dict(password_hash='x', revision='1', role='monitor')
        saved['admin']['totp_secret'] = 'lost'
        accounts.write_text(json.dumps(saved), encoding='utf-8')
        demo.prepare(self.state, 'second', str.upper)
        after = json.loads(accounts.read_text(encoding='utf-8'))
        self.assertEqual(rules.read_text(encoding='utf-8'), '^kept\\.example$\n')
        self.assertEqual((after['admin']['password_hash'], after['colleague']), ('SECOND', saved['colleague']))
        self.assertNotIn('totp_secret', after['admin'])
        self.assertNotEqual(after['admin']['revision'], before['revision'])

    def test_it_refuses_a_computer_with_an_installation(self):
        with mock.patch.object(Path, 'exists', return_value=True), mock.patch.object(sys, 'stderr', open(os.devnull, 'w', encoding='utf-8')) as quiet:
            self.addCleanup(quiet.close)
            with self.assertRaises(SystemExit) as stopped:
                demo.main(['--port', '0'])
        self.assertEqual(stopped.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
