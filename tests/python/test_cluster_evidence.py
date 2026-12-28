"""Status is derived from quorum, TLS witness and resource evidence, never secrets."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app.core.cluster_evidence import summarize, xml, fencing_coverage
from app.core import cluster
from scripts.deploy import cluster_status
from xml.etree import ElementTree as ET

CIB = '''<cib><configuration><nodes><node id="1" uname="node-a"/><node id="2" uname="node-b"/></nodes><crm_config><cluster_property_set>
<nvpair name="stonith-enabled" value="true"/>
<nvpair name="startup-fencing" value="true"/>
<nvpair name="no-quorum-policy" value="stop"/>
</cluster_property_set></crm_config><resources>
<primitive id="fencer" class="stonith" type="fence_xvm"><instance_attributes>
<nvpair name="pcmk_host_check" value="static-list"/>
<nvpair name="pcmk_host_list" value="node-a node-b"/>
<nvpair name="pcmk_host_map" value="node-a:vm-a;node-b:vm-b"/>
<nvpair name="password" value="private-fixture-value"/></instance_attributes></primitive>
<primitive id="proxypermit-vip" class="ocf" provider="proxypermit" type="vip">
<meta_attributes><nvpair name="requires" value="fencing"/></meta_attributes></primitive>
</resources></configuration></cib>'''
MONITOR = '''<crm_mon><summary><current_dc present="true" with_quorum="true"/></summary><resources>
<resource id="fencer" resource_agent="stonith:fence_xvm" active="true" failed="false" managed="true"/>
<resource id="proxypermit-vip" active="true" managed="true" nodes_running_on="1">
<node name="node-a"/></resource></resources></crm_mon>'''
DEVICE = 'Expected votes:\t3\nState:\tConnected\nTLS active:\tYes (client certificate sent)\n'
CRYPTO = 'totem.crypto_cipher (str) = aes256\ntotem.crypto_hash (str) = sha256\n'
QUORUM = 'Quorate:          Yes\nExpected votes:   3\nQuorum:           2  \nFlags:            Quorate WaitForAll Qdevice \n'


class ClusterEvidenceTests(unittest.TestCase):
    def evidence(self, cib=CIB, monitor=MONITOR, device=DEVICE, crypto=CRYPTO, local=True,
                 node='node-a', quorum=QUORUM, native_credential='unknown'):
        return summarize(cib, monitor, device, crypto, local, node, quorum_text=quorum,
                         native_credential=native_credential)

    def test_healthy_local_and_peer_ownership(self):
        self.assertEqual(self.evidence()['state'], 'protected')
        peer = self.evidence(local=False, node='node-b')
        self.assertEqual(peer['state'], 'protected')
        self.assertNotIn('private-fixture-value', json.dumps(peer))
        self.assertNotIn('password', json.dumps(peer))

    def test_a_lost_owner_that_fencing_did_not_confirm_is_not_protected(self):
        def nodes(**owner):
            attributes = ' '.join(f'{key}="{value}"' for key, value in dict(dict(online='true', unclean='false'), **owner).items())
            return MONITOR.replace('<resources>', f'<nodes><node name="node-a" {attributes}/><node name="node-b" online="true"/></nodes><resources>', 1)
        seen = self.evidence(monitor=nodes(), local=False, node='node-b')
        self.assertEqual((seen['state'], seen['standby']), ('protected', 'available'))
        self.assertNotIn('ownerLost', seen)
        for owner in ({'online': 'false', 'unclean': 'true'}, {'unclean': 'true'}, {'online': 'false'}):
            seen = self.evidence(monitor=nodes(**owner), local=False, node='node-b')
            self.assertEqual((seen['state'], seen['ownerLost']), ('degraded', True))
            self.assertNotIn('standby', seen)

    def test_missing_quorum_witness_or_encryption_is_degraded(self):
        for values in ({'monitor': MONITOR.replace('with_quorum="true"', 'with_quorum="false"')},
                       {'device': DEVICE.replace('Connected', 'Disconnected')},
                       {'device': DEVICE.replace('Yes (client certificate sent)', 'No')},
                       {'crypto': CRYPTO.replace('aes256', 'none')},
                       {'cib': CIB.replace('name="stonith-enabled" value="true"', 'name="stonith-enabled" value="false"')},
                       {'cib': CIB.replace('value="stop"', 'value="ignore"')}):
            with self.subTest(values=values):
                self.assertEqual(self.evidence(**values)['state'], 'degraded')

    def test_known_fencer_failure_is_not_healthy(self):
        monitor = MONITOR.replace('resource_agent="stonith:fence_xvm" active="true" failed="false"',
                                  'resource_agent="stonith:fence_xvm" active="false" failed="true"')
        self.assertEqual(self.evidence(monitor=monitor)['state'], 'degraded')

    def test_stale_qdevice_vote_count_is_checked_against_live_votequorum(self):
        rejoined = DEVICE.replace('votes:\t3', 'votes:\t2')
        self.assertEqual(self.evidence(device=rejoined)['state'], 'protected')
        for unsafe in ('', QUORUM.replace('votes:   3', 'votes:   2'), QUORUM.replace(' Qdevice', ''),
                       QUORUM.replace('Quorate:          Yes', 'Quorate:          No')):
            self.assertEqual(self.evidence(device=rejoined, quorum=unsafe)['state'], 'degraded')
        self.assertEqual(self.evidence(device=rejoined.replace('client certificate sent', 'no client certificate'))['state'], 'degraded')

    def test_reports_active_wait_for_all_without_confusing_it_with_the_configured_flag(self):
        waiting = CRYPTO + 'runtime.votequorum.wait_for_all_status (u8) = 1\n'
        blocked = QUORUM.replace('Quorate:          Yes', 'Quorate:          No').replace(
            'Quorum:           2  ', 'Quorum:           2 Activity blocked')
        evidence = self.evidence(crypto=waiting, quorum=blocked)
        self.assertTrue(evidence['waitingForAll'])
        self.assertFalse(evidence['quorate'])
        self.assertTrue(evidence['witnessConnected'])
        for sample in (CRYPTO, waiting.replace('= 1', '= 0')):
            self.assertNotIn('waitingForAll', self.evidence(crypto=sample, quorum=blocked))
        self.assertNotIn('waitingForAll', self.evidence(crypto=waiting))

    def test_partial_cluster_evidence_explains_pacemaker_failure_without_claiming_safety(self):
        quorum = QUORUM.replace('Quorate:          Yes', 'Quorate:          No')
        cmap = CRYPTO + 'runtime.votequorum.wait_for_all_status (u8) = 1\n'
        with patch.object(cluster_status.cluster, 'reserved', return_value=True), \
                patch.multiple(cluster_status.ha_resource, profile=lambda: {}, validate_service=lambda: None,
                               owns_vip=lambda _: False), patch.object(cluster_status, 'command') as run:
            run.side_effect = [quorum, cmap, CIB, subprocess.CalledProcessError(1, 'crm_mon', stderr='private fixture')]
            unavailable = cluster_status.evidence()
            self.assertEqual(unavailable['state'], 'unknown')
            self.assertEqual(unavailable['evidenceUnavailable'], 'pacemaker')
            self.assertTrue(unavailable['waitingForAll'])
            self.assertFalse(unavailable['policySafe'] or unavailable['fencingReady'])
            self.assertNotIn('private fixture', json.dumps(unavailable))
            run.side_effect = [quorum, cmap, '<cib>', MONITOR, 'node-a', DEVICE]
            malformed = cluster_status.evidence()
            self.assertEqual(malformed['state'], 'unknown')
            self.assertEqual(malformed['evidenceUnavailable'], 'status-data')

    def test_shared_fencer_cannot_hide_expired_local_peer_credential(self):
        cib = CIB.replace('fence_xvm', 'fence_proxypermit_pve').replace('node-a:vm-a;node-b:vm-b', 'node-a:101;node-b:102')
        cib = cib.replace('<instance_attributes>', '<instance_attributes><nvpair name="ipaddr" value="pve.example"/>'
            '<nvpair name="ssl" value="true"/>', 1)
        monitor = MONITOR.replace('fence_xvm', 'fence_proxypermit_pve')
        self.assertEqual(self.evidence(cib=cib, monitor=monitor, native_credential='current')['state'], 'protected')
        expiring = self.evidence(cib=cib, monitor=monitor, native_credential='expiring')
        self.assertEqual((expiring['state'], expiring['fencingReady'], expiring['localFencingCredential']),
                         ('protected', True, 'expiring'))
        for status in ('expired', 'unknown'):
            result = self.evidence(cib=cib, monitor=monitor, native_credential=status)
            self.assertEqual(result['state'], 'degraded')
            self.assertEqual(result['owners'], 1)
            self.assertFalse(result['fencingReady'])
            self.assertEqual(result['localFencingCredential'], status)
        self.assertNotIn('localFencingCredential', self.evidence(native_credential='expired'))

    def test_needrestart_never_restarts_cluster_or_vrrp_services_automatically(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'conf.d'
            with patch.object(cluster_status, 'NEEDRESTART', folder):
                self.assertFalse(any('needrestart' in str(path) for path in cluster_status.assets(Path('/opt/release'))))
                folder.mkdir()
                assets = cluster_status.assets(Path('/opt/release'))
            content = assets[folder / 'proxypermit-cluster.conf']
            self.assertTrue(content.startswith(cluster_status.MARKER))
            rule = re.search(r'qr\((.*)\)\} = 0;', content).group(1)
            for unit in ('pacemaker.service', 'corosync.service', 'corosync-qdevice.service', 'keepalived.service'):
                self.assertRegex(unit, rule)
            for unit in ('tinyproxy.service', 'pacemaker.service.d', 'xpacemaker.service', 'ssh.service'):
                self.assertNotRegex(unit, rule)

    def test_cluster_timers_skip_nodes_without_ha_and_keep_routine_starts_out_of_the_journal(self):
        assets = {path.name: content for path, content in cluster_status.assets(Path('/opt/release')).items()}
        reserved = {'ConditionPathExists=|' + path.as_posix() for path in cluster.RESERVATIONS}
        managed = 'ConditionPathExists=|' + cluster.MANAGED_HA.as_posix()
        for name, expected in (('proxypermit-cluster-status', reserved | {managed}),
                               ('proxypermit-vip-return', reserved), ('proxypermit-survivor', reserved)):
            with self.subTest(name):
                unit, service = assets[name + '.service'].split('[Service]')
                self.assertEqual({line for line in unit.splitlines() if line.startswith('Condition')}, expected)
                # The service's own messages need the same level, or systemd would drop them too.
                self.assertIn('\nSyslogLevel=notice\nLogLevelMax=notice\n', service)

    def test_only_a_lasting_pacemaker_failure_releases_the_vip(self):
        assets = {path.name: content for path, content in cluster_status.assets(Path('/opt/release')).items()}
        hook, unit = assets['proxypermit-vip-release.conf'], assets[cluster_status.VIP_RELEASE]
        self.assertIn('OnFailure=' + cluster_status.VIP_RELEASE, hook)
        self.assertIn('"$$EXIT_STATUS" != 100', hook)
        self.assertRegex(unit, r'ConditionPathExists=\S+\n')
        if os.name != 'posix':
            return
        script = re.search(r"ExecStart=/bin/sh -c '(.*)'\n", unit).group(1).replace('$$', '$')
        for states, released in ((['deactivating', 'inactive'], True), (['failed'], True), (['activating'], True),
                                 (['activating', 'active'], False), (['active', 'activating', 'active', 'failed'], True)):
            with self.subTest(states), tempfile.TemporaryDirectory() as folder:
                Path(folder, 'answers').write_text(''.join(state + '\n' for state in states + [states[-1]] * 20))
                calls = Path(folder, 'calls')
                calls.touch()
                for name, body in (('sleep', ''), ('systemctl', 'if [ "$1" = is-active ]; then head -1 "$D/answers"; '
                                                   'sed -i 1d "$D/answers"; else echo "$*" >> "$D/calls"; fi')):
                    Path(folder, name).write_text('#!/bin/sh\n' + body + '\n')
                    Path(folder, name).chmod(0o755)
                subprocess.run(['/bin/sh', '-c', script], check=True, capture_output=True,
                               env=dict(PATH=folder + ':/usr/bin:/bin', D=folder))
                self.assertEqual(calls.read_text(), 'stop keepalived.service\nis-enabled --quiet pacemaker.service\n'
                                 '--no-block start pacemaker.service\n' if released else '')

    def test_local_expiry_reads_private_root_metadata_and_exports_only_state(self):
        with patch.object(cluster_status.cluster_setup, 'protected') as read:
            week = cluster_status.CREDENTIAL_WARNING
            for version, expires, result in ((1, 101 + week, 'current'), (1, 100 + week, 'expiring'), (1, 101, 'expiring'),
                                             (1, 100, 'expired'), (1, True, 'unknown'), (True, 101, 'unknown')):
                read.return_value = dict(version=version, expires=expires, token='never exported')
                self.assertEqual(cluster_status.native_credential_status(now=100), result)
            read.side_effect = PermissionError
            self.assertEqual(cluster_status.native_credential_status(now=100), 'unknown')
            read.assert_called_with(cluster_status.FENCING_PROFILE, private=True)

    def test_owner_count_alone_cannot_confirm_remote_protection(self):
        for owner in ('', '<node name="unknown-node"/>'):
            with self.subTest(owner=owner):
                monitor = MONITOR.replace('<node name="node-a"/>', owner)
                self.assertEqual(self.evidence(monitor=monitor, local=False, node='node-b')['state'], 'degraded')
        self.assertEqual(self.evidence(local=False, node='unknown-node')['state'], 'degraded')

    def test_fencer_must_explicitly_cover_both_distinct_nodes(self):
        for value in (CIB.replace('static-list', 'none'), CIB.replace('node-a node-b', 'node-a'),
                      CIB.replace('node-b:vm-b', 'node-b:vm-a'), CIB.replace('node-b:vm-b', 'node-c:vm-b')):
            status = self.evidence(cib=value)
            self.assertEqual(status['state'], 'degraded')
            self.assertFalse(status['fencingConfigured'])

    def test_conflicting_resource_or_unmanaged_local_vip_is_unsafe(self):
        monitor = MONITOR.replace('nodes_running_on="1"', 'nodes_running_on="2"')
        self.assertEqual(self.evidence(monitor=monitor)['state'], 'unsafe')
        self.assertEqual(self.evidence(node='node-b', local=True)['state'], 'unsafe')

    def test_same_guest_cannot_cover_two_nodes_through_separate_fencers(self):
        root = xml(CIB)
        resources = root.find('configuration/resources')
        first = resources.find("primitive[@id='fencer']")
        first.find("instance_attributes/nvpair[@name='pcmk_host_list']").set('value', 'node-a')
        first.find("instance_attributes/nvpair[@name='pcmk_host_map']").set('value', 'node-a:vm-a')
        second = ET.fromstring(ET.tostring(first))
        second.set('id', 'second-fencer')
        second.find("instance_attributes/nvpair[@name='pcmk_host_list']").set('value', 'node-b')
        second.find("instance_attributes/nvpair[@name='pcmk_host_map']").set('value', 'node-b:vm-a')
        resources.append(second)
        self.assertEqual(fencing_coverage([first, second], {'fencer', 'second-fencer'}, {'node-a', 'node-b'}),
                         (False, False))
        second.find("instance_attributes/nvpair[@name='pcmk_host_map']").set('value', 'node-b:vm-b')
        self.assertEqual(fencing_coverage([first, second], {'fencer', 'second-fencer'}, {'node-a', 'node-b'}),
                         (True, True))

    def test_reported_agent_must_match_and_disabled_or_rule_driven_devices_are_not_proof(self):
        wrong = MONITOR.replace('resource_agent="stonith:fence_xvm"', 'resource_agent="stonith:fence_pve"')
        self.assertEqual(self.evidence(monitor=wrong)['state'], 'degraded')
        for metadata in ('<meta_attributes><nvpair name="target-role" value="Stopped"/></meta_attributes>',
                         '<meta_attributes><nvpair name="is-managed" value="false"/></meta_attributes>',
                         '<meta_attributes><rule/></meta_attributes>'):
            cib = CIB.replace('<primitive id="fencer" class="stonith" type="fence_xvm">',
                              '<primitive id="fencer" class="stonith" type="fence_xvm">' + metadata)
            self.assertFalse(self.evidence(cib=cib)['fencingConfigured'])

    def test_proxmox_fencing_requires_verified_tls_and_explicit_numeric_targets(self):
        cib = CIB.replace('fence_xvm', 'fence_pve').replace('node-a:vm-a;node-b:vm-b', 'node-a:101;node-b:102')
        cib = cib.replace('<instance_attributes>', '<instance_attributes>'
            '<nvpair name="ipaddr" value="pve.example.invalid"/><nvpair name="ssl" value="true"/>', 1)
        monitor = MONITOR.replace('fence_xvm', 'fence_pve')
        self.assertEqual(self.evidence(cib=cib, monitor=monitor)['state'], 'protected')
        self.assertEqual(self.evidence(cib=cib.replace('fence_pve', 'fence_proxypermit_pve'),
                                       monitor=monitor.replace('fence_pve', 'fence_proxypermit_pve'),
                                       native_credential='current')['state'], 'protected')
        for invalid in (cib.replace('name="ssl" value="true"', 'name="ssl" value="false"'),
                        cib.replace('name="ssl"', 'name="ssl_insecure"'),
                        cib.replace('node-b:102', 'node-b:named-guest'),
                        cib.replace('name="ipaddr"', 'name="unrecognized_endpoint"')):
            self.assertFalse(self.evidence(cib=invalid, monitor=monitor)['fencingConfigured'])

    def test_stopped_and_unknown_resources_are_distinct(self):
        monitor = MONITOR.replace('nodes_running_on="1"', 'nodes_running_on="0"').replace('<node name="node-a"/>', '')
        self.assertEqual(self.evidence(monitor=monitor, local=False)['state'], 'stopped')
        self.assertEqual(self.evidence(monitor='<crm_mon/>', local=False)['state'], 'unknown')

    def test_vmware_requires_https_with_verified_server_identity(self):
        cib = CIB.replace('fence_xvm', 'fence_vmware_rest').replace('<instance_attributes>', '<instance_attributes>'
            '<nvpair name="ipaddr" value="vcenter.example.invalid"/><nvpair name="ssl_secure" value="1"/>', 1)
        monitor = MONITOR.replace('fence_xvm', 'fence_vmware_rest')
        self.assertTrue(self.evidence(cib=cib, monitor=monitor)['fencingConfigured'])
        current = cib.replace('name="ipaddr"', 'name="ip"')
        self.assertTrue(self.evidence(cib=current, monitor=monitor)['fencingConfigured'])
        for other, accepted in (('vcenter.example.invalid', True), ('other.example.invalid', False)):
            both = current.replace('</instance_attributes>', f'<nvpair name="ipaddr" value="{other}"/></instance_attributes>', 1)
            self.assertIs(self.evidence(cib=both, monitor=monitor)['fencingConfigured'], accepted)
        for insecure in ('ssl_insecure', 'ssl-insecure'):
            unsafe = cib.replace('</instance_attributes>', f'<nvpair name="{insecure}" value="TRUE"/></instance_attributes>', 1)
            self.assertFalse(self.evidence(cib=unsafe, monitor=monitor)['fencingConfigured'])

    def test_physical_hosts_require_one_encrypted_bmc_per_chassis(self):
        template = ('<primitive id="{id}" class="stonith" type="fence_ipmilan"><instance_attributes>'
            '<nvpair name="pcmk_host_check" value="static-list"/><nvpair name="pcmk_host_list" value="{node}"/>'
            '<nvpair name="pcmk_host_map" value="{node}:{node}"/><nvpair name="ipaddr" value="{endpoint}"/>'
            '<nvpair name="lanplus" value="1"/><nvpair name="cipher" value="17"/></instance_attributes></primitive>')
        fencers = ''.join(template.format(id='fence-' + side, node='node-' + side,
                                         endpoint='bmc-' + side + '.example.invalid') for side in ('a', 'b'))
        first = CIB.index('<primitive id="fencer"')
        last = CIB.index('</primitive>', first) + len('</primitive>')
        cib = CIB[:first] + fencers + CIB[last:]
        current = cib.replace('name="ipaddr"', 'name="ip"').replace('name="lanplus" value="1"', 'name="lanplus" value="true"')
        plain = re.sub('<nvpair name="pcmk_host_map" value="node-[ab]:node-[ab]"/>', '', current)
        self.assertEqual(plain.count('pcmk_host_map'), 0)
        for accepted in (cib, current, plain):
            self.assertTrue(self.evidence(cib=accepted)['fencingConfigured'])
        both = plain.replace('name="pcmk_host_list" value="node-a"', 'name="pcmk_host_list" value="node-a node-b"')
        for unsafe in (plain.replace('bmc-b.', 'bmc-a.'), both, cib.replace('bmc-b.', 'bmc-a.'), current.replace('bmc-b.', 'bmc-a.'), cib.replace('value="17"', 'value="0"'),
                       cib.replace('name="lanplus" value="1"', 'name="lanplus" value="0"')):
            self.assertFalse(self.evidence(cib=unsafe)['fencingConfigured'])

    def test_reports_whether_the_peer_can_take_over_the_vip(self):
        def nodes(**peer):
            attributes = dict(online='true', standby='false', standby_onfail='false', maintenance='false',
                              pending='false', unclean='false', shutdown='false')
            attributes.update(peer)
            listed = ' '.join(f'{key}="{value}"' for key, value in attributes.items())
            return MONITOR.replace('<resources>', '<nodes><node name="node-a" online="true"/>'
                                   f'<node name="node-b" {listed}/></nodes><resources>', 1)
        def failures(count, last=1000):
            return CIB.replace('</cib>', '<status><node_state uname="node-b"><transient_attributes><instance_attributes>'
                               f'<nvpair name="fail-count-proxypermit-vip#monitor_5000" value="{count}"/>'
                               f'<nvpair name="last-failure-proxypermit-vip#monitor_5000" value="{last}"/>'
                               '</instance_attributes></transient_attributes></node_state></status></cib>')
        def options(*pairs):
            return CIB.replace('<nvpair name="requires" value="fencing"/>', '<nvpair name="requires" value="fencing"/>'
                               + ''.join(f'<nvpair name="{key}" value="{value}"/>' for key, value in pairs))
        def standby(cib=CIB, monitor=MONITOR, now=2000, **values):
            return summarize(cib, monitor, DEVICE, CRYPTO, True, 'node-a', quorum_text=QUORUM, now=now,
                             **values).get('standby')
        self.assertIsNone(standby())
        self.assertEqual(standby(monitor=nodes()), 'available')
        for peer, expected in (({'online': 'false'}, 'offline'), ({'unclean': 'true'}, 'offline'),
                               ({'pending': 'true'}, 'offline'), ({'shutdown': 'true'}, 'offline'),
                               ({'standby': 'true'}, 'standby'), ({'standby_onfail': 'true'}, 'standby'),
                               ({'maintenance': 'true'}, 'maintenance')):
            with self.subTest(peer=peer):
                self.assertEqual(standby(monitor=nodes(**peer)), expected)
        self.assertEqual(standby(monitor=nodes(), cib=failures(5)), 'available')
        self.assertEqual(standby(monitor=nodes(), cib=failures('INFINITY')), 'excluded')
        failed = failures(1).replace('<nvpair name="requires" value="fencing"/>',
                                     '<nvpair name="requires" value="fencing"/>'
                                     '<nvpair name="migration-threshold" value="1"/>'
                                     '<nvpair name="failure-timeout" value="10min"/>')
        self.assertEqual(standby(monitor=nodes(), cib=failed, now=1000), 'excluded')
        self.assertEqual(standby(monitor=nodes(), cib=failed, now=1599), 'excluded')
        self.assertEqual(standby(monitor=nodes(), cib=failed, now=1600), 'available')
        self.assertEqual(standby(monitor=nodes(), cib=failed.replace('value="1"/><nvpair name="failure', 'value="2"/>'
                                                                    '<nvpair name="failure'), now=1000), 'available')
        self.assertEqual(standby(monitor=nodes(), cib=failed.replace('value="1"/><nvpair name="failure', 'value="0"/>'
                                                                    '<nvpair name="failure'), now=1000), 'available')
        self.assertEqual(standby(monitor=nodes(), cib=options(('migration-threshold', '3')).replace(
            '</cib>', failures(3).split('</configuration>')[1])), 'excluded')
        self.assertNotIn('standby', summarize(CIB, nodes(online='false').replace('with_quorum="true"', 'with_quorum="false"')
                                              .replace('nodes_running_on="1">\n<node name="node-a"/>',
                                                       'nodes_running_on="0">'),
                                              DEVICE, CRYPTO, False, 'node-a', quorum_text=QUORUM))

    def test_xml_entities_are_never_expanded(self):
        with self.assertRaises(ValueError):
            xml('<!DOCTYPE cib [<!ENTITY secret "private-fixture">]><cib>&secret;</cib>')
