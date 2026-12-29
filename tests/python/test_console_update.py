"""Signed updates: nothing unverified is unpacked, and installing needs a fresh administrator sign-in."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from werkzeug.security import generate_password_hash

from app.core import console_settings, console_update as control, management_https, update_check
from app.web import manager
from scripts import release
from scripts.deploy import console_update as job, release_package as package

VERSION = '9.0.0'


def build(version=VERSION, extra=(), files=None):
    """A release archive like scripts/release.py makes, optionally with hostile members."""
    import hashlib
    files = files or {'VERSION': version.encode() + b'\n', 'install.sh': b'#!/bin/sh\n', 'app/__init__.py': b''}
    manifest = json.dumps(dict(version=version, sha256={name: hashlib.sha256(data).hexdigest() for name, data in files.items()}))
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w:gz') as bundle:
        for name, data in {**files, 'release-manifest.json': manifest.encode()}.items():
            info = tarfile.TarInfo(f'proxypermit-{version}/{name}')
            info.size, info.mode = len(data), 0o755 if name.endswith('.sh') else 0o644
            bundle.addfile(info, io.BytesIO(data))
        for info in extra:
            bundle.addfile(info, io.BytesIO(b'x' * info.size))
    return output.getvalue()


@unittest.skipUnless(shutil.which('ssh-keygen'), 'ssh-keygen is not installed')
class SignatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.root = Path(cls.folder.name)
        for name, kind in (('maintainer', 'ed25519'), ('stranger', 'ed25519'), ('rsa', 'rsa')):
            subprocess.run(['ssh-keygen', '-q', '-t', kind, '-N', '', '-C', name, '-f', str(cls.root / name)], check=True,
                           stdin=subprocess.DEVNULL)

    def sign(self, data, key='maintainer', namespace=package.NAMESPACE):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, 'archive')
            target.write_bytes(data)
            subprocess.run(['ssh-keygen', '-Y', 'sign', '-f', str(self.root / key), '-n', namespace, str(target)],
                           check=True, capture_output=True)
            return Path(directory, 'archive.sig').read_bytes()

    def trusted(self, key='maintainer'):
        return [package.signer_line((self.root / (key + '.pub')).read_text())]

    def test_only_the_trusted_key_over_exactly_these_bytes_is_accepted(self):
        data = build()
        self.assertRegex(package.verify_signature(data, self.sign(data), self.trusted()), r'^SHA256:')
        for archive, signature, trusted in ((data + b'\0', self.sign(data), self.trusted()),
                                            (data, self.sign(data, 'stranger'), self.trusted()),
                                            (data, self.sign(data, namespace='file'), self.trusted()),
                                            (data, b'', self.trusted()), (data, self.sign(data), [])):
            with self.assertRaises(package.PackageError):
                package.verify_signature(archive, signature, trusted)

    def test_only_an_ed25519_public_key_can_be_trusted_once(self):
        (self.root / 'deploy').mkdir(exist_ok=True)
        signers = self.root / package.SIGNERS
        shutil.copy(release.ROOT / package.SIGNERS, signers)
        signers.write_text('# comment\n', encoding='utf-8')
        release.trust_key(self.root / 'maintainer.pub', self.root)
        self.assertEqual(package.signers(signers.read_text()), self.trusted())
        for name in ('maintainer.pub', 'rsa.pub', 'maintainer'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.trust_key(self.root / name, self.root)
        with self.assertRaises(package.PackageError):
            package.signers(signers.read_text() + '* ssh-ed25519 AAAA\n')


class ArchiveTests(unittest.TestCase):
    def test_the_repository_signer_list_is_valid(self):
        package.signers((release.ROOT / package.SIGNERS).read_text(encoding='utf-8'))

    def test_checked_contents_are_unpacked_with_their_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory, 'release')
            package.unpack(package.contents(build(), VERSION), target)
            self.assertEqual((target / 'VERSION').read_text().strip(), VERSION)
            if os.name == 'posix':
                self.assertEqual((target / 'install.sh').stat().st_mode & 0o777, 0o755)
                self.assertEqual((target / 'app/__init__.py').stat().st_mode & 0o777, 0o644)

    def test_unsafe_or_inconsistent_archives_are_refused(self):
        def member(name, kind=tarfile.REGTYPE, size=1):
            info = tarfile.TarInfo(name)
            info.type, info.size = kind, size if kind == tarfile.REGTYPE else 0
            info.linkname = '/etc/passwd' if kind != tarfile.REGTYPE else ''
            return info
        prefix = f'proxypermit-{VERSION}/'
        hostile = [member(name) for name in (prefix + '../escape', '/etc/cron.d/x', prefix + 'unlisted', prefix + 'VERSION',
                                             prefix + 'a\\b', prefix + './x', 'other/file')]
        hostile += [member(prefix + 'link', kind) for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.DIRTYPE)]
        for info in hostile:
            with self.subTest(name=info.name, kind=info.type), self.assertRaises(package.PackageError):
                package.contents(build(extra=[info]), VERSION)
        for archive in (b'', b'not an archive', build('8.0.0'), build()[:-40],
                        build(files={'VERSION': b'8.0.0\n', 'install.sh': b''}), build(files={'VERSION': b'9.0.0\n'})):
            with self.assertRaises(package.PackageError):
                package.contents(archive, VERSION)

    def test_downloads_stay_on_https(self):
        with self.assertRaises(package.PackageError):
            package.download('http://example.test/a', 10, '1.0.0')
        with self.assertRaises(package.PackageError):
            package.HttpsOnly().redirect_request(None, None, 302, '', {}, 'http://example.test/a')


class RootJobTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.base = self.root / 'opt'
        (self.base / 'current/deploy').mkdir(parents=True)
        (self.base / 'current/VERSION').write_text('8.0.0\n')
        (self.base / 'current' / package.SIGNERS).write_text('# none\n')
        self.request = dict(id='a' * 32, action='prepare', version=VERSION, plan='', username='admin',
                            accountRevision='r', created=int(time.time()))
        self.release = dict(version=VERSION, url=None, prerelease=False,
                            assets=dict(archive='https://example.test/a', signature='https://example.test/s'))
        self.commands = []
        self.installs = VERSION
        for item in (patch.multiple(job, STAGE=self.root / 'stage', PLAN=self.root / 'plan.json'),
                     patch.object(job.tls, 'write', side_effect=lambda path, content, *_: path.write_text(content)),
                     patch.object(job.tls, 'protected', side_effect=lambda path, *_, **__: path.read_text()),
                     patch.object(job.tls.deploy, 'require_trusted_path'),
                     # The installer runs these tests on servers in use: never read the settings of that server.
                     patch.object(job.tls.deploy, 'env_values', return_value=dict(SESSION_STATE_FILE=str(self.root / 'session.json'))),
                     patch.object(update_check, 'read_release', side_effect=lambda *_: self.release),
                     patch.object(package, 'download', side_effect=lambda url, *_: build() if url.endswith('/a') else b'signature'),
                     patch.object(job.subprocess, 'run', side_effect=self.run_installer)):
            item.start()
            self.addCleanup(item.stop)
        verify = patch.object(package, 'verify_signature', return_value='SHA256:key')
        self.verify = verify.start()
        self.addCleanup(verify.stop)

    def run_installer(self, command, **_kwargs):
        self.commands.append(command)
        self.assertTrue(Path(command[1]).is_file(), 'the installer comes from the verified folder')
        if '--apply' in command and self.installs:
            (self.base / 'current/VERSION').write_text(self.installs + '\n')
        return SimpleNamespace(stdout=json.dumps(dict(steps=['step'], notes=['note'])))

    def prepare(self, **changes):
        return job.prepare({**self.request, **changes}, self.base, 1000)

    def install(self, **changes):
        return job.install({**self.request, 'id': 'b' * 32, 'action': 'install', 'plan': 'a' * 32, **changes}, self.base)

    def test_verified_release_is_planned_and_installed_once(self):
        prepared = self.prepare()
        self.assertEqual((prepared['phase'], prepared['current'], prepared['signer']), ('prepared', '8.0.0', 'SHA256:key'))
        self.assertIn('--plan', self.commands[0])
        self.assertEqual(self.install(), dict(phase='complete', previous='8.0.0'))
        self.assertEqual(self.commands[1][2:], ['--upgrade', '--install-dir', str(self.base), '--apply', '--reviewed-action', 'upgrade'])
        self.assertFalse(job.STAGE.exists() or job.PLAN.exists())
        with self.assertRaises(OSError):
            self.install()

    def test_nothing_is_unpacked_or_run_without_a_valid_signature(self):
        self.verify.side_effect = package.PackageError('no')
        with patch.object(package, 'contents') as contents, self.assertRaises(package.PackageError):
            self.prepare()
        contents.assert_not_called()
        self.assertEqual(self.commands, [])
        self.assertFalse(job.STAGE.exists() or job.PLAN.exists())

    @unittest.skipUnless(os.name == 'posix', 'The root job checks the owner and mode of the file.')
    def test_the_source_chosen_in_the_console_is_used(self):
        fork = 'https://git.example.org/api/v1/repos/team/proxypermit/releases/latest'
        state = self.root / 'state/session.json'
        state.parent.mkdir()
        settings = console_settings.location(state)
        environment = dict(SESSION_STATE_FILE=str(state), UPDATE_SOURCE='https://old.example.org/latest')
        owner = settings.parent.stat().st_uid
        with patch.object(job.tls.deploy, 'env_values', return_value=environment):
            self.assertEqual(job.source_settings(owner)['host'], 'old.example.org')
            console_settings.write(settings, dict(UPDATE_SOURCE=fork, FLASK_SECRET_KEY='x'))
            self.assertNotIn('FLASK', settings.read_text())
            self.assertEqual(job.source_settings(owner)['source'], fork)
            with self.assertRaises(ValueError):
                job.source_settings(owner + 1)
            console_settings.write(settings, dict(UPDATE_CHECK='false'))
            with self.assertRaises(ValueError):
                job.prepare(self.request, self.base, owner)
            settings.write_text(json.dumps(dict(UPDATE_SOURCE='http://git.example.org/x', UPDATE_CHECK='maybe')))
            self.assertEqual(job.source_settings(owner)['host'], 'old.example.org')
        self.assertEqual(self.commands, [])

    def test_a_stable_installation_never_prepares_a_test_version(self):
        # The console asks for it, and the source did not mark it as a prerelease.
        self.release = {**self.release, 'version': '9.1.0-dev.1'}
        with self.assertRaisesRegex(package.PackageError, 'test version'):
            self.prepare(version='9.1.0-dev.1')
        self.release = {**self.release, 'version': VERSION, 'prerelease': True}
        with self.assertRaisesRegex(package.PackageError, 'test version'):
            self.prepare()
        self.assertEqual(self.commands, [])
        self.assertFalse(job.STAGE.exists() or job.PLAN.exists())
        (self.base / 'current/VERSION').write_text('8.0.0-dev.1\n')
        self.assertEqual(self.prepare()['phase'], 'prepared')

    def test_downgrades_other_versions_and_unsigned_releases_are_refused(self):
        for changes, assets in ((dict(version='8.0.0'), True), (dict(version='7.9.9'), True), (dict(version='9.0.1'), True), ({}, None)):
            self.release['assets'] = self.release['assets'] if assets else None
            with self.subTest(changes=changes), self.assertRaises(package.PackageError):
                self.prepare(**changes)
        self.assertEqual(self.commands, [])

    def test_installation_requires_the_same_administrator_plan_and_version(self):
        self.prepare()
        for changes in (dict(plan='c' * 32), dict(username='other'), dict(version='9.0.1')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.install(**changes)
        with patch.object(job.time, 'time', return_value=time.time() + control.PLAN_LIFETIME + 5), self.assertRaises(ValueError):
            self.install()
        (self.base / 'current/VERSION').write_text('8.0.1\n')
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(len(self.commands), 1)

    def test_an_installer_that_activates_nothing_is_a_failure(self):
        self.prepare()
        self.installs = None
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(job.STAGE.exists())

    def test_web_worker_controls_only_one_fixed_unit(self):
        assets = job.assets(Path('/opt/proxypermit'))
        self.assertEqual(assets[job.SUDOERS], job.RULE)
        self.assertEqual(control.COMMAND[2:], job.RULE.split('NOPASSWD: ')[1].split())
        self.assertEqual(len(assets), 3)


class UpdateJobRouteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        accounts = root / 'accounts.json'
        hashed = generate_password_hash('update job passphrase')
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role + '-v1', role=role)
                                        for role in ('admin', 'manager', 'monitor')}))
        self.job = None
        latest = dict(version=VERSION, url=None, prerelease=False, signed=True)
        for item in (patch.dict(os.environ, UPDATE_CHECK_CACHE=str(root / 'check.json'), DEMO_MODE='true', DEPLOYMENT_MODE='standalone',
                                PROXYPERMIT_ACCESS_SAFETY_FILE=str(root / 'safety.json')),
                     patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts),
                                    SESSION_STATE_FILE=str(root / 'session.json'), AUTH_LOGIN_RATE_LIMIT_ENABLED=False),
                     patch.object(update_check, 'fetch', return_value=latest),
                     patch.multiple(control, REQUEST=root / 'request.json'),
                     patch.object(control, 'job', side_effect=lambda: self.job),
                     patch.object(control, 'unit_busy', return_value=False)):
            item.start()
            self.addCleanup(item.stop)
        obstacle, start = patch.object(control, 'obstacle', return_value=None), patch('app.web.updates.subprocess.run')
        self.obstacle, self.start = obstacle.start(), start.start()
        self.addCleanup(obstacle.stop)
        self.addCleanup(start.stop)

    def login(self, role='admin'):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=role, password='update job passphrase')).status_code, 200)
        with client.session_transaction() as session:
            session['settings_csrf'] = 'isolated-csrf'
        return client

    def post(self, client, token='isolated-csrf', **fields):
        return client.post('/api/updates/job', json={'action': 'prepare', 'version': VERSION, **fields}, headers={'X-CSRF-Token': token})

    def test_only_a_system_administrator_with_the_form_token_starts_a_job(self):
        for role in ('manager', 'monitor'):
            client = self.login(role)
            self.assertEqual(client.get('/api/updates/job').status_code, 403)
            self.assertEqual(self.post(client).status_code, 403)
        self.assertEqual(self.post(self.login(), token='other').status_code, 403)
        self.start.assert_not_called()

    def test_verification_is_queued_once_for_the_offered_signed_release(self):
        client = self.login()
        self.assertEqual(self.post(client, version='9.0.1').status_code, 409)
        self.assertEqual(self.post(client).status_code, 202)
        self.assertEqual(json.loads(control.REQUEST.read_text())['action'], 'prepare')
        self.assertEqual(self.post(client).status_code, 409)
        self.assertEqual([call.args[0] for call in self.start.call_args_list], [control.COMMAND])

    def test_installation_needs_a_verified_plan_confirmation_and_password(self):
        client = self.login()
        install = dict(action='install', confirmed=True, password='update job passphrase')
        self.assertEqual(self.post(client, **install).status_code, 409)
        self.job = dict(id='a' * 32, action='prepare', version=VERSION, phase='prepared', created=1, expires=time.time() + 60)
        self.assertEqual(self.post(client, **{**install, 'confirmed': False}).status_code, 400)
        self.assertEqual(self.post(client, **{**install, 'password': 'wrong'}).status_code, 401)
        self.start.assert_not_called()
        self.assertEqual(self.post(client, **install).status_code, 202)
        stored = control.REQUEST.read_text()
        self.assertEqual(json.loads(stored)['plan'], 'a' * 32)
        self.assertNotIn('passphrase', stored)

    def test_the_reason_a_node_cannot_update_is_shown_and_enforced(self):
        client = self.login()
        self.obstacle.return_value = 'protected-cluster'
        self.assertEqual(client.get('/api/updates/job').get_json()['obstacle'], 'protected-cluster')
        self.assertEqual(self.post(client).status_code, 409)
        self.obstacle.return_value = None
        remote = dict(REMOTE_ADDR='192.0.2.8')
        self.assertEqual(client.get('/api/updates/job', environ_overrides=remote).get_json().get('obstacle'), 'insecure')


class JobStatusTests(unittest.TestCase):
    def test_an_interrupted_job_is_not_shown_as_running(self):
        value = dict(id='a' * 32, action='install', version=VERSION, phase='running', created=1)
        with patch.object(control, 'result', return_value=value), patch.object(control, 'unit_busy', return_value=False):
            self.assertEqual(control.job()['error'], 'interrupted')
        with patch.object(control, 'result', return_value=value), patch.object(control, 'unit_busy', return_value=True):
            self.assertEqual(control.job()['phase'], 'running')

    def test_a_slow_answer_of_systemd_counts_as_busy(self):
        value = dict(id='a' * 32, action='install', version=VERSION, phase='running', created=1)
        with patch.object(control, 'result', return_value=value), \
                patch.object(control.subprocess, 'run', side_effect=subprocess.TimeoutExpired('systemctl', 3)):
            self.assertEqual(control.job()['phase'], 'running')
            self.assertTrue(management_https.unit_busy())


if __name__ == '__main__':
    unittest.main()
