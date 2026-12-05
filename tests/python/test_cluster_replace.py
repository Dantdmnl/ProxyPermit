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
            with self.subTest(power=power), self.facts(dict(quorate=True, owners=1, state='degraded')),                     patch.object(replace, 'fence_status', return_value=power):
                self.assertEqual(replace.status()['next'], step)
        with self.facts(dict(waitingForAll=True, quorate=False)):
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
        nss = {name: (('fixture-' + name).encode(), 0o600) for name in replace.NSS_FILES}
        with patch.object(replace, 'survivor', return_value=('a' * 32, plan(), folder)), \
                patch.object(replace, 'facts', return_value=dict(evidence=dict(quorate=True, owners=1), peerMember=False,
                                                                targets=['8101', '8108'], profileTarget='8108')), \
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
        self.assertEqual(nss['key4.db'], (b'fixture-key4.db', 0o600))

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


if __name__ == '__main__':
    unittest.main()
