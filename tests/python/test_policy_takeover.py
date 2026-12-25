"""Two consoles that hand rule management to B and back, and the root job that records it."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

from app.core import filter_lists, policy_writer as control
from app.core.ha_policy import baseline
from app.i18n import CATALOGS
from app.web import ha_replication as replication, manager as main, policy_writer as web
from scripts.deploy import policy_writer as root

TOKEN = 'a' * 32
CIB = ('<cib><configuration><nodes><node id="1" uname="node-a"/><node id="2" uname="node-b"/></nodes></configuration><status/></cib>')
PROTECTED = dict(state='protected', quorate=True, policySafe=True, owners=1)


class HandbackTests(unittest.TestCase):
    """Both roles run in this process, each with its own files and exported cluster state."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.nodes = {}
        for name in ('a', 'b'):
            folder = self.folder / name
            folder.mkdir()
            (folder / 'filter.txt').write_text('^one\\.example$\n')
            (folder / 'tinyproxy.conf').write_text('Port 3128\nAllow 127.0.0.1\n')
            self.nodes[name] = dict(folder=folder, state=self.state())
        self.released = []
        real_is_file = Path.is_file
        firewall = Path('/etc/proxypermit/ha-firewall.json')
        summary = dict(filterMode='allowlist', filterType='ere', filterURLs=False)
        for item in (
                patch.object(main, 'ENABLE_AUTH', False), patch.object(web.cluster, 'reserved', return_value=True),
                patch.object(web.control, 'read', side_effect=lambda: self.nodes[os.environ['PROXYPERMIT_HA_NODE']]['state']),
                patch.object(web.control, 'result', return_value=None),
                patch.object(web, 'request_release', side_effect=self.released.append),
                patch('app.web.proxy.activation_supported', return_value=True),
                patch('app.web.proxy.summary', side_effect=lambda content: dict(summary, filterPath=str(main.whitelist_manager.whitelist_path))),
                patch('app.web.proxy.domain_editor_error', return_value=None), patch('app.web.history.domain_editor_error', return_value=None),
                patch('app.web.manager.domain_editor_error', return_value=None),
                patch.object(main, 'restart_tinyproxy_async'),
                patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)),
                patch.object(main.whitelist_manager, 'reload_tinyproxy', return_value=(True, None)),
                patch.object(Path, 'is_file', lambda path: path == firewall or real_is_file(path)),
                patch.object(replication, 'fetch_primary', side_effect=self.fetch),
                patch('app.web.ha_replication.CERTIFICATE_TRANSITION', self.folder / 'transition.json')):
            item.start()
            self.addCleanup(item.stop)
        with self.on('a'):
            replication.write_state('peer', dict(key='b' * 64))
            self.publish()
        with self.on('b'):
            replication.write_state('peer', dict(key='b' * 64, pin='c' * 64))
            self.reconcile()
            self.base = replication.read_state('applied-policy')['revision']

    def state(self, **values):
        return dict(dict(version=1, checked=int(time.time()), enforced=True, confirmed=True, quorate=True, peerOnline=True,
                         obstacle='vip-elsewhere', owner=None, fencedAt=None), **values)

    @contextmanager
    def on(self, name):
        folder = self.nodes[name]['folder']
        with patch.dict(os.environ, DEPLOYMENT_MODE='ha', PROXYPERMIT_MANAGED_HA='true', PROXYPERMIT_HA_NODE=name,
                        NODE0_ADDRESS='192.0.2.11', NODE1_ADDRESS='192.0.2.12', VIP_ADDRESS='192.0.2.10', DEMO_MODE='true',
                        TINYPROXY_CONFIG_PATH=str(folder / 'tinyproxy.conf'), SESSION_STATE_FILE=str(folder / 'session.json')), \
                patch.object(main.whitelist_manager, 'whitelist_path', folder / 'filter.txt'):
            yield folder

    def fetch(self, _pins, key, action, applied='', payload=None, **_):
        with self.on('a'):
            response = main.app.test_client().open(
                '/internal/ha/' + action, method='GET' if action == 'policy' else 'POST', json=payload,
                headers={'Authorization': 'Bearer ' + key, 'X-HA-Applied-Revision': applied})
            if response.status_code != 200:
                raise OSError(response.status_code)
            if (replication.state('handback-offer')).exists():
                main.app.extensions['ha_policy_handback']()  # systemd starts this when the file appears.
            return response.json

    def publish(self):
        main.record_published_policy(main.whitelist_manager.whitelist_path, main.logger)

    def reconcile(self):
        with main.app.app_context():
            main.app.extensions['ha_policy_reconcile']()

    def add(self, name, rule, status=200):
        with self.on(name):
            response = main.app.test_client().post('/api/entries', json=dict(content=rule, auto_restart=False))
            self.assertEqual(response.status_code, status, response.json)
            return response.json

    def rules(self, name):
        return (self.nodes[name]['folder'] / 'filter.txt').read_text()

    def take_over(self):
        """A was fenced and the root job recorded B."""
        self.nodes['b']['state'] = self.state(owner='local', token=TOKEN, base=self.base, peerOnline=False, fencedAt=time.time() - 5)
        self.nodes['a']['state'] = None
        with self.on('b'):
            self.reconcile()

    def return_a(self):
        self.nodes['b']['state'] = self.state(owner='local', token=TOKEN, base=self.base)
        self.nodes['a']['state'] = self.state(owner='peer', token=TOKEN, base=self.base)

    def finish(self):
        self.assertEqual(self.released, [TOKEN])
        self.nodes['a']['state'] = self.nodes['b']['state'] = self.state()
        with self.on('b'):
            self.assertIsNone(main.app.extensions['policy_writer_overview']('b'))
            self.reconcile()  # At once: the takeover was recorded, so its absence is final.
            self.assertIsNone(replication.read_state('takeover'))
            self.assertEqual(replication.read_state('replication-status')['state'], 'synchronized')

    def test_only_the_confirmed_writer_accepts_changes(self):
        self.add('b', 'two.example', 409)
        self.add('a', 'two.example')
        self.nodes['a']['state'] = None  # Just restarted.
        self.assertEqual(self.add('a', 'three.example', 409)['error'], CATALOGS['nl'][web.A_WAITING])
        with self.on('a'), main.app.test_request_context():
            self.assertFalse(main.get_app_config()['canEditRules'])

    def test_rules_from_b_return_to_a_without_loss(self):
        self.take_over()
        self.add('a', 'two.example', 409)
        self.add('b', 'two.example')
        with self.on('b'):
            self.reconcile()  # A is still away: nothing is offered or fetched.
            self.assertNotIn('offered', replication.read_state('takeover'))
        self.return_a()
        self.add('b', 'late.example', 409)
        with self.on('b'):
            self.reconcile()
            self.assertEqual(self.released, [])
            self.reconcile()
            self.assertEqual(replication.read_state('takeover')['result'], 'accepted')
        self.assertEqual(self.rules('a'), self.rules('b'))
        self.assertIn('two', self.rules('a'))
        self.finish()
        self.assertEqual(self.rules('a'), self.rules('b'))
        self.add('a', 'three.example')

    def test_b_can_continue_when_a_fails_again_during_the_return(self):
        self.take_over()
        self.add('b', 'two.example')
        self.return_a()
        with self.on('b'):
            self.reconcile()
        # A published the first offer and is then fenced again.
        self.nodes['b']['state'] = self.state(owner='local', token=TOKEN, base=self.base, peerOnline=False, fencedAt=time.time() - 60)
        self.add('b', 'three.example', 409)
        self.nodes['b']['state']['fencedAt'] = time.time() + 1
        self.add('b', 'three.example')
        self.return_a()
        with self.on('b'):
            self.reconcile()
            self.reconcile()
        self.assertIn('three', self.rules('a'))
        self.finish()

    def conflicting(self):
        with self.on('a') as folder:  # Published by A just before it failed; B never received it.
            (folder / 'filter.txt').write_text('^one\\.example$\n^only-a\\.example$\n')
            self.publish()
        self.take_over()
        self.add('b', 'only-b.example')
        self.return_a()
        before = self.rules('a')
        with self.on('b'):
            self.reconcile()
            self.reconcile()
            self.assertEqual(replication.read_state('takeover')['result'], 'conflict')
        self.assertEqual(self.rules('a'), before)
        self.assertEqual(self.released, [])

    def resolve(self, choice, status=202, **changes):
        with self.on('a'), patch('app.web.settings.secure_access', return_value=True), \
                patch.dict(main.app.extensions, reauthenticate_admin_change=lambda data: None):
            client = main.app.test_client()
            with client.session_transaction() as session:
                session.update(user='admin', proxy_csrf='token')
            shown = client.get('/api/policy-writer/conflict')
            self.assertEqual(shown.status_code, 200, shown.json)
            response = client.post('/api/policy-writer/resolve', headers={'X-CSRF-Token': 'token'},
                                   json={'choice': choice, 'token': shown.json['token'], 'digest': shown.json['digest'], **changes})
            self.assertEqual(response.status_code, status, response.json)
            if replication.state('handback-offer').exists():
                main.app.extensions['ha_policy_handback']()
            return shown.json

    def test_domains_of_filter_lists_do_not_hide_own_rules_in_the_comparison(self):
        self.conflicting()
        with patch('app.web.policy_writer.own_part', side_effect=filter_lists.own_part) as own, \
                patch('app.web.policy_writer.generated_part', side_effect=[filter_lists.block({'ads.example': True}), '']):
            shown = self.resolve('a')
        self.assertTrue(shown['lists'])
        self.assertEqual((own.call_count, shown['difference']['addedCount']), (2, 1))

    def test_conflict_keeps_both_versions_until_an_administrator_chooses_b(self):
        self.conflicting()
        self.resolve('b', 409, digest='d' * 64)
        shown = self.resolve('b')
        self.assertEqual([line['text'] for line in shown['difference']['removed']], ['only-a.example'])
        self.assertEqual(shown['difference']['addedCount'], 1)
        with self.on('b'):
            self.reconcile()
        self.assertEqual(self.rules('a'), self.rules('b'))
        self.assertIn('only\\-b', self.rules('a'))
        self.finish()

    def test_choosing_a_replaces_the_rules_on_b(self):
        self.conflicting()
        self.resolve('a')
        self.finish()
        self.assertEqual(self.rules('a'), self.rules('b'))
        self.assertIn('only-a', self.rules('b'))
        with self.on('b'):
            self.assertNotIn('diverged', replication.read_state('applied-policy'))

    def test_choosing_a_also_works_when_a_never_changed(self):
        self.take_over()
        self.add('b', 'only-b.example')
        edited = self.rules('b')
        self.return_a()
        self.resolve('a')
        self.finish()
        self.assertIn('only\\-b', edited)
        self.assertNotIn('only\\-b', self.rules('b'))

    def test_endpoint_refuses_other_takeovers_and_damaged_offers(self):
        filters = '^x$\n'
        offer = dict(token=TOKEN, base=self.base, filters=filters, digest=web.digest(filters))
        with self.on('a'):
            self.assertEqual(web.receive_offer(offer), 'waiting')
            self.nodes['a']['state'] = self.state(owner='peer', token='f' * 32, base=self.base)
            self.assertEqual(web.receive_offer(offer), 'waiting')
            self.assertFalse(replication.state('handback-offer').exists())
            for change in (dict(digest='0' * 64), dict(token='x'), dict(extra='1'), dict(filters=5)):
                with self.assertRaises(ValueError):
                    web.receive_offer({**offer, **change})
        with self.assertRaises(OSError):
            self.fetch((), 'd' * 64, 'handback', payload=offer)

    def test_takeover_request_is_checked_recorded_and_undone_when_it_fails(self):
        request = self.folder / 'request.json'
        ready = self.state(peerOnline=False, obstacle=None, fencedAt=time.time())
        with self.on('b'), patch('app.web.settings.secure_access', return_value=True), \
                patch.object(web.control, 'REQUEST', request), patch.object(web, 'account_for', return_value=dict(revision='r1')), \
                patch.object(web, 'account_role', return_value='admin'), patch.object(main, 'AUTH_ACCOUNTS_FILE', 'accounts.json'), \
                patch.object(web.subprocess, 'run') as run, \
                patch.dict(main.app.extensions, reauthenticate_admin_change=lambda data: None, track_operation=lambda *_: None):
            def post(**changes):
                client = main.app.test_client()
                with client.session_transaction() as session:
                    session.update(user='admin', proxy_csrf='token')
                return client.post('/api/policy-writer/takeover', headers={'X-CSRF-Token': 'token'}, json={'confirmed': True, **changes})
            with patch.object(main, 'ENABLE_AUTH', True), patch.object(main, 'current_role', return_value='admin'), \
                    patch.object(main, '_is_authenticated_request', return_value=True):
                self.assertEqual(post(confirmed=False).status_code, 400)
                refused = post()  # A is still online.
                self.assertEqual((refused.status_code, refused.json['reason']), (409, 'vip-elsewhere'))
                self.nodes['b']['state'] = ready
                run.side_effect = subprocess.CalledProcessError(1, 'systemctl')
                self.assertEqual(post().status_code, 409)
                self.assertFalse(request.exists() or replication.state('takeover').exists())
                run.side_effect = None
                queued = post()
                self.assertEqual(queued.status_code, 202, queued.json)
                value = json.loads(request.read_text())
                self.assertEqual((value['action'], value['base'], value['username']), ('claim', self.base, 'admin'))
                self.assertEqual(replication.read_state('takeover')['token'], value['id'])
                self.assertEqual(post().status_code, 409)
                # The root job took the request, but the exported state still shows no writer.
                request.unlink()
                job = dict(id=value['id'], action='claim', phase='running', created=value['created'])
                for result in (None, job):
                    with patch.object(web.control, 'result', return_value=result):
                        self.assertEqual(post().status_code, 409)
                        self.assertEqual(replication.read_state('takeover')['token'], value['id'])
                # Until the cluster has recorded it, B neither edits nor fetches rules.
                self.assertFalse(web.local_writer())
                with patch.object(replication, 'fetch_primary') as fetched:
                    self.reconcile()
                    fetched.assert_not_called()
                with patch.object(web.control, 'result', return_value=dict(job, phase='failed', error='quorum')):
                    self.assertEqual(post().status_code, 202)  # A refused takeover can be tried again.

    def test_obstacles_before_a_takeover(self):
        ready = self.state(peerOnline=False, obstacle=None, fencedAt=time.time())
        with self.on('b'):
            tools = main.app.extensions['policy_writer_overview']
            self.nodes['b']['state'] = ready
            with main.app.test_request_context(), patch.dict(main.app.extensions, has_permission=lambda name: True):
                self.assertEqual(tools('b')['state'], 'available')
                peer = replication.read_state('peer')
                replication.write_state('peer', {key: value for key, value in peer.items() if key != 'writerProtocol'})
                self.assertEqual(tools('b')['reason'], 'peer-version')
                replication.write_state('peer', peer)
                (self.nodes['b']['folder'] / 'filter.txt').write_text('^other$\n')
                self.assertEqual(tools('b')['reason'], 'local-changes')
                self.nodes['b']['state'] = {**ready, 'obstacle': 'peer-unconfirmed'}
                self.assertEqual(tools('b')['reason'], 'peer-unconfirmed')
                self.nodes['b']['state'] = self.state()
                self.assertIsNone(tools('b'))


