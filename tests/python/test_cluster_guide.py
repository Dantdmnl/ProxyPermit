"""The guided cluster setup: pasted blocks, keys for one node only, and the order of the steps."""
import base64
from contextlib import nullcontext
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import DEFAULT, patch

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from app.core import cluster_setup
from scripts.deploy import cluster_guide as guide

PLAN = {'version': 1, 'platform': 'proxmox', 'witness': '192.0.2.13', 'fenceAddress': '192.0.2.100',
        'nodes': [{'name': 'proxy-a', 'address': '192.0.2.11', 'target': '201'},
                  {'name': 'proxy-b', 'address': '192.0.2.12', 'target': '202'}]}
STAMP = cluster_setup.plan_hash(PLAN)
OPERATION = 'a1' * 16


class GuideTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.said = []
        self.start(patch.object(guide, 'say', side_effect=lambda text='': self.said.append(text)))
        self.start(patch.object(guide, 'STATE', self.folder / 'guide.json'))
        self.start(patch.object(guide.bootstrap, 'FOLDER', self.folder))
        self.start(patch.object(guide.native, 'STATE', self.folder / 'state.json'))
        self.start(patch.object(guide.preflight, 'CREDENTIAL', self.folder / 'fencing.json'))
        self.start(patch.object(guide, 'FENCE_CA', self.folder / 'fencing-ca.pem'))
        self.start(patch.object(guide.install, 'maintenance_lock', side_effect=nullcontext))
        self.start(patch.object(guide.cluster_setup, 'protected', side_effect=lambda path, private=False: json.loads(Path(path).read_text())))
        self.start(patch.object(guide.time, 'sleep'))
        self.clock = self.start(patch.object(guide.bootstrap, 'run', return_value=SimpleNamespace(stdout='NTP=yes\nNTPSynchronized=yes\n')))

    def start(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    @property
    def output(self):
        return '\n'.join(self.said)

    def test_a_pasted_block_survives_extra_text_but_not_a_change_or_the_wrong_kind(self):
        value = {'planHash': STAMP, 'request': 'x' * 3000}
        pasted = 'user@host:~$ \n  ' + guide.block(guide.REQUEST, value).replace('\n', '  \r\n  ') + '\nnext line\n'
        self.assertTrue(all(len(line) < 80 for line in guide.block(guide.REQUEST, value).splitlines()))
        source = io.StringIO(pasted)
        self.assertEqual(guide.read_block(guide.REQUEST, source), value)
        self.assertEqual(source.read(), 'next line\n')
        with self.assertRaisesRegex(ValueError, 'needs "WITNESS REPLY"'):
            guide.read_block(guide.REPLY, io.StringIO(pasted))
        lines = guide.block(guide.REQUEST, value).splitlines()
        for broken in ([lines[0], *lines[2:]], [lines[0], lines[1].swapcase(), *lines[2:]], [lines[0], '!', lines[-1]]):
            with self.assertRaisesRegex(ValueError, 'incomplete or changed'):
                guide.read_block(guide.REQUEST, io.StringIO('\n'.join(broken)))
        for unfinished in ('', '\n'.join(lines[:-1])):
            with self.assertRaisesRegex(ValueError, 'No complete block'):
                guide.read_block(guide.REQUEST, io.StringIO(unfinished))
        with self.assertRaisesRegex(ValueError, 'too long'):
            guide.read_block(guide.REQUEST, io.StringIO('x' * 40000 + '\n'))
        bomb = guide.block(guide.REQUEST, {'x': '0' * 200000})
        with self.assertRaisesRegex(ValueError, 'incomplete or changed'):
            guide.read_block(guide.REQUEST, io.StringIO(bomb))

    def test_only_node_b_can_read_the_cluster_keys_of_this_setup(self):
        private = X25519PrivateKey.generate()
        public = private.public_key().public_bytes_raw()
        sealed = guide.seal({'authkey': 'secret-value'}, public, STAMP + OPERATION)
        self.assertNotIn('secret-value', json.dumps(sealed) + base64.b64decode(sealed['sealed']).decode('latin-1'))
        self.assertEqual(guide.unseal(sealed, private.private_bytes_raw(), STAMP + OPERATION), {'authkey': 'secret-value'})
        for key, bound in ((X25519PrivateKey.generate().private_bytes_raw(), STAMP + OPERATION), (private.private_bytes_raw(), STAMP + 'b2' * 16)):
            with self.assertRaisesRegex(ValueError, 'another run'):
                guide.unseal(sealed, key, bound)

    def test_certificates_and_keys_travel_from_a_to_the_witness_and_b_without_a_readable_secret(self):
        """Three hosts, each with its own folder; only the certificate tools are replaced."""
        a, b = {'version': 1, 'planHash': STAMP}, {'version': 1, 'planHash': STAMP}
        folder = self.folder / OPERATION
        folder.mkdir()
        (folder / 'witness-client.key').write_bytes(b'cluster private key')
        (folder / 'authkey').write_bytes(b'K' * 1024)
        stored = []
        with patch.multiple(guide, new_request=DEFAULT, import_certificate=DEFAULT, stored=DEFAULT) as tools, \
                patch.object(guide.preflight, 'perform') as perform, patch.object(guide.secrets, 'token_hex', return_value=OPERATION), \
                patch.object(guide.native, 'private_bytes', side_effect=lambda path, maximum=65536: Path(path).read_bytes()), \
                patch.object(guide.native, 'write_key', side_effect=lambda path, value: stored.append(value)):
            tools['new_request'].return_value = b'request'
            tools['stored'].side_effect = {'QNet CA': b'ca', 'Cluster Cert': b'certificate'}.get
            self.assertFalse(guide.enroll_a(PLAN, STAMP, a, PLAN['nodes'][1]))
            request = guide.read_block(guide.REQUEST, io.StringIO(self.output))
            self.assertEqual((request['plan'], base64.b64decode(request['request'])), (PLAN, b'request'))
            self.said.clear()
            self.assertFalse(guide.enroll_b(PLAN, STAMP, b, PLAN['nodes'][0]))
            join = self.output
            self.said.clear()
            reply = guide.block(guide.REPLY, dict(planHash=STAMP, ca=guide.text(b'ca'), certificate=guide.text(b'certificate')))
            with patch('builtins.input', return_value=''), patch('sys.stdin', io.StringIO(reply + '\n' + join)):
                self.assertTrue(guide.enroll_a(PLAN, STAMP, a, PLAN['nodes'][1]))
            keys = self.output[self.output.index('-----BEGIN PROXYPERMIT CLUSTER KEYS'):]
            for secret in (b'cluster private key', b'K' * 64):
                self.assertNotIn(base64.b64encode(secret).decode()[:24], keys.replace('\n', ''))
            (folder / 'authkey').unlink()
            with patch('builtins.input', return_value=''), patch('sys.stdin', io.StringIO(keys)):
                self.assertTrue(guide.enroll_b(PLAN, STAMP, b, PLAN['nodes'][0]))
            self.assertEqual((stored, b['operation']), ([b'K' * 1024], OPERATION))
            self.assertEqual(tools['import_certificate'].call_args.args[2:], (b'ca', b'certificate', b'cluster private key'))
            self.assertEqual([call.args[0] for call in perform.call_args_list], ['workspace', 'workspace', 'witness', 'key', 'workspace', 'witness', 'key'])

    def test_the_witness_recognizes_the_cluster_in_a_request_with_every_openssl_version(self):
        self.assertTrue(guide.requested_by('subject=CN=proxypermit-0123\n', 'proxypermit-0123'))
        self.assertTrue(guide.requested_by('Certificate request self-signature verify OK\nsubject=CN=proxypermit-0123\n', 'proxypermit-0123'))
        for other in ('', 'subject=CN=proxypermit-01234\n', 'subject=CN=other,O=proxypermit-0123\n'):
            self.assertFalse(guide.requested_by(other, 'proxypermit-0123'))

    def test_a_block_of_another_plan_is_refused(self):
        reply = guide.block(guide.REPLY, dict(planHash='0' * 64, ca='', certificate=''))
        state = {'operation': OPERATION, 'requested': True}
        with patch.object(guide.preflight, 'perform'), patch.object(guide, 'import_certificate') as imported, \
                patch('builtins.input', return_value=''), patch('sys.stdin', io.StringIO(reply)), self.assertRaisesRegex(ValueError, 'different cluster plan'):
            guide.enroll_a(PLAN, STAMP, state, PLAN['nodes'][1])
        imported.assert_not_called()

    def test_a_fencing_token_is_kept_only_after_proxmox_confirms_it(self):
        answers = ['pve1.example.net', 'pve1', 'fence-a@pve!proxypermit', '2099-01-01']
        with patch('builtins.input', side_effect=lambda _question: answers.pop(0)), patch.object(guide.getpass, 'getpass', return_value='0' * 36), \
                patch.object(guide, 'read_pem', return_value='certificate'), patch('scripts.deploy.proxmox_fence.install'), \
                patch('scripts.deploy.proxmox_fence.require_library'), \
                patch.object(guide, 'power', side_effect=['', 'ON']) as power:
            with self.assertRaisesRegex(ValueError, 'was not kept'):
                guide.configure_fencing(PLAN['nodes'][1])
            self.assertFalse(guide.preflight.CREDENTIAL.exists())
            answers[:] = ['pve1.example.net', 'pve1', 'fence-a@pve!proxypermit', '2099-01-01']
            guide.configure_fencing(PLAN['nodes'][1])
        saved = json.loads(guide.preflight.CREDENTIAL.read_text())
        self.assertEqual((saved['target'], saved['expires'], power.call_count), (202, 4070908800, 2))
        self.assertNotIn('0' * 36, self.output)
        answers[:] = ['pve1.example.net', 'pve1', 'root@pam!all', '2099-01-01']
        with patch('builtins.input', side_effect=lambda _question: answers.pop(0)), patch('scripts.deploy.proxmox_fence.require_library') as library:
            with self.assertRaisesRegex(ValueError, 'realm pve'):
                guide.configure_fencing(PLAN['nodes'][1])
            library.side_effect = ValueError('Install the OS fencing library first')
            with patch.object(guide, 'ask') as questions, self.assertRaisesRegex(ValueError, 'fencing library'):
                guide.configure_fencing(PLAN['nodes'][1])
            questions.assert_not_called()

    def test_the_other_node_is_switched_off_only_after_its_name_is_typed(self):
        (self.folder / OPERATION).mkdir()
        guide.preflight.CREDENTIAL.write_text(json.dumps({'target': 202}))
        with patch.object(guide, 'fence') as fence, patch.object(guide, 'power', side_effect=['ON', 'ON', 'OFF', 'OFF', 'ON']), \
                patch.object(guide.preflight, 'perform') as perform:
            for answer in ('', 'yes', 'proxy-a'):
                with patch('builtins.input', return_value=answer), self.assertRaisesRegex(ValueError, 'Nothing was changed'):
                    guide.test_fencing(OPERATION, PLAN['nodes'][1])
            fence.assert_not_called()
            with patch('builtins.input', return_value='proxy-b'):
                guide.test_fencing(OPERATION, PLAN['nodes'][1])
        self.assertEqual([call.args[1] for call in fence.call_args_list], ['off'])
        self.assertEqual([call.args[0] for call in perform.call_args_list], ['fence-off', 'fence-on'])

    def test_the_owner_of_the_address_waits_for_the_block_of_the_other_node(self):
        topology = {'interface': 'eth0', 'vip': '192.0.2.10/24'}
        report = {'operation': OPERATION, 'planHash': STAMP, 'phase': 'reserved', 'name': 'proxy-b', 'vipPresent': False, 'checked': 1}
        folder = self.folder / OPERATION
        folder.mkdir()
        with patch.object(guide.native, 'reserve', return_value=report) as reserve, patch('builtins.input', return_value='yes'):
            with patch.object(guide.ha_resource, 'owns_vip', return_value=False):
                self.assertFalse(guide.reserve(topology, OPERATION, folder, STAMP, PLAN['nodes'][0]))
            pasted = self.output
            with patch.object(guide.ha_resource, 'owns_vip', return_value=True), patch('sys.stdin', io.StringIO('')), self.assertRaises(ValueError):
                guide.reserve(topology, OPERATION, folder, STAMP, PLAN['nodes'][1])
            self.assertEqual(reserve.call_count, 1)
            with patch.object(guide.ha_resource, 'owns_vip', return_value=True), patch('sys.stdin', io.StringIO(pasted)):
                self.assertTrue(guide.reserve(topology, OPERATION, folder, STAMP, PLAN['nodes'][1]))
        self.assertEqual(json.loads((folder / 'peer-reserved.json').read_text()), report)
        self.assertEqual(reserve.call_count, 2)

    def bring_up(self, side, phase, following='review', **changes):
        steps = []
        def step(name):
            return lambda *args, **options: steps.append(name) or {'phase': name}
        mocks = {name: step(name) for name in ('transport', 'start', 'pacemaker', 'seed', 'activate', 'finalize')}
        evidence = [{'state': 'configured'}, {'state': 'protected'}]
        with patch.multiple(guide.native, load=lambda _operation: ({}, {}, self.folder, {'phase': phase}), activation_ready=lambda _value: True, status=lambda _operation: {'next': following},
                            **{**mocks, **changes}), \
                patch.object(guide, 'matching', side_effect=lambda plan, role=None: steps.append('match') or role is None), \
                patch.object(guide.cluster_status, 'evidence', side_effect=lambda: evidence.pop(0) if len(evidence) > 1 else evidence[0]):
            guide.bring_up(PLAN, side, OPERATION, PLAN['nodes'][1])
        return steps

    def test_a_adds_and_starts_the_address_while_b_waits_for_it(self):
        self.assertEqual(self.bring_up('a', 'reserved'), ['transport', 'start', 'pacemaker', 'seed', 'activate'])
        self.assertEqual(self.bring_up('b', 'reserved'), ['transport', 'start', 'pacemaker', 'match', 'seed', 'finalize'])

    def test_an_interrupted_setup_continues_where_it_stopped(self):
        self.assertEqual(self.bring_up('a', 'running'), ['pacemaker', 'seed', 'activate'])
        self.assertEqual(self.bring_up('a', 'configured'), ['activate'])
        self.assertEqual(self.bring_up('a', 'activating'), ['finalize'])
        self.assertEqual(self.bring_up('a', 'activating', following='retry-activation'), ['activate'])
        self.assertEqual(self.bring_up('b', 'configured'), ['finalize'])

    def test_a_node_that_is_not_ready_yet_is_tried_again(self):
        answers = [ValueError('not yet'), ValueError('not yet'), {'phase': 'running'}]
        def pacemaker(_operation):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.assertEqual(self.bring_up('a', 'running', pacemaker=pacemaker), ['seed', 'activate'])
        with patch.object(guide.time, 'monotonic', side_effect=[0, 5, 1000]), self.assertRaisesRegex(ValueError, 'continues here'):
            guide.wait('Waiting', lambda: None, 900)

    def test_a_server_that_just_restarted_waits_for_its_clock(self):
        self.clock.side_effect = [SimpleNamespace(stdout=f'NTP=yes\nNTPSynchronized={value}\n') for value in ('no', 'no', 'yes')]
        guide.require_clock()
        self.assertIn('Waiting until the clock', self.output)
        self.clock.side_effect = None
        self.clock.return_value = SimpleNamespace(stdout='NTP=no\nNTPSynchronized=no\n')
        with self.assertRaisesRegex(ValueError, 'set-ntp true'):
            guide.require_clock()

    def test_a_finished_setup_shows_its_state_in_words(self):
        for report, words in (({'vipPresent': True, 'protection': 'protected'}, ('on this node', 'Protection: active')),
                              ({'vipPresent': False, 'protection': 'degraded'}, ('belongs on proxy-b', 'needs attention (degraded)'))):
            self.said.clear()
            guide.show_status(report, PLAN['nodes'][1])
            for text in words:
                self.assertIn(text, self.output)

    def test_a_host_without_a_plan_or_pair_gets_the_next_step(self):
        environment = self.folder / '.env'
        with patch.object(guide, 'ENVIRONMENT', environment), patch.object(guide.cluster_setup, 'PLAN', self.folder / 'plan.json'):
            environment.write_text('PROXYPERMIT_MANAGED_HA=false\n')
            with self.assertRaisesRegex(ValueError, 'two paired nodes'):
                guide.node()
            environment.write_text('PROXYPERMIT_MANAGED_HA=true\nPROXYPERMIT_HA_NODE=a\n')
            with self.assertRaisesRegex(ValueError, 'no cluster plan yet'):
                guide.node()

    def test_the_command_shows_the_reason_without_a_traceback(self):
        with patch.object(guide.install, 'require_linux_root'), patch.object(guide, 'ENVIRONMENT', self.folder / 'missing'), \
                patch.object(guide.os, 'umask'), patch.object(guide, 'witness', side_effect=ValueError('The reason.')):
            self.assertEqual(guide.main([]), 1)
        self.assertIn('Stopped: The reason.', self.output)


if __name__ == '__main__':
    unittest.main()
