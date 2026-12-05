"""The explicit VIP return to node A."""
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


if __name__ == '__main__':
    unittest.main()
