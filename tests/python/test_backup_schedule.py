"""Automatic backups: when one is due, the way to another system, what stays on this server, and the settings."""
import base64
import http.server
import json
import os
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import backup, backup_schedule as schedule, notifications
from app.core.filter_sources import FilterSources
from app.runtime import backup_schedule as job, notify
from app.web import backup_schedule as web, manager

PASSWORD, PASSPHRASE = 'schedule test passphrase', 'a passphrase for the files'
HOME = 'https://proxy.example.com'
HOST_KEY = 'ssh-ed25519 ' + base64.b64encode(b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20' + b'k' * 32).decode()
SFTP = dict(kind='sftp', host='backup.example.com', port=22, username='proxy', folder='backups/a', hostKey=HOST_KEY)
WEBDAV = dict(kind='webdav', url='https://cloud.example.com/dav/backups', username='proxy', password='app password')
PROTECTION = dict(salt=base64.b64encode(b's' * 16).decode(), key=base64.b64encode(b'k' * 32).decode())
BASE = dict(every='day', weekday=0, hour=2, keep=3, target=None)


def at(text):
    return datetime.fromisoformat(text).timestamp()


class PlanTests(unittest.TestCase):
    def test_the_planned_moments(self):
        daily, weekly = dict(BASE), dict(BASE, every='week', weekday=2)
        self.assertEqual(schedule.planned(daily, at('2026-12-25T01:59')), (at('2026-12-24T02:00'), at('2026-12-25T02:00')))
        self.assertEqual(schedule.planned(daily, at('2026-12-25T02:00')), (at('2026-12-25T02:00'), at('2026-12-26T02:00')))
        # 23 December 2026 is a Wednesday.
        self.assertEqual(schedule.planned(weekly, at('2026-12-25T12:00')), (at('2026-12-23T02:00'), at('2026-12-30T02:00')))
        self.assertEqual(schedule.planned(weekly, at('2026-12-23T01:00')), (at('2026-12-16T02:00'), at('2026-12-23T02:00')))

    @unittest.skipUnless(hasattr(time, 'tzset'), 'Needs a system on which the time zone can be changed.')
    def test_the_hour_that_returns_in_autumn_counts_once(self):
        self.addCleanup(time.tzset)  # pylint: disable=no-member
        with patch.dict(os.environ, TZ='Europe/Amsterdam'):
            time.tzset()  # pylint: disable=no-member
            first = datetime(2027, 10, 31, 0, 0, tzinfo=timezone.utc).timestamp()  # 02:00 in summer time; 02:00 returns an hour later.
            for later in (0, 1800, 3600, 5400, 7200):
                self.assertEqual(schedule.planned(dict(BASE), first + later)[0], first)

    def test_when_a_backup_is_due(self):
        now = at('2026-12-25T12:00')
        for state, expected in ((dict(since=at('2026-12-25T11:00')), False), (dict(since=at('2026-12-20T11:00')), True), (dict(since=0, made=at('2026-12-25T02:03')), False),
                                (dict(since=0, made=at('2026-12-24T02:03')), True), (dict(since=0, made=now, error='x', attempted=now - 60), False),
                                (dict(since=0, made=now, error='x', attempted=now - 3700), True),
                                # A new time does not make an old backup due at once.
                                (dict(since=now - 5, made=at('2026-12-24T02:03')), False)):
            with self.subTest(state=state):
                self.assertEqual(schedule.due(BASE, state, now), expected)

    def test_a_file_opens_with_the_passphrase_that_was_not_saved(self):
        protection = schedule.protect(PASSPHRASE)
        self.assertNotIn(PASSPHRASE, json.dumps(protection))
        document = dict(format=backup.FORMAT, schema=backup.SCHEMA, version='1.5', node='n', omitted=[], created='2026-12-25T12:00:00+00:00', filterType='ere',
                        filterMode='allowlist', parts=dict(rules='^a$\n'))
        first, second = (backup.seal(document, key=schedule.sealing_key(protection)) for _ in range(2))
        self.assertNotEqual(json.loads(first)['nonce'], json.loads(second)['nonce'])
        self.assertEqual(backup.unseal(first, PASSPHRASE)['parts'], dict(rules='^a$\n'))
        with self.assertRaisesRegex(backup.BackupError, 'passphrase is incorrect'):
            backup.unseal(first, 'another passphrase')

    def test_only_usable_settings_are_accepted(self):
        good = dict(BASE, protection=PROTECTION)
        self.assertEqual(schedule.clean(dict(good, target=SFTP))['target'], SFTP)
        self.assertEqual(schedule.clean(dict(good, target=dict(WEBDAV, url=WEBDAV['url'] + '/')))['target'], WEBDAV)
        for change in (dict(every='hour'), dict(hour=24), dict(hour='2'), dict(weekday=7), dict(keep=0), dict(keep=91), dict(protection=None), dict(protection=dict(PROTECTION, key='eA==')),
                       dict(target='x'), *(dict(target=dict(SFTP, **item)) for item in (dict(host='-oProxyCommand=x'), dict(username='-x'), dict(username='a b'), dict(folder='a"b'),
                       dict(folder='a\nrm x'), dict(folder='-x'), dict(port=0), dict(hostKey=''), dict(hostKey='ssh-ed25519 AAAA'), dict(hostKey=HOST_KEY + '\nother'))),
                       *(dict(target=dict(WEBDAV, **item)) for item in (dict(url='http://x/y'), dict(url='https://u:p@x/y'), dict(url='https://x/y?a=b'), dict(username='a:b'), dict(password=''),
                       dict(password='a\r\nb')))):
            with self.subTest(change=change), self.assertRaises(schedule.ScheduleError):
                schedule.clean(dict(good, **change))

    def test_old_files_go_and_other_files_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            names = [f'proxypermit-node-2026-12-{day:02}-0200.json' for day in range(1, 6)]
            for number, name in enumerate([*names, 'notes.txt', 'proxypermit-node-2026-12-01-0200.json.part']):
                (Path(folder) / name).write_text('x')
                os.utime(Path(folder) / name, (number, number))
            schedule.prune(folder, 2)
            self.assertEqual({path.name for path in Path(folder).iterdir()}, {*names[3:], 'notes.txt', 'proxypermit-node-2026-12-01-0200.json.part'})


class TransportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / 'proxypermit-node-2026-12-25-0200.json'
        self.file.write_text('{"encrypted": 1}')

    def test_sftp_uses_only_the_checked_key_and_no_shell(self):
        with patch.object(schedule.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stderr='')) as run:
            schedule.send(SFTP, self.file, self.root / 'key', self.root / 'known')
        command, options = run.call_args[0][0], run.call_args[1]
        self.assertEqual(command[-2:], ['--', 'proxy@backup.example.com'])
        for option in ('StrictHostKeyChecking=yes', 'BatchMode=yes', 'HostKeyAlgorithms=ssh-ed25519', 'IdentitiesOnly=yes'):
            self.assertIn(option, command)
        self.assertNotIn('shell', options)
        self.assertEqual((self.root / 'known').read_text(), f'proxypermit-backup {HOST_KEY}\n')
        self.assertEqual(options['input'], f'cd "backups/a"\nput "{self.file.name}" "{self.file.name}.part"\nrename "{self.file.name}.part" "{self.file.name}"\n')

    def test_sftp_failures_are_explained(self):
        for text, message in (('Host key verification failed.', 'another key'), ('proxy@x: Permission denied (publickey).', 'refused the key'), ('Couldn\'t canonicalize: No such file or directory', 'does not exist'),
                              ('dest open "x.part": Permission denied', 'may not write'), ('ssh: connect to host x port 22: Connection refused', 'refused the connection'),
                              ('ssh: connect to host x port 22: Connection timed out', 'did not answer'), ('ssh: Could not resolve hostname x: Name or service not known', 'could not be resolved'),
                              ('ssh: connect to host x port 22: No route to host', 'could not be reached')):
            with self.subTest(text=text), patch.object(schedule.subprocess, 'run', return_value=SimpleNamespace(returncode=255, stderr=text)), \
                    self.assertRaisesRegex(schedule.ScheduleError, message):
                schedule.send(SFTP, self.file, 'key', self.root / 'known')
        for error, message in ((FileNotFoundError(), 'openssh-client'), (subprocess.TimeoutExpired('sftp', 1), 'could not be reached')):
            with patch.object(schedule.subprocess, 'run', side_effect=error), self.assertRaisesRegex(schedule.ScheduleError, message):
                schedule.send(SFTP, self.file, 'key', self.root / 'known')

    def test_the_strongest_key_of_a_server_is_shown(self):
        answer = f'# x:22 SSH-2.0\nx ssh-rsa AAAA\nx {HOST_KEY}\n'
        with patch.object(schedule.subprocess, 'run', return_value=SimpleNamespace(stdout=answer)):
            self.assertEqual(schedule.scan('backup.example.com', 22), HOST_KEY)
        self.assertRegex(schedule.fingerprint(HOST_KEY), r'^SHA256:[A-Za-z0-9+/]{43}$')
        with patch.object(schedule.subprocess, 'run', return_value=SimpleNamespace(stdout='')), \
                patch.object(schedule, 'probe', return_value='The server did not answer.'), self.assertRaisesRegex(schedule.ScheduleError, 'did not answer'):
            schedule.scan('backup.example.com', 22)
        with self.assertRaises(schedule.ScheduleError):
            schedule.scan('-x', 22)

    def test_the_key_pair_is_made_once(self):
        first = schedule.key_pair(self.root / 'key')
        self.assertTrue(first.startswith('ssh-ed25519 ') and first.endswith(' proxypermit-backup'))
        self.assertEqual(schedule.key_pair(self.root / 'key'), first)
        self.assertIn('OPENSSH PRIVATE KEY', (self.root / 'key').read_text())

    def test_webdav_sends_the_file_and_never_follows_a_redirect(self):
        seen, status = [], [201]

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_PUT(self):
                seen.append((self.path, self.headers['Authorization'], self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(status[0])
                self.send_header('Location', '/other')
                self.send_header('Content-Length', '0')
                self.end_headers()

            def log_message(self, *_arguments):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        target = dict(WEBDAV, url=f'http://127.0.0.1:{server.server_address[1]}/dav')
        with patch.object(urllib.request, 'getproxies', return_value={}):
            schedule.send(target, self.file, None, None)
            self.assertEqual(seen, [('/dav/' + self.file.name, 'Basic ' + base64.b64encode(b'proxy:app password').decode(), self.file.read_bytes())])
            for status[0], message in ((401, 'refused the user name'), (403, 'may not write'), (404, 'does not exist'), (302, 'did not accept'), (507, 'full')):
                with self.subTest(status=status[0]), self.assertRaisesRegex(schedule.ScheduleError, message):
                    schedule.send(target, self.file, None, None)
        self.assertEqual({path for path, _, _ in seen}, {'/dav/' + self.file.name})
        for reason, message in ((ssl.SSLCertVerificationError(), 'could not be verified'), (OSError(), 'could not be reached')):
            with patch.object(urllib.request.OpenerDirector, 'open', side_effect=urllib.error.URLError(reason)), self.assertRaisesRegex(schedule.ScheduleError, message):
                schedule.send(target, self.file, None, None)


class SettingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.records, self.sent = Path(folder.name), [], []
        accounts, hashed = self.root / 'accounts.json', generate_password_hash(PASSWORD)
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role, role=role) for role in ('admin', 'monitor')}))
        rules, config = self.root / 'filter.txt', self.root / 'tinyproxy.conf'
        rules.write_bytes(b'^one\\.example$\n')
        config.write_text(f'Port 3128\nAllow 127.0.0.1\nFilter "{rules.as_posix()}"\nFilterType ere\nFilterDefaultDeny Yes\n')

        def send(target, path, *_):
            if self.problem:
                raise schedule.ScheduleError(self.problem)
            self.sent.append((target['kind'], Path(path).name))
        self.problem = None
        for patcher in (patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts), AUTH_LOGIN_RATE_LIMIT_ENABLED=False,
                                       SESSION_STATE_FILE=str(self.root / 'session.json')), patch.object(manager.whitelist_manager, 'whitelist_path', rules),
                        patch.dict(os.environ, SESSION_STATE_FILE=str(self.root / 'session.json'), DEPLOYMENT_MODE='standalone', TINYPROXY_CONFIG_PATH=str(config)),
                        patch.object(web, 'SCAN_INTERVAL', 0), patch.object(schedule, 'send', side_effect=send),
                        patch.object(manager.audit_logger, 'info', side_effect=lambda text, *_: self.records.append(str(text)))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def client(self, name='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=name, password=PASSWORD), base_url=HOME).status_code, 200)
        return client

    def post(self, client, path='', **body):
        with client.session_transaction(base_url=HOME) as session:
            token = session['settings_csrf']
        return client.post('/api/settings/backup-schedule' + path, json=body, headers={'X-CSRF-Token': token}, base_url=HOME)

    def current(self, client):
        return client.get('/api/settings/backup-schedule', base_url=HOME).get_json()

    def save(self, client, settings, **changes):
        return self.post(client, **dict(dict(settings=settings, passphrase=PASSPHRASE, revision=self.current(client)['revision'], password=PASSWORD), **changes))

    def test_make_send_download_and_open_a_backup(self):
        admin = self.client()
        self.assertEqual(self.save(admin, dict(BASE, target=WEBDAV), password='wrong').status_code, 401)
        self.assertEqual(self.save(admin, dict(BASE, target=WEBDAV), passphrase='').status_code, 400)
        answer = self.save(admin, dict(BASE, target=WEBDAV))
        self.assertEqual(answer.status_code, 200, answer.get_data(as_text=True))
        self.assertNotIn('app password', answer.get_data(as_text=True))
        self.assertNotIn(schedule.read(self.root / web.SETTINGS)['protection']['key'], answer.get_data(as_text=True))
        self.assertEqual(self.sent, [])
        shown = self.post(admin, '/run').get_json()
        self.assertIsNone(shown['failed'])
        self.assertEqual(self.sent, [('webdav', shown['files'][0]['name'])])
        file = admin.get('/api/settings/backup-schedule/files/' + shown['files'][0]['name'], base_url=HOME)
        parts = backup.unseal(file.get_data(as_text=True), PASSPHRASE)['parts']
        self.assertEqual((parts['rules'], sorted(parts['accounts'])), ('^one\\.example$\n', ['admin', 'monitor']))
        for _ in range(4):
            shown = self.post(admin, '/run').get_json()
        self.assertEqual(len(shown['files']), 3)
        self.assertEqual(admin.get('/api/settings/backup-schedule/files/..%2faccounts.json', base_url=HOME).status_code, 404)
        self.assertFalse(self.save(admin, None).get_json()['settings'])
        self.assertEqual(len(self.current(admin)['files']), 3)

    def test_the_job_sends_a_waiting_file_again_instead_of_making_another(self):
        admin = self.client()
        self.save(admin, dict(BASE, target=SFTP))
        self.assertEqual((job.main(), len(self.current(admin)['files'])), (0, 0))
        state = self.root / web.STATE
        state.write_text(json.dumps(dict(json.loads(state.read_text()), since=0)))
        self.problem = 'The backup server could not be reached.'
        self.assertEqual(job.main(), 1)
        self.assertEqual(notify.backup_failure(), self.problem)
        self.assertEqual(job.main(), 0)  # Not again within the hour.
        state.write_text(json.dumps(dict(json.loads(state.read_text()), attempted=0)))
        self.problem = None
        self.assertEqual(job.main(), 0)
        self.assertEqual((len(self.current(admin)['files']), len(self.sent), notify.backup_failure()), (1, 1, ''))
        self.assertEqual(job.main(), 0)
        self.assertEqual(len(self.sent), 1)

    def test_an_absent_server_does_not_stop_new_backups(self):
        admin, state = self.client(), self.root / web.STATE
        self.save(admin, dict(BASE, target=SFTP))
        self.problem = 'The backup server could not be reached.'
        for number in range(1, 6):
            state.write_text(json.dumps(dict(json.loads(state.read_text()), since=0, made=0, attempted=0)))
            self.assertEqual(job.main(), 1)
            self.assertEqual(len(self.current(admin)['files']), min(number, 3))

    def test_a_backup_that_cannot_be_made_is_reported(self):
        admin = self.client()
        self.save(admin, BASE)
        with patch.object(FilterSources, 'settings', side_effect=OSError('damaged')):
            self.assertEqual(self.post(admin, '/run').get_json()['failed'], web.FAILED)
        self.assertEqual(notify.backup_failure(), web.FAILED)
        self.assertIn('backup', notifications.CONDITIONS)

    def test_a_saved_password_is_only_used_for_its_own_address(self):
        admin = self.client()
        self.save(admin, dict(BASE, target=WEBDAV))
        self.assertEqual(self.save(admin, dict(BASE, hour=4, target=dict(WEBDAV, password='')), passphrase='').status_code, 200)
        self.assertEqual(schedule.read(self.root / web.SETTINGS)['target'], WEBDAV)
        self.assertEqual(self.save(admin, dict(BASE, target=dict(WEBDAV, password='', url='https://other.example/dav')), passphrase='').status_code, 400)

    def test_other_roles_and_older_forms_are_refused(self):
        monitor, admin = self.client('monitor'), self.client()
        self.assertEqual(monitor.get('/api/settings/backup-schedule', base_url=HOME).status_code, 403)
        for path in ('', '/run', '/server', '/key'):
            self.assertEqual(self.post(monitor, path).status_code, 403)
        self.assertEqual(self.post(admin, '/run').status_code, 409)
        old = self.current(admin)['revision']
        self.save(admin, BASE)
        self.assertEqual(self.save(admin, dict(BASE, hour=5), revision=old).status_code, 409)
        self.assertTrue(self.post(admin, '/key').get_json()['publicKey'].startswith('ssh-ed25519 '))


if __name__ == '__main__':
    unittest.main()
