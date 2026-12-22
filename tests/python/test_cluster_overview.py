import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.web import ha_replication as replication, manager as main


class ClusterOverviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        state = Path(self.temp.name)
        self.config = state / 'tinyproxy.conf'
        self.config.write_text('Port 3128\nAllow 127.0.0.1\n')
        self.filter = state / 'filter.txt'
        self.filter.write_text('*.example.com\n')
        self.environment = patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), DEPLOYMENT_MODE='standalone',
                                      DEMO_MODE='true', SESSION_STATE_FILE=str(state / 'session.json'))
        self.environment.start()
        self.auth = patch.object(main, 'ENABLE_AUTH', False)
        self.auth.start()
        self.client = main.app.test_client()
        with self.client.session_transaction() as session:
            session['user'] = 'test-admin'

    def tearDown(self):
        self.auth.stop()
        self.environment.stop()
        self.temp.cleanup()

    def managed(self, role, evidence=None):
        stack = [
            patch.dict(os.environ, DEPLOYMENT_MODE='ha', PROXYPERMIT_MANAGED_HA='true', PROXYPERMIT_HA_NODE=role,
                       NODE0_ADDRESS='192.0.2.11', NODE1_ADDRESS='192.0.2.12', VIP_ADDRESS='192.0.2.10'),
            patch('app.web.proxy.activation_supported', return_value=True),
            patch.object(main.whitelist_manager, 'whitelist_path', self.filter),
            patch('app.web.proxy.cluster.read_status', return_value=evidence or {'state': 'not-configured'}),
        ]
        for item in stack:
            item.start()
            self.addCleanup(item.stop)

    def overview(self):
        response = self.client.get('/api/cluster/overview')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        return response.json

    def test_standalone_and_legacy_nodes_report_no_managed_cluster(self):
        self.assertEqual(self.overview(), {'schema': 1, 'managed': False})
        with patch.dict(os.environ, DEPLOYMENT_MODE='ha', PROXYPERMIT_MANAGED_HA='false'):
            self.assertFalse(self.overview()['managed'])

    def test_requires_a_signed_in_user(self):
        with self.client.session_transaction() as session:
            session.pop('user')
        self.assertEqual(self.client.get('/api/cluster/overview').status_code, 403)

    def test_primary_reports_recent_standby_contact_and_published_revision(self):
        self.managed('a')
        replication.write_state('peer', {'key': 'b' * 64, 'pin': 'c' * 64})
        replication.snapshot(self.config.read_text(), self.filter.read_text())
        published = replication.read_state('published-policy')['revision']
        replication.write_state('replication-status', {'state': 'reported', 'revision': published,
                                                       'checked': int(time.time()) - 5})
        result = self.overview()
        self.assertEqual(result['role'], 'a')
        self.assertTrue(result['peer']['reachable'])
        self.assertEqual(result['policy']['state'], 'synchronized')
        self.assertEqual(result['policy']['revision'], published[:12])
        self.assertEqual(result['addresses'], {'a': '192.0.2.11', 'b': '192.0.2.12'})
        self.assertEqual(result['protection'], {'state': 'not-configured'})
        self.assertNotIn('key', str(result))

    def test_standby_with_stale_primary_contact_is_not_reachable(self):
        self.managed('b')
        replication.write_state('peer', {'key': 'b' * 64, 'pin': 'c' * 64})
        old = int(time.time()) - 600
        replication.write_state('replication-status', {'state': 'pending', 'revision': 'd' * 64, 'checked': int(time.time()),
                                                       'reason': 'request-failed', 'primaryRevision': 'd' * 64,
                                                       'primaryChecked': old})
        result = self.overview()
        self.assertEqual(result['peer'], {'lastContact': old, 'reachable': False})
        self.assertEqual(result['policy']['state'], 'pending')
        self.assertEqual(result['policy']['revision'], 'd' * 12)

    def test_certificate_validity_is_reported_on_both_nodes(self):
        self.managed('b')
        replication.write_state('peer', {'key': 'b' * 64, 'pin': 'c' * 64})
        now = int(time.time())
        for remaining, expected in ((60 * 86400, 'current'), (86400, 'expiring'), (-60, 'expired')):
            replication.write_state('replication-status', {'state': 'synchronized', 'revision': 'd' * 64, 'checked': now,
                                                           'certificateExpires': now + remaining})
            self.assertEqual(self.overview()['policy']['certificate'], expected)
        with patch.dict(os.environ, PROXYPERMIT_HA_NODE='a'), \
                patch('app.web.proxy.certificates.file_expires', return_value=now + 86400):
            self.assertEqual(self.overview()['policy']['certificate'], 'expiring')

    def test_unpaired_node_and_protection_fields_are_normalized(self):
        evidence = {'state': 'protected', 'checked': int(time.time()), 'validFor': 15, 'owners': 1, 'quorate': True,
                    'witnessConnected': True, 'fencingConfigured': True, 'fencingReady': True, 'policySafe': True,
                    'migrationPhase': 'active'}
        self.managed('b', evidence)
        result = self.overview()
        self.assertEqual(result['peer'], {'lastContact': None, 'reachable': False})
        self.assertEqual(result['policy']['state'], 'unpaired')
        self.assertNotIn('migrationPhase', result['protection'])
        self.assertEqual(result['protection']['owners'], 1)

    def test_node_addresses_are_limited_to_system_administrators(self):
        self.managed('a')
        with patch.dict(main.app.extensions, has_permission=lambda permission: permission != 'admin'):
            self.assertNotIn('addresses', self.overview())

    def test_replication_status_endpoint_is_unchanged(self):
        self.managed('a')
        replication.write_state('peer', {'key': 'b' * 64, 'pin': 'c' * 64})
        with patch.dict(os.environ, DEMO_MODE='false'):
            response = self.client.post('/api/proxy/ha-replication/status',
                                        headers={'X-CSRF-Token': self.csrf()}, base_url='https://localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json), {'paired', 'certificate', 'credential', 'status', 'revision', 'protection'})
        self.assertTrue(response.json['paired'])

    def csrf(self):
        return self.client.get('/api/proxy/config').json['csrfToken']


if __name__ == '__main__':
    unittest.main()
