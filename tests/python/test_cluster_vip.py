"""The explicit and automatic VIP return to node A."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts.deploy import cluster_vip as vip


def setUpModule():
    # Release checks run on installed cluster nodes: never read the host's real member record.
    folder = tempfile.TemporaryDirectory()
    isolated = patch('app.core.cluster_setup.MEMBERS', Path(folder.name) / 'cluster-members.json')
    isolated.start()
    unittest.addModuleCleanup(folder.cleanup)
    unittest.addModuleCleanup(isolated.stop)


def plan():
    return dict(version=1, platform='proxmox', witness='192.0.2.13', fenceAddress='192.0.2.100',
                nodes=[dict(name='node-a', address='192.0.2.11', target='8101'),
                       dict(name='node-b', address='192.0.2.12', target='8102')])


CIB = """<cib><configuration><crm_config><cluster_property_set id="proxypermit-bootstrap-options">
<nvpair id="m" name="maintenance-mode" value="false"/></cluster_property_set></crm_config>
<nodes><node id="1" uname="node-a"/><node id="2" uname="node-b"/></nodes><resources/><constraints>
<rsc_location id="proxypermit-prefer-a" rsc="proxypermit-vip" node="node-a" score="100"/></constraints></configuration></cib>"""

MONITOR = """<crm_mon><nodes><node name="node-a" online="true" standby="false"/><node name="node-b" online="true" standby="false"/></nodes>
<resources><resource id="proxypermit-vip"><node name="{owner}"/></resource></resources>
<node_history><node name="node-a"><resource_history id="proxypermit-vip" {failure}/></node></node_history></crm_mon>"""


class VipReturnTests(unittest.TestCase):
    def setUp(self):
        self.cib = [ET.fromstring(CIB)]
        self.owner = 'node-b'
        self.audit = patch.object(vip.native, 'audit').start()
        patch.object(vip, 'primary', return_value=('a' * 32, plan())).start()
        patch.object(vip.cluster_maintenance, 'query', side_effect=lambda: ET.fromstring(ET.tostring(self.cib[-1]))).start()
        patch.object(vip.cluster_maintenance, 'replace', side_effect=self.replaced).start()
        patch.object(vip.cluster_status, 'evidence', side_effect=lambda: dict(state='protected', owners=1)).start()
        patch.object(vip, 'proxy_healthy', return_value=True).start()
        patch.object(vip.cluster_setup, 'protected', return_value=dict(host='pve.example', pveNode='pve')).start()
        patch.object(vip.cluster_setup, 'fence_targets', return_value=['8101', '8102']).start()
        patch.object(vip.native, 'configuration_matches', return_value=True).start()
        patch.object(vip.time, 'sleep').start()
        self.failure = ''
        patch.object(vip.bootstrap, 'run', side_effect=self.crm).start()
        self.addCleanup(patch.stopall)

    def crm(self, *_args, **_kwargs):
        text = MONITOR.format(owner=self.owner, failure=self.failure)
        return type('Result', (), dict(returncode=0, stdout=text))()

    def replaced(self, root):
        self.cib.append(root)
        if root.find(f".//rsc_location[@id='{vip.RULE}']") is not None:
            self.owner = 'node-a'
        return True

    def rule(self):
        return self.cib[-1].find(f".//rsc_location[@id='{vip.RULE}']")

    def test_return_moves_the_vip_and_always_removes_the_temporary_rule(self):
        self.assertEqual(vip.status()['next'], 'return-to-a')
        self.assertTrue(vip.return_to_a()['changed'])
        self.assertIsNone(self.rule())
        self.assertEqual(self.cib[1].find(f".//rsc_location[@id='{vip.RULE}']").get('score'), 'INFINITY')
        self.assertIsNotNone(self.cib[-1].find(".//rsc_location[@id='proxypermit-prefer-a']"))
        self.assertEqual([call.args[0] for call in self.audit.call_args_list],
                         ['cluster_vip_return_requested', 'cluster_vip_returned'])
        self.assertFalse(vip.return_to_a()['changed'])

    def test_a_recorded_failure_on_a_blocks_the_return_with_the_cleanup_command(self):
        self.failure = 'fail-count="1"'
        self.assertEqual(vip.status()['blocked'], ['failure-on-a'])
        with self.assertRaisesRegex(vip.StepRefused, 'crm_resource --cleanup'):
            vip.return_to_a()
        self.assertEqual(len(self.cib), 1)
        self.audit.assert_not_called()

    def test_unhealthy_proxy_or_degraded_cluster_blocks_the_return(self):
        with patch.object(vip, 'proxy_healthy', return_value=False), self.assertRaisesRegex(vip.StepRefused, 'health'):
            vip.return_to_a()
        with patch.object(vip.cluster_status, 'evidence', return_value=dict(state='degraded', owners=1)), \
                self.assertRaisesRegex(vip.StepRefused, 'fully protected'):
            vip.return_to_a()
        self.assertEqual(len(self.cib), 1)

    def test_a_vip_that_does_not_arrive_still_loses_the_temporary_rule(self):
        def stuck(root):
            self.cib.append(root)
            return True
        with patch.object(vip.cluster_maintenance, 'replace', side_effect=stuck), patch.object(vip, 'TIMEOUT', 0), \
                self.assertRaisesRegex(vip.StepRefused, 'temporary rule was removed'):
            vip.return_to_a()
        self.assertIsNone(self.rule())
        self.assertEqual([call.args[0] for call in self.audit.call_args_list], ['cluster_vip_return_requested'])



class AutomaticReturnTests(VipReturnTests):
    """Timer ticks on A: a stable window, current policy and no back-and-forth."""
    def setUp(self):
        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.values = dict(VIP_AUTO_RETURN='true', VIP_AUTO_RETURN_DELAY='10',
                           SESSION_STATE_FILE=str(root / 'session-state.json'))
        self.state = {}
        patch.object(vip, 'read_auto_state', side_effect=lambda: dict(self.state)).start()
        patch.object(vip, 'write_auto_state', side_effect=self.store).start()
        patch.object(vip.cluster, 'reserved', return_value=True).start()
        patch.object(vip, 'pacemaker_since', return_value=0).start()
        self.policy(revision='r1', checked=100000)

    def store(self, value):
        self.state = dict(value)

    def policy(self, revision, checked, published='r1'):
        root = Path(self.folder.name)
        (root / 'ha-published-policy.json').write_text(json.dumps(dict(revision=published)))
        (root / 'ha-replication-status.json').write_text(json.dumps(dict(state='reported', revision=revision,
                                                                          checked=checked)))

    def tick(self, now, fresh=True):
        if fresh:
            self.policy(revision='r1', checked=now - 5)  # B reports regularly.
        return vip.auto(self.values, now=now)

    def test_settings_are_off_by_default_and_reject_unsafe_delays(self):
        self.assertEqual(vip.auto_settings({}), (False, 15))
        self.assertEqual(vip.auto_settings(dict(VIP_AUTO_RETURN='TRUE', VIP_AUTO_RETURN_DELAY='5')), (True, 5))
        for delay in ('4', '1441', '-5', '10min', ''):
            with self.subTest(delay=delay):
                self.assertEqual(vip.auto_settings(dict(VIP_AUTO_RETURN='true', VIP_AUTO_RETURN_DELAY=delay))[1],
                                 None if delay else 15)
        self.assertEqual(vip.auto({**self.values, 'VIP_AUTO_RETURN': 'false'}, now=100000)['action'], 'none')
        self.assertEqual(vip.auto({**self.values, 'VIP_AUTO_RETURN_DELAY': '1'}, now=100000)['action'], 'invalid-delay')
        self.assertEqual(self.owner, 'node-b')

    def test_returns_only_after_a_full_healthy_window(self):
        self.assertEqual(self.tick(100000)['returnAfter'], 100600)
        self.assertEqual(self.tick(100300)['action'], 'waiting')
        self.assertEqual(self.tick(100600)['action'], 'returned')
        self.assertEqual(self.owner, 'node-a')
        self.assertIsNone(self.rule())
        self.assertEqual([call.args[0] for call in self.audit.call_args_list],
                         ['cluster_vip_auto_return_requested', 'cluster_vip_auto_returned'])
        self.assertEqual(self.state, dict(returned=100600))

    def test_any_failed_check_restarts_the_window(self):
        self.tick(100000)
        with patch.object(vip, 'proxy_healthy', return_value=False):
            self.assertEqual(self.tick(100300)['blocked'], ['proxy-unhealthy'])
        self.assertEqual(self.tick(100600)['returnAfter'], 101200)
        self.assertEqual(self.owner, 'node-b')

    def test_the_window_counts_once_and_only_from_the_last_start_of_a(self):
        with patch.object(vip, 'pacemaker_since', return_value=99990):
            self.assertEqual(self.tick(100000)['returnAfter'], 100600)
        with patch.object(vip, 'pacemaker_since', return_value=100300):  # A restarted between two ticks.
            self.assertEqual(self.tick(100600)['returnAfter'], 101200)
            self.assertEqual(self.tick(101199)['action'], 'waiting')
            self.assertEqual(self.tick(101200)['action'], 'returned')

    def test_stale_or_different_policy_and_an_unknown_start_of_a_block_the_return(self):
        self.policy(revision='r0', checked=100000)
        self.assertIn('policy-not-current', self.tick(100000, fresh=False)['blocked'])
        self.policy(revision='r1', checked=100000)
        self.assertIn('policy-not-current', self.tick(100100, fresh=False)['blocked'])
        Path(self.folder.name, 'ha-publication-error.json').write_text('{}')
        self.assertIn('policy-not-current', self.tick(100010)['blocked'])
        Path(self.folder.name, 'ha-publication-error.json').unlink()
        with patch.object(vip, 'pacemaker_since', return_value=None):
            self.assertEqual(self.tick(100010)['blocked'], ['a-start-unknown'])
        self.assertNotIn('clearSince', self.state)

    def test_a_vip_that_leaves_a_soon_after_a_return_suspends_until_an_administrator_returns_it(self):
        self.state = dict(returned=100000)
        self.owner = 'node-a'
        self.assertEqual(self.tick(100500)['action'], 'none')
        self.owner = 'node-b'
        self.assertEqual(self.tick(101000)['action'], 'suspended')
        self.assertEqual(self.audit.call_args_list[-1].args[0], 'cluster_vip_auto_return_suspended')
        self.assertEqual(self.tick(110000)['action'], 'remains-suspended')
        self.assertEqual(self.owner, 'node-b')
        self.assertTrue(vip.auto_status(self.values)['suspended'])

    def test_planned_maintenance_or_standby_of_a_is_not_a_bounce(self):
        self.state = dict(returned=100000)
        self.cib.append(ET.fromstring(CIB.replace('<node id="1" uname="node-a"/>',
            '<node id="1" uname="node-a"><instance_attributes id="s"><nvpair id="s1" name="standby" value="on"/>'
            '</instance_attributes></node>')))
        self.assertNotEqual(self.tick(100500)['action'], 'suspended')
        self.assertNotIn('suspended', self.state)

    def test_maintenance_that_blocked_the_timer_is_not_a_bounce(self):
        self.state = dict(returned=100000)
        vip.planned_departure()  # The upgrade held the lock; the next tick runs after standby was restored.
        self.assertEqual(self.tick(100500)['returnAfter'], 101100)
        self.state = dict(suspended=1, returned=100000)
        vip.planned_departure()
        self.assertEqual(self.tick(100500)['action'], 'remains-suspended')

    def test_a_failed_automatic_move_suspends_and_never_leaves_the_rule(self):
        self.tick(100000)
        def stuck(root):
            self.cib.append(root)
            return True
        with patch.object(vip.cluster_maintenance, 'replace', side_effect=stuck), patch.object(vip, 'TIMEOUT', 0), \
                self.assertRaises(vip.StepRefused):
            self.tick(100600)
        self.assertIsNone(self.rule())
        self.assertIn('suspended', self.state)

    def test_node_b_and_unprotected_nodes_do_nothing(self):
        with patch.object(vip, 'primary', side_effect=vip.StepRefused('B')):
            self.assertEqual(self.tick(100000)['action'], 'not-node-a')
        with patch.object(vip.cluster, 'reserved', return_value=False):
            self.assertEqual(self.tick(100000)['action'], 'none')
        self.assertEqual(self.state, {})

if __name__ == '__main__':
    unittest.main()
