import time
import unittest
from xml.etree import ElementTree as ET

from app.core import cluster_lease, policy_writer as writer

TOKEN, BASE = 'a' * 32, 'b' * 64
CIB = '<cib><configuration><nodes><node id="1" uname="node-a"/><node id="2" uname="node-b"/></nodes></configuration><status/></cib>'
EVENT = dict(action='off', target='node-a', delegate='node-b', status='success', completed='2026-12-23 12:25:34.536640Z')
FENCED_AT = 1798028734.53664


def monitor(events=(), **node):
    root = ET.Element('pacemaker-result')
    values = {'name': 'node-a', 'online': 'false', 'unclean': 'false', 'pending': 'false', **node}
    ET.SubElement(ET.SubElement(root, 'nodes'), 'node', values)
    history = ET.SubElement(root, 'fence_history')
    for event in events:
        ET.SubElement(history, 'fence_event', {**EVENT, **event})
    return root


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.root = ET.fromstring(CIB)

    def test_claim_and_release_restore_the_configuration(self):
        self.assertIsNone(writer.marker(self.root))
        writer.claim(self.root, 'node-b', TOKEN, BASE, 1)
        self.assertEqual(writer.marker(self.root), dict(owner='node-b', token=TOKEN, base=BASE, created='1'))
        with self.assertRaises(writer.WriterConflict):
            writer.claim(self.root, 'node-b', 'c' * 32, BASE, 2)
        with self.assertRaises(writer.WriterConflict):
            writer.release(self.root, 'c' * 32)
        writer.release(self.root, TOKEN)
        self.assertEqual(ET.tostring(self.root), ET.tostring(ET.fromstring(CIB)))
        with self.assertRaises(writer.WriterConflict):
            writer.release(self.root, TOKEN)

    def test_invalid_requests_and_records_are_refused(self):
        for arguments in (('node-c', TOKEN, BASE, 1), ('node-b', 'x', BASE, 1), ('node-b', TOKEN, None, 1), ('node-b', TOKEN, BASE, -1)):
            with self.subTest(arguments=arguments), self.assertRaises(writer.WriterConflict):
                writer.claim(self.root, *arguments)
        self.assertEqual(ET.tostring(self.root), ET.tostring(ET.fromstring(CIB)))
        writer.claim(self.root, 'node-b', TOKEN, BASE, 1)
        self.root.find(f".//nvpair[@id='{writer.WRITER_ID}-owner']").set('value', 'node-c')
        with self.assertRaises(writer.WriterConflict):
            writer.marker(self.root)

    def test_maintenance_and_takeover_exclude_each_other_but_records_coexist(self):
        cluster_lease.claim(self.root, 'node-b', TOKEN, 1)
        with self.assertRaises(writer.WriterConflict):
            writer.claim(self.root, 'node-b', TOKEN, BASE, 1)
        root = ET.fromstring(CIB)
        writer.claim(root, 'node-b', TOKEN, BASE, 1)
        self.assertIsNone(cluster_lease.marker(root))


class FencingProofTests(unittest.TestCase):
    def fenced(self, *events, last_online=FENCED_AT - 10, **node):
        return writer.fenced_at(monitor(events, **node), 'node-b', 'node-a', last_online)

    def test_confirmed_power_off_after_departure_is_proof(self):
        self.assertTrue(self.fenced({}))
        self.assertTrue(self.fenced(dict(action='reboot')))
        self.assertTrue(self.fenced(dict(status='failed'), {}))

    def test_anything_less_is_not_proof(self):
        self.assertFalse(self.fenced())  # Offline alone, for example after a clean stop.
        for event in (dict(status='failed'), dict(status='pending'), dict(action='on'), dict(target='node-b'),
                      dict(delegate='node-a'), dict(completed='yesterday'), dict(completed='2026-12-23 12:25:34')):
            with self.subTest(event=event):
                self.assertFalse(self.fenced(event))
        self.assertFalse(self.fenced({}, dict(status='pending')))
        for node in (dict(online='true'), dict(unclean='true'), dict(pending='true'), dict(name='other')):
            with self.subTest(node=node):
                self.assertFalse(self.fenced({}, **node))
        for last_online in (FENCED_AT, FENCED_AT + 60, None, 0, True):
            with self.subTest(last_online=last_online):
                self.assertFalse(self.fenced({}, last_online=last_online))

    def test_time_notations(self):
        self.assertAlmostEqual(writer.moment(EVENT['completed']), FENCED_AT, places=3)
        self.assertAlmostEqual(writer.moment('2026-12-23 13:25:34 +01:00'), int(FENCED_AT), places=3)
        self.assertIsNone(writer.moment('2026-13-23 12:25:34Z'))


