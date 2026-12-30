"""Background activation reports application outcome rather than process liveness."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.web import manager as main


class ActivationStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.patches = [
            patch.object(main, 'SESSION_STATE_FILE', str(root / 'session.json')),
            patch.object(main, 'DEMO_MODE', False),
            patch.object(main.whitelist_manager, 'whitelist_path', root / 'filters'),
            patch.object(main, 'has_pending_changes', return_value=False),
            patch.object(main.threading, 'Thread', side_effect=lambda target, daemon: SimpleNamespace(start=target)),
            patch.object(main, '_audit_event'),
            patch.object(main, 'ACTIVATION_PAUSE', 0),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_success_is_recorded_after_confirmed_activation(self):
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)), \
                patch.object(main, 'record_published_policy') as publish:
            main.restart_tinyproxy_async()
        self.assertEqual(main.activation_status()['state'], 'succeeded')
        publish.assert_called_once()

    def test_running_service_does_not_hide_activation_failure(self):
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(False, 'unsafe backend diagnostic')), \
                patch.object(main, 'record_published_policy') as publish:
            main.restart_tinyproxy_async()
        result = main.activation_status()
        self.assertEqual(result['state'], 'failed')
        self.assertNotIn('unsafe backend', result['error'])
        publish.assert_not_called()

    def test_opt_in_reload_failure_never_restarts_or_publishes(self):
        with patch.object(main, 'service_activation_action', return_value='reload'), \
                patch.object(main, 'config_store'), \
                patch.object(main.whitelist_manager, 'reload_tinyproxy', return_value=(False, 'Reload was not acknowledged.')), \
                patch.object(main.whitelist_manager, 'restart_tinyproxy') as restart, \
                patch.object(main, 'record_published_policy') as publish:
            main.restart_tinyproxy_async('policy')
        self.assertEqual(main.activation_status()['state'], 'failed')
        restart.assert_not_called()
        publish.assert_not_called()

    def test_pending_configuration_prevents_background_activation(self):
        with patch.object(main, 'has_pending_changes', return_value=True), \
                patch.object(main.whitelist_manager, 'restart_tinyproxy') as restart:
            main.restart_tinyproxy_async()
        self.assertEqual(main.activation_status()['state'], 'failed')
        restart.assert_not_called()

    def waiting(self, *actions):
        """Queue activations without running them; returns what each background thread would do."""
        work = []
        with patch.object(main.threading, 'Thread', side_effect=lambda target, daemon: SimpleNamespace(start=lambda: work.append(target))):
            for action in actions:
                main.restart_tinyproxy_async(action)
        return work

    def test_quick_changes_share_one_restart(self):
        work = self.waiting(*['restart'] * 6)
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)) as restart, \
                patch.object(main, 'record_published_policy'):
            for run in work:
                run()
        restart.assert_called_once()
        self.assertEqual(main.activation_status()['state'], 'succeeded')

    def test_a_shared_activation_keeps_the_restart_that_an_earlier_change_needs(self):
        work = self.waiting('restart', 'reload')
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)) as restart, \
                patch.object(main.whitelist_manager, 'reload_tinyproxy') as reload, patch.object(main, 'record_published_policy'):
            for run in work:
                run()
        restart.assert_called_once()
        reload.assert_not_called()

    def test_steady_changes_do_not_postpone_an_activation_forever(self):
        with patch.object(main, 'ACTIVATION_LIMIT', 0):
            work = self.waiting('restart', 'restart')
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)) as restart, \
                patch.object(main, 'record_published_policy'):
            work[0]()
            restart.assert_called_once()
            self.assertEqual(main.activation_status()['state'], 'queued')
            work[1]()
        self.assertEqual(main.activation_status()['state'], 'succeeded')

    def test_one_restart_is_enough_for_every_change_that_was_waiting(self):
        """The newest change can get its turn first; restarts for the others would only interrupt the proxy."""
        with patch.object(main, 'ACTIVATION_LIMIT', 0):
            work = self.waiting(*['restart'] * 40)
            with patch.object(main.whitelist_manager, 'restart_tinyproxy', return_value=(True, None)) as restart, \
                    patch.object(main, 'record_published_policy'):
                for run in reversed(work):
                    run()
                restart.assert_called_once()
                self.assertEqual(main.activation_status()['state'], 'succeeded')
                for run in self.waiting('restart'):
                    run()
                self.assertEqual(restart.call_count, 2)

    def test_a_failed_restart_or_a_reload_does_not_count_for_a_waiting_restart(self):
        with patch.object(main, 'ACTIVATION_LIMIT', 0):
            work = self.waiting('restart', 'restart', 'reload')
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', side_effect=[(False, 'x'), (True, None)]) as restart, \
                patch.object(main.whitelist_manager, 'reload_tinyproxy', return_value=(True, None)) as reload, \
                patch.object(main, 'record_published_policy'):
            for run in reversed(work):
                run()
        self.assertEqual((reload.call_count, restart.call_count), (1, 2))

    def test_a_change_during_a_running_activation_gets_its_own(self):
        first, = self.waiting('restart')
        later = []

        def restart():
            if not later:
                later.extend(self.waiting('restart'))
            return True, None
        with patch.object(main.whitelist_manager, 'restart_tinyproxy', side_effect=restart) as restarted, \
                patch.object(main, 'record_published_policy'):
            first()
            self.assertEqual(main.activation_status()['state'], 'queued')
            later[0]()
        self.assertEqual(restarted.call_count, 2)
        self.assertEqual(main.activation_status()['state'], 'succeeded')