class RootJobTests(unittest.TestCase):
    def setUp(self):
        self.cib = ET.fromstring(CIB)
        self.replaced = 0
        self.online = 'false'
        self.accept = True
        for item in (patch.object(root.maintenance, 'query', side_effect=lambda: ET.fromstring(ET.tostring(self.cib))),
                     patch.object(root.maintenance, 'replace', side_effect=self.replace),
                     patch.object(root.maintenance, 'local_name', side_effect=lambda: 'node-' + self.role),
                     patch.object(root.maintenance, 'command', side_effect=self.monitor),
                     patch.object(root.ha_resource, 'profile'), patch.object(root.ha_resource, 'owns_vip', return_value=True),
                     patch('scripts.deploy.cluster_status.evidence', return_value=PROTECTED),
                     patch.object(root, 'node_role', side_effect=lambda: self.role), patch.object(root, 'enforced', return_value=True),
                     patch.object(root, 'previous_state', side_effect=lambda: dict(version=1, lastOnline=self.last)),
                     patch.object(root.time, 'sleep')):
            item.start()
            self.addCleanup(item.stop)
        self.role = 'b'
        self.last = time.time() - 60

    def replace(self, value):
        self.replaced += 1
        if self.accept:
            self.cib = value
        return self.accept

    def monitor(self, *_args, **_):
        peer = 'a' if self.role == 'b' else 'b'
        done = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time() - 30))
        text = (f'<pacemaker-result><nodes><node name="node-{self.role}" online="true" pending="false"/>'
                f'<node name="node-{peer}" online="{self.online}" unclean="false" pending="false"/></nodes><fence_history>'
                f'<fence_event action="off" target="node-{peer}" delegate="node-{self.role}" status="success" completed="{done}Z"/>'
                '</fence_history></pacemaker-result>')
        return SimpleNamespace(returncode=0, stdout=text.encode())

    def claim(self):
        root.claim(dict(id=TOKEN, base='b' * 64))

    def test_claim_records_b_and_release_on_a_restores_the_default(self):
        self.claim()
        self.assertEqual(control.marker(self.cib)['owner'], 'node-b')
        self.assertEqual(root.cluster_view(PROTECTED, dict(lastOnline=self.last))['owner'], 'local')
        with self.assertRaises(root.Refused):
            root.release(dict(token=TOKEN))
        self.role, self.online = 'a', 'true'
        self.assertEqual(root.cluster_view(PROTECTED)['owner'], 'peer')
        with self.assertRaises(control.WriterConflict):
            root.release(dict(token='c' * 32))
        root.release(dict(token=TOKEN))
        self.assertIsNone(control.marker(self.cib))
        root.release(dict(token=TOKEN))

    def test_claim_is_refused_without_proof(self):
        for change, reason in ((dict(online='true'), 'peer-unconfirmed'), (dict(last=time.time()), 'peer-unconfirmed'),
                               (dict(role='a'), 'cluster-unconfirmed')):
            with self.subTest(change=change), patch.multiple(self, **change), self.assertRaises(root.Refused) as caught:
                self.claim()
            self.assertEqual(str(caught.exception), reason)
        with patch('scripts.deploy.cluster_status.evidence', return_value={**PROTECTED, 'quorate': False}), self.assertRaises(root.Refused):
            self.claim()
        self.assertEqual(self.replaced, 0)

    def test_first_observation_never_counts_an_earlier_fencing(self):
        self.assertIsNone(root.cluster_view(PROTECTED, {})['fencedAt'])
        self.assertIsNotNone(root.cluster_view(PROTECTED, dict(lastOnline=self.last))['fencedAt'])

    def test_a_rejected_replace_never_reports_success(self):
        self.accept = False
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(self.replaced, root.ATTEMPTS)

    def test_requests_are_strict(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(root.control, 'REQUEST', Path(folder) / 'request.json'):
            good = dict(id=TOKEN, action='release', token=TOKEN, created=int(time.time()))

            def read(value):
                root.control.REQUEST.write_text(json.dumps(value))
                info = os.stat(root.control.REQUEST)
                fake = SimpleNamespace(st_mode=0o100600, st_uid=5, st_nlink=1, st_size=info.st_size, st_mtime=info.st_mtime)
                with patch.object(root.os, 'fstat', return_value=fake):
                    return root.read_request(5)
            self.assertEqual(read(good), good)
            for change in (dict(action='claim'), dict(token='x'), dict(created=1), dict(extra=1), dict(id='x')):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    read({**good, **change})


class ExportTests(unittest.TestCase):
    def test_a_confirmation_survives_lost_quorum_but_not_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / 'writer.json'
            view = dict(quorate=True, confirmed=True, owner='peer', token=TOKEN, base='b' * 64, created=1, peerOnline=True,
                        lastOnline=5, fencedAt=None, obstacle=None)
            previous = {}
            with patch.object(root.control, 'STATE', state), patch.object(root.cluster, 'reserved', return_value=True), \
                    patch.object(root, 'enforced', return_value=True), patch.object(root, 'previous_state', side_effect=lambda: previous), \
                    patch.object(root.os, 'chown', create=True), patch.dict('sys.modules', grp=SimpleNamespace(getgrnam=lambda _: SimpleNamespace(gr_gid=0))):
                with patch.object(root, 'cluster_view', return_value=dict(view)):
                    previous = root.export(PROTECTED)
                with patch.object(root, 'cluster_view', return_value={**view, 'quorate': False, 'confirmed': False, 'owner': None}):
                    later = root.export(PROTECTED)
                self.assertEqual((later['confirmed'], later['owner'], later['quorate']), (True, 'peer', False))
                with patch.object(root, 'cluster_view', side_effect=subprocess.TimeoutExpired('crm_mon', 3)):
                    self.assertEqual(root.export(PROTECTED)['owner'], 'peer')
                    previous = {}
                    self.assertFalse(root.export(PROTECTED)['confirmed'])


if __name__ == '__main__':
    unittest.main()
