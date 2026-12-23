import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ('app', 'scripts', 'legacy', 'deploy')
# Written by the installer or HA setup, or meant for tests; an administrator does not set these.
INTERNAL = {'HA_CLIENT_CIDR', 'HA_POLICY_TLS_PIN', 'HA_VIP_PREFIX', 'HA_VRID', 'PROXYPERMIT_ACCESS_SAFETY_FILE',
            'PROXYPERMIT_HA_INTERFACE', 'PROXYPERMIT_HA_NODE', 'PROXYPERMIT_MANAGED_HA', 'PROXYPERMIT_MANAGED_LOGGING',
            'SESSION_COOKIE_NAME', 'UPDATE_CHECK_CACHE',
            # Older names that still work.
            'GUNICORN_BIND', 'GUNICORN_WORKERS', 'MAX_WHITELIST_SIZE', 'SYNC_SECRET_PATH',
            # Set by the shell, a web server or Pacemaker.
            'OCF_EXIT_REASON_PREFIX', 'PATH_INFO', 'REQUEST_METHOD', 'SSH_CONNECTION', 'SUDO_UID', 'TERM'}


class EnvironmentExampleTests(unittest.TestCase):
    def setUp(self):
        self.lines = (ROOT / '.env.example').read_text(encoding='utf-8').splitlines()
        self.names = [match[1] for line in self.lines if (match := re.match(r'#?([A-Z][A-Z0-9_]+)=', line))]
        files = [path for folder in SOURCES for path in (ROOT / folder).rglob('*') if path.suffix in ('.py', '.sh')]
        self.code = '\n'.join(path.read_text(encoding='utf-8') for path in files)

    def test_every_setting_is_listed_once_and_used(self):
        self.assertEqual(len(self.names), len(set(self.names)))
        used = set(re.findall(r'\b[A-Z][A-Z0-9_]+\b', self.code))
        self.assertEqual([name for name in self.names if name not in used], [])

    def test_every_setting_the_application_reads_is_listed(self):
        read = set()
        for path in (ROOT / 'app').rglob('*.py'):
            read |= set(re.findall(r'''(?:getenv|environ\.get|env\.get|bounded_setting)\(['"]([A-Z][A-Z0-9_]+)['"]''',
                                   path.read_text(encoding='utf-8')))
        self.assertEqual(sorted(read - set(self.names) - INTERNAL), [])

    def test_only_required_values_are_active_and_no_secret_is_included(self):
        active = [line for line in self.lines if line and not line.startswith('#')]
        self.assertEqual(active, ['FLASK_SECRET_KEY=', 'AUTH_ACCOUNTS_FILE=/var/lib/proxypermit/accounts.json'])


if __name__ == '__main__':
    unittest.main()
