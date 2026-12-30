"""Importing rules: the notations of other programs keep their meaning, and the preview says what the import does."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import rule_import
from app.core.filters import WhitelistManager
from app.core.native_filter import matching_hosts
from app.web import manager as main


class TranslateTests(unittest.TestCase):
    def test_other_notations_become_rules(self):
        for line, rules in {
                'example.com  # Ours': ['example.com  # Ours'], '^a|b$': ['^a|b$'], '# note': ['# note'],
                '0.0.0.0 ads.example.com': ['ads.example.com'], '127.0.0.1\tlocalhost': [], '::1 localhost ip6-localhost ip6-loopback': [],
                '127.0.0.1 a.example b.example # both': ['a.example # both', 'b.example # both'],
                '||ads.example^': ['*.ads.example'], '||ads.example^$important': ['*.ads.example'],
                '||ads.example^$script': ['||ads.example^$script'],
                '! Title: a list': ['# Title: a list'], '!': [], '; note': ['# note'], '[Adblock Plus 2.0]': [],
                'acl allowed dstdomain .example.com www.example.org': ['.example.com', 'www.example.org'],
                'ACL x dstdomain -n .example.com # Office': ['.example.com # Office'],
                'acl x dstdom_regex ^www': ['acl x dstdom_regex ^www'], 'http_access allow x': ['http_access allow x'],
                'address=/ads.example/0.0.0.0': ['*.ads.example'], 'address=/ads.example/': ['*.ads.example']}.items():
            with self.subTest(line=line):
                self.assertEqual(rule_import.translate(line), rules)

    def test_a_line_with_the_opposite_meaning_is_refused(self):
        for line in ('0.0.0.0 ads.example', '||ads.example^', 'address=/ads.example/0.0.0.0'):
            with self.subTest(line=line), self.assertRaisesRegex(rule_import.Opposite, 'is an allowlist'):
                rule_import.translate(line, allowlist=True)
        with self.assertRaisesRegex(rule_import.Opposite, 'is a blocklist'):
            rule_import.translate('@@||good.example^')
        self.assertEqual(rule_import.translate('@@||good.example^', allowlist=True), ['*.good.example'])
        self.assertEqual(rule_import.translate('127.0.0.1 localhost', allowlist=True), [])
        self.assertEqual(rule_import.translate('acl x dstdomain .a.example', allowlist=True), ['.a.example'])


class ImportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.filter = Path(temporary.name) / 'rules.txt'
        self.filter.write_text('^old\\.example(:[0-9]+)?$  # Order system\n#[off] ^off\\.example(:[0-9]+)?$\n# Group\n')
        self.manager = WhitelistManager(str(self.filter))
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main, 'whitelist_manager', self.manager),
                        patch.object(main, 'restart_tinyproxy_async'), patch.object(main, '_audit_event'),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.filter.with_name('missing.conf')), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'

    def post(self, path, content, mode='append'):
        return self.client.post('/api/import' + path, json=dict(content=content, mode=mode))

    def test_the_preview_changes_nothing_and_the_import_does_the_same(self):
        content = '! From Squid\nacl ok dstdomain .shop.example api.example\nhttp_access allow ok\n0.0.0.0 ads.example\nold.example\noff.example\nAPI.example\n'
        before = self.filter.read_bytes()
        shown = self.post('/check', content).json
        self.assertEqual(self.filter.read_bytes(), before)
        self.assertEqual((shown['total'], shown['comments'], shown['skipped'], shown['removed']['count']), (7, 1, 4, 0))
        self.assertEqual(shown['added'], dict(count=4, sample=['# From Squid', '*.shop.example', 'api.example', 'ads.example']))
        self.assertEqual([error.split(':')[0] for error in shown['errors']], ['Line 3', 'Line 5', 'Line 6', 'Line 7'])
        done = self.post('', content).json
        self.assertEqual((done['imported_count'], done['skipped_count'], done['errors']), (4, 4, shown['errors']))
        self.assertTrue(self.filter.read_text().startswith(before.decode().replace('\r\n', '\n')))
        hosts = ['shop.example', 'www.shop.example', 'api.example', 'www.api.example', 'ads.example', 'off.example']
        self.assertEqual(matching_hosts(self.filter.read_text(), 'ere', hosts), {'shop.example', 'www.shop.example', 'api.example', 'ads.example'})
        self.assertEqual(self.post('', content.split('\n', 1)[1]).json['imported_count'], 0)

    def test_an_allowlist_never_opens_what_a_list_blocks(self):
        with patch.object(main, '_is_allowlist', return_value=True):
            shown = self.post('/check', '0.0.0.0 bad.example\n||worse.example^\n@@||good.example^\nfine.example').json
            self.assertEqual((shown['added']['sample'], shown['skipped']), (['*.good.example', 'fine.example'], 2))
            self.assertIn('allowlist', shown['errors'][0])

    def test_replacing_shows_what_goes(self):
        shown = self.post('/check', 'old.example\nnew.example', 'replace').json
        self.assertEqual((shown['added']['sample'], shown['removed']['sample']), (['new.example'], ['#[off] off.example', '# Group']))
        self.assertEqual(self.post('', 'old.example\nnew.example', 'replace').json['imported_count'], 2)
        self.assertEqual(self.filter.read_text().splitlines(), [r'^old\.example(:[0-9]+)?$', r'^new\.example(:[0-9]+)?$'])

    def test_a_comment_after_a_tab_does_not_become_a_rule(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = WhitelistManager(str(Path(folder) / 'filter.txt'))
            for line in ('0.0.0.0\tads.example\t# see mail.example', 'acl bad dstdomain .ads.example\t# see mail.example', '||ads.example^\t# see mail.example'):
                found = rule_import.read(manager, line, 'append')
                self.assertEqual((len(found['entries']), found['errors']), (1, []), line)
                self.assertTrue(found['entries'][0].endswith('$  # see mail.example'), found['entries'])

    def test_an_export_can_be_imported_again(self):
        for style in ('domain', 'regex'):
            before = self.filter.read_text()
            content = self.client.get('/api/export?format=' + style).get_data(as_text=True)
            self.assertEqual(self.post('/check', content, 'replace').json['added']['count'], 0)
            self.assertEqual(self.post('', content, 'replace').status_code, 200)
            self.assertEqual(self.filter.read_text(), before)

    def test_a_leading_dot_includes_the_subdomains_everywhere(self):
        self.assertEqual(self.client.post('/api/entries', json=dict(content='.dot.example')).status_code, 200)
        self.assertEqual(matching_hosts(self.filter.read_text(), 'ere', ['dot.example', 'a.dot.example', 'xdot.example']), {'dot.example', 'a.dot.example'})
        self.assertEqual(self.post('/check', '..\n.\nhttps://.x.example/').json['added']['count'], 1)

    def test_one_strange_line_does_not_stop_the_others(self):
        long = 'word ' * 120
        shown = self.post('/check', f'https://x.exam[ple/a\n^two words$\n(a#b)\ngood.example\nlong.example  # {long}\n# {long}').json
        self.assertEqual((shown['added']['sample'], shown['skipped']), (['good.example'], 5))
        with patch('app.core.filters.broken_patterns', return_value={'^bad{1$'}):
            shown = self.post('/check', '^bad{1$\ngood.example').json
            self.assertEqual((shown['added']['sample'], shown['errors']), (['good.example'], ['Line 1: Tinyproxy cannot read this regular expression.']))

    def test_a_rule_that_tinyproxy_reads_differently_is_refused_everywhere(self):
        before = self.filter.read_text()
        for rule in ('^two words$', '(a#b)', 'https://$x.example/p?q#z', '(?i)abc'):
            self.assertEqual(self.client.post('/api/entries', json=dict(content=rule)).status_code, 400, rule)
        with patch('app.core.filters.broken_patterns', return_value={'^bad{1$'}):
            self.assertEqual(self.client.post('/api/entries', json=dict(content='^bad{1$')).status_code, 400)
        # Tinyproxy would read the end of a longer line as another rule, also after a mark comes in front of it.
        for length, status in ((600, 400), (475, 400), (460, 200)):
            self.assertEqual(self.client.post('/api/entries', json=dict(content='long.example', description='x' * length)).status_code, status, length)
        self.assertTrue(self.filter.read_text().startswith(before))

    def test_a_hash_in_a_pattern_is_not_its_description(self):
        self.assertEqual(self.client.post('/api/entries', json=dict(content='^x\\#y$  # Ours')).status_code, 200)
        entry = self.manager.read_whitelist()[-1]
        self.assertEqual((entry['content'], entry['description']), ('^x\\#y$', 'Ours'))
        self.test_an_export_can_be_imported_again()

    def test_a_body_that_is_not_an_object_or_not_text_is_refused(self):
        for method, path in (('POST', '/api/entries'), ('PUT', '/api/entries/0'), ('POST', '/api/entries/reorder'), ('POST', '/api/import'), ('POST', '/api/validate')):
            for body in ('[1]', '3', '"x"', 'null', '{', '{"content": "\\ud800.example", "entry_ids": ["\\udfff"]}'):
                answer = self.client.open(path, method=method, data=body, content_type='application/json')
                self.assertEqual(answer.status_code, 400, (method, path, body))
        whole = self.client.post('/api/entries', json=dict(content='smile.example', description='\U0001f600'))  # A complete pair is text.
        self.assertEqual((whole.status_code, self.manager.read_whitelist()[-1]['description']), (200, '\U0001f600'))

    def test_unusable_input_is_refused(self):
        for body in ({}, dict(content=3), dict(content=' \n'), dict(content='a.example', mode='other')):
            for path in ('', '/check'):
                self.assertEqual(self.client.post('/api/import' + path, json=body).status_code, 400, body)
        refused = self.post('', '10.0.0.0/8')
        self.assertEqual((refused.status_code, len(refused.json['errors'])), (400, 1))


if __name__ == '__main__':
    unittest.main()
