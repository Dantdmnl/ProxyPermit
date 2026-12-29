import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.core.files import DurabilityError
from app.core.filter_history import FilterHistory, differences
from app.core.filters import WhitelistManager
from app.web import manager as main

DOMAIN = '^{}\\.example(:[0-9]+)?$\n'


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / 'filter.txt'
        self.path.write_bytes(b'# managed\n')
        self.manager = WhitelistManager(str(self.path))

    def test_every_change_is_kept_and_described(self):
        for change in (lambda: self.manager.add_entry('one.example'), lambda: self.manager.add_entry('two.example'),
                       lambda: self.manager.reorder_entries([2, 1, 0]), lambda: self.manager.delete_entry(0)):
            self.assertEqual(change(), (True, None))
        changes = self.manager.history.changes(self.manager.current_content())
        self.assertEqual([(len(item['added']), len(item['removed']), item['reordered'], item['exact']) for item in changes],
                         [(0, 1, False, True), (0, 0, True, True), (1, 0, False, True), (1, 0, False, True)])
        self.assertEqual(changes[0]['id'], self.manager.last_version)

    def test_restore_returns_exact_bytes_and_can_be_undone(self):
        original = b'# managed\n\n^one\\.example$  # caf\xc3\xa9\n'
        self.path.write_bytes(original)
        self.manager.add_entry('two.example')
        changed, first = self.path.read_bytes(), self.manager.last_version
        self.assertEqual(self.manager.restore_version(first), (True, None))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.manager.restore_version(self.manager.last_version), (True, None))
        self.assertEqual(self.path.read_bytes(), changed)

    def test_rules_that_would_be_refused_today_do_not_block_other_changes(self):
        self.path.write_bytes(b'||ads.example.com^\nlocalhost\n^one\\.example$\n')
        self.assertEqual([entry['matches_everything'] for entry in self.manager.read_whitelist()], [True, False, False])
        self.assertEqual(self.manager.add_entry('two.example'), (True, None))
        self.assertEqual(self.manager.delete_entry(0), (True, None))
        self.assertEqual(self.path.read_bytes(), b'localhost\n^one\\.example$\n' + DOMAIN.format('two').encode())
        self.assertFalse(self.manager.add_entry('||ads.example.com^')[0])

    def test_a_rule_of_which_the_proxy_uses_only_a_part_says_so(self):
        self.path.write_bytes(b'^intern portal$  # Office\nk#l[.]example\n.* x\n^x\\#y$\n^one\\.example$  # Two words\n# A comment line\n')
        entries = self.manager.read_whitelist()
        self.assertEqual([entry.get('used_part') for entry in entries], ['^intern', 'k', '.*', None, None, None])
        self.assertEqual([entry.get('matches_everything') for entry in entries], [False, False, True, False, False, None])

    def test_unknown_or_invalid_version_changes_nothing(self):
        self.manager.add_entry('one.example')
        before = self.path.read_bytes()
        for name in ('missing', '../filter', '20260101_000000'):
            self.assertFalse(self.manager.restore_version(name)[0])
        version = self.manager.history.versions()[0]
        version['path'].write_bytes(b'x' * 600 + b'\n')
        self.assertFalse(self.manager.restore_version(version['id'])[0])
        version['path'].write_bytes(b'\xff\n')
        self.assertFalse(self.manager.restore_version(version['id'])[0])
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_change_outside_the_rule_list_is_marked(self):
        self.manager.add_entry('one.example')
        with self.path.open('ab') as handle:
            handle.write(b'^manual$\n')
        self.manager.add_entry('two.example')
        newest, older = self.manager.history.changes(self.manager.current_content())
        self.assertTrue(newest['exact'])
        self.assertFalse(older['exact'])
        self.assertIn('^manual$', older['added'])

    def test_failed_write_leaves_no_version_but_uncertain_write_does(self):
        from app.core import filters
        for error, kept in ((OSError('full'), 0), (DurabilityError('unknown'), 1)):
            with patch.object(filters, 'atomic_write', side_effect=error):
                self.assertFalse(self.manager.add_entry('one.example')[0])
            self.assertEqual(len(self.manager.history.versions()), kept)

    def test_change_is_refused_when_the_previous_version_cannot_be_kept(self):
        before = self.path.read_bytes()
        with patch('app.core.filter_history.atomic_write', side_effect=OSError('full')):
            self.assertIn('previous version', self.manager.add_entry('one.example')[1])
        self.assertEqual(self.path.read_bytes(), before)

    def test_only_recent_versions_are_kept_and_other_files_stay(self):
        history = FilterHistory(self.manager.backup_dir, keep=3)
        self.manager.history = history
        other = self.manager.backup_dir / 'whitelist_notes.txt.bak'
        other.write_text('mine')
        for number in range(5):
            self.manager.add_entry(f'host{number}.example')
        self.assertEqual(len(history.versions()), 3)
        self.assertTrue(other.exists())

    def test_versions_of_earlier_releases_are_listed_in_order(self):
        local = (datetime.now() - timedelta(hours=1)).strftime('%Y%m%d_%H%M%S')
        (self.manager.backup_dir / f'whitelist_{local}.txt.bak').write_bytes(b'# older\n')
        self.manager.add_entry('one.example')
        newest, older = self.manager.history.changes(self.manager.current_content())
        self.assertEqual(older['id'], local)
        self.assertFalse(older['exact'])
        self.assertAlmostEqual((datetime.now(timezone.utc) - older['time']).total_seconds(), 3600, delta=60)
        self.assertEqual(self.manager.restore_version(newest['id']), (True, None))

    def test_differences_count_duplicates_and_ignore_blank_lines(self):
        self.assertEqual(differences('a\na\nb\n', 'a\n\nb\nc\n'), dict(removed=['a'], added=['c'], reordered=False))
        self.assertTrue(differences('a\nb\n', 'b\na\n')['reordered'])
        self.assertFalse(differences('a\n', '\na\n')['reordered'])


class HistoryApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.path = root / 'filter.txt'
        self.path.write_text(DOMAIN.format('one'), newline='')
        self.audit = root / 'audit.log'
        self.audit.write_text('')
        manager = main.whitelist_manager
        self.queued = []
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'WHITELIST_PATH', str(self.path)),
                        patch.object(manager, 'whitelist_path', self.path), patch.object(manager, 'last_version', None),
                        patch.object(manager, 'history', FilterHistory(root / '.backups')),
                        patch.object(main, 'audit_log_path', lambda: self.audit),
                        patch.object(main, 'restart_tinyproxy_async', self.queued.append),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(root / 'missing.conf'), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()

    def add(self, name, user):
        records = []
        with patch.object(main, '_audit_event', lambda event, **details: records.append((event, details))):
            response = self.client.post('/api/entries', json=dict(content=name, auto_restart=False))
        self.assertEqual(response.status_code, 200, response.data)
        event, details = records[0]
        with self.audit.open('a') as handle:
            handle.write(json.dumps(dict(timestamp=datetime.now(timezone.utc).isoformat(), event=event, username=user,
                                         message=event, filter_version=details['filter_version'])) + '\n')
        return details['filter_version']

    def test_list_detail_and_restore(self):
        first, second = self.add('two.example', 'alice'), self.add('three.example', 'bob')
        data = self.client.get('/api/entries/history').get_json()
        self.assertEqual([(item['id'], item['user'], item['event'], item['added']) for item in data['changes']],
                         [(second, 'bob', 'whitelist_add', 1), (first, 'alice', 'whitelist_add', 1)])
        self.assertEqual([item['sample'] for item in data['changes']], ['three.example', 'two.example'])
        self.assertIsNone(data['obstacle'])
        detail = self.client.get('/api/entries/history/' + first).get_json()
        self.assertEqual([line['text'] for line in detail['change']['added']], ['two.example'])
        self.assertEqual([line['text'] for line in detail['restore']['removed']], ['two.example', 'three.example'])
        url = f'/api/entries/history/{first}/restore'
        self.assertEqual(self.client.post(url, json={}).status_code, 400)
        self.assertEqual(self.client.post(url, json=dict(revision='0' * 64)).status_code, 409)
        self.assertEqual(self.queued, [])
        response = self.client.post(url, json=dict(revision=detail['revision']))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.path.read_text(), DOMAIN.format('one'))
        self.assertEqual(self.queued, ['policy'])
        self.assertEqual(len(self.client.get('/api/entries/history').get_json()['changes']), 3)

    def test_notation_changes_stay_recognizable(self):
        self.path.write_text('^(.+\\.)?one\\.example$\n', newline='')
        old = self.path.read_text()
        self.path.write_text('^(.+\\.)?one\\.example(:[0-9]+)?$\n', newline='')
        main.whitelist_manager.record_publication(old)
        version = main.whitelist_manager.last_version
        change = self.client.get('/api/entries/history/' + version).get_json()['change']
        self.assertNotEqual(change['added'][0]['text'], change['removed'][0]['text'])

    def test_lines_that_cannot_be_a_rule_are_not_imported(self):
        response = self.client.post('/api/import', headers={'Accept-Language': 'nl'}, json=dict(mode='append', auto_restart=False,
                                    content='||ads.example.com^$script\n10.0.0.0/24\ntwo.example\n'))
        self.assertEqual(response.json['imported_count'], 1)
        self.assertEqual(len(response.json['errors']), 2)
        self.assertIn('adblocker', response.json['errors'][0])
        self.assertEqual(self.path.read_text(), DOMAIN.format('one') + DOMAIN.format('two'))

    def test_validation_shows_the_pattern_that_is_saved(self):
        preview = self.client.post('/api/validate', json=dict(content='https://Two.example/path')).json['generated_regex']
        self.assertEqual(preview, DOMAIN.format('two').strip())

    def test_standby_can_read_but_not_restore(self):
        version = self.add('two.example', 'alice')
        with patch('app.web.proxy.managed_ha', return_value=True), \
                patch.dict('os.environ', PROXYPERMIT_HA_NODE='b'), patch('app.web.proxy.writer.local_writer', return_value=False), \
                patch('app.web.proxy.replication.state', return_value=self.path):
            self.assertIn('primary HA node', self.client.get('/api/entries/history').get_json()['obstacle'])
            revision = self.client.get('/api/entries/history/' + version).get_json()['revision']
            response = self.client.post(f'/api/entries/history/{version}/restore', json=dict(revision=revision))
        self.assertEqual(response.status_code, 409)
        self.assertIn('two', self.path.read_text())

    def test_unknown_version(self):
        self.assertEqual(self.client.get('/api/entries/history/20260101_000000').status_code, 404)
        self.assertEqual(self.client.post('/api/entries/history/none/restore', json=dict(revision='0' * 64)).status_code, 409)

    def test_import_is_audited_with_its_version(self):
        records = []
        with patch.object(main, '_audit_event', lambda event, **details: records.append((event, details))):
            self.assertEqual(self.client.post('/api/import', json=dict(content='new.example', mode='append')).status_code, 200)
        self.assertEqual(records[0][0], 'whitelist_import')
        self.assertEqual(records[0][1]['filter_version'], main.whitelist_manager.history.versions()[0]['id'])


if __name__ == '__main__':
    unittest.main()
