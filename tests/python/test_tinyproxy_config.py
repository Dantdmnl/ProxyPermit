import errno
import os
import re
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from app.core.tinyproxy import (ConfigError, PolicyCheckpointError, PolicyCompletionError, RevisionConflict,
                                TinyproxyConfigStore, parse, summary, validate)
from app.core.access_safety import without_safety
from app.core.files import file_lock
from app.core.ha_policy import merge_policy, portable_config
from app.runtime.policy_recovery import drop_in, recover

BASE = 'Port 3128\nAllow 127.0.0.1\nConnectPort 443\n'


class ConfigTests(unittest.TestCase):
    def test_all_sections(self):
        content = BASE + '''Listen ::1
Bind 192.0.2.1
Timeout 600
MaxClients 100
BasicAuth user secret
Filter "/etc/tinyproxy/filter"
FilterType fnmatch
FilterDefaultDeny No
Upstream socks5 proxy.example:1080 ".example.com"
Upstream none ".internal"
AddHeader "X-Company" "Some Company"
Anonymous "Host"
ReversePath "/app/" "http://192.0.2.2/"
ReverseOnly Yes
LogLevel Connect
Syslog On
ErrorFile 403 "/usr/share/tinyproxy/403.html"
'''
        self.assertTrue(validate(content)['valid'], validate(content))
        self.assertEqual(summary(content)['filterMode'], 'blocklist')

    def test_the_older_option_for_the_pattern_type_counts_too(self):
        for option, kind in (('FilterExtended Yes', 'ere'), ('FilterExtended On', 'ere'), ('FilterExtended No', 'bre'), ('', 'bre'),
                             ('FilterExtended Yes\nFilterType fnmatch', 'fnmatch')):
            content = f'{BASE}Filter "/etc/tinyproxy/filter"\n{option}\n'
            with self.subTest(option=option):
                self.assertEqual(summary(content)['filterType'], kind)
                self.assertEqual(any('BRE' in item for item in validate(content)['warnings']), kind == 'bre')

    def test_invalid_values_and_conflicts(self):
        for extra in ('Port 0', 'Listen nope', 'Syslog On\nLogFile /tmp/test', 'FilterType regex',
                      'BasicAuth only-user', 'Upstream socks6 host:2', 'ReversePath app not-a-url',
                      'ConnectPort 65536', 'Timeout', 'FilterURLs', 'NewOption yes'):
            with self.subTest(extra=extra):
                self.assertFalse(validate(BASE + extra)['valid'])

    def test_notation_that_tinyproxy_refuses_is_explained(self):
        # Verified with Tinyproxy 1.11.2 and 1.11.3, which do not start with any of the refused lines.
        base = 'Port 3128\nAllow 127.0.0.1\n'
        for line, reason in (('Allow 10.0.0.0/8 # office', 'comment on a line of its own'), ('Filter "/tmp/x" # c', 'comment on a line of its own'),
                             (' # indented', 'beginning of the line'), ('Allow "10.0.0.0/8"', 'without quotes'), ('LogLevel "Notice"', 'without quotes'),
                             ('Allow 10.0.0.0/255.0.0.0', '10.0.0.0/8'), ('Filter /tmp/x', 'between double quotes'), ('ViaProxyName proxy', 'between double quotes'),
                             ('AddHeader X-A "b"', 'between double quotes'), ('ErrorFile "403" "/tmp/x"', 'the number without quotes'),
                             ('Upstream http a.example:80 b.example', 'only the destination'), ('Upstream none b.example', 'only the destination'),
                             ('Upstream http "a.example:80"', 'only the destination'), ('BasicAuth anna geheim@1', 'password with @'), ('User "proxy"', 'without quotes'),
                             ('Group a/b', 'only letters'), ('Timeout 5\r', 'Windows line endings')):
            with self.subTest(line=line):
                errors = validate(base + line + '\n')['errors']
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(reason, errors[0])
                self.assertNotIn('geheim', errors[0])
        for line in ('# office', 'allow\t10.0.0.0/8  ', '  Timeout 5', 'ConnectPort 443', 'BasicAuth "anna" "ge heim"', "BasicAuth anna ge#h'eim\\", 'Filter "/tmp/a # b"',
                     'Upstream HTTP u:p#w@a.example:80 ".b.example"', 'Upstream none "."', 'AddHeader "X"  "a # b"', 'FilterType ERE', 'User www-data', 'Allow 2001:DB8::/32'):
            with self.subTest(line=line):
                self.assertEqual(validate(base + line + '\n')['errors'], [])

    def test_open_proxy_is_rejected(self):
        self.assertFalse(validate('Port 3128\n')['valid'])

    def test_an_invisible_line_break_starts_no_new_setting(self):
        """Tinyproxy only sees a comment here, and would admit everyone."""
        for mark in '\u2028\u2029\x85':
            hidden = f'Port 3128\n# Office{mark}Allow 10.0.0.0/8\n'
            with self.subTest(mark=ascii(mark)):
                self.assertFalse(validate(hidden)['valid'])
                self.assertEqual([row['name'] for row in parse(hidden)], ['Port'])
                self.assertFalse(validate(f'Port 3128\nAllow 10.0.0.0/8{mark}Timeout 60\n')['valid'])
                config = f'Port 3128\n# Office{mark}Allow 10.0.0.0/8\nAllow 192.0.2.0/24\nTimeout 60\n'
                self.assertEqual(portable_config(config), 'Allow 192.0.2.0/24\nTimeout 60')
                self.assertEqual(merge_policy(config, 'Allow 192.0.2.9\nTimeout 60'), config.replace('0/24', '9'))
                self.assertEqual(without_safety(config), config)

    def test_empty_or_malformed_content_never_crashes(self):
        for content in ('', 'Port\nAllow\nFilterDefaultDeny\n', 'Port "oops', '\x00'):
            self.assertFalse(validate(content)['valid'])

    def test_argument_errors_do_not_expose_credentials(self):
        checks = validate(BASE + 'Upstream http user:very-secret@bad-port\n')
        self.assertNotIn('very-secret', str(checks))

    def test_roundtrip_preserves_comments_unknowns_and_order(self):
        content = '# migration\n\n' + BASE + '# Custom stays disabled\n'
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.path.write_text(content, encoding='utf-8')
            store.save(content, store.read()['revision'])
            self.assertEqual(store.path.read_text(encoding='utf-8'), content)
        self.assertIsNone(parse('FutureDirective yes')[0]['spec'])

    def test_stale_revision_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            initial = store.read()['revision']
            store.save(BASE, initial)
            with self.assertRaises(RevisionConflict):
                store.save(BASE + 'Timeout 40\n', initial)
            self.assertEqual(store.read()['content'], BASE)

    def test_activation_failure_restores_exact_previous_content(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.path.write_text(BASE, encoding='utf-8')
            activate = Mock(side_effect=[(False, 'failure'), (True, None)])
            with self.assertRaisesRegex(ConfigError, 'The previous configuration was restored'):
                store.save(BASE + 'Timeout 40\n', store.read()['revision'], activate)
            self.assertEqual(store.read()['content'], BASE)
            self.assertEqual(activate.call_count, 2)

    def test_invalid_configuration_does_not_touch_file(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            with self.assertRaises(ConfigError):
                store.save('Port nope', store.read()['revision'])
            self.assertFalse(store.path.exists())

    def test_failed_activation_after_multiple_saves_restores_active_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.path.write_text(BASE, encoding='utf-8')
            store.save(BASE + 'Timeout 40\n', store.read()['revision'])
            store.save(BASE + 'Timeout 50\n', store.read()['revision'])
            with self.assertRaises(ConfigError):
                store.save(BASE + 'Timeout 60\n', store.read()['revision'], Mock(return_value=(False, 'failed')))
            self.assertEqual(store.path.read_text(encoding='utf-8'), BASE)
            self.assertEqual(store.read()['content'], BASE + 'Timeout 50\n')

    def test_prestart_recovers_only_an_unconfirmed_policy_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = TinyproxyConfigStore(Path(directory) / 'filters')
            for store, original in ((config, BASE), (filters, 'original\n')):
                store.path.write_text(original, encoding='utf-8')

            for committed in (False, True):
                with self.subTest(committed=committed):
                    config._publish(BASE + 'Timeout 40\n', BASE)
                    filters._publish('changed\n', 'original\n')
                    if committed:
                        config.finish_activation()
                    self.assertEqual(recover(config.path, filters.path), not committed)
                    self.assertEqual(config.path.read_text(), BASE + ('Timeout 40\n' if committed else ''))
                    self.assertEqual(filters.path.read_text(), 'changed\n' if committed else 'original\n')
                    self.assertFalse(config.pending_path.exists() or filters.pending_path.exists())

    def test_prestart_allows_service_operation_requested_by_active_publisher(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = Path(directory) / 'filters'
            config.path.write_text(BASE, encoding='utf-8')
            config._publish(BASE + 'Timeout 40\n', BASE)
            with file_lock(config.activation_lock), ThreadPoolExecutor(max_workers=1) as worker:
                self.assertFalse(worker.submit(recover, config.path, filters).result(timeout=5))
            self.assertTrue(config.pending_path.exists())
            self.assertTrue(recover(config.path, filters))
            self.assertEqual(config.path.read_text(), BASE)

    def test_prestart_preserves_files_when_checkpoint_is_malformed(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = TinyproxyConfigStore(Path(directory) / 'filters')
            config.path.write_text(BASE, encoding='utf-8')
            filters.path.write_text('original\n', encoding='utf-8')
            changed = BASE + 'Timeout 40\n'
            config._publish(changed, BASE)
            filters._publish('changed\n', 'original\n')
            config.pending_path.write_text('[]', encoding='utf-8')
            with self.assertRaisesRegex(PolicyCheckpointError, 'checkpoint is invalid'):
                recover(config.path, filters.path)
            self.assertEqual(config.path.read_text(), changed)
            self.assertEqual(filters.path.read_text(), 'changed\n')
            self.assertTrue(config.rollback_path.is_file() and filters.rollback_path.is_file())

    def test_prestart_preserves_both_files_if_the_rollback_copy_does_not_match(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = TinyproxyConfigStore(Path(directory) / 'filters')
            config.path.write_text(BASE, encoding='utf-8')
            filters.path.write_text('original\n', encoding='utf-8')
            changed = BASE + 'Timeout 40\n'
            config._publish(changed, BASE)
            filters._publish('changed\n', 'original\n')
            config.rollback_path.write_text(BASE + 'Timeout 20\n', encoding='utf-8')
            with self.assertRaisesRegex(PolicyCheckpointError, 'does not match'):
                recover(config.path, filters.path)
            self.assertEqual(config.path.read_text(), changed)
            self.assertEqual(filters.path.read_text(), 'changed\n')
            self.assertTrue(config.pending_path.is_file() and filters.pending_path.is_file())

    def test_draft_left_by_an_interrupted_cleanup_is_not_a_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.path.write_text(BASE, encoding='utf-8')
            store.save(BASE + 'Timeout 40\n', store.read()['revision'])
            # A crash after activation leaves the published draft behind.
            store.path.write_text(BASE + 'Timeout 40\n', encoding='utf-8')
            self.assertFalse(store.read()['draft'])
            self.assertFalse(store.has_draft())
            store.save(BASE + 'Timeout 50\n', store.read()['revision'], Mock(return_value=(True, None)))
            self.assertEqual(store.path.read_text(encoding='utf-8'), BASE + 'Timeout 50\n')
            self.assertFalse(store.draft_path.exists())

    def test_unconfirmed_commit_reports_the_active_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.path.write_text(BASE, encoding='utf-8')
            original = Path.unlink

            def unlink(path, *args, **kwargs):
                if path == store.pending_path:
                    raise OSError(errno.ENOSPC, 'test disk full')
                return original(path, *args, **kwargs)

            with patch.object(Path, 'unlink', unlink), self.assertRaises(PolicyCompletionError) as error:
                store.save(BASE + 'Timeout 40\n', store.read()['revision'], Mock(return_value=(True, None)))
            self.assertIn('The new policy is active', str(error.exception))
            self.assertEqual(store.path.read_text(encoding='utf-8'), BASE + 'Timeout 40\n')
            self.assertTrue(store.pending_path.exists())
            self.assertTrue(recover(store.path, Path(directory) / 'filters'))
            self.assertEqual(store.path.read_text(encoding='utf-8'), BASE)

    def test_cleanup_after_the_commit_does_not_fail_a_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = TinyproxyConfigStore(Path(directory) / 'filters')
            store.path.write_text(BASE, encoding='utf-8')
            filters.path.write_text('original\n', encoding='utf-8')
            original = Path.unlink
            blocked = {store.rollback_path, filters.pending_path}

            def unlink(path, *args, **kwargs):
                if path in blocked:
                    raise OSError(errno.ENOSPC, 'test disk full')
                return original(path, *args, **kwargs)

            def activate():
                filters._publish('changed\n', 'original\n')
                return True, None

            with patch.object(Path, 'unlink', unlink):
                store.save(BASE + 'Timeout 40\n', store.read()['revision'], activate)
                self.assertFalse(filters.finish_after_commit())
            self.assertFalse(store.pending_path.exists())
            self.assertTrue(filters.pending_path.exists())
            self.assertFalse(recover(store.path, filters.path))
            self.assertEqual((store.path.read_text(), filters.path.read_text()), (BASE + 'Timeout 40\n', 'changed\n'))
            self.assertFalse(filters.pending_path.exists())

    def test_prestart_removes_only_temporary_files_of_interrupted_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            filters = TinyproxyConfigStore(Path(directory) / 'filters')
            config.path.write_text(BASE, encoding='utf-8')
            config.backup_dir.mkdir()
            stale = [Path(directory) / '.tinyproxy.confab12_x9z', Path(directory) / '.filtersq0w9e8r7',
                     config.backup_dir / ('.' + config.pending_path.name + 'abcdefgh'),
                     config.backup_dir / '.20261219T164623626987Z.confk3j4h5g6', config.rollback_path]
            kept = [Path(directory) / '.tinyproxy.conf.bak', Path(directory) / '.tinyproxy.confABCDEFGH',
                    Path(directory) / 'notes12345678', config.backup_dir / '20260101T000000000000Z.conf']
            for path in stale + kept:
                path.write_text('x', encoding='utf-8')
            self.assertFalse(recover(config.path, filters.path))
            self.assertEqual([path for path in stale if path.exists()], [])
            self.assertEqual([path for path in kept if not path.exists()], [])

    @unittest.skipIf(os.name == 'nt', 'The service runs this with the shell of Linux.')
    def test_a_start_without_leftovers_does_not_wait_for_python(self):
        command = re.search(r"^ExecStartPre=\+/bin/sh -c '(.*)'$", drop_in('/opt/proxypermit'), re.M)[1]
        with tempfile.TemporaryDirectory() as directory:
            store = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            store.backup_dir.mkdir()
            script = re.sub(r'exec /usr/sbin/runuser .*?policy_recovery', 'exec echo recovery',
                            command.replace('$$', '$').replace('/etc/tinyproxy', directory))
            def starts_recovery():
                result = subprocess.run(['/bin/sh', '-c', script], capture_output=True, text=True, check=True)
                self.assertEqual(result.stderr, '')
                return result.stdout == 'recovery\n'
            store.path.write_text(BASE, encoding='utf-8')
            store.draft_path.write_text('{}', encoding='utf-8')
            store.backup_dir.joinpath('20261229T120000000000Z.conf').write_text(BASE, encoding='utf-8')
            self.assertFalse(starts_recovery())
            for path in (store.pending_path, store.rollback_path, store.path.with_name('.tinyproxy.confab12cd34'),
                         store.backup_dir / ('.' + store.pending_path.name + 'ab12cd34')):
                path.write_text('x', encoding='utf-8')
                self.assertTrue(starts_recovery(), path)
                path.unlink()
            store.pending_path.mkdir()  # Not a checkpoint that ProxyPermit made: recovery must judge it.
            self.assertTrue(starts_recovery())

    @unittest.skipIf(os.name == 'nt', 'Linux flock error check.')
    def test_prestart_does_not_mistake_flock_failure_for_an_active_publisher(self):
        with tempfile.TemporaryDirectory() as directory:
            config = TinyproxyConfigStore(Path(directory) / 'tinyproxy.conf')
            config.path.write_text(BASE, encoding='utf-8')
            config._publish(BASE + 'Timeout 40\n', BASE)
            with patch('fcntl.flock', side_effect=OSError(errno.ENOLCK, 'test locking failure')):
                with self.assertRaises(OSError) as error:
                    recover(config.path, Path(directory) / 'filters')
            self.assertEqual(error.exception.errno, errno.ENOLCK)
            self.assertTrue(config.pending_path.exists())


if __name__ == '__main__':
    unittest.main()
