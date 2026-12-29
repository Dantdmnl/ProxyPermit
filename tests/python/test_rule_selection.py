import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.filter_history import FilterHistory
from app.web import manager as main

LINES = [f'^{name}\\.example(:[0-9]+)?$' for name in ('one', 'two', 'three', 'four')]


class RuleSelectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.path, manager = root / 'filter.txt', main.whitelist_manager
        self.path.write_text('\n'.join(LINES) + '\n', newline='')
        self.events, self.activated = [], []
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(manager, 'whitelist_path', self.path),
                        patch.object(manager, 'last_version', None), patch.object(manager, 'history', FilterHistory(root / '.backups')),
                        patch.object(main, 'restart_tinyproxy_async', self.activated.append), patch.object(main.audit_logger, 'info', self.record),
                        patch.dict(os.environ, DEPLOYMENT_MODE='standalone', TINYPROXY_CONFIG_PATH=str(root / 'tinyproxy.conf'))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()

    def record(self, message, *_args, **_kwargs):
        self.events.append(message)

    def remove(self, *ids, status=200, **body):
        revision = hashlib.sha256(self.path.read_bytes()).hexdigest()
        response = self.client.post('/api/entries/remove', json={'entry_ids': list(ids), 'revision': revision, **body})
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def test_several_rules_leave_in_one_change_that_history_undoes(self):
        self.assertEqual(self.remove(2, 0, 2)['removed'], 2)
        self.assertEqual(self.path.read_text().split(), [LINES[1], LINES[3]])
        self.assertEqual(self.activated, ['policy'])
        self.assertIn('whitelist_delete_many', self.events[-1])
        history = self.client.get('/api/entries/history').get_json()
        self.assertEqual([change['removed'] for change in history['changes']], [2])
        address = f"/api/entries/history/{history['changes'][0]['id']}"
        response = self.client.post(address + '/restore', json=dict(revision=self.client.get(address).get_json()['revision']))
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(self.path.read_text().split(), LINES)

    def test_every_rule_can_be_removed(self):
        self.remove(*range(4))
        self.assertEqual(self.path.read_text().strip(), '')

    def test_an_invalid_choice_changes_nothing(self):
        for ids in ((), (4,), (-1,), (0, '1'), (0, True), (0, 1.0)):
            with self.subTest(ids=ids):
                self.remove(*ids, status=400)
        self.remove(0, status=400, entry_ids=0)
        self.remove(0, status=400, revision=None)
        self.remove(0, status=409, revision='0' * 64)
        self.assertEqual((self.path.read_text().split(), self.activated), (LINES, []))


class ExposedRoutesTests(unittest.TestCase):
    """What answers without signing in. Extend this list only on purpose."""
    PUBLIC = {'static', 'index', 'auth_login', 'auth_me', 'auth_consume', 'handle_preflight', 'connection_check', 'privacy_notice',
              'branding.styles', 'branding.logo', 'settings.page', 'proxy.page', 'filter_lists.page',
              # The visitor has no session yet; the flow has its own state, nonce and rate limit.
              'company.start', 'company.callback',
              # Off until an administrator creates a token, and then only with that token.
              'metrics.scrape'}
    # Requests between nodes have their own signature, checked by the handler.
    NODES = {'proxy.ha_peer', 'sync_clear_conflict', 'sync_download', 'sync_info', 'sync_set_conflict', 'sync_status', 'sync_upload'}

    # Scripts send a token instead; test_api.py tries each of these without one.
    SCRIPTS = {'api.status', 'api.rules', 'api.add', 'api.remove', 'api.check'}

    def test_every_other_route_requires_a_session(self):
        views = main.app.view_functions
        self.assertEqual({name for name, view in views.items() if not getattr(view, 'requires_session', False)} - self.NODES - self.SCRIPTS - self.PUBLIC, set())

    def test_nothing_for_development_is_exposed(self):
        self.assertFalse(main.app.debug)
        self.assertFalse(main.app.testing)
        for rule in main.app.url_map.iter_rules():
            # An administrator can test messages, a RADIUS server and a log server; those routes require a session.
            if rule.endpoint not in ('notifications.test', 'radius.test', 'audit_forward.test'):
                self.assertNotRegex(str(rule), r'debug|/dev(?!ice-setup)|/test|demo|console')

    def test_a_console_without_sign_in_says_so(self):
        for enabled in (False, True):
            with patch.object(main, 'ENABLE_AUTH', enabled):
                self.assertEqual('openConsoleNotice' in main.app.test_client().get('/').get_data(as_text=True), not enabled)


if __name__ == '__main__':
    unittest.main()
