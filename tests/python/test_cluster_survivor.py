"""A node running alone regains quorum only with proof that its peer is off."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts.deploy import cluster_survivor as survivor

ON = {'VIP_SURVIVOR_RECOVERY': 'true'}
CIB = ('<cib><configuration><crm_config><cluster_property_set id="proxypermit-bootstrap-options">'
       '<nvpair id="m" name="maintenance-mode" value="{}"/></cluster_property_set></crm_config>'
       '<nodes><node id="1" uname="node-a"/><node id="2" uname="node-b"/></nodes></configuration></cib>')


class SurvivorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(patch.stopall)
        self.state, self.run_id = {}, '100'
        self.quorate, self.waiting, self.members = True, False, {'node-a', 'node-b'}
        self.power, self.node, self.witness, self.maintenance = 'off', 'a', True, 'false'
        self.released, self.accepted = 0, True
        nodes = [dict(name='node-a', target='8101'), dict(name='node-b', target='8102')]
        for target, name, side in (
                (survivor.cluster, 'reserved', lambda: True),
                (survivor, 'corosync_run', lambda: self.run_id),
                (survivor, 'read_state', lambda: dict(self.state)),
                (survivor, 'write_state', lambda value: setattr(self, 'state', value)),
                (survivor, 'quorum', lambda: (self.quorate, self.waiting, self.members)),
                (survivor.native, 'load', lambda _operation: (dict(nodes=nodes), dict(node=self.node), Path(folder.name),
                                                              dict(phase='active'))),
                (survivor.cluster_setup, 'fence_targets', lambda _plan: ['8101', '8102']),
                (survivor.cluster_setup, 'protected', lambda *_a, **_k: dict(
                    operation='a' * 32, target=8102 if self.node == 'a' else 8101)),
                (survivor.cluster_maintenance, 'query', lambda: ET.fromstring(CIB.format(self.maintenance))),
                (survivor.cluster_status, 'evidence', lambda: dict(witnessConnected=self.witness)),
                (survivor.bootstrap, 'run', self.command),
                (survivor.time, 'sleep', lambda _seconds: None)):
            patch.object(target, name, side_effect=side).start()
        self.fence = patch.object(survivor, 'fence_status', side_effect=lambda *_a: self.power).start()
        self.audit = patch.object(survivor.native, 'audit').start()

    def command(self, *args, **_options):
        self.assertIn('quorum.cancel_wait_for_all', args)
        self.released += 1
        if self.accepted:
            self.quorate, self.waiting = True, False

    def blocked(self):
        """Quorum with both nodes first, then alone and blocked by wait_for_all."""
        self.quorate, self.waiting, self.members = True, False, {'node-a', 'node-b'}
        survivor.auto(ON)
        self.quorate, self.waiting = False, True
        self.members = {'node-a' if self.node == 'a' else 'node-b'}

    def test_disabled_by_default(self):
        self.blocked()
        for values in ({}, {'VIP_SURVIVOR_RECOVERY': 'false'}, {'VIP_SURVIVOR_RECOVERY': '1'}):
            self.assertEqual(survivor.auto(values)['action'], 'none')
        self.assertEqual(self.released, 0)

    def test_either_node_recovers_once_its_peer_is_proven_off(self):
        for node, target in (('a', '8102'), ('b', '8101')):
            with self.subTest(node=node):
                self.node, self.released = node, 0
                self.audit.reset_mock()
                self.blocked()
                self.assertEqual(survivor.auto(ON), dict(action='recovered', peerOff=target))
                self.assertEqual((self.released, self.fence.call_args.args[1]), (1, target))
                self.assertEqual([call.args[0] for call in self.audit.call_args_list],
                                 ['cluster_quorum_auto_recovery_requested', 'cluster_quorum_auto_recovered'])

    def test_a_cold_start_or_restarted_corosync_keeps_waiting_for_both_nodes(self):
        self.quorate, self.waiting, self.members = False, True, {'node-a'}
        self.assertEqual(survivor.auto(ON)['action'], 'none')
        self.blocked()
        self.run_id = '200'
        self.assertEqual(survivor.auto(ON)['action'], 'none')
        self.assertEqual(self.released, 0)

    def test_every_missing_proof_blocks_the_release(self):
        for name, value in (('power', 'on'), ('power', 'unverified'), ('witness', False), ('maintenance', 'true'),
                            ('members', {'node-a', 'node-b'})):
            with self.subTest(name=name, value=value):
                self.blocked()
                before = getattr(self, name)
                setattr(self, name, value)
                self.assertEqual(survivor.auto(ON)['action'], 'waiting')
                setattr(self, name, before)
        self.assertEqual(self.released, 0)

    def test_a_peer_that_joins_during_the_checks_is_not_overruled(self):
        self.blocked()
        def joined(*_args):
            self.members = {'node-a', 'node-b'}
            return 'off'
        self.fence.side_effect = joined
        self.assertEqual(survivor.auto(ON)['action'], 'waiting')
        self.assertEqual(self.released, 0)

    def test_no_release_without_an_audit_record(self):
        self.blocked()
        self.audit.side_effect = OSError('disk full')
        with self.assertRaises(OSError):
            survivor.auto(ON)
        self.assertEqual(self.released, 0)

    def test_unconfirmed_releases_stop_after_three_attempts(self):
        self.blocked()
        self.accepted = False
        with patch.object(survivor, 'CONFIRM', 0):
            for _ in range(survivor.ATTEMPTS):
                with self.assertRaises(survivor.StepRefused):
                    survivor.auto(ON)
            self.assertEqual(survivor.auto(ON)['action'], 'exhausted')
        self.assertEqual(self.released, survivor.ATTEMPTS)


if __name__ == '__main__':
    unittest.main()