class DecisionTests(unittest.TestCase):
    def test_takeover_needs_every_condition(self):
        status = dict(state='degraded', quorate=True, policySafe=True, owners=1)
        good = dict(holds_vip=True, fenced=True, applied=BASE, recorded=None)
        self.assertIsNone(writer.takeover_obstacle(status, **good))
        for change, reason in ((dict(holds_vip=False), 'vip-elsewhere'), (dict(fenced=False), 'peer-unconfirmed'),
                               (dict(applied=None), 'no-policy'), (dict(recorded={}), 'writer-recorded')):
            self.assertEqual(writer.takeover_obstacle(status, **{**good, **change}), reason)
        for change in (dict(state='unsafe'), dict(state='unknown'), dict(quorate=False), dict(policySafe=False), dict(owners=0), dict(owners=2)):
            self.assertEqual(writer.takeover_obstacle({**status, **change}, **good), 'cluster-unconfirmed')
        self.assertEqual(writer.takeover_obstacle({}, **good), 'cluster-unconfirmed')

    def state(self, **values):
        return dict(dict(version=1, checked=1000, enforced=True, confirmed=True, quorate=True, peerOnline=False, obstacle=None,
                         owner=None, token=TOKEN, base=BASE, fencedAt=None), **values)

    def test_node_a_writes_only_after_the_cluster_confirmed_it(self):
        self.assertTrue(writer.may_write('a', self.state()))
        # The confirmation lasts until a restart, also when the cluster status is no longer refreshed.
        self.assertTrue(writer.may_write('a', self.state(quorate=False), now=9999))
        self.assertFalse(writer.may_write('a', None))
        self.assertFalse(writer.may_write('a', self.state(confirmed=False)))
        self.assertFalse(writer.may_write('a', self.state(owner='peer')))
        self.assertTrue(writer.may_write('a', self.state(enforced=False, confirmed=False)))

    def test_node_b_writes_only_with_current_proof(self):
        good = self.state(owner='local', fencedAt=900)
        self.assertTrue(writer.may_write('b', good, now=1005))
        for change in (dict(owner=None), dict(owner='peer'), dict(quorate=False), dict(fencedAt=None)):
            self.assertFalse(writer.may_write('b', {**good, **change}, now=1005), change)
        self.assertFalse(writer.may_write('b', good, now=1100))
        # After offering its rules, B waits until A is proven off again.
        self.assertFalse(writer.may_write('b', good, offered=950, now=1005))
        self.assertTrue(writer.may_write('b', good, offered=850, now=1005))

    def test_handback_never_overwrites_a_newer_publication(self):
        state = self.state(owner='peer', checked=int(time.time()))
        offer = dict(token=TOKEN, base=BASE, offered='c' * 64)
        self.assertEqual(writer.handback(state, live=BASE, **offer), 'accept')
        self.assertEqual(writer.handback(state, live='c' * 64, **offer), 'accept')
        self.assertEqual(writer.handback(state, live='c' * 64, accepted='c' * 64, **offer), 'complete')
        self.assertEqual(writer.handback(state, live='d' * 64, accepted='d' * 64, **offer), 'accept')
        self.assertEqual(writer.handback(state, live='d' * 64, **offer), 'conflict')
        self.assertEqual(writer.handback(state, live=BASE, **{**offer, 'token': 'd' * 32}), 'refuse')
        for change in (dict(owner=None), dict(owner='local'), dict(confirmed=False), dict(checked=1)):
            self.assertEqual(writer.handback({**state, **change}, live=BASE, **offer), 'refuse', change)


if __name__ == '__main__':
    unittest.main()
