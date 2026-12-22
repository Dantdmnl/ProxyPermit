"""Certificate commit is durable before replacement and cannot be rolled back silently."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core.tinyproxy import ConfigError
from scripts.deploy import ha_certificates as maintenance


class CertificateMaintenanceTests(unittest.TestCase):
    def setUp(self):
        audit = patch.object(maintenance, 'audit')
        self.audit = audit.start()
        self.addCleanup(audit.stop)
        actor = patch.object(maintenance, 'actor_uid', return_value=1000)
        actor.start()
        self.addCleanup(actor.stop)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.private = Path(self.folder.name)
        self.peer = dict(key='a' * 64, certificatePrepared='b' * 32)
        self.plan = dict(id='b' * 32, oldPin='c' * 64, newPin='d' * 64, created=1000, expires=1600,
                         phase='offered', binding=hashlib.sha256(('a' * 64).encode()).hexdigest(),
                         service='proxypermit-ha-tls.service')

    def test_candidate_without_standby_ack_does_not_commit(self):
        with patch.object(maintenance, 'load_plan', return_value=self.plan), \
                patch.object(maintenance, 'peer_state', return_value={'key': 'a' * 64}), \
                patch.object(maintenance.time, 'time', return_value=1100), \
                patch.object(maintenance, 'root_write') as write, patch.object(maintenance, 'finish') as finish:
            with self.assertRaises(ConfigError):
                maintenance.activate(self.private, 0)
            write.assert_not_called()
            finish.assert_not_called()

    def test_changed_peer_or_expiring_transition_does_not_commit(self):
        for peer, now in (({**self.peer, 'key': 'f' * 64}, 1100), (self.peer, 1540)):
            with patch.object(maintenance, 'load_plan', return_value=self.plan), \
                    patch.object(maintenance, 'peer_state', return_value=peer), \
                    patch.object(maintenance.time, 'time', return_value=now), \
                    patch.object(maintenance, 'root_write') as write:
                with self.assertRaises(ConfigError):
                    maintenance.activate(self.private, 0)
                write.assert_not_called()

    def test_failed_replacement_leaves_irreversible_commit_record(self):
        committed = []
        def write(_path, data):
            committed.append(json.loads(data))
        def fail(_private, plan, _gid):
            self.assertEqual(committed[-1]['phase'], 'committed')
            self.assertEqual(plan, committed[-1])
            raise OSError('simulated storage failure')
        with patch.object(maintenance, 'load_plan', return_value=self.plan), \
                patch.object(maintenance, 'peer_state', return_value=self.peer), \
                patch.object(maintenance.time, 'time', return_value=1100), \
                patch.object(maintenance, 'root_write', side_effect=write), \
                patch.object(maintenance, 'finish', side_effect=fail):
            with self.assertRaises(OSError):
                maintenance.activate(self.private, 0)
        self.assertEqual(len(committed), 1)
        self.assertEqual(committed[0]['phase'], 'committed')

    def test_failed_commit_storage_does_not_replace_certificates(self):
        with patch.object(maintenance, 'load_plan', return_value=self.plan), \
                patch.object(maintenance, 'peer_state', return_value=self.peer), \
                patch.object(maintenance.time, 'time', return_value=1100), \
                patch.object(maintenance, 'root_write', side_effect=OSError('test disk full')), \
                patch.object(maintenance, 'finish') as finish:
            with self.assertRaises(OSError):
                maintenance.activate(self.private, 0)
            finish.assert_not_called()

    def test_committed_renewal_cannot_be_cancelled(self):
        with patch.object(maintenance, 'load_plan', return_value={**self.plan, 'phase': 'committed'}):
            with self.assertRaises(ConfigError):
                maintenance.cancel(self.private)

    def test_completion_after_lost_reply_does_not_rewrite_active_files(self):
        peer = {**self.peer, 'certificateVersion': self.plan['id']}
        with patch.object(maintenance, 'load_plan', return_value={**self.plan, 'phase': 'committed'}), \
                patch.object(maintenance, 'peer_state', return_value=peer), \
                patch.object(maintenance, 'pin', return_value=self.plan['newPin']), \
                patch.object(maintenance.deploy, 'env_values', return_value={'HA_POLICY_TLS_PIN': self.plan['newPin']}), \
                patch.object(maintenance, 'root_write') as write, patch.object(maintenance, 'finish') as finish:
            maintenance.activate(self.private, 0)
            finish.assert_not_called()
            self.assertEqual(json.loads(write.call_args.args[1])['phase'], 'complete')

    def replace(self, expiring=True, plan=None, peer=None):
        with patch.object(maintenance, 'load_plan', return_value=plan), \
                patch.object(maintenance, 'peer_state', return_value=peer or self.peer), \
                patch.object(maintenance, 'active_pin', return_value='c' * 64), \
                patch.object(maintenance, 'expiring', return_value=expiring), \
                patch.object(maintenance, 'candidate', return_value=self.plan) as candidate, \
                patch.object(maintenance, 'install_recovery'), \
                patch.object(maintenance, 'root_write') as write, patch.object(maintenance, 'finish') as finish:
            try:
                maintenance.replace_expired(self.private, {}, self.plan['service'], Path('/opt/proxypermit'), 0)
            finally:
                self.created, self.finished = candidate.called, finish.called
            return json.loads(write.call_args.args[1])

    def test_expired_certificate_is_replaced_with_a_durable_commit(self):
        self.assertEqual(self.replace()['phase'], 'committed')
        self.assertTrue(self.finished)
        self.assertIn('ha_certificate_expired_replaced', [call.args[0] for call in self.audit.call_args_list])

    def test_valid_certificate_or_open_transition_is_not_replaced(self):
        rotating = {**self.peer, 'rotation': {'state': 'prepared'}}
        for options in (dict(expiring=False), dict(plan=self.plan), dict(plan={**self.plan, 'phase': 'committed'}),
                        dict(peer=rotating)):
            with self.subTest(options=options):
                with self.assertRaises(ConfigError):
                    self.replace(**options)
                self.assertFalse(self.created or self.finished)

    def test_replacement_without_an_audit_record_changes_nothing(self):
        self.audit.side_effect = OSError('disk full')
        with self.assertRaises(OSError):
            self.replace()
        self.assertFalse(self.finished)

    def test_stage_names_the_recovery_step_before_it_asks_for_synchronization(self):
        with patch.object(maintenance, 'load_plan', return_value=None), \
                patch.object(maintenance, 'peer_state', return_value=self.peer), \
                patch.object(maintenance, 'active_pin', return_value='c' * 64), \
                patch.object(maintenance, 'expiring', return_value=True), \
                self.assertRaisesRegex(ConfigError, 'replace-expired'):
            maintenance.stage(self.private, {}, self.plan['service'], Path('/opt/proxypermit'), 0)

    def trust(self, value, **fetch):
        peer = {'pin': 'c' * 64, 'key': 'a' * 64, 'certificatePending': {'id': 'x'}}
        with patch.object(maintenance, 'peer_state', return_value=peer), \
                patch.object(maintenance.ha_replication, 'state', side_effect=lambda name: self.private / name), \
                patch.object(maintenance.ha_replication, 'read_state', return_value=None), \
                patch.object(maintenance.ha_replication, 'validate_published') as validate, \
                patch.object(maintenance.ha_replication, 'fetch_primary', **fetch) as primary, \
                patch.object(maintenance.ha_replication, 'write_state') as write:
            validate.side_effect = self.invalid
            try:
                maintenance.trust(value)
            finally:
                self.requested = primary.call_args
                self.written = write.call_args

    def test_standby_trusts_a_new_pin_only_after_a_verified_policy_reply(self):
        self.invalid = None
        self.trust('d' * 64, return_value={})
        self.assertEqual(self.requested.args[0], 'd' * 64)
        self.assertEqual(self.written.args, ('peer', {'pin': 'd' * 64, 'key': 'a' * 64}))

    def test_wrong_pin_or_invalid_policy_keeps_the_previous_trust(self):
        self.invalid = None
        for value, options in (('short', {}), (None, {}), ('d' * 64, dict(side_effect=ConfigError('pin mismatch')))):
            with self.subTest(value=value), self.assertRaises(ConfigError):
                self.trust(value, **options)
            self.assertIsNone(self.written)
        self.invalid = ConfigError('changed policy')
        with self.assertRaises(ConfigError):
            self.trust('d' * 64, return_value={})
        self.assertIsNone(self.written)
