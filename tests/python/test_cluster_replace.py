"""Guards of the guided standby replacement on node A."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

from app.core import cluster_setup, cluster_topology
from scripts.deploy import cluster_replace as replace


def setUpModule():
    # Release checks run on installed cluster nodes: never read the host's real member record.
    folder = tempfile.TemporaryDirectory()
    isolated = patch('app.core.cluster_setup.MEMBERS', Path(folder.name) / 'cluster-members.json')
    isolated.start()
    unittest.addModuleCleanup(folder.cleanup)
    unittest.addModuleCleanup(isolated.stop)

QUORUM = """Votequorum information
Expected votes:   3
Membership information
----------------------
    Nodeid      Votes    Qdevice Name
         1          1    A,V,NMW node-a (local)
         0          1            Qdevice
"""


def plan():
    return dict(version=1, platform='proxmox', witness='192.0.2.13', fenceAddress='192.0.2.100',
                nodes=[dict(name='node-a', address='192.0.2.11', target='8101'),
                       dict(name='node-b', address='192.0.2.12', target='8102')])


def credential(target=8102):
    return dict(version=1, host='pve.example', pveNode='pve', target=target, expires=4102444800,
                tokenId='fence@pve!node-a', token='isolated-secret')


class MembershipTests(unittest.TestCase):
    def test_membership_ignores_the_quorum_device(self):
        self.assertEqual(replace.members_online(QUORUM), {'node-a'})
        both = QUORUM.replace('         0', '         2          1    A,V,NMW node-b\n         0')
        self.assertEqual(replace.members_online(both), {'node-a', 'node-b'})


class MemberRecordTests(unittest.TestCase):
    def record(self, **changes):
        value = dict(version=1, planHash=cluster_setup.plan_hash(plan()), standbyTarget='8108',
                     retiredTargets=['8102'], changed=1)
        value.update(changes)
        return value

    def test_replacement_keeps_the_cluster_identity_and_moves_only_the_standby_target(self):
        self.assertEqual(cluster_setup.fence_targets(plan(), self.record()), ['8101', '8108'])
        name = cluster_topology.name(plan())
        cib = ET.fromstring('<cib><configuration><crm_config/><nodes/><resources/><constraints/></configuration></cib>')
        cluster_topology.initial_configuration(cib, plan(), 'pve.example', 'pve', ['8101', '8108'])
        mapping = cib.find(replace.HOST_MAP)
        self.assertEqual(mapping.get('value'), 'node-a:8101;node-b:8108')
        self.assertEqual(cluster_topology.name(plan()), name)

    def test_member_record_rejects_reused_or_foreign_targets(self):
        for changes in (dict(standbyTarget='8101'), dict(standbyTarget='8102'), dict(retiredTargets=['8107']),
                        dict(planHash='0' * 64), dict(retiredTargets=['8102', '8102']), dict(extra=1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                cluster_setup.validate_members(plan(), self.record(**changes))


class StepTests(unittest.TestCase):
    def setUp(self):
        self.audit = patch.object(replace, 'audit').start()
        patch.object(replace, 'survivor', return_value=('a' * 32, plan(), Path(tempfile.mkdtemp()))).start()
        self.addCleanup(patch.stopall)

    def facts(self, evidence, member=False, profile='8102', targets=('8101', '8102')):
        return patch.object(replace, 'facts', return_value=dict(
            credential=credential(int(profile)), targets=list(targets), evidence=evidence,
            peer='node-b', peerMember=member, profileTarget=profile))

    def test_quorum_is_released_only_after_the_agent_proves_the_retired_vm_is_off(self):
        blocked = dict(waitingForAll=True, quorate=False, witnessConnected=True)
        cases = [(dict(blocked, waitingForAll=False), False, '8102', 'off', 'not blocked'),
                 (blocked, True, '8102', 'off', 'Corosync member'),
                 (blocked, False, '8105', 'off', 'recorded for this cluster is 8102'),
                 (dict(blocked, witnessConnected=False), False, '8102', 'off', 'witness'),
                 (blocked, False, '8102', 'on', 'did not confirm'),
                 (blocked, False, '8102', 'unverified', 'did not confirm')]
        for evidence, member, retired, power, message in cases:
            with self.subTest(message=message), self.facts(evidence, member), \
                    patch.object(replace, 'fence_status', return_value=power), \
                    patch.object(replace.bootstrap, 'run') as run, \
                    self.assertRaisesRegex(replace.StepRefused, message):
                replace.recover_quorum(None, retired)
            run.assert_not_called()
        self.audit.assert_not_called()
        with self.facts(blocked), patch.object(replace, 'fence_status', return_value='off'), \
                patch.object(replace.bootstrap, 'run') as run, \
                patch.object(replace.cluster_status, 'evidence', return_value=dict(state='protected', owners=1)):
            self.assertTrue(replace.recover_quorum(None, '8102')['quorate'])
        run.assert_called_once_with('/usr/sbin/corosync-cmapctl', '-s', 'quorum.cancel_wait_for_all', 'u8', '1')
        self.audit.assert_called_once_with('cluster_quorum_recovered', 'a' * 32)

    def test_status_tells_retargeting_from_joining_by_the_standby_power_state(self):
        for power, step in (('off', 'replace-fencing-scope-then-retarget-fencing'),
                            ('on', 'bundle-then-join-on-new-b'), ('unverified', 'review-fencing-profile')):
            with self.subTest(power=power), self.facts(dict(quorate=True, owners=1, state='degraded')), \
                    patch.object(replace, 'fence_status', return_value=power), \
                    patch.object(replace.cluster_maintenance, 'query', return_value=ET.fromstring(CIB)):
                self.assertEqual(replace.status()['next'], step)
        with self.facts(dict(waitingForAll=True, quorate=False)), \
                patch.object(replace.cluster_maintenance, 'query', return_value=ET.fromstring(CIB)):
            self.assertEqual(replace.status()['next'], 'recover-quorum')

    def test_retarget_restores_the_profile_when_proxmox_rejects_the_new_scope(self):
        scope = dict(version=1, tokenId='fence@pve!node-a', target=8108, expires=4102444800)
        writes = []
        with tempfile.TemporaryDirectory() as folder:
            members = Path(folder) / 'members.json'
            with self.facts(dict(quorate=True, owners=1)), patch.object(replace, 'read_scope', return_value=scope), \
                    patch.object(replace.cluster_setup, 'MEMBERS', members), \
                    patch.object(replace.native, 'configuration_matches', return_value=True), \
                    patch.object(replace.cluster_maintenance, 'query'), \
                    patch.object(replace, 'atomic_write', side_effect=lambda path, text, mode: writes.append((path, json.loads(text)))), \
                    patch.object(replace, 'fence_status', return_value='unverified'), \
                    self.assertRaisesRegex(replace.StepRefused, 'previous profile was restored'):
                replace.retarget_fencing(None, Path('scope.json'))
        profiles = [value for path, value in writes if path == replace.CREDENTIAL]
        self.assertEqual([item['target'] for item in profiles], [8108, 8102])
        self.assertFalse(any(path == members for path, _ in writes))
        self.audit.assert_not_called()

    def test_retarget_refuses_a_foreign_token_or_a_present_peer(self):
        for scope, member, message in ((dict(tokenId='other@pve!x', target=8108), False, 'different fencing token'),
                                       (dict(tokenId='fence@pve!node-a', target=8108), True, 'still a Corosync member')):
            scope = dict(version=1, expires=4102444800, **scope)
            with self.subTest(message=message), self.facts(dict(quorate=True, owners=1), member), \
                    patch.object(replace, 'read_scope', return_value=scope), \
                    patch.object(replace, 'atomic_write') as write, \
                    self.assertRaisesRegex(replace.StepRefused, message):
                replace.retarget_fencing(None, Path('scope.json'))
            write.assert_not_called()


def members():
    return dict(version=1, planHash=cluster_setup.plan_hash(plan()), standbyTarget='8108', retiredTargets=['8102'], changed=1)


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.audit = patch.object(replace, 'audit').start()
        self.addCleanup(patch.stopall)

    def make_bundle(self, **changes):
        writes = {}
        folder = Path(tempfile.mkdtemp())
        nss = {name: (('fixture-' + name).encode(), 0o660) for name in replace.NSS_FILES}
        with patch.object(replace, 'survivor', return_value=('a' * 32, plan(), folder)), \
                patch.object(replace, 'facts', return_value=dict(evidence=dict(quorate=True, owners=1), peerMember=False,
                                                                targets=['8101', '8108'], profileTarget='8108',
                                                                credential=credential(8108))), \
                patch.object(replace, 'fencing_ca', return_value='-----BEGIN CERTIFICATE-----\nfixture\n'), \
                patch.object(replace.bootstrap, 'plan'), \
                patch('scripts.deploy.management_tls.protected', return_value=cluster_topology.corosync_config(plan())), \
                patch.object(replace, 'environment', return_value={}), \
                patch.object(replace, 'policy_state', return_value=dict(revision='r' * 16)), \
                patch.object(replace, 'nss_file', side_effect=lambda path: nss[path.name]), \
                patch.object(replace, 'witness_hashes', return_value=dict(caHash='c' * 64, certificateHash='d' * 64)), \
                patch.object(replace.cluster_setup, 'protected', return_value=members()), \
                patch.object(replace, 'atomic_write', side_effect=lambda path, text, mode: writes.update({path: text})):
            result = replace.bundle(None, '8108')
        value = json.loads(writes[Path(result['bundle'])])
        value.update(changes)
        return value

    def read(self, value):
        with patch.object(replace.native, 'private_bytes', return_value=json.dumps(value).encode()):
            return replace.read_bundle(Path('bundle.json'))

    def test_bundle_carries_identity_and_witness_but_never_the_cluster_key(self):
        value = self.make_bundle()
        self.assertEqual(value['cluster'], cluster_topology.name(plan()))
        self.assertEqual(value['members']['standbyTarget'], '8108')
        self.assertNotIn('authkey', json.dumps(value))
        self.audit.assert_called_once_with('cluster_standby_bundle_created', 'a' * 32)
        _, read_plan, nss = self.read(value)
        self.assertEqual(read_plan, plan())
        self.assertEqual(nss['key4.db'], (b'fixture-key4.db', 0o660))
        self.assertIn('pkcs11.txt', nss)

    def test_bundle_waits_for_fencing_to_target_the_replacement(self):
        with patch.object(replace, 'survivor', return_value=('a' * 32, plan(), Path('.'))), \
                patch.object(replace, 'facts', return_value=dict(evidence=dict(quorate=True, owners=1), peerMember=False,
                                                                targets=['8101', '8102'], profileTarget='8102')), \
                self.assertRaisesRegex(replace.StepRefused, 'retarget-fencing'):
            replace.bundle(None, '8108')

    def test_bundle_rejects_tampering_and_clock_differences(self):
        now = int(time.time())
        cases = ((dict(planHash='0' * 64), 'copied unchanged'),
                 (dict(standbyTarget='8102'), 'copied unchanged'),
                 (dict(nss={}), 'copied unchanged'),
                 (dict(nss={name: dict(mode=0o664, data='') for name in replace.NSS_FILES}), 'copied unchanged'),
                 (dict(created=now + 300), 'clock on this node is behind'),
                 (dict(expires=now - 1), 'expired'))
        for changes, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(replace.StepRefused, message):
                self.read(self.make_bundle(**changes))

    def test_standby_checks_release_role_and_synchronized_policy(self):
        value = self.make_bundle()
        good = dict(PROXYPERMIT_MANAGED_HA='true', PROXYPERMIT_HA_NODE='b')
        synced = dict(state='synchronized', revision='r' * 16, checked=int(time.time()))
        cases = ((dict(value, release='0.0.1'), good, synced, 'Install ProxyPermit 0.0.1'),
                 (value, dict(good, PROXYPERMIT_HA_NODE='a'), synced, 'replacement node B'),
                 (value, good, dict(synced, revision='other'), 'synchronized'),
                 (value, good, dict(synced, checked=1), 'synchronized'))
        for bundle, values, status, message in cases:
            with self.subTest(message=message), \
                    patch.object(replace.cluster_setup, 'require_installed_pair'), \
                    patch.object(replace.socket, 'gethostname', return_value='node-b'), \
                    patch.object(replace, 'policy_state', return_value=status), \
                    patch.object(replace.bootstrap, 'run') as run, \
                    self.assertRaisesRegex(replace.StepRefused, message):
                replace.check_standby(bundle, plan(), values)
            run.assert_not_called()

    def test_standby_fencing_must_reach_only_node_a(self):
        def check(credential, endpoint='192.0.2.100', power='on'):
            with patch.object(replace.cluster_setup, 'protected', return_value=credential), \
                    patch.object(replace.install, 'require_trusted_path'), \
                    patch.object(replace.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', (endpoint, 8006))]), \
                    patch.object(replace, 'fence_status', return_value=power) as status:
                replace.check_fencing(plan())
            return status
        status = check(credential(8101))
        status.assert_called_once_with(credential(8101), '8101')
        for args, message in (((credential(8102),), 'must target node A'),
                              ((credential(8101), '198.51.100.9'), 'must resolve to 192.0.2.100'),
                              ((credential(8101), '192.0.2.100', 'unverified'), 'could not confirm')):
            with self.subTest(message=message), self.assertRaisesRegex(replace.StepRefused, message):
                check(*args)

    def test_join_builds_the_fencing_profile_of_b_from_the_helper_token(self):
        value = self.make_bundle()
        issued = dict(version=1, tokenId='fence@pve!node-b-8108', token='0' * 8 + '-0000-0000-0000-' + '0' * 12,
                      target=8101, expires=4102444800)
        writes = {}
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(replace, 'CREDENTIAL', Path(folder) / 'profile.json'), \
                    patch.object(replace, 'FENCING_CA', Path(folder) / 'ca.pem'), \
                    patch.object(replace.native, 'private_bytes', return_value=json.dumps(issued).encode()), \
                    patch.object(replace, 'atomic_write', side_effect=lambda path, text, mode: writes.update({path.name: (text, mode)})):
                with self.assertRaisesRegex(replace.StepRefused, '--token'):
                    replace.install_fencing(value, plan(), None)
                replace.install_fencing(value, plan(), Path('node-b.json'))
                with patch.object(replace.native, 'private_bytes', return_value=json.dumps(dict(issued, target=8102)).encode()), \
                        self.assertRaisesRegex(replace.StepRefused, 'not for node A'):
                    replace.install_fencing(value, plan(), Path('node-b.json'))
        profile, mode = writes['profile.json']
        self.assertEqual(mode, 0o600)
        with tempfile.TemporaryDirectory() as folder:
            existing = Path(folder) / 'profile.json'
            existing.write_text(profile)
            with patch.object(replace, 'CREDENTIAL', existing),                     patch.object(replace.native, 'private_bytes', return_value=json.dumps(issued).encode()),                     patch.object(replace.cluster_setup, 'protected', return_value=json.loads(profile)),                     patch.object(replace, 'atomic_write') as rewrite:
                replace.install_fencing(value, plan(), Path('node-b.json'))  # The same command may be repeated.
                with patch.object(replace.native, 'private_bytes', return_value=json.dumps(dict(issued, expires=4102444801)).encode()),                         self.assertRaisesRegex(replace.StepRefused, 'different fencing profile'):
                    replace.install_fencing(value, plan(), Path('node-b.json'))
            rewrite.assert_not_called()
        self.assertEqual(json.loads(profile), dict(version=1, host='pve.example', pveNode='pve', target=8101,
                                                   expires=4102444800, tokenId=issued['tokenId'], token=issued['token']))
        self.assertTrue(writes['ca.pem'][0].startswith('-----BEGIN CERTIFICATE-----'))

    def test_join_on_a_fresh_node_asks_for_package_preparation(self):
        value = self.make_bundle()
        with tempfile.TemporaryDirectory() as folder:
            staged = Path(folder) / 'plan.json'
            staged.write_text('{}')
            with patch.object(replace, 'read_bundle', return_value=(value, plan(), {})),                     patch.object(replace, 'environment', return_value={}),                     patch.object(replace.cluster, 'reserved', return_value=False),                     patch.object(replace, 'check_standby'),                     patch.object(replace.native, 'KEY', Path(folder) / 'authkey'),                     patch.object(replace.cluster_setup, 'PLAN', staged),                     patch.object(replace.cluster_setup, 'protected', return_value=plan()),                     patch.object(replace.native, 'require_prepared', side_effect=FileNotFoundError('preparation.json')),                     patch.object(replace, 'install_fencing') as fencing,                     self.assertRaisesRegex(replace.StepRefused, 'cluster_bootstrap --role node --apply'):
                replace.join(Path('bundle.json'), Path('node-b.json'))
        fencing.assert_not_called()

    def test_join_refuses_a_node_with_other_cluster_state_and_repeats_safely(self):
        with patch.object(replace.cluster, 'reserved', return_value=True), \
                patch.object(replace.cluster_setup, 'protected', return_value=dict(operation='b' * 32)), \
                self.assertRaisesRegex(replace.StepRefused, 'freshly installed VM'):
            replace.joined_state('a' * 32, '8108')
        done = dict(operation='a' * 32, phase='transport', replacement=dict(target='8108'))
        with patch.object(replace, 'read_bundle', return_value=(self.make_bundle(), plan(), {})), \
                patch.object(replace, 'environment', return_value={}), \
                patch.object(replace.cluster, 'reserved', return_value=True), \
                patch.object(replace.cluster_setup, 'protected', return_value=done), \
                patch.object(replace, 'check_standby') as check:
            self.assertFalse(replace.join(Path('bundle.json'))['changed'])
        check.assert_not_called()


CIB = """<cib><configuration><crm_config>
<cluster_property_set id="cib-bootstrap-options"><nvpair id="o1" name="have-watchdog" value="false"/></cluster_property_set>
<cluster_property_set id="proxypermit-bootstrap-options">
<nvpair id="proxypermit-option-maintenance-mode" name="maintenance-mode" value="false"/></cluster_property_set>
</crm_config><nodes><node id="1" uname="node-a"/><node id="2" uname="node-b">
<instance_attributes id="n2"><nvpair id="n2-standby" name="standby" value="on"/></instance_attributes></node></nodes>
<resources/><constraints/></configuration></cib>"""


class KeyRotationTests(unittest.TestCase):
    def setUp(self):
        self.audit = patch.object(replace, 'audit').start()
        self.folder = Path(tempfile.mkdtemp())
        self.key = bytes(range(256)) * 4
        (self.folder / replace.NEXT_KEY).write_bytes(self.key)
        patch.object(replace, 'survivor', return_value=('a' * 32, plan(), self.folder)).start()
        patch.object(replace.native, 'load', return_value=(plan(), {}, self.folder, dict(phase='active'))).start()
        patch.object(replace.native, 'private_bytes', side_effect=lambda path, _size: Path(path).read_bytes()).start()
        self.addCleanup(patch.stopall)

    def test_cluster_changes_use_proxypermit_properties_and_clear_only_the_replaced_standby_flag(self):
        stored = [ET.fromstring(CIB)]
        def replaced(root):
            stored.append(root)
            return True
        with patch.object(replace.cluster_maintenance, 'query', side_effect=lambda: ET.fromstring(ET.tostring(stored[-1]))), \
                patch.object(replace.cluster_maintenance, 'replace', side_effect=replaced):
            replace.change_cluster(True)
            self.assertIsNotNone(stored[-1].find(".//nvpair[@name='standby']"))
            replace.change_cluster(False, standby='node-b')
        self.assertEqual(stored[-1].find(replace.MAINTENANCE).get('value'), 'false')
        self.assertIsNone(stored[-1].find(".//nvpair[@name='standby']"))
        self.assertEqual(len(stored[-1].findall('.//cluster_property_set/nvpair')), 2)

    def test_duplicate_properties_are_named_and_block_changes(self):
        cib = ET.fromstring(CIB.replace('name="have-watchdog" value="false"', 'name="maintenance-mode" value="true"'))
        self.assertEqual(replace.duplicate_properties(cib), ['maintenance-mode'])
        with patch.object(replace.cluster_maintenance, 'query', return_value=cib), \
                patch.object(replace.cluster_maintenance, 'replace') as write, \
                self.assertRaisesRegex(replace.StepRefused, 'duplicate'):
            replace.change_cluster(True)
        write.assert_not_called()

    def test_rotation_requires_the_key_hash_reported_by_b(self):
        with patch.object(replace.bootstrap, 'run') as run, patch.object(replace, 'change_cluster') as change, \
                self.assertRaisesRegex(replace.StepRefused, 'different key'):
            replace.rotate_key(None, '0' * 64)
        run.assert_not_called()
        change.assert_not_called()

    def test_rotation_waits_until_node_b_no_longer_manages_the_rules(self):
        seen = dict(credential=credential(8108), targets=['8101', '8108'], peerMember=False,
                    evidence=dict(quorate=True, owners=1), profileTarget='8108')
        with patch.object(replace, 'facts', return_value=seen), patch.object(replace.native, 'digest', return_value='0' * 64), \
                patch.object(replace.cluster_maintenance, 'query'), \
                patch.object(replace.policy_writer, 'marker', return_value=dict(owner='node-b')), \
                patch.object(replace.bootstrap, 'run') as run, patch.object(replace, 'change_cluster') as change, \
                self.assertRaisesRegex(replace.StepRefused, 'continue with the rules of this node'):
            replace.rotate_key(None, replace.key_hash(self.key))
        run.assert_not_called()
        change.assert_not_called()

    def test_rotation_enters_maintenance_before_stopping_and_starts_pacemaker_after_quorum(self):
        calls = []
        seen = dict(credential=credential(8108), targets=['8101', '8108'], peerMember=False,
                    evidence=dict(quorate=True, owners=1), profileTarget='8108')
        old = self.folder / 'authkey'
        old.write_bytes(b'o' * 1024)
        with patch.object(replace, 'facts', return_value=seen), \
                patch.object(replace.native, 'KEY', old), \
                patch.object(replace.native, 'digest', side_effect=['0' * 64, 'new']), \
                patch.object(replace.cluster_maintenance, 'query'), \
                patch.object(replace.policy_writer, 'marker', return_value=None), \
                patch.object(replace.native.cluster_lease, 'marker', return_value=None), \
                patch.object(replace.native, 'configuration_matches', return_value=True), \
                patch.object(replace.native, 'save'), \
                patch.object(replace.bootstrap, 'plan'), \
                patch.object(replace, 'change_cluster', side_effect=lambda enabled: calls.append(('maintenance', enabled))), \
                patch.object(replace.bootstrap, 'run', side_effect=lambda *args, **_kw: calls.append(args[1:])), \
                patch.object(replace.native, 'write_key', side_effect=lambda path, _value: calls.append(('key', Path(path).name))), \
                patch.object(replace, 'quorum_with_peer', side_effect=[False, True]), \
                patch.object(replace.time, 'sleep'):
            result = replace.rotate_key(None, replace.key_hash(self.key))
        self.assertEqual(result['peer'], 'node-b')
        self.assertEqual(calls, [('maintenance', True), ('stop', 'pacemaker.service'),
                                 ('stop', 'corosync-qdevice.service', 'corosync.service'),
                                 ('key', replace.PREVIOUS_KEY), ('key', 'authkey'), ('-t',),
                                 ('start', 'corosync.service'), ('start', 'corosync-qdevice.service'),
                                 ('start', 'pacemaker.service')])
        self.audit.assert_called_once_with('cluster_standby_key_rotation_started', 'a' * 32)

    def test_waiting_again_after_rotation_does_not_stop_anything(self):
        with patch.object(replace.native, 'digest', return_value=replace.key_hash(self.key)), \
                patch.object(replace, 'quorum_with_peer', return_value=False), \
                patch.object(replace, 'JOIN_TIMEOUT', -1), \
                patch.object(replace.bootstrap, 'run') as run, \
                self.assertRaisesRegex(replace.StepRefused, 'run rotate-key again'):
            replace.rotate_key(None, replace.key_hash(self.key))
        run.assert_not_called()

    def test_standby_installs_the_key_only_after_join(self):
        state = dict(operation='a' * 32, phase='reserved', replacement=dict(target='8108'))
        with patch.object(replace, 'replacement_state', return_value=(plan(), self.folder, state)), \
                patch.object(replace.native, 'write_key') as write, \
                self.assertRaisesRegex(replace.StepRefused, 'Run join'):
            replace.install_key(self.folder / replace.NEXT_KEY)
        write.assert_not_called()
        state = dict(operation='a' * 32, phase='transport', configHash='c', replacement=dict(target='8108'))
        with patch.object(replace, 'replacement_state', return_value=(plan(), self.folder, state)), \
                patch.object(replace.native, 'digest', side_effect=['c', replace.key_hash(self.key)]), \
                patch.object(replace.native, 'KEY', self.folder / 'authkey'), \
                patch.object(replace, 'check_fencing'), \
                patch.object(replace.native, 'save'), \
                patch.object(replace.native, 'write_key') as write, \
                patch.object(replace.native, 'start') as start:
            result = replace.install_key(self.folder / replace.NEXT_KEY)
        write.assert_called_once_with(self.folder / 'authkey', self.key)
        start.assert_called_once_with('a' * 32)
        self.assertIn(replace.key_hash(self.key), result['next'])

    def test_finish_waits_for_both_pacemaker_nodes(self):
        seen = dict(credential=credential(8108), targets=['8101', '8108'], peerMember=True,
                    evidence=dict(quorate=True, owners=1), profileTarget='8108')
        with patch.object(replace, 'facts', return_value=seen), \
                patch.object(replace, 'pacemaker_online', return_value={'node-a'}), \
                patch.object(replace, 'change_cluster') as change, \
                self.assertRaisesRegex(replace.StepRefused, 'start-cluster'):
            replace.finish(None)
        change.assert_not_called()
        with patch.object(replace, 'facts', return_value=seen), \
                patch.object(replace, 'pacemaker_online', return_value={'node-a', 'node-b'}), \
                patch.object(replace, 'change_cluster') as change, \
                patch.object(replace.cluster_maintenance, 'query'), \
                patch.object(replace.native, 'configuration_matches', return_value=True), \
                patch.object(replace.cluster_status, 'evidence', return_value=dict(state='protected', owners=1)):
            self.assertEqual(replace.finish(None)['protection'], 'protected')
        change.assert_called_once_with(False, standby='node-b')
        self.assertFalse((self.folder / replace.NEXT_KEY).exists())
        self.audit.assert_called_once_with('cluster_standby_replaced', 'a' * 32)


if __name__ == '__main__':
    unittest.main()
