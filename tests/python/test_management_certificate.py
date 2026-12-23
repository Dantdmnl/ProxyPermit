"""Replacing an administrator-provided certificate keeps a working console at every step."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core import management_https, management_tls as public_tls
from app.core.tinyproxy import ConfigError
from scripts.deploy import management_certificate as replacement
from scripts.deploy import management_tls as tls


@unittest.skipUnless(os.name == 'posix' and getattr(os, 'geteuid', lambda: -1)() == 0, 'Root-owned certificate fixtures')
class ManagementCertificateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.folder = self.root / 'management-tls'
        self.folder.mkdir(mode=0o750)
        self.env = self.root / '.env'
        self.commands, self.events = [], []
        original = tls.run

        def command(*args, **kwargs):
            if args[0] == 'systemctl':
                self.commands.append(args[1:])
                return None
            return original(*args, **kwargs)
        for item in (patch.object(tls, 'FOLDER', self.folder), patch.object(tls, 'ENVIRONMENT', self.env),
                     patch.object(tls, 'SERVICE_UNIT', self.root / 'missing.service'), patch.object(public_tls, 'FOLDER', self.folder),
                     # The shared temporary directory is writable by others; its own test covers this rule.
                     patch.object(tls.deploy, 'require_trusted_path'), patch.object(tls, 'run', side_effect=command),
                     patch.object(tls, 'audit', side_effect=lambda event, *_: self.events.append(event))):
            item.start()
            self.addCleanup(item.stop)
        cert, key = self.issue('first', 'console.example.test', 'IP:192.0.2.10')
        target = self.folder / 'custom'
        tls.directory(target)
        tls.custom_certificate(cert, key, target, 0)
        self.env.write_text(f'SECRET=isolated\nMANAGER_SCHEME=https\nGUNICORN_USE_TLS=true\nGUNICORN_BIND=127.0.0.1:8444\n'
                            f'MANAGER_CERT={target}/cert.pem\nMANAGER_KEY={target}/key.pem\n')
        self.env.chmod(0o640)

    def issue(self, name, *names, days=90):
        cert, key = self.root / f'{name}.pem', self.root / f'{name}-key.pem'
        sans = ','.join(item if ':' in item else 'DNS:' + item for item in names)
        tls.run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-days', str(days),
                '-subj', '/CN=example', '-addext', 'subjectAltName=' + sans, '-keyout', str(key), '-out', str(cert))
        key.chmod(0o600)
        return cert, key

    def values(self):
        return tls.deploy.manager_values(self.env, self.root / 'missing.service')

    def install(self, cert, key, answers=True, **options):
        values = self.values()
        cert, key, offered, unchanged = replacement.review(cert, key, values, **options)
        self.assertFalse(unchanged)
        with patch.object(replacement, 'wait', return_value=answers):
            return replacement.replace(cert, key, offered, values, self.root, 0)

    def test_renewal_through_a_link_switches_both_files_and_shows_the_expiry(self):
        cert, key = self.issue('second', 'console.example.test', 'IP:192.0.2.10', 'extra.example.test')
        live = self.root / 'live'
        live.mkdir()
        (live / 'fullchain.pem').symlink_to(cert)
        (live / 'privkey.pem').symlink_to(key)
        target = self.install(live / 'fullchain.pem', live / 'privkey.pem')
        values = self.values()
        self.assertEqual((values['MANAGER_CERT'], values['MANAGER_KEY']), (f'{target}/cert.pem', f'{target}/key.pem'))
        self.assertIn('SECRET=isolated\n', self.env.read_text())
        self.assertEqual((target / 'key.pem').stat().st_mode & 0o777, 0o640)
        self.assertEqual({item.name for item in target.iterdir()}, replacement.CONTENTS)
        self.assertEqual(self.events, ['management_tls_requested', 'management_tls_renewed'])
        self.assertIn(('restart', tls.UNIT), self.commands)
        info = json.loads((target / 'info.json').read_text())
        for moment, state in ((info['starts'], 'valid'), (info['expires'] - 20 * 86400, 'valid'),
                              (info['expires'] - 10 * 86400, 'due'), (info['expires'], 'expired')):
            self.assertEqual(public_tls.status(values, now=moment)['state'], state)
        # The same certificate again changes nothing.
        self.assertTrue(replacement.review(cert, key, values)[3])

    def test_failed_readiness_restores_the_previous_certificate(self):
        before = self.env.read_text()
        cert, key = self.issue('second', 'console.example.test', 'IP:192.0.2.10')
        with self.assertRaisesRegex(ConfigError, 'previous certificate is active again'):
            self.install(cert, key, answers=False)
        self.assertEqual(self.env.read_text(), before)
        self.assertEqual([item.name for item in self.folder.iterdir()], ['custom'])
        self.assertEqual(self.commands.count(('restart', tls.UNIT)), 2)
        self.assertEqual(self.events[-1], 'management_tls_recovered')

    def test_wrong_certificates_are_refused_before_anything_changes(self):
        before = self.env.read_text()
        other = self.issue('other', 'mail.example.test')
        with self.assertRaisesRegex(ConfigError, 'does not cover: dns:console.example.test, ip address:192.0.2.10'):
            replacement.review(*other, self.values())
        cert, _ = self.issue('second', 'console.example.test', 'IP:192.0.2.10')
        with self.assertRaisesRegex(ConfigError, 'matching private key'):
            self.install(cert, other[1])
        other[1].chmod(0o644)
        with self.assertRaisesRegex(ConfigError, 'protected root-owned'):
            replacement.review(*other, self.values(), allow_name_change=True)
        (self.folder / 'profile.json').write_text('{}')
        with self.assertRaisesRegex(ConfigError, 'local CA'):
            replacement.review(*other, self.values())
        self.assertEqual(self.env.read_text(), before)
        self.assertEqual(self.commands, [('is-active', '--quiet', tls.UNIT)] if self.commands else [])
        self.assertEqual([item.name for item in self.folder.glob('custom-*')], [])

    def test_only_the_active_and_previous_generation_are_kept(self):
        unknown = self.folder / ('custom-' + 'e' * 32)
        unknown.mkdir()
        (unknown / 'notes.txt').write_text('Administrator file')
        targets = [self.install(*self.issue(f'renewal{number}', 'console.example.test', 'IP:192.0.2.10')) for number in range(3)]
        self.assertEqual([target.exists() for target in targets], [False, True, True])
        self.assertTrue((unknown / 'notes.txt').exists())
        self.assertTrue((self.folder / 'custom').exists())

    def test_application_rollback_keeps_the_replaced_certificate(self):
        upgrade = [{'path': str(self.env), 'existed': True}]
        self.assertIsNone(tls.rollback_values(upgrade))
        target = self.install(*self.issue('second', 'console.example.test', 'IP:192.0.2.10'))
        self.assertEqual(tls.rollback_values(upgrade), dict(MANAGER_CERT=f'{target}/cert.pem', MANAGER_KEY=f'{target}/key.pem'))
        self.assertIsNone(tls.rollback_values([{'path': str(self.env), 'existed': False}]))

    def test_console_does_not_offer_its_own_renewal_for_this_certificate(self):
        def root_text(path, *_):
            return Path(path).read_text(encoding='utf-8')
        with patch.object(management_https, 'ENVIRONMENT', self.env), patch.object(management_https, 'root_text', side_effect=root_text), \
                patch.object(management_https, 'approved_names', return_value=[]):
            state = management_https.snapshot()
        self.assertEqual((state['managed'], state['canRenew'], state['canEnable']), (False, False, False))
        (self.folder / 'custom/info.json').unlink()
        self.assertIsNone(public_tls.status(self.values()))


if __name__ == '__main__':
    unittest.main()
