"""Guards of the guided standby replacement on node A."""
import json
import tempfile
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


if __name__ == '__main__':
    unittest.main()
