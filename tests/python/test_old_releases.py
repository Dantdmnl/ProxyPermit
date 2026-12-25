"""Cleanup of old application copies after an upgrade."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.deploy import install as installer, old_releases


def stamp(number):
    return f'202612{number:02d}T120000000000Z'


@unittest.skipIf(os.name == 'nt', 'The installer manages Linux symlinks.')
class OldReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.base, self.processes = self.root / 'proxypermit', self.root / 'proc'
        (self.base / 'releases').mkdir(parents=True)
        (self.base / 'backups').mkdir()
        self.processes.mkdir()

    def release(self, number):
        path = self.base / 'releases' / stamp(number)
        path.mkdir()
        (path / 'VERSION').write_text('1.0.0', encoding='utf-8')
        return path

    def backup(self, number, target):
        """Record a recovery point that brings back the given version."""
        folder = self.base / 'backups' / stamp(number)
        folder.mkdir()
        entries = [dict(path='/etc/proxypermit/.env', existed=True, backup='1'),
                   dict(path=str(self.base / 'current'), existed=True, symlink=str(self.base / 'releases' / stamp(target)))]
        (folder / 'manifest.json').write_text(json.dumps(entries), encoding='utf-8')
        return folder

    def switch(self, number):
        current = self.base / 'current'
        current.unlink(missing_ok=True)
        current.symlink_to(self.base / 'releases' / stamp(number))

    def upgrades(self, last):
        """Install version 1 and upgrade up to the last one, as the installer records it."""
        self.release(1)
        for number in range(2, last + 1):
            self.backup(number, number - 1)
            self.release(number)
        self.switch(last)

    def names(self):
        return [path.name for path in sorted((self.base / 'releases').iterdir())]

    def test_keeps_the_running_version_and_four_to_return_to(self):
        self.upgrades(9)
        self.assertEqual(old_releases.remove(self.base, processes=self.processes), 4)
        self.assertEqual(self.names(), [stamp(number) for number in range(5, 10)])
        self.assertEqual(len(list((self.base / 'backups').iterdir())), 8)
        self.assertEqual(old_releases.remove(self.base, processes=self.processes), 0)

    def test_failed_upgrades_do_not_push_out_working_versions(self):
        self.upgrades(5)
        for number in range(6, 12):  # Six failed attempts to replace version 5.
            self.backup(number, 5)
            self.release(number)
        self.assertEqual(old_releases.remove(self.base, processes=self.processes), 6)
        self.assertEqual(self.names(), [stamp(number) for number in range(1, 6)])

    def test_a_restored_older_version_stays(self):
        self.upgrades(9)
        self.switch(2)
        old_releases.remove(self.base, processes=self.processes)
        self.assertEqual(self.names(), [stamp(number) for number in (2, 5, 6, 7, 8)])

    def test_a_version_with_a_running_process_stays(self):
        self.upgrades(8)
        (self.processes / '42').mkdir()
        (self.processes / '42/cwd').symlink_to(self.base / 'releases' / stamp(1) / 'app')
        (self.processes / '43').mkdir()
        (self.processes / 'self').mkdir()
        old_releases.remove(self.base, processes=self.processes)
        self.assertEqual(self.names(), [stamp(number) for number in (1, 4, 5, 6, 7, 8)])

    def test_nothing_goes_without_a_clear_current_version(self):
        self.upgrades(9)
        (self.base / 'current').unlink()
        self.assertEqual(old_releases.removable(self.base, processes=self.processes), [])
        (self.base / 'current').symlink_to(self.root)
        self.assertEqual(old_releases.removable(self.base, processes=self.processes), [])
        (self.base / 'current').unlink()
        self.switch(20)  # A version that does not exist.
        self.assertEqual(old_releases.removable(self.base, processes=self.processes), [])

    def test_other_files_and_links_are_left_alone(self):
        self.upgrades(7)
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'keep').write_text('x', encoding='utf-8')
        (self.base / 'releases/my-own-copy').mkdir()
        (self.base / 'releases' / stamp(28)).symlink_to(outside, target_is_directory=True)
        (self.base / 'releases' / stamp(1) / 'link').symlink_to(outside, target_is_directory=True)
        (self.base / 'backups' / stamp(27)).mkdir()  # A recovery point without a manifest.
        self.backup(26, 25)  # One whose version is already gone does not count.
        self.assertEqual(old_releases.remove(self.base, processes=self.processes), 2)
        self.assertIn('my-own-copy', self.names())
        self.assertIn(stamp(28), self.names())
        self.assertTrue((outside / 'keep').is_file())
        self.assertEqual(len(self.names()), 7)

    def test_an_interrupted_removal_is_finished_by_the_next_upgrade(self):
        self.upgrades(7)
        output = io.StringIO()
        with patch.object(old_releases.shutil, 'rmtree', side_effect=OSError(5, 'Input/output error')), redirect_stdout(output):
            self.assertEqual(old_releases.remove(self.base, processes=self.processes), 0)
        self.assertIn('The next upgrade tries again', output.getvalue())
        self.assertIn('.removed-' + stamp(1), self.names())
        self.assertEqual(old_releases.remove(self.base, processes=self.processes), 2)
        self.assertEqual(self.names(), [stamp(number) for number in range(3, 8)])

    def test_a_backup_of_a_removed_version_is_refused_before_anything_changes(self):
        self.upgrades(9)
        old_releases.remove(self.base, processes=self.processes)
        for number in (3, 8):
            (self.base / 'backups' / stamp(number) / 'service-state.json').write_text('{}', encoding='utf-8')
        with redirect_stdout(io.StringIO()), patch.object(installer, 'require_linux_root') as root:
            for execute in (False, True):
                with self.assertRaisesRegex(ValueError, 'no longer on this server'):
                    installer.rollback_install(str(self.base), stamp(3), execute=execute)
            installer.rollback_install(str(self.base), stamp(8))
            root.assert_not_called()


if __name__ == '__main__':
    unittest.main()
