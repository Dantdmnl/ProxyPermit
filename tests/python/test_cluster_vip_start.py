from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.deploy import cluster_vip_start as start, install

TOPOLOGY = dict(node='b', interface='ens18', vrid=51, local='192.0.2.12', peer='192.0.2.11', vip='192.0.2.10/24')


class ProtectedVipStartTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.standard = install.keepalived_text(TOPOLOGY)
        paths = dict(SOURCE_CONFIG=self.root / 'keepalived.conf', CONFIG=self.root / 'protected.conf',
                     DROP_IN=self.root / 'unit.d/start.conf')
        patcher = patch.multiple(start, **paths)
        patcher.start()
        self.addCleanup(patcher.stop)
        start.SOURCE_CONFIG.write_text(self.standard, encoding='utf-8', newline='')
        start.DROP_IN.parent.mkdir()
        self.checks = []

    def check(self, *command):
        self.assertFalse(start.DROP_IN.exists(), 'the unit must not refer to an untested configuration')
        self.checks.append(command)

    def test_only_version_and_interval_differ_from_the_generated_configuration(self):
        result = start.protected_text(self.standard)
        self.assertEqual(result.replace(start.MARKER, '').replace('    version 3\n', '')
                         .replace('advert_int 0.2', 'advert_int 1'), self.standard)
        self.assertIn('    version 3\n', result)
        with self.assertRaises(ValueError):
            start.protected_text(self.standard.replace('advert_int 1', 'advert_int 2'))

    def test_upgrade_adds_both_files_once_and_a_failed_upgrade_removes_them(self):
        transaction = install.Transaction(self.root / 'backup')
        self.assertTrue(start.upgrade(transaction, self.standard, self.check))
        self.assertEqual(self.checks, [('/usr/sbin/keepalived', '--config-test', '-f', str(start.CONFIG))])
        self.assertEqual(start.DROP_IN.read_text(encoding='utf-8'), start.UNIT)
        self.assertEqual(start.SOURCE_CONFIG.read_text(encoding='utf-8'), self.standard)
        self.assertFalse(start.upgrade(transaction, self.standard, self.check))
        transaction.restore()
        self.assertFalse(start.CONFIG.exists() or start.DROP_IN.exists())

    def test_upgrade_keeps_administrator_files(self):
        transaction = install.Transaction(self.root / 'backup')
        start.SOURCE_CONFIG.write_text(self.standard + '# local\n', encoding='utf-8')
        self.assertFalse(start.upgrade(transaction, self.standard, self.check))
        start.SOURCE_CONFIG.write_text(self.standard, encoding='utf-8', newline='')
        start.DROP_IN.write_text('[Service]\n', encoding='utf-8')
        self.assertFalse(start.upgrade(transaction, self.standard, self.check))
        self.assertFalse(start.CONFIG.exists())
        self.assertEqual(transaction.entries, [])
        with self.assertRaisesRegex(ValueError, 'preserve it for review'):
            start.review(self.standard)


if __name__ == '__main__':
    unittest.main()
