import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import contextmanager, nullcontext, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('installer', Path(__file__).resolve().parents[2] / 'scripts/deploy/install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        # Installer self-tests also run on real protected cluster hosts. Each
        # test supplies its own cluster state rather than using the host profile.
        reservation = patch.object(installer.cluster, 'reserved', return_value=False)
        reservation.start()
        self.addCleanup(reservation.stop)
        # Rollback fixtures must not discover a real node's managed TLS profile.
        from scripts.deploy import management_tls
        tls_state = tempfile.TemporaryDirectory()
        self.addCleanup(tls_state.cleanup)
        tls_folder = patch.object(management_tls, 'FOLDER', Path(tls_state.name) / 'management-tls')
        tls_folder.start()
        self.addCleanup(tls_folder.stop)

    def test_manager_readiness_waits_for_slow_workers_and_has_a_deadline(self):
        with patch.object(installer.time, 'sleep'), patch.object(installer.time, 'monotonic', side_effect=(0, 16)):
            self.assertTrue(installer.wait_manager(Mock(side_effect=(False, True))))
        with patch.object(installer.time, 'sleep'), patch.object(installer.time, 'monotonic', side_effect=(0, 60)):
            self.assertFalse(installer.wait_manager(Mock(return_value=False)))

    def test_a_proxy_that_stops_right_after_its_start_fails_the_installation(self):
        with patch.object(installer, 'proxy_responsive', side_effect=(False, True)), patch.object(installer.time, 'sleep'):
            installer.check_proxy_start('/etc/tinyproxy/tinyproxy.conf')
        with patch.object(installer, 'proxy_responsive', return_value=False), self.assertRaisesRegex(RuntimeError, 'does not answer'):
            installer.check_proxy_start('/etc/tinyproxy/tinyproxy.conf', 0)

    def test_a_failed_package_download_says_what_the_server_needs(self):
        output = "WARNING: Retrying (Retry(total=4))\nERROR: No matching distribution found for flask\nERROR: second\n"
        with patch.object(installer.subprocess, 'run', return_value=Mock(returncode=1, stderr=output)), \
                self.assertRaisesRegex(ValueError, r'pypi\.org and files\.pythonhosted\.org.*pip says: No matching distribution found for flask$'):
            installer.install_requirements('python', Path('requirements/base.txt'))
        with patch.object(installer.subprocess, 'run', return_value=Mock(returncode=2, stderr='')), \
                self.assertRaisesRegex(ValueError, 'pip says: exit status 2$'):
            installer.install_requirements('python', Path('requirements/base.txt'))
        with patch.object(installer.subprocess, 'run', return_value=Mock(returncode=0, stderr='')) as pip:
            installer.install_requirements('python', Path('requirements/base.txt'))
        self.assertEqual(pip.call_args.kwargs['umask'], 0o022)

    def test_apparmor_lets_tinyproxy_read_the_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            profile, local = Path(directory) / 'tinyproxy', Path(directory) / 'local/tinyproxy'
            transaction = installer.Transaction(Path(directory) / 'backup')
            with patch.object(installer, 'APPARMOR_PROFILE', profile), patch.object(installer, 'APPARMOR_LOCAL', local), \
                    patch.object(installer, 'require_trusted_path'), patch.object(installer, 'run_captured') as reload, \
                    patch.object(installer, 'run', return_value=Mock(returncode=0)):
                installer.allow_filter_in_apparmor(transaction)
                self.assertFalse(local.exists())  # No AppArmor on this system.
                local.parent.mkdir()
                local.write_text('/srv/pages/* r,', encoding='utf-8')
                installer.allow_filter_in_apparmor(transaction)
                reload.assert_not_called()  # This system has no profile for Tinyproxy yet.
                self.assertEqual(local.read_text(encoding='utf-8'), '/srv/pages/* r,\n' + installer.APPARMOR_RULE)
                profile.touch()
                installer.allow_filter_in_apparmor(transaction)
                reload.assert_called_once_with('apparmor_parser', '--replace', str(profile))
                self.assertEqual(local.read_text(encoding='utf-8').count(installer.APPARMOR_RULE), 1)
            transaction.restore()
            self.assertEqual(local.read_text(encoding='utf-8'), '/srv/pages/* r,')

    def test_routine_command_output_is_shown_only_when_the_command_fails(self):
        self.assertEqual(installer.APT_ENV['DEBIAN_FRONTEND'], 'noninteractive')
        self.assertEqual(installer.APT_ENV['NEEDRESTART_SUSPEND'], '1')
        script = 'import sys; print("Created symlink"); print("warning", file=sys.stderr); sys.exit(int(sys.argv[1]))'
        error = io.StringIO()
        with patch.object(installer.sys, 'stderr', error), redirect_stdout(io.StringIO()) as output:
            installer.run_captured(installer.sys.executable, '-c', script, '0')
            self.assertEqual((output.getvalue(), error.getvalue()), ('', ''))
            with self.assertRaises(subprocess.CalledProcessError):
                installer.run_captured(installer.sys.executable, '-c', script, '3')
        self.assertIn('Created symlink', error.getvalue())
        self.assertIn('warning', error.getvalue())

    def test_installer_waits_for_another_package_operation(self):
        with patch.object(installer.time, 'sleep') as sleep, redirect_stdout(io.StringIO()) as output:
            installer.wait_for_package_manager(busy=Mock(return_value=False))
            self.assertEqual((output.getvalue(), sleep.call_count), ('', 0))
            installer.wait_for_package_manager(busy=Mock(side_effect=(True, True, True, False)))
            self.assertEqual(sleep.call_count, 2)
            self.assertIn('automatic updates', output.getvalue())
            with self.assertRaisesRegex(ValueError, 'Nothing was installed'):
                installer.wait_for_package_manager(0, busy=Mock(return_value=True))

    @unittest.skipIf(os.name == 'nt', 'POSIX record locks')
    def test_package_locks_of_another_process_are_seen_and_left_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            lock = Path(directory) / 'lock-frontend'
            paths = (str(Path(directory) / 'missing'), str(lock))
            self.assertFalse(installer.package_manager_busy(paths))
            lock.touch()
            self.assertFalse(installer.package_manager_busy(paths))
            script = 'import fcntl, sys; f = open(sys.argv[1], "r+"); fcntl.lockf(f, fcntl.LOCK_EX); print("held", flush=True); sys.stdin.read()'
            with subprocess.Popen([installer.sys.executable, '-c', script, str(lock)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as holder:
                self.assertEqual(holder.stdout.readline(), 'held\n')
                self.assertTrue(installer.package_manager_busy(paths))
                holder.stdin.close()
            self.assertFalse(installer.package_manager_busy(paths))

    def test_uninstall_forgets_only_its_own_units_and_empty_folders(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ('proxypermit.service.d', 'tinyproxy.service.d'):
                (folder / name).mkdir()
            (folder / 'tinyproxy.service.d/override.conf').touch()
            with patch.object(installer, 'run') as command:
                installer.forget_removed_units([folder / 'proxypermit.service.d/20.conf', folder / 'tinyproxy.service.d/20.conf'], folder)
                command.assert_not_called()
                installer.forget_removed_units([folder / 'proxypermit.service'], folder)
                self.assertEqual(command.call_args.args, ('systemctl', 'reset-failed', 'proxypermit.service'))
            self.assertEqual([path.name for path in folder.iterdir()], ['tinyproxy.service.d'])

    def test_recovery_brings_back_a_dropin_folder_that_uninstall_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            dropin = Path(directory) / 'pacemaker.service.d/proxypermit.conf'
            dropin.parent.mkdir()
            dropin.write_text('[Service]\n', encoding='utf-8')
            transaction = installer.Transaction(Path(directory) / 'backup')
            transaction.track(dropin)
            dropin.unlink()
            dropin.parent.rmdir()
            transaction.restore()
            self.assertEqual(dropin.read_text(encoding='utf-8'), '[Service]\n')

    def test_direct_console_plan_requires_tls_scoped_ipv4_and_listener_port(self):
        with tempfile.TemporaryDirectory() as directory:
            options = ['--plan', '--root', directory, '--manager-bind', '192.0.2.10']
            scoped = options + ['--management-cidr', '192.0.2.8/32']
            tls = scoped + ['--manager-tls', 'local-ca']
            with patch('sys.stderr', new_callable=io.StringIO):
                for invalid in (options + ['--manager-tls', 'local-ca'], scoped, tls + ['--management-web-port', '443']):
                    with self.subTest(invalid=invalid):
                        self.assertEqual(installer.main(invalid), 1)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(installer.main(tls), 0)
            plan = json.loads(output.getvalue())
            console = plan['management']
            self.assertEqual((console['bind'], console['port'], console['scheme']), ('192.0.2.10', 8444, 'https'))
            self.assertIn('IP:192.0.2.10', console['certificateNames'])
            self.assertEqual(plan['accessSafety']['webPorts'], [8444])

    @unittest.skipIf(os.name == 'nt', 'The legacy renderer uses Bash.')
    def test_legacy_nginx_renders_one_host_only_or_retirement_hsts_policy(self):
        script = Path(__file__).resolve().parents[2] / 'scripts/deploy/render_nginx_config.sh'
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / 'app.env'
            config = env.with_name('nginx.conf')
            settings = 'NGINX_SSL_CERT=/etc/example/cert.pem\nNGINX_SSL_KEY=/etc/example/key.pem\n'
            flags = 'HSTS_INCLUDE_SUBDOMAINS=true\nHSTS_PRELOAD=true\n'
            for extra, expected in (('', 'max-age=31536000'), ('HSTS_MAX_AGE=000\n' + flags, 'max-age=0'),
                                    ('ENABLE_HSTS=false\n' + flags, None)):
                with self.subTest(extra=extra):
                    env.write_text(settings + extra)
                    subprocess.run(['bash', str(script), str(env), str(config)], check=True, capture_output=True)
                    rendered = config.read_text()
                    policy = [line.strip() for line in rendered.splitlines()
                              if line.lstrip().startswith('add_header Strict-Transport-Security ')]
                    self.assertEqual(policy, [f'add_header Strict-Transport-Security "{expected}" always;'] if expected else [])
                    self.assertIn('proxy_hide_header Strict-Transport-Security;', rendered)
            env.write_text(settings + 'HSTS_MAX_AGE=-1\n')
            invalid = subprocess.run(['bash', str(script), str(env), str(config)], capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn('HSTS_MAX_AGE must contain decimal seconds', invalid.stderr)
            self.assertEqual(config.read_text(), rendered)

    def test_uninstall_preserves_recovery_hook_if_publication_is_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            hook = base / 'policy-recovery.conf'
            hook.write_text('isolated recovery hook', encoding='utf-8')
            plan = {'mode': 'standalone', 'service': 'proxypermit.service', 'paths': [str(hook)]}
            config = installer.TinyproxyConfigStore(base / 'tinyproxy.conf')
            config.backup_dir.mkdir()

            def run(*args):
                if args == ('systemctl', 'disable', '--now', plan['service']):
                    config.pending_path.touch()

            with patch.object(installer.policy_recovery, 'DROP_IN', hook), patch.multiple(
                    installer, require_linux_root=lambda _: None, maintenance_lock=nullcontext,
                    build_uninstall_plan=lambda *_: plan, verify_live_manager=lambda _: None,
                    service_state=lambda _: {'active': True}, restore_auxiliary_services=Mock(),
                    env_values=lambda _: {'TINYPROXY_CONFIG_PATH': str(config.path)}, run=Mock(side_effect=run)):
                with self.assertRaisesRegex(ValueError, 'Recover the interrupted Tinyproxy policy'):
                    installer.uninstall(str(base))
                self.assertEqual(hook.read_text(), 'isolated recovery hook')
                self.assertTrue(config.pending_path.exists())
                installer.restore_auxiliary_services.assert_called_once()
                installer.run.reset_mock()
                with self.assertRaisesRegex(ValueError, 'Recover the interrupted Tinyproxy policy'):
                    installer.uninstall(str(base))
                installer.run.assert_not_called()

    def test_upgrade_rechecks_policy_recovery_before_snapshotting_active_files(self):
        from scripts.deploy import ha_setup

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            config = installer.TinyproxyConfigStore(base / 'tinyproxy.conf')
            filters = installer.TinyproxyConfigStore(base / 'filter.txt')
            lock = Path(str(filters.path) + '.lock')
            lock.touch()
            config.backup_dir.mkdir()
            plan = dict(mode='standalone', action='upgrade', configPath=str(config.path),
                        whitelistPath=str(filters.path), installDir=str(base))
            exists = Path.exists

            @contextmanager
            def freeze(_directory, _lock):
                filters.pending_path.touch()
                yield

            with patch.multiple(installer, require_linux_root=Mock(), maintenance_lock=nullcontext,
                    installed_deployment=Mock(), verify_live_manager=Mock(), _apply_locked=Mock()), \
                    patch.object(Path, 'read_text', return_value='ID=ubuntu\n'), \
                    patch.object(Path, 'exists', lambda path: path == Path('/run/systemd/system') or exists(path)), \
                    patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 3)), \
                    patch.object(ha_setup, 'frozen_proxy_directory', freeze):
                with self.assertRaisesRegex(ValueError, 'Recover the interrupted Tinyproxy policy'):
                    installer.apply(plan, SimpleNamespace(upgrade=True))
                installer._apply_locked.assert_not_called()

    def test_backup_rollback_preserves_policy_and_resumes_current_writers_if_shutdown_is_interrupted(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            stamp = '20261127T120000000001Z'
            backup = base / 'backups' / stamp
            backup.mkdir(parents=True)
            (backup / 'manifest.json').write_text('[]')
            (backup / 'service-state.json').write_text('{"active":false,"enabled":false}')
            config = installer.TinyproxyConfigStore(base / 'tinyproxy.conf')
            config.backup_dir.mkdir()
            manager = 'proxypermit.service'
            timer = 'proxypermit-ha-policy.timer'
            job = 'proxypermit-ha-policy.service'

            def systemctl(command, **_):
                state = 'activating' if command[-1] == job else 'active'
                return subprocess.CompletedProcess(command, 0, stdout=state)

            def run(*command):
                if command == ('systemctl', 'stop', manager):
                    config.pending_path.touch()

            with patch.multiple(installer, require_linux_root=Mock(), maintenance_lock=nullcontext,
                    installed_policy_paths=lambda: (config.path, base / 'filter.txt'), run=Mock(side_effect=run)), \
                    patch.object(subprocess, 'run', side_effect=systemctl) as inspect, \
                    patch.object(installer.Transaction, 'restore') as restore:
                with self.assertRaisesRegex(ValueError, 'Recover the interrupted Tinyproxy policy'):
                    installer.rollback_install(str(base), stamp, execute=True)
                self.assertEqual([entry.args for entry in installer.run.call_args_list], [
                    ('systemctl', 'stop', timer), ('systemctl', 'stop', job), ('systemctl', 'stop', manager),
                ])
                inspect.assert_called_with(['systemctl', 'start', '--no-block', manager, job, timer], check=False)
                self.assertTrue(config.pending_path.exists())
                restore.assert_not_called()
                inspect.reset_mock()
                with self.assertRaisesRegex(ValueError, 'Recover the interrupted Tinyproxy policy'):
                    installer.rollback_install(str(base), stamp, execute=True)
                inspect.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'Directory descriptors require POSIX')
    def test_native_draft_tree_is_validated_without_privileged_recursive_migration(self):
        uid = getattr(os, 'getuid')()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            backups = root / 'drafts'
            backups.mkdir(mode=0o700)
            fixture = backups / 'pending.json'
            fixture.write_text('isolated draft')
            fixture.chmod(0o600)
            installer.validate_native_backups(backups, uid)
            before = fixture.stat()
            fixture.chmod(0o644)
            with self.assertRaisesRegex(ValueError, 'OS review'):
                installer.validate_native_backups(backups, uid)
            self.assertEqual(fixture.stat().st_mode & 0o777, 0o644)
            fixture.chmod(0o600)
            link = backups / 'redirect.json'
            link.symlink_to(fixture)
            with self.assertRaisesRegex(ValueError, 'OS review'):
                installer.validate_native_backups(backups, uid)
            self.assertEqual(fixture.stat().st_uid, before.st_uid)
            self.assertEqual(fixture.read_text(), 'isolated draft')
            with self.assertRaises((OSError, ValueError)):
                installer.validate_native_backups(link, uid)

    def test_fresh_install_prepares_backups_before_unprivileged_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            transaction = installer.Transaction(root / 'transaction')
            backups = root / '.backups'
            ownership = []
            installer.prepare_filter_backups(backups, transaction, 123, 456,
                lambda path, uid, gid: ownership.append((path, uid, gid)))
            self.assertTrue(backups.is_dir())
            self.assertEqual(ownership, [(backups, 123, 456)])
            transaction.restore()
            self.assertFalse(backups.exists())

    @unittest.skipIf(os.name == 'nt', 'Symlink creation requires POSIX')
    def test_filter_backup_symlink_cannot_redirect_privileged_ownership(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'operator-folder'
            target.mkdir()
            backups = root / '.backups'
            backups.symlink_to(target, target_is_directory=True)
            with patch.object(installer.os, 'chown') as chown:
                with self.assertRaises(ValueError):
                    installer.prepare_filter_backups(backups, installer.Transaction(root / 'transaction'), 123, 456, chown)
                chown.assert_not_called()

    def test_a_protected_node_stays_in_service_until_the_release_is_checked(self):
        from app.core.tinyproxy import ConfigError
        from scripts.deploy import cluster_maintenance

        steps, reserved = [], []

        @contextmanager
        def rolling(_health, _install_dir):
            steps.append('reserve')
            if fail == 'reserve':
                raise ConfigError('The other cluster node must be online.')
            reserved.append(True)
            if fail == 'takeover':
                raise ConfigError('The peer did not take over safely.')
            yield
            reserved.clear()
            steps.append('release')

        def ready():
            steps.append('ready')
            if fail == 'ready':
                raise ConfigError('Maintenance requires healthy quorum.')

        def build(_plan, _source, release, log, phases):
            steps.append('build')
            self.assertFalse(reserved)
            release.mkdir(parents=True)
            log.write_text('report', encoding='utf-8')
            phases.next('Checking the release')
            if fail == 'build':
                raise RuntimeError('The release checks failed.')

        for fail, expected, kept in ((None, ['ready', 'build', 'reserve', 'change', 'release'], True), ('ready', ['ready'], False), ('build', ['ready', 'build'], False),
                                     ('reserve', ['ready', 'build', 'reserve'], False), ('takeover', ['ready', 'build', 'reserve'], False), ('change', ['ready', 'build', 'reserve', 'change'], True)):
            steps.clear()
            reserved.clear()
            output = io.StringIO()
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as folder, redirect_stdout(output), \
                    patch.multiple(cluster_maintenance, require_ready=ready, rolling=rolling, load=lambda: reserved[0] if reserved else None), \
                    patch.multiple(installer, build_release=build, installed_deployment=Mock(), verify_live_manager=Mock(), prepare_release_parent=Mock()):
                try:
                    with installer.built_first(dict(installDir=folder), SimpleNamespace(cluster_maintenance=True, rollback=None)) as built:
                        steps.append('change')
                        self.assertEqual((built.release.name, built.log.read_text(encoding='utf-8')), (built.stamp, 'report'))
                        if fail == 'change':
                            raise OSError('disk full')
                except (ConfigError, RuntimeError, OSError) as error:
                    self.assertIsNotNone(fail, error)
                self.assertEqual(steps, expected)
                self.assertEqual(any(Path(folder).glob('releases/*')), kept)
                # Only true when the cluster was left alone.
                self.assertEqual('Nothing was changed' in output.getvalue(), fail in ('build', 'reserve'))

    def test_an_upgrade_builds_first_when_the_packages_for_it_are_present(self):
        def build(_plan, _source, release, _log, _phases):
            release.mkdir(parents=True)
            if fail:
                raise RuntimeError('The release checks failed.')

        upgrade = dict(mode='standalone', action='upgrade')
        for plan, code, expected in ((upgrade, 0, True), (upgrade, 1, False), (dict(upgrade, action='install'), 0, False),
                                     (dict(mode='ha', action='upgrade', managedHa=True), 0, True), (dict(mode='ha', action='upgrade'), 0, False)):
            for fail in (False, True):
                output = io.StringIO()
                with self.subTest(plan=plan, code=code, fail=fail), tempfile.TemporaryDirectory() as folder, redirect_stdout(output), \
                        patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], code)), \
                        patch.multiple(installer, build_release=build, prepare_release_parent=Mock()):
                    context = self.assertRaises(RuntimeError) if fail and expected else nullcontext()
                    with context, installer.built_first(dict(plan, installDir=folder), SimpleNamespace()) as built:
                        self.assertEqual(built is not None, expected)
                    self.assertEqual(any(Path(folder).glob('releases/*')), expected and not fail)
                    self.assertEqual('Nothing was changed' in output.getvalue(), expected and fail)

    def test_cluster_maintenance_is_restricted_to_protected_managed_upgrades(self):
        good = dict(action='upgrade', mode='ha', managedHa=True)
        with patch.object(installer.cluster, 'reserved', return_value=True):
            installer.validate_cluster_upgrade(good, SimpleNamespace(upgrade=True))
            for plan in ({**good, 'mode': 'standalone'}, {**good, 'action': 'install'},
                         {**good, 'ha': {'node': 'a'}}, {**good, 'managedHa': False}):
                with self.assertRaises(ValueError):
                    installer.validate_cluster_upgrade(plan, SimpleNamespace(upgrade=True))
        with patch.object(installer.cluster, 'reserved', return_value=False):
            with self.assertRaises(ValueError):
                installer.validate_cluster_upgrade(good, SimpleNamespace(upgrade=True))
        self.assertEqual(installer.main(['--plan', '--cluster-maintenance']), 1)

    def test_protected_rollback_selects_only_the_current_protected_upgrade_receipt(self):
        stamp = '20261122T120000000002Z'
        root = Path('/opt/proxypermit')
        marker = root / 'installed.json'
        previous = root / 'releases/20261122T120000000001Z'
        current = root / 'releases' / stamp
        installed = dict(mode='ha', release=str(current), backup=str(root / 'backups' / stamp))
        receipt = dict(protectedUpgrade=dict(before=str(previous), after=str(current)))
        with patch.object(installer, 'installed_deployment', return_value=(installed, None, None, marker)), \
                patch.object(installer, 'require_trusted_path'), \
                patch.object(installer.cluster_setup, 'protected', return_value=receipt) as read:
            self.assertEqual(installer.cluster_rollback_release(str(root), stamp), previous)
            read.assert_called_once_with(root / 'backups' / stamp / 'service-state.json', private=True)
            with self.assertRaisesRegex(ValueError, 'currently installed'):
                installer.cluster_rollback_release(str(root), previous.name)
            receipt['protectedUpgrade']['after'] = str(previous)
            with self.assertRaisesRegex(ValueError, 'does not match'):
                installer.cluster_rollback_release(str(root), stamp)
            receipt.clear()
            with self.assertRaisesRegex(ValueError, 'no protected-upgrade record'):
                installer.cluster_rollback_release(str(root), stamp)

    def test_cluster_agent_upgrade_tracks_only_the_previous_release_agent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            previous = root / 'previous.py'
            candidate = root / 'candidate.py'
            agent = root / 'vip'
            previous.write_bytes(b'old agent\r\n')
            candidate.write_bytes(b'new agent\n')
            agent.write_bytes(b'local custom agent\n')
            transaction = installer.Transaction(root / 'backup')
            with patch.object(installer, 'require_trusted_path'):
                installer.upgrade_cluster_agent(transaction, agent, previous, candidate)
                self.assertEqual(agent.read_bytes(), b'local custom agent\n')
                self.assertEqual(transaction.entries, [])

                agent.write_bytes(b'old agent\n')
                installer.upgrade_cluster_agent(transaction, agent, previous, candidate)
                self.assertEqual(agent.read_bytes(), candidate.read_bytes())
                self.assertEqual(len(transaction.entries), 1)
                transaction.restore()
                self.assertEqual(agent.read_bytes(), b'old agent\n')

    def test_detached_cleanup_requires_persistent_service_masks_and_no_local_vip(self):
        from scripts.deploy import ha_resource
        checkpoint = dict(version=1, phase='active', name='node-b', planHash='a' * 64)
        profile = dict(address='192.0.2.10', vip='192.0.2.10/24', interface='ens18')
        with patch.object(installer.cluster_setup, 'protected', return_value=checkpoint), \
                patch.object(installer.socket, 'gethostname', return_value='node-b'), \
                patch.object(ha_resource, 'profile', return_value=profile), \
                patch.object(installer, 'local_ipv4_addresses', return_value={'192.0.2.12'}) as addresses, \
                patch.object(installer, 'run') as run:
            run.return_value.stdout = 'ActiveState=inactive\nUnitFileState=masked\n'
            self.assertEqual(installer.detached_cluster(), (checkpoint, profile))
            self.assertEqual(run.call_count, 4)
            for unsafe in ('ActiveState=active\nUnitFileState=masked\n',
                           'ActiveState=inactive\nUnitFileState=masked-runtime\n',
                           'ActiveState=inactive\nUnitFileState=disabled\n'):
                run.return_value.stdout = unsafe
                with self.assertRaisesRegex(ValueError, 'permanently mask'):
                    installer.detached_cluster()
            run.return_value.stdout = 'ActiveState=inactive\nUnitFileState=masked\n'
            addresses.return_value = {'192.0.2.10', '192.0.2.12'}
            with self.assertRaisesRegex(ValueError, 'still has'):
                installer.detached_cluster()

    def test_detached_uninstall_requires_matching_retirement_and_stopped_proxy(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(installer, 'detached_cluster', return_value=({'planHash': 'a' * 64}, {})), \
                patch.object(installer, 'HA_FIREWALL_STATE', Path(folder) / 'ha-firewall.json'), \
                patch.object(installer.cluster_setup, 'protected') as read, \
                patch.object(installer, 'run') as run:
            run.return_value.stdout = 'ActiveState=inactive\nUnitFileState=disabled\n'
            read.return_value = dict(version=1, planHash='a' * 64)
            installer.require_retired_cluster()
            read.return_value['planHash'] = 'b' * 64
            with self.assertRaisesRegex(ValueError, 'Complete detached HA retirement'):
                installer.require_retired_cluster()
            read.return_value['planHash'] = 'a' * 64
            run.return_value.stdout = 'ActiveState=failed\nUnitFileState=disabled\n'
            with self.assertRaisesRegex(ValueError, 'Complete detached HA retirement'):
                installer.require_retired_cluster()

    def test_detached_retirement_resumes_after_receipt_and_repeats_as_noop(self):
        class PowerLoss(BaseException):
            pass

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            firewall = root / 'ha-firewall.json'
            receipt = root / 'ha-retired.json'
            config = root / 'keepalived.conf'
            topology = installer.ha_topology('b', 'ens18', '192.0.2.11', '192.0.2.12',
                                            '192.0.2.10/24', '192.0.2.0/24', 51)
            firewall.write_text(json.dumps(dict(topology=topology, rules=[])))
            config.write_text(installer.keepalived_text(topology), newline='')
            ufw = (root / 'user.rules', root / 'user6.rules')
            peer_state = (root / 'ha-peer.json', root / 'ha-enrollment.json')
            for path in (*ufw, *peer_state):
                path.write_text('original')
            checkpoint = {'planHash': 'a' * 64, 'ownedRules': []}
            profile = {key: topology[key] for key in ('vip', 'interface')}
            detach = (checkpoint, profile)
            properties = subprocess.CompletedProcess([], 0, stdout='ActiveState=inactive\nUnitFileState=disabled\n')
            original_unlink = Path.unlink

            def interrupted_unlink(path, *args, **kwargs):
                if path == firewall:
                    raise PowerLoss()
                return original_unlink(path, *args, **kwargs)

            def read_receipt(path, *, private):
                self.assertTrue(private)
                return json.loads(path.read_text())

            with (patch.multiple(installer, HA_FIREWALL_STATE=firewall, HA_RETIRED_STATE=receipt,
                                 HA_PEER_STATE=peer_state, KEEPALIVED_CONFIG=config, UFW_RULE_FILES=ufw,
                                 require_linux_root=lambda _: None, maintenance_lock=nullcontext,
                                 detached_cluster=lambda: detach, installed_deployment=lambda *_: ({'mode': 'ha'}, None, None, None),
                                 require_trusted_path=lambda *_, **_kw: None, verify_live_manager=lambda _: None,
                                 service_state=lambda _: {}, manager_values=lambda *_: {}, probe_manager=lambda _: True,
                                 verify_remote_proxy=lambda *_: None, sync_directory=lambda _: None),
                  patch.object(installer.cluster_setup, 'protected', side_effect=read_receipt),
                  patch.object(installer, 'remove_owned_ha_firewall') as remove_rules,
                  patch.object(installer, 'run', return_value=properties) as command):
                with patch.object(Path, 'unlink', interrupted_unlink), self.assertRaises(PowerLoss):
                    installer.retire_ha_node(str(root), detached=True)
                self.assertTrue(firewall.is_file())
                self.assertTrue(receipt.is_file())
                with self.assertRaisesRegex(ValueError, 'Complete detached HA retirement'):
                    installer.require_retired_cluster()
                installer.retire_ha_node(str(root), detached=True)
                self.assertFalse(firewall.exists())
                self.assertFalse(any(path.exists() for path in peer_state))
                self.assertEqual([path.read_text() for path in ufw], ['original', 'original'])
                self.assertTrue(installer.build_ha_retirement_plan(str(root), detached=True)['alreadyRetired'])
                command.reset_mock()
                installer.retire_ha_node(str(root), detached=True)
                command.assert_called_once_with('systemctl', 'show', 'tinyproxy.service',
                                                '--property=ActiveState,UnitFileState', capture_output=True, text=True)
                self.assertEqual(remove_rules.call_count, 2)

    def test_cluster_reservation_blocks_independent_service_mutations(self):
        from app.core import cluster
        with patch.object(cluster, 'reserved', return_value=True), \
                patch.object(installer, 'require_linux_root'), \
                patch.object(installer, 'maintenance_lock', return_value=nullcontext()), \
                patch.object(installer, 'run') as run:
            for action in (lambda: installer.apply({}, None), lambda: installer.uninstall('/opt/proxypermit'),
                           lambda: installer.build_ha_retirement_plan('/opt/proxypermit')):
                with self.assertRaises(ValueError):
                    action()
            run.assert_not_called()

    @unittest.skipUnless(os.name != 'nt' and shutil.which('setfacl'), 'POSIX ACL tools required.')
    def test_recovery_restores_acl_and_its_original_absence(self):
        import subprocess
        from app.core.files import access_acl
        for original_acl in (False, True):
            with self.subTest(original_acl=original_acl), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'native.conf'
                path.write_text('original')
                path.chmod(0o640)
                if original_acl:
                    subprocess.run(['setfacl', '--no-mask', '-m', 'u:42424:r--', str(path)], check=True)
                before = access_acl(path)
                transaction = installer.Transaction(Path(directory) / 'backup')
                transaction.track(path)
                subprocess.run(['setfacl', '--no-mask', '-m', 'u:42425:r--', str(path)], check=True)
                transaction.restore()
                self.assertEqual(access_acl(path), before)
                self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    @unittest.skipUnless(os.name != 'nt' and shutil.which('setfacl'), 'POSIX ACL tools required.')
    def test_reload_acl_does_not_unmask_custom_denied_readers(self):
        import subprocess
        from app.core.files import access_acl
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'native.conf'
            path.write_text('User nobody\n')
            subprocess.run(['setfacl', '-m', 'u:42424:r--,m::---', str(path)], check=True)
            before = access_acl(path)
            with patch.object(installer, 'run') as run:
                with self.assertRaises(ValueError):
                    installer.configure_reload_access(path, path)
            self.assertEqual(access_acl(path), before)
            run.assert_not_called()

    def test_a_new_configuration_fits_the_installed_tinyproxy(self):
        for version, option in (('tinyproxy 1.11.0', 'FilterExtended Yes'), ('tinyproxy 1.10.0', 'FilterExtended Yes'), ('tinyproxy 1.11.1', 'FilterType ere'),
                                ('tinyproxy 1.11.3', 'FilterType ere'), ('tinyproxy 1.12.0', 'FilterType ere'), ('', 'FilterType ere')):
            with self.subTest(version=version):
                text = installer.tinyproxy_text('/etc/tinyproxy/whitelist.txt', None, version)
                self.assertIn(f'\n{option}\n', text)
                self.assertEqual(text.count('FilterType') + text.count('FilterExtended'), 1)
                self.assertEqual('PidFile "/run/tinyproxy/tinyproxy.pid"\n' in text, option.startswith('FilterExtended'))

    @unittest.skipIf(os.name == 'nt', 'POSIX directory and executable permissions.')
    def test_private_source_permissions_do_not_block_runtime_or_expose_existing_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            secret = root / 'existing-secret'
            secret.write_text('isolated test value')
            secret.chmod(0o600)
            release = root / 'new-release'
            module = release / 'app' / 'web'
            module.mkdir(parents=True, mode=0o700)
            code = module / 'manager.py'
            code.write_text('pass\n')
            code.chmod(0o600)
            script = release / 'install.sh'
            script.write_text('#!/bin/sh\n')
            script.chmod(0o700)
            installer.prepare_release_permissions(release)
            self.assertEqual(module.stat().st_mode & 0o777, 0o755)
            self.assertEqual(code.stat().st_mode & 0o777, 0o644)
            self.assertEqual(script.stat().st_mode & 0o777, 0o755)
            self.assertEqual(secret.stat().st_mode & 0o777, 0o600)

    def test_release_copy_keeps_the_settings_example_and_leaves_secrets_out(self):
        with tempfile.TemporaryDirectory() as directory:
            source, release = Path(directory, 'source'), Path(directory, 'release')
            for name in ('app/main.py', '.env', '.env.example', '.env.local', '.env.example.bak', 'key.pem',
                         'accounts.json', '.git/config', 'node_modules/a.js'):
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture')
            shutil.copytree(source, release, ignore=installer.release_ignore)
            self.assertEqual({path.relative_to(release).as_posix() for path in release.rglob('*') if path.is_file()},
                             {'app/main.py', '.env.example'})

    @unittest.skipIf(os.name == 'nt', 'POSIX directory permissions.')
    def test_private_umask_keeps_new_release_ancestors_traversable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            install = root / 'proxypermit'
            release_parent = install / 'releases'
            original = os.umask(0o077)
            try:
                with patch.object(installer, 'require_trusted_path'):
                    installer.prepare_release_parent(release_parent)
                backup = installer.Transaction(install / 'backups' / 'fixture').directory
            finally:
                os.umask(original)
            self.assertEqual(install.stat().st_mode & 0o777, 0o755)
            self.assertEqual(release_parent.stat().st_mode & 0o777, 0o755)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)

    @unittest.skipIf(os.name == 'nt', 'POSIX symlinks.')
    def test_release_permission_normalization_does_not_follow_external_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            secret = root / 'existing-secret'
            secret.write_text('isolated test value')
            secret.chmod(0o600)
            release = root / 'new-release'
            release.mkdir()
            (release / 'unexpected-link').symlink_to(secret)
            with self.assertRaises(ValueError):
                installer.prepare_release_permissions(release)
            self.assertEqual(secret.stat().st_mode & 0o777, 0o600)

    def test_health_helper_upgrade_is_reversible_and_preserves_custom_helpers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'health'
            transaction = installer.Transaction(Path(directory) / 'backup')
            path.write_bytes(installer.LEGACY_KEEPALIVED_HEALTH_TEXT.encode('utf-8'))
            path.chmod(0o755)
            with patch.object(installer, 'require_trusted_path'):
                self.assertTrue(installer.upgrade_health_helper(transaction, path))
                self.assertEqual(path.read_text(), installer.KEEPALIVED_HEALTH_TEXT)
                transaction.restore()
                self.assertEqual(path.read_text(), installer.LEGACY_KEEPALIVED_HEALTH_TEXT)
                path.write_bytes(installer.previous_health_helper_text('/srv/proxy.conf').encode('utf-8'))
                self.assertFalse(installer.upgrade_health_helper(transaction, path))
                self.assertTrue(installer.upgrade_health_helper(transaction, path, '/srv/proxy.conf'))
                self.assertEqual(path.read_text(), installer.health_helper_text('/srv/proxy.conf'))
                self.assertFalse(installer.upgrade_health_helper(transaction, path, '/srv/proxy.conf'))
                path.write_text('#!/bin/sh\nexit 1\n', encoding='utf-8')
                self.assertFalse(installer.upgrade_health_helper(transaction, path))
                self.assertEqual(path.read_text(), '#!/bin/sh\nexit 1\n')
                path.write_bytes(b'\x7fELF\xff')
                self.assertFalse(installer.upgrade_health_helper(transaction, path))
                self.assertEqual(path.read_bytes(), b'\x7fELF\xff')

    def test_recovery_removes_created_tls_directory_without_deleting_unknown_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tls = root / 'tls'
            transaction = installer.Transaction(root / 'backup')
            transaction.track(tls)
            transaction.track(tls / 'cert.pem')
            tls.mkdir()
            (tls / 'cert.pem').write_text('example certificate')
            transaction.restore()
            self.assertFalse(tls.exists())
            tls.mkdir()
            (tls / 'unknown').write_text('operator file')
            with self.assertRaises(OSError):
                transaction.restore()
            self.assertEqual((tls / 'unknown').read_text(), 'operator file')

    @unittest.skipIf(os.name == 'nt', 'The installer manages Linux symlinks and systemd.')
    def test_uninstall_recognizes_units_that_another_release_wrote(self):
        from scripts.deploy import cluster_status, cluster_web, console_update, management_tls, management_tls_web, policy_writer
        base = Path('/opt/proxypermit')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / 'opt/proxypermit').mkdir(parents=True)
            (root / 'opt/proxypermit/installed.json').write_text(json.dumps({'release': '/opt/proxypermit/releases/fixture'}))
            (root / 'opt/proxypermit/current').symlink_to('/opt/proxypermit/releases/fixture')
            unit = root / 'etc/systemd/system/proxypermit.service'
            unit.parent.mkdir(parents=True)
            unit.write_text('WorkingDirectory=/opt/proxypermit/current\n')
            for helper, location in ((cluster_status, base / 'current'), (management_tls, base / 'current'), (management_tls_web, base),
                                     (cluster_web, base), (console_update, base), (policy_writer, base)):
                for path, content in helper.assets(location).items():
                    if not path.as_posix().startswith('/etc/systemd/'):
                        continue
                    target = root / path.as_posix().lstrip('/')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    cases = [(content, True), (content.replace(helper.MARKER, helper.MARKER + '# An earlier version\n'), True),
                             (content.replace(helper.MARKER, '# Administrator\n'), False)]
                    if 'WorkingDirectory=' in content:
                        cases.append((content.replace('/opt/proxypermit', '/srv/other'), False))
                    for text, removed in cases:
                        with self.subTest(path=path.name, removed=removed, text=text[:60]):
                            target.write_text(text, encoding='utf-8', newline='\n')
                            self.assertEqual(str(target) in installer.build_uninstall_plan(root, '/opt/proxypermit')['paths'], removed)

    @unittest.skipIf(os.name == 'nt', 'The installer manages Linux symlinks and systemd.')
    def test_uninstall_is_scoped_and_can_restore_on_failure(self):
        from scripts.deploy import proxmox_fence
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / 'opt/proxypermit'
            base.mkdir(parents=True)
            release = '/opt/proxypermit/releases/fixture'
            marker = base / 'installed.json'
            marker.write_text(json.dumps({'release': release, 'mode': 'ha'}))
            current = base / 'current'
            current.symlink_to(release)
            (base / 'releases' / Path(release).name).mkdir(parents=True)
            unit = root / 'etc/systemd/system/proxypermit.service'
            unit.parent.mkdir(parents=True)
            unit.write_text('WorkingDirectory=/opt/proxypermit/current\n')
            config = root / 'etc/tinyproxy.conf'
            config.write_text('Port 3128\n')
            sudoers = root / 'etc/sudoers.d/proxypermit'
            sudoers.parent.mkdir()
            sudoers.write_text('# Administrator-managed rule\n')
            retained = {
                root / 'etc/ssh/sshd_config.d/99-management.conf': 'Port 22\n',
                root / 'etc/ufw/user.rules': '# ProxyPermit access safety IN - SSH\n',
                root / proxmox_fence.TARGET.as_posix().lstrip('/'): proxmox_fence.content(),
            }
            for path, content in retained.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8')

            plan = installer.build_uninstall_plan(root, '/opt/proxypermit')
            self.assertEqual(plan['paths'], list(map(str, (unit, current, marker))))
            self.assertTrue(current.is_symlink())
            hook = root / installer.policy_recovery.DROP_IN.as_posix().lstrip('/')
            hook.parent.mkdir(parents=True)
            for content, removed in ((installer.policy_recovery.drop_in('/opt/proxypermit'), True),
                                     (installer.policy_recovery.MARKER + '[Service]\n# An earlier version\n', True), ('# Administrator\n', False)):
                hook.write_text(content, encoding='utf-8')
                self.assertEqual(str(hook) in installer.build_uninstall_plan(root, '/opt/proxypermit')['paths'], removed)
            hook.unlink()
            # Optional functions stop with ProxyPermit. Log retention continues, and a file of the administrator stays.
            units = unit.parent
            for name in (*installer.FEATURE_UNITS, 'proxypermit-audit-retention.timer'):
                (units / name).write_text(installer.LOGGING_MARKER + '[Unit]\n', encoding='utf-8')
            (units / installer.FEATURES[0]).write_text('[Unit]\n', encoding='utf-8')
            names = [Path(path).name for path in installer.build_uninstall_plan(root, '/opt/proxypermit')['paths'][3:]]
            self.assertEqual(sorted(names), sorted(set(installer.FEATURE_UNITS) - {installer.FEATURES[0]}))
            names = [Path(path).name for path in installer.build_uninstall_plan(root, '/opt/proxypermit', purge=True)['paths'][3:]]
            self.assertEqual(sorted(names), sorted({*installer.FEATURE_UNITS, 'proxypermit-audit-retention.timer'} - {installer.FEATURES[0]}))
            for name in (*installer.FEATURE_UNITS, 'proxypermit-audit-retention.timer'):
                (units / name).unlink()
            purge = installer.build_uninstall_plan(root, '/opt/proxypermit', purge=True)
            self.assertIn(str(base / 'backups'), purge['purgePaths'])
            self.assertIn(str(root / 'var/log/proxypermit'), purge['purgePaths'])
            self.assertNotIn(str(root / 'etc/proxypermit'), purge['purgePaths'])
            previous = {'active': True, 'enabled': False}
            fragment = subprocess.CompletedProcess([], 0, stdout=(
                'FragmentPath=/etc/systemd/system/proxypermit.service\n'
                f'WorkingDirectory={base}/current\n'
            ))
            with patch.multiple(installer, require_linux_root=lambda _: None, maintenance_lock=nullcontext,
                                build_uninstall_plan=lambda *_: plan, service_state=lambda _: previous):
                foreign = subprocess.CompletedProcess([], 0, stdout='FragmentPath=/run/systemd/system/proxypermit.service\n')
                with patch.object(installer, 'run', return_value=foreign) as command:
                    with self.assertRaisesRegex(ValueError, 'different unit file'):
                        installer.uninstall(str(base))
                    command.assert_called_once()
                self.assertFalse((base / 'backups').exists())
                with patch.object(installer, 'run', side_effect=[
                    fragment, None, subprocess.CalledProcessError(1, 'daemon-reload'), None,
                ]), patch.object(installer, 'restore_auxiliary_services') as restore_services:
                    with self.assertRaises(subprocess.CalledProcessError):
                        installer.uninstall(str(base))
                    restore_services.assert_called_once_with({'proxypermit.service': previous})
                self.assertTrue(current.is_symlink())
                self.assertTrue(unit.is_file())
                self.assertTrue(marker.is_file())
                with patch.object(installer, 'run', side_effect=[fragment, None, None]) as command, \
                        patch.object(installer, 'require_retired_cluster') as detached:
                    installer.uninstall(str(base), detached=True)
                    detached.assert_called_once_with()
                    command.assert_any_call('systemctl', 'disable', '--now', 'proxypermit.service')
                self.assertFalse(current.is_symlink())
                self.assertFalse(unit.exists())
                self.assertFalse(marker.exists())
                self.assertEqual(config.read_text(), 'Port 3128\n')
                self.assertTrue(sudoers.is_file())
                for path, content in retained.items():
                    self.assertEqual(path.read_text(encoding='utf-8'), content)
                self.assertEqual(len(list((base / 'backups').glob('*/manifest.json'))), 2)
            backup = max(path.parent.name for path in (base / 'backups').glob('*/manifest.json'))
            with (
                patch.multiple(installer, require_linux_root=lambda _: None, maintenance_lock=nullcontext,
                               manager_values=lambda *_: {}, probe_manager=lambda _: True),
                patch.object(installer, 'run') as command,
                patch.object(installer.subprocess, 'run') as systemctl,
            ):
                installer.rollback_install(str(base), backup, execute=True)
                command.assert_any_call('systemctl', 'start', 'proxypermit.service')
                systemctl.assert_any_call(['systemctl', 'disable', 'proxypermit.service'], check=False)
            self.assertEqual(os.readlink(current), release)
            self.assertTrue(unit.is_file())
            self.assertTrue(marker.is_file())

    @unittest.skipIf(os.name == 'nt', 'The purge checks Linux mount points.')
    def test_purge_removes_scoped_data_and_leaves_shared_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            pinned = root / 'access-safety.json'
            pinned.write_text('pinned')
            releases = root / 'releases'
            releases.mkdir()
            (releases / 'state').write_text('private')
            (releases / 'link').symlink_to(pinned)
            with self.assertRaisesRegex(ValueError, 'symbolic links'):
                installer.validate_purge_paths([str(releases / 'link')])
            paths = installer.validate_purge_paths([str(releases)])
            with patch.object(installer, 'run') as run:
                installer.purge_data(paths, {'paths': []})
            self.assertFalse(releases.exists())
            self.assertEqual(pinned.read_text(), 'pinned')
            run.assert_any_call('systemctl', 'stop', 'systemd-journald@proxypermit.service',
                                'systemd-journald@proxypermit.socket')

    def test_ha_wizard_prefills_local_address_and_retries_invalid_fields(self):
        from types import SimpleNamespace
        from scripts.deploy.install_terminal import InstallTerminal
        args = SimpleNamespace(ha_node=None, ha_interface=None, ha_node_a=None, ha_node_b=None,
                               ha_vip=None, ha_client_cidr=None, ha_vrid=None)
        row = dict(interface='ens18', address='192.0.2.12', prefix=24, network='192.0.2.0/24', dynamic=False)
        terminal = InstallTerminal()
        with patch.object(terminal, 'choose', side_effect=[1, 0]), \
                patch.object(installer, 'discover_network', return_value=[row]), \
                patch('builtins.input', side_effect=['', '', '192.0.2.12', '192.0.2.11', '192.0.2.10',
                                                     '192.0.2.10/24', '0.0.0.0/0', '192.0.2.0/24', '256', '']):
            ha = installer.wizard_ha(terminal, args)
        self.assertEqual((ha['node'], ha['interface'], ha['local'], ha['peer'], ha['vrid']),
                         ('b', 'ens18', '192.0.2.12', '192.0.2.11', 51))

    def test_ha_purge_accepts_inactive_static_jobs_but_rejects_live_sync(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(installer, 'HA_FIREWALL_STATE', Path(directory) / 'ha-firewall.json'), \
                patch.object(installer, 'service_state') as service:
            static_jobs = {'proxypermit-ha-policy.service', 'whitelist-sync-v2.service'}
            service.side_effect = lambda unit: {'active': False, 'enabled': unit in static_jobs}
            installer.require_ha_purge_ready()
            service.side_effect = lambda unit: {'active': unit in static_jobs, 'enabled': unit in static_jobs}
            with self.assertRaisesRegex(ValueError, 'Retire this HA node'):
                installer.require_ha_purge_ready()

    def test_upgrade_and_uninstall_refuse_an_unmanaged_path(self):
        with tempfile.TemporaryDirectory() as directory:
            for operation in ('--upgrade', '--uninstall'):
                with self.subTest(operation=operation):
                    self.assertEqual(installer.main([operation, '--root', directory]), 1)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_new_ha_plans_both_nodes_with_reciprocal_vrrp(self):
        with tempfile.TemporaryDirectory() as directory:
            for node, local, peer, priority in (('a', '192.0.2.11', '192.0.2.12', 150),
                                                ('b', '192.0.2.12', '192.0.2.11', 100)):
                with self.subTest(node=node):
                    ha = installer.ha_topology(node, 'ens18', '192.0.2.11', '192.0.2.12',
                                               '192.0.2.10/24', '198.51.100.0/24', 51)
                    plan = installer.build_plan(directory, '/opt/proxypermit', 'ha', ha=ha)
                    self.assertEqual(plan['action'], 'install')
                    config = installer.keepalived_text(plan['ha'])
                    self.assertIn(f'unicast_src_ip {local}', config)
                    self.assertIn(f'unicast_peer {{\n        {peer}', config)
                    self.assertIn(f'priority {priority}', config)
                    self.assertIn('192.0.2.10/24 dev ens18', config)
                    self.assertIn('script_user nobody', config)
                    incoming, peer_in, peer_out, policy, vip_check = plan['firewallRules']
                    self.assertEqual(incoming[:12], ['allow', 'in', 'on', 'ens18', 'from', '198.51.100.0/24',
                                                     'to', '192.0.2.10', 'port', '3128', 'proto', 'tcp'])
                    self.assertEqual(peer_in[4:10], ['from', peer, 'to', local, 'proto', 'vrrp'])
                    self.assertEqual(peer_out[4:10], ['from', local, 'to', peer, 'proto', 'vrrp'])
                    self.assertIn(' HA IN - ', peer_in[-1])
                    self.assertIn(' HA OUT - ', peer_out[-1])
                    self.assertEqual(policy[:12], ['allow', 'in' if node == 'a' else 'out', 'on', 'ens18', 'from', '192.0.2.12',
                                                   'to', '192.0.2.11', 'port', '8443', 'proto', 'tcp'])
                    self.assertEqual(vip_check[:10], ['allow', 'out', 'on', 'ens18', 'from', local, 'to', '192.0.2.10', 'port', '3128'])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_keepalived_that_stops_its_own_check_is_accepted_only_without_a_report(self):
        for status, report, accepted in ((0, '', True), (0, 'a note', True), (-15, '', True), (-15, "Unknown keyword 'x'", False),
                                         (5, 'Unknown keyword', False), (5, '', False), (-11, '', False)):
            result = subprocess.CompletedProcess([], status, stdout='', stderr=report)
            with self.subTest(status=status, report=report), patch.object(installer.subprocess, 'run', return_value=result):
                if accepted:
                    installer.check_keepalived('/etc/keepalived/keepalived.conf')
                else:
                    with self.assertRaisesRegex(ValueError, report or 'exit status'):
                        installer.check_keepalived('/etc/keepalived/keepalived.conf')

    def test_a_firewall_without_vrrp_is_refused_with_an_explanation(self):
        for status in (0, 1):
            with self.subTest(status=status), patch.object(installer.subprocess, 'run', return_value=subprocess.CompletedProcess([], status)):
                if status:
                    with self.assertRaisesRegex(ValueError, 'UFW 0.36.2 or later'):
                        installer.require_vrrp_firewall()
                else:
                    installer.require_vrrp_firewall()

    def test_firewall_dry_runs_finish_before_any_rule_is_added(self):
        rules = [['allow', 'in'], ['allow', 'out']]
        existing = subprocess.CompletedProcess([], 0, stdout='')
        with patch.object(installer, 'run', side_effect=[existing, None, subprocess.CalledProcessError(1, 'ufw')]) as command:
            with self.assertRaises(subprocess.CalledProcessError):
                installer.apply_ha_firewall(rules)
            self.assertEqual(command.call_count, 3)
            command.assert_any_call('ufw', '--dry-run', 'allow', 'in', capture_output=True)
            command.assert_any_call('ufw', '--dry-run', 'allow', 'out', capture_output=True)

    def test_firewall_rejects_replacing_an_existing_rule(self):
        existing = subprocess.CompletedProcess([], 0, stdout="ufw allow 3128/tcp comment 'Original'\n")
        changed = subprocess.CompletedProcess([], 0, stdout="ufw allow 3128/tcp comment 'Replacement'\n")
        with patch.object(installer, 'run', side_effect=[existing, None, None, changed]):
            with self.assertRaisesRegex(ValueError, 'existing UFW rule conflicts'):
                installer.apply_ha_firewall([['allow', '3128/tcp', 'comment', 'Replacement']])

    def test_ha_firewall_cleanup_preserves_unrelated_rules(self):
        owned = "ufw allow in from 192.0.2.1 to 192.0.2.2 proto vrrp comment 'ProxyPermit HA IN - Keepalived VRRP from peer'"
        unrelated = 'ufw allow 22/tcp'
        with patch.object(installer, 'ufw_added_rules', side_effect=[{owned, unrelated}, {unrelated}]), \
                patch.object(installer, 'run') as command:
            installer.remove_owned_ha_firewall([owned])
            command.assert_called_once_with('ufw', '--force', 'delete', 'allow', 'in', 'from', '192.0.2.1',
                                            'to', '192.0.2.2', 'proto', 'vrrp', 'comment',
                                            'ProxyPermit HA IN - Keepalived VRRP from peer')

    def test_detached_firewall_cleanup_preserves_pinned_management_rules(self):
        owned = "ufw allow in from 192.0.2.1 to 192.0.2.2 port 5405 proto udp comment 'ProxyPermit cluster IN - Corosync peer'"
        management = "ufw allow in from 192.0.2.3 to any port 22 proto tcp comment 'ProxyPermit access safety IN - SSH'"
        with patch.object(installer, 'ufw_added_rules', side_effect=[{owned, management}, {management}]), \
                patch.object(installer, 'run') as command:
            installer.remove_owned_ha_firewall([owned], include_cluster=True)
            self.assertEqual(command.call_args.args[-1], 'ProxyPermit cluster IN - Corosync peer')
        with patch.object(installer, 'ufw_added_rules', return_value={owned, management}), \
                patch.object(installer, 'run') as command:
            with self.assertRaisesRegex(ValueError, 'firewall rule record is invalid'):
                installer.remove_owned_ha_firewall([owned, management], include_cluster=True)
            command.assert_not_called()

    def test_retirement_refuses_to_stop_services_when_vip_is_local(self):
        plan = {'vip': '192.0.2.10', 'peer': '192.0.2.12'}
        addresses = subprocess.CompletedProcess([], 0, stdout=json.dumps([
            {'addr_info': [{'local': plan['vip']}]},
        ]))
        with (
            patch.multiple(installer, require_linux_root=lambda _: None, maintenance_lock=nullcontext,
                           build_ha_retirement_plan=lambda _, **_options: plan, verify_live_manager=lambda _: None),
            patch.object(installer, 'run', return_value=addresses) as command,
            patch.object(installer.socket, 'create_connection') as connection,
        ):
            with self.assertRaisesRegex(ValueError, 'Move the virtual IP'):
                installer.retire_ha_node('/opt/proxypermit')
            command.assert_called_once_with('ip', '-j', '-4', 'address', 'show', capture_output=True, text=True)
            connection.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'The installer manages Linux ownership and symlinks.')
    def test_privileged_paths_reject_symlinks_and_writable_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / 'runtime'
            runtime.mkdir()
            runtime.chmod(0o777)
            with self.assertRaisesRegex(ValueError, 'root-owned path'):
                installer.require_trusted_path(runtime, directory=True)
            lock = runtime / 'install.lock'
            lock.symlink_to(root / 'target')
            with self.assertRaisesRegex(ValueError, 'root-owned path'):
                installer.require_trusted_path(lock, directory=False)
            self.assertFalse((root / 'target').exists())

    def test_new_ha_rejects_unsafe_or_incomplete_topology(self):
        args = ['a', 'ens18', '192.0.2.11', '192.0.2.12', '192.0.2.10/24', '198.51.100.0/24', 51]
        for index, invalid in ((1, 'ens18\nfoo'), (3, '192.0.2.11'), (4, '203.0.113.5/24'),
                               (5, '0.0.0.0/0'), (6, 256)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                values = args.copy()
                values[index] = invalid
                installer.ha_topology(*values)
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            installer.build_plan(directory, '/opt/proxypermit', 'ha')

    def test_upgrades_append_only_settings_that_change(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / '.env'
            legacy = '# Local settings\nAPP_SERVER=granian\nDEPLOYMENT_MODE=standalone\nFLASK_SECRET_KEY=keep-me\n'
            env.write_text(legacy)
            unchanged = dict(APP_SERVER='granian', DEPLOYMENT_MODE='standalone')
            self.assertEqual(installer.migrated_env(legacy, installer.env_values(env), unchanged), legacy)
            changed = installer.migrated_env(legacy, installer.env_values(env), {**unchanged, 'APP_SERVER': 'gunicorn', 'LOG_IP_MODE': 'masked'})
            self.assertTrue(changed.startswith(legacy.rstrip()))
            self.assertEqual(changed[len(legacy.rstrip()):], '\n\n# ProxyPermit installer migration\nAPP_SERVER=gunicorn\nLOG_IP_MODE=masked\n')
            env.write_text(changed)
            self.assertEqual(installer.migrated_env(changed, installer.env_values(env), {'APP_SERVER': 'gunicorn'}), changed)
            self.assertEqual(installer.migrated_env('', {}, {'APP_SERVER': 'granian'}), '\n\n# ProxyPermit installer migration\nAPP_SERVER=granian\n')

    def test_fresh_plan_is_standalone_and_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            plan = installer.build_plan(directory, '/opt/proxypermit')
            self.assertEqual(plan['mode'], 'standalone')
            self.assertEqual(plan['action'], 'install')
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_plan_announces_reload_only_when_it_will_be_enabled(self):
        def reload_plan(files):
            with tempfile.TemporaryDirectory() as directory:
                for name, content in files.items():
                    path = Path(directory) / name
                    path.parent.mkdir(parents=True)
                    path.write_text(content, encoding='utf-8')
                plan = installer.build_plan(directory, '/opt/proxypermit')
                return (any('read-only ACLs' in step for step in plan['steps']),
                        any('enabled for this new installation' in note for note in plan['notes']))
        environment = 'etc/proxypermit/.env'
        self.assertEqual(reload_plan({}), (True, True))
        self.assertEqual(reload_plan({'etc/tinyproxy/tinyproxy.conf': 'Port 3128\n'}), (False, False))
        self.assertEqual(reload_plan({environment: 'DEPLOYMENT_MODE=standalone\n'}), (False, False))
        self.assertEqual(reload_plan({environment: 'TINYPROXY_RELOAD_ENABLED=true\n'}), (True, False))

    def test_unattended_http_console_and_http_upgrades_get_migration_guidance(self):
        with tempfile.TemporaryDirectory() as directory:
            def notes(*options):
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(installer.main(['--plan', '--root', directory, *options]), 0)
                return ' '.join(json.loads(output.getvalue())['notes'])
            self.assertIn('Without --manager-tls the console uses HTTP on loopback', notes())
            for choice in ('http', 'local-ca'):
                self.assertNotIn('Without --manager-tls', notes('--manager-tls', choice))
            env = Path(directory) / 'opt/proxypermit/.env'
            env.parent.mkdir(parents=True)
            base = 'FLASK_SECRET_KEY=keep-me\nDEPLOYMENT_MODE=standalone\n'
            for extra, guided in (('MANAGER_SCHEME=http\n', True), ('', True), ('MANAGER_SCHEME=https\n', False),
                                  ('GUNICORN_USE_TLS=true\n', False), ('PROXY_FIX_ENABLED=true\n', False),
                                  ('NGINX_SSL_CERT=/etc/example/cert.pem\n', False)):
                with self.subTest(extra=extra):
                    env.write_text(base + extra)
                    plan = installer.build_plan(directory, '/opt/proxypermit')
                    self.assertEqual(plan['action'], 'upgrade')
                    self.assertEqual(any('console still uses HTTP' in note for note in plan['notes']), guided)

    def test_existing_ha_topology_is_discovered_and_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / 'opt/proxypermit/.env'
            env.parent.mkdir(parents=True)
            content = 'NODE0_ADDRESS=192.0.2.1\nNODE1_ADDRESS=192.0.2.2\nFLASK_SECRET_KEY=keep-me\n'
            env.write_text(content)
            plan = installer.build_plan(directory, '/opt/proxypermit')
            self.assertEqual(plan['mode'], 'ha')
            self.assertEqual(plan['action'], 'upgrade')
            self.assertEqual(env.read_text(), content)
            with self.assertRaises(ValueError):
                installer.build_plan(directory, '/opt/proxypermit', 'standalone')

    def test_rollback_restores_existing_and_removes_new_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old, new = root / 'old.conf', root / 'new.conf'
            old.write_text('before')
            transaction = installer.Transaction(root / 'backup')
            transaction.track(old)
            transaction.track(new)
            old.write_text('after')
            new.write_text('new')
            transaction.restore()
            self.assertEqual(old.read_text(), 'before')
            self.assertFalse(new.exists())

    def test_standalone_service_uses_account_and_loopback(self):
        service = installer.service_text('/opt/proxypermit/current', 'standalone', '127.0.0.1', 8080)
        self.assertIn('User=proxypermit', service)
        self.assertIn('GUNICORN_BIND=127.0.0.1:8080', service)

    def test_upgrade_preserves_existing_nginx_socket_or_tls_binding(self):
        service = installer.service_text('/opt/proxypermit/current', 'ha', '127.0.0.1', 8080, preserve_binding=True)
        self.assertNotIn('Environment=GUNICORN_BIND=', service)
        self.assertNotIn('Environment=GUNICORN_USE_TLS=', service)

    def test_invalid_rollback_path_is_rejected(self):
        with self.assertRaises(ValueError):
            installer.rollback_install('/opt/proxypermit', '../../etc')

    def test_server_selection_is_explicit_and_preserved_on_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / 'etc/proxypermit/.env'
            env.parent.mkdir(parents=True)
            env.write_text('APP_SERVER=granian\n')
            self.assertEqual(installer.build_plan(directory, '/opt/proxypermit')['server'], 'granian')
            self.assertEqual(installer.build_plan(directory, '/opt/proxypermit', requested_server='gunicorn')['server'], 'gunicorn')

    def test_binding_from_old_systemd_unit_survives_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            env, unit = Path(directory) / '.env', Path(directory) / 'service'
            env.write_text('APP_SERVER=granian\n')
            unit.write_text('Environment=GUNICORN_BIND=127.0.0.1:8098\nEnvironment=GUNICORN_USE_TLS=false\n')
            self.assertEqual(installer.manager_values(env, unit)['GUNICORN_BIND'], '127.0.0.1:8098')
            env.write_text('GUNICORN_BIND=unix:/run/proxypermit/app.sock\n')
            self.assertEqual(installer.manager_values(env, unit)['GUNICORN_BIND'], 'unix:/run/proxypermit/app.sock')


if __name__ == '__main__':
    unittest.main()
