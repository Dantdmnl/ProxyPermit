"""Anti-lockout boundaries, local HA exceptions and protected UFW ownership."""
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from unittest.mock import Mock
import io
from contextlib import redirect_stdout

from app.core.access_safety import ensure_access, firewall_rules, protect_configuration, without_safety
from app.core.ha_policy import baseline, merge_policy, portable_config
from app.core.tinyproxy import ConfigError
from scripts.deploy import access_safety as deployment
from scripts.deploy.install import Transaction
from scripts.deploy import install


class AccessSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'safety.json'
        self.environment = patch.dict(os.environ, PROXYPERMIT_ACCESS_SAFETY_FILE=str(self.path), DEMO_MODE='true')
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.profile = dict(version=1, managementNetworks=['192.0.2.8/32'],
                            proxyNetworks=['127.0.0.1/32', '192.0.2.8/32', '::1/128'],
                            sshPorts=[22], webPorts=[443], proxyPort=3128, listeners=['0.0.0.0'])
        self.path.write_text(json.dumps(self.profile), encoding='utf-8')
        self.original = 'Port 3128\nListen 0.0.0.0\nAllow 198.51.100.0/24\nDeny 0.0.0.0/0\n'
        self.safe = protect_configuration(self.original, self.profile)

    def test_protected_prefix_and_binding_changes_cannot_lock_out_management(self):
        ensure_access(self.safe)
        for change in (self.original, self.safe.replace('Port 3128', 'Port 4000'),
                       self.safe.replace('Listen 0.0.0.0', 'Listen 127.0.0.1'),
                       'Deny 192.0.2.8\n' + self.safe,
                       self.safe.replace('Allow 192.0.2.8/32\n', '')):
            with self.assertRaises(ConfigError):
                ensure_access(change)

    def test_local_exceptions_survive_shared_policy_and_do_not_change_replication_baseline(self):
        self.assertEqual(without_safety(self.safe), self.original)
        self.assertEqual(baseline(self.safe, '# rules\n'), baseline(self.original, '# rules\n'))
        self.assertEqual(portable_config(self.safe), portable_config(self.original))
        updated = merge_policy(self.safe, 'Allow 203.0.113.0/24\nDeny 0.0.0.0/0\n')
        ensure_access(updated)
        self.assertIn('Allow 192.0.2.8/32', updated)
        self.assertIn('Allow 203.0.113.0/24', updated)
        # A shared setting before the local block must not move shared ACLs
        # ahead of the fixed management exception during reconciliation.
        updated = merge_policy('Timeout 600\n' + self.safe,
                               'Timeout 500\nDeny 0.0.0.0/0\n')
        ensure_access(updated)
        self.assertLess(updated.index('Allow 192.0.2.8/32'), updated.index('Deny 0.0.0.0/0'))

    def test_firewall_exceptions_are_narrow_additive_and_not_owned_by_ha_cleanup(self):
        rules = firewall_rules(self.profile)
        self.assertEqual(len(rules), 3)
        for rule in rules:
            self.assertEqual(rule[:3], ['prepend', 'allow', 'in'])
            self.assertIn('192.0.2.8/32', rule)
            self.assertTrue(rule[-1].startswith('ProxyPermit SAFETY IN - '))
            self.assertFalse(rule[-1].startswith('ProxyPermit HA '))
        self.assertEqual({rule[rule.index('port') + 1] for rule in rules}, {'22', '443', '3128'})
        safety = "ufw allow in from 192.0.2.8 to any port 22 proto tcp comment 'ProxyPermit SAFETY IN - SSH management'"
        with patch.object(install, 'ufw_added_rules', return_value={safety}), patch.object(install, 'run') as command:
            with self.assertRaises(ValueError):
                install.remove_owned_ha_firewall([safety])
            command.assert_not_called()

    def test_unconfigured_installs_are_compatible_and_broad_profiles_fail_closed(self):
        self.path.unlink()
        ensure_access(self.original)
        with self.assertRaises(ConfigError):
            ensure_access(self.safe)

        self.profile['managementNetworks'] = ['0.0.0.0/0']
        self.path.write_text(json.dumps(self.profile), encoding='utf-8')
        with self.assertRaises(ConfigError):
            ensure_access(self.safe)

    def test_installer_checks_all_rules_before_applying_and_can_restore_profile_and_config(self):
        root = Path(self.temporary.name)
        config, filters = root / 'tinyproxy.conf', root / 'filter.txt'
        config.write_text(self.original, encoding='utf-8')
        filters.write_text('# example\n', encoding='utf-8')
        self.path.unlink()
        ufw = [root / 'user.rules', root / 'user6.rules']
        for path in ufw:
            path.write_text('# existing firewall\n', encoding='utf-8')
        host = SimpleNamespace(run=Mock(), require_trusted_path=Mock(), chown=Mock(), UFW_RULE_FILES=ufw)
        args = SimpleNamespace(management_cidr=['192.0.2.8/32'], management_ssh_port=[22], management_web_port=[443], manager_port=8080)
        transaction = Transaction(root / 'backup')
        transaction.track(config)
        with patch.object(deployment, 'PROFILE', self.path):
            self.assertTrue(deployment.configure(host, transaction, config, filters, args, {}, 0))
        ensure_access(config.read_text())
        commands = [call.args for call in host.run.call_args_list]
        self.assertEqual(len(commands), 6)
        self.assertTrue(all(command[:2] == ('ufw', '--dry-run') for command in commands[:3]))
        self.assertTrue(all(command[:2] == ('ufw', 'prepend') for command in commands[3:]))
        transaction.restore()
        self.assertFalse(self.path.exists())
        self.assertEqual(config.read_text(), self.original)

    def test_firewall_validation_failure_preserves_configuration_and_profile(self):
        root = Path(self.temporary.name)
        config, filters = root / 'tinyproxy.conf', root / 'filter.txt'
        config.write_text(self.safe, encoding='utf-8')
        filters.write_text('# example\n', encoding='utf-8')
        previous = self.path.read_bytes()
        host = SimpleNamespace(run=Mock(side_effect=ValueError('Firewall rejected rule')),
                               require_trusted_path=Mock(), chown=Mock(), UFW_RULE_FILES=[])
        args = SimpleNamespace(management_cidr=['198.51.100.8/32'], management_ssh_port=[2222],
                               management_web_port=[8443], manager_port=8080)
        with patch.object(deployment, 'PROFILE', self.path):
            with self.assertRaisesRegex(ValueError, 'Firewall rejected'):
                deployment.configure(host, Transaction(root / 'backup'), config, filters, args, {}, 0)
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(config.read_text(), self.safe)
        self.assertEqual(host.run.call_args.args[:2], ('ufw', '--dry-run'))
        host.chown.assert_not_called()

    def test_non_root_wizard_keeps_reviewed_access_sources_and_real_host_ports(self):
        args = SimpleNamespace(install_dir='/opt/proxypermit', admin_user='admin', manager_port=8080,
                               manager_bind='127.0.0.1', manager_tls=None, manager_name=[], manager_cert=None,
                               manager_key=None, management_cidr=None, management_ssh_port=None,
                               management_web_port=None, enable_ufw=False)
        plan = dict(action='install', mode='standalone', server='gunicorn', steps=[], notes=[])
        terminal = Mock()
        terminal.choose.side_effect = [0, 1, 0, 1, 1, 1, 1]
        terminal.ask.side_effect = ['admin', '/root/fullchain.pem', '/root/privkey.pem', 8444, '192.0.2.8/32', 2222, 443]
        output = io.StringIO()
        with patch.object(install, 'InstallTerminal', return_value=terminal), \
                patch.object(install, 'build_plan', return_value=plan), \
                patch.object(install, 'wizard_sudo', return_value=7) as sudo, \
                patch.object(install.sys, 'platform', 'linux'), \
                patch.object(install.os, 'geteuid', return_value=1000, create=True), \
                patch.dict(os.environ, SSH_CONNECTION=''), redirect_stdout(output):
            self.assertEqual(install.run_wizard(args), 7)
        sudo.assert_called_once_with('--mode', 'standalone', '--server', 'granian', '--install-dir', '/opt/proxypermit',
                                     '--reviewed-action', 'install', '--apply', '--admin-user=admin', '--manager-port', '8444',
                                     '--manager-tls', 'custom', '--manager-cert', '/root/fullchain.pem', '--manager-key', '/root/privkey.pem',
                                     '--management-cidr', '192.0.2.8/32', '--management-ssh-port', '2222',
                                     '--management-web-port', '443', '--enable-ufw')
        self.assertIsNone(terminal.ask.call_args_list[4].args[1])

    def test_upgrade_wizard_discards_selected_server_and_reads_the_host_again(self):
        args = SimpleNamespace(install_dir='/opt/proxypermit', manager_bind='127.0.0.1',
                               manager_tls=None, manager_cert=None, manager_key=None, manager_name=[])
        detected = dict(action='upgrade', mode='standalone', server='gunicorn')
        terminal = Mock()
        terminal.choose.side_effect = [1, 3, 0, 0]
        with patch.object(install, 'InstallTerminal', return_value=terminal), \
                patch.object(install, 'build_plan', side_effect=[detected, {**detected, 'server': 'granian'}, detected, detected]) as build, \
                patch.object(install, 'apply') as apply, patch.object(install, 'wizard_sudo') as sudo, redirect_stdout(io.StringIO()):
            self.assertEqual(install.run_wizard(args), 0)
        self.assertIn('Discard plan and start over', terminal.choose.call_args_list[1].args[1])
        self.assertEqual(terminal.choose.call_args_list[2].kwargs['default'], 0)
        self.assertEqual([call.args for call in build.call_args_list], [
            ('/', '/opt/proxypermit'), ('/', '/opt/proxypermit', 'standalone', 'granian', None),
            ('/', '/opt/proxypermit'), ('/', '/opt/proxypermit', 'standalone', 'gunicorn', None),
        ])
        apply.assert_not_called()
        sudo.assert_not_called()

    def test_ufw_activation_requires_current_ssh_access(self):
        args = SimpleNamespace(enable_ufw=True, management_cidr=['192.0.2.0/24'], management_ssh_port=[22])
        with patch.dict(os.environ, SSH_CONNECTION='192.0.2.8 40001 192.0.2.10 2222'):
            with self.assertRaisesRegex(ValueError, 'current SSH connection'):
                install.validate_ufw_activation({'action': 'install'}, args)
            args.management_ssh_port.append(2222)
            install.validate_ufw_activation({'action': 'install'}, args)
            with self.assertRaisesRegex(ValueError, 'fresh installation'):
                install.validate_ufw_activation({'action': 'upgrade'}, args)

    def test_wizard_switches_ports_and_clears_certificate_fields_when_returning_to_http(self):
        args = SimpleNamespace(admin_user='admin', manager_bind='127.0.0.1', manager_port=8444, manager_tls='custom', manager_name=[],
                               manager_cert='/root/cert.pem', manager_key='/root/key.pem',
                               management_cidr=['192.0.2.8/32'], management_ssh_port=[2222], management_web_port=[8444])
        ui = install.InstallTerminal()
        with patch.object(ui, 'choose', return_value=0), patch.object(install, 'console_port_available', return_value=True), \
                patch('builtins.input', side_effect=[''] * 5):
            install.wizard_management(ui, args)
        self.assertEqual((args.manager_tls, args.manager_port, args.management_web_port), ('http', 8080, [8080]))
        self.assertIsNone(args.manager_cert)
        self.assertIsNone(args.manager_key)

    def test_fresh_wizard_suggests_local_https_and_matching_management_port(self):
        args = SimpleNamespace(admin_user='admin', manager_bind='127.0.0.1', manager_port=8080, manager_tls=None, manager_name=[],
                               manager_cert=None, manager_key=None, management_cidr=['192.0.2.8/32'],
                               management_ssh_port=[22], management_web_port=None)
        ui = install.InstallTerminal()
        with patch.object(install, 'console_port_available', return_value=True), \
                patch('builtins.input', side_effect=[''] * 9):
            install.wizard_management(ui, args)
        self.assertEqual((args.manager_tls, args.manager_port, args.management_web_port), ('local-ca', 8444, [8444]))

    def test_direct_wizard_uses_host_address_and_never_asks_about_http(self):
        args = SimpleNamespace(admin_user='admin', manager_bind='127.0.0.1', manager_port=8080, manager_tls=None,
                               manager_name=[], manager_cert=None, manager_key=None, management_cidr=None,
                               management_ssh_port=None, management_web_port=None)
        ui = install.InstallTerminal()
        with patch.object(ui, 'choose', side_effect=[1, 0]) as choose, \
                patch.object(install, 'console_port_available', return_value=True) as available, \
                patch.object(install, 'local_ipv4_addresses', return_value={'127.0.0.1', '169.254.1.1', '192.0.2.10'}), \
                patch.dict(os.environ, SSH_CONNECTION='192.0.2.8 40100 192.0.2.10 22'), \
                patch('builtins.input', side_effect=[''] * 6), redirect_stdout(io.StringIO()):
            install.wizard_management(ui, args)
        self.assertEqual([call.args[0] for call in choose.call_args_list], ['Management console access', 'HTTPS certificate'])
        self.assertEqual((args.manager_bind, args.manager_port, args.manager_tls), ('192.0.2.10', 8444, 'local-ca'))
        self.assertEqual((args.management_cidr, args.management_web_port), (['192.0.2.8/32'], [8444]))
        available.assert_called_with(8444, '192.0.2.10')

    def test_ufw_activation_preserves_active_firewall_and_requires_restrictive_inbound_policy(self):
        config = self.path.with_name('ufw.conf')
        defaults = self.path.with_name('defaults')
        defaults.write_text('DEFAULT_INPUT_POLICY="ACCEPT"\n', encoding='utf-8')
        config.write_text('ENABLED=yes\n', encoding='utf-8')
        transaction = Mock()
        with patch.multiple(install, UFW_CONFIG=config, UFW_DEFAULTS=defaults, require_trusted_path=Mock()):
            self.assertFalse(install.prepare_ufw_activation(transaction))
            config.write_text('ENABLED=no\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'deny or reject'):
                install.prepare_ufw_activation(transaction)
            transaction.track.assert_not_called()
            defaults.write_text('DEFAULT_INPUT_POLICY="DROP"\n', encoding='utf-8')
            self.assertTrue(install.prepare_ufw_activation(transaction))
        transaction.track.assert_called_once_with(config)

    def test_a_port_is_free_as_soon_as_nothing_listens_on_it(self):
        with socket.create_server(('127.0.0.1', 0)) as server:
            port = server.getsockname()[1]
            self.assertFalse(install.console_port_available(port))
            client = socket.create_connection(('127.0.0.1', port), 5)
            accepted, _ = server.accept()
            accepted.close()  # The server closes first, so its side of the connection lingers.
            self.assertEqual(client.recv(1), b'')
            client.close()
        self.assertTrue(install.console_port_available(port))
