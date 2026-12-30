"""Subscribed lists through the console API: review, application, return and the borders with own rules."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import filter_lists as lists
from app.core.files import LockTimeout
from app.core.filter_sources import FilterSources, ListError
from app.web import filter_lists as web
from app.web import manager as main

OWN = '# Office\n^portal\\.example(:[0-9]+)?$  # Portal\n'
LIST = '\n'.join(f'ads{number}.example' for number in range(1, 41)) + '\n'


class ListsWebTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config, self.rules = self.folder / 'tinyproxy.conf', self.folder / 'filter.txt'
        self.rules.write_text(OWN, encoding='utf-8', newline='')
        self.mode('No')
        self.events, self.served = [], {'https://lists.example/ads.txt': LIST}
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main.whitelist_manager, 'whitelist_path', self.rules),
                        patch.object(main, 'WHITELIST_PATH', str(self.rules)),
                        patch.object(main, 'SESSION_STATE_FILE', str(self.folder / 'session.json')),
                        patch.object(main.audit_logger, 'info', side_effect=lambda text, *a, **k: self.events.append(text)),
                        patch('app.core.filter_sources.download', self.download),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'
        with self.client.session_transaction() as session:
            session['lists_csrf'] = 'token'
        self.sources = FilterSources(self.folder)

    def mode(self, deny, extra=''):
        self.config.write_text(f'Port 3128\nAllow 127.0.0.1\nFilter "{self.rules.as_posix()}"\nFilterType ere\nFilterDefaultDeny {deny}\n{extra}')

    def download(self, url, version, etag='', modified='', opener=None):
        text = self.served[url]
        if isinstance(text, str):
            return dict(text=text, etag='', modified='')
        raise text

    def get(self, path=''):
        return self.client.get('/api/filter-lists' + path).get_json()

    def post(self, path, status=200, **data):
        response = self.client.post('/api/filter-lists' + path, json=data, headers={'X-CSRF-Token': 'token'})
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def add(self, accept=True, url='https://lists.example/ads.txt', **changes):
        source = dict(dict(name='Ads', url=url, kind='block', hours=24, enabled=True, subdomains=True, automatic=True), **changes)
        shown = self.post('/sources', action='add', source=source, revision=self.get()['revision'])
        if accept:
            shown = self.decide(shown['saved'], 'accept')
        return shown

    def decide(self, identifier, action, status=200):
        digest = self.get(f'/{identifier}/changes')['digest'] if action != 'previous' else None
        return self.post('/decide', status, id=identifier, action=action, digest=digest)

    def content(self):
        return self.rules.read_text(encoding='utf-8')

    def check(self, address):
        return self.client.post('/api/filter/check', json=dict(address=address)).get_json()

    def later(self, text=None, url='https://lists.example/ads.txt'):
        """The timer runs after the refresh time has passed."""
        if text is not None:
            self.served[url] = text
        state = self.sources.state()
        for entry in state['sources'].values():
            entry['checked'] = 1
        self.sources.write_state(state)
        with main.app.app_context(), patch('app.core.filter_sources.NIGHT', range(24)):
            main.app.extensions['refresh_filter_lists']()

    def test_a_new_list_waits_and_then_applies_without_touching_own_rules(self):
        shown = self.add(accept=False)
        self.assertEqual((shown['sources'][0]['waiting']['reason'], shown['sources'][0]['count'], self.content()), ('first', 0, OWN))
        changes = self.get(f"/{shown['saved']}/changes")
        self.assertEqual((changes['addedCount'], changes['removedCount'], changes['added'][0]), (40, 0, 'ads1.example'))
        shown = self.decide(shown['saved'], 'accept')
        self.assertEqual((shown['applied']['count'], shown['applied']['error'], shown['sources'][0]['count']), (40, '', 40))
        self.assertTrue(self.content().startswith(OWN + lists.BEGIN))
        checked = self.check('www.ads1.example')
        self.assertEqual((checked['allowed'], checked['rules'], checked['listed'], checked['lists']), (False, [], True, ['Ads']))
        self.assertTrue(self.check('other.example')['allowed'])
        # The list is not shown between the own rules, in their history, in the editor or in a download.
        entries = json.dumps(self.client.get('/api/entries').get_json())
        self.assertIn('portal', entries)
        self.assertNotIn('ads1', entries)
        self.assertNotIn('ads1', json.dumps(self.client.get('/api/filter/history').get_json()))
        editor = self.client.get('/api/proxy/filter').get_json()
        self.assertEqual((editor['content'], editor['subscribed']), (OWN, True))
        self.assertEqual(sum('event=filter_lists_applied' in event for event in self.events), 1)
        # Removing the list leaves exactly the own rules.
        self.post('/sources', action='remove', id=shown['sources'][0]['id'], revision=shown['revision'])
        self.assertEqual(self.content(), OWN)
        self.assertFalse(list((self.folder / 'filter-lists').glob('*.json')))

    def test_a_change_during_a_refresh_is_saved_and_applied(self):
        """The timer can be busy with other lists for minutes. The change itself does not depend on that."""
        shown = self.add()
        source = dict(next(item for item in shown['sources']), enabled=True, name='Advertising')
        source = {key: source[key] for key in ('name', 'url', 'kind', 'hours', 'enabled', 'subdomains', 'automatic')}
        with patch('app.web.filter_lists.REFRESH_WAIT', 0), patch.object(FilterSources, 'refreshing', side_effect=LockTimeout('busy')):
            shown = self.post('/sources', action='change', id=shown['sources'][0]['id'], source=source, revision=shown['revision'])
        self.assertEqual(shown['sources'][0]['name'], 'Advertising')
        self.assertIn('was saved', shown['failed'])

    def test_changes_to_own_rules_leave_the_lists_alone(self):
        self.add()
        generated = lists.generated_part(self.content())
        self.assertEqual(self.client.post('/api/entries', json=dict(content='new.example')).status_code, 200)
        self.assertEqual(lists.generated_part(self.content()), generated)
        self.assertIn('new\\.example', lists.own_part(self.content()))
        self.assertEqual(lists.split(self.content())[0] + generated, self.content())

    def test_the_timer_uses_small_changes_and_holds_large_ones(self):
        self.add()
        self.later(LIST + 'ads99.example\n')
        self.assertIn('ads99\\.', self.content())
        before = self.content()
        self.later('ads1.example\n')
        shown = self.get()['sources'][0]
        self.assertEqual((shown['waiting']['reason'], shown['waiting']['removed'], self.content()), ('large', 40, before))
        # Rejected: nothing changes and the same version is not offered again.
        self.decide(shown['id'], 'reject')
        self.later()
        self.assertEqual((self.get()['sources'][0]['waiting'], self.content()), (None, before))

    def test_a_failing_source_keeps_the_last_good_version(self):
        self.add()
        self.served['https://lists.example/more.txt'] = 'one.example\ntwo.example\n'
        self.add(url='https://lists.example/more.txt', name='More')
        self.assertEqual(self.get()['applied']['count'], 42)
        self.served['https://lists.example/more.txt'] = '\n'.join(f'more{number}.example' for number in range(20))
        before = self.content()
        for problem in (ListError('The server could not be reached. Check the address, DNS and the certificate.'), '<html>Sign in</html>', '# empty\n'):
            self.later(problem)
            shown = {source['name']: source for source in self.get()['sources']}
            self.assertTrue(shown['Ads']['error'])
            self.assertEqual(self.content(), before)
        self.assertEqual(shown['More']['waiting']['reason'], 'large')  # The other list was refreshed all the same.
        self.later(LIST)
        self.assertEqual(self.get()['sources'][0]['error'], '')

    def test_return_to_the_previous_version(self):
        shown = self.add()
        self.later(LIST + 'ads99.example\n')
        shown = self.post('/decide', id=shown['sources'][0]['id'], action='previous')
        self.assertNotIn('ads99\\.', self.content())
        self.later()  # The same mistake is not applied again.
        self.assertNotIn('ads99\\.', self.content())
        self.later(LIST + 'ads99.example\nads98.example\n')
        self.assertEqual(self.get()['sources'][0]['waiting']['reason'], 'hold')
        self.assertNotIn('ads99\\.', self.content())
        self.assertIn('no earlier version', self.post('/decide', 400, id=shown['sources'][0]['id'], action='previous')['error'])

    def test_the_kind_has_to_match_the_filter_mode(self):
        self.mode('Yes')
        shown = self.add()
        self.assertEqual((shown['sources'][0]['used'], shown['applied']['count'], self.content()), (False, 0, OWN))
        self.assertFalse(self.check('ads1.example')['allowed'])

    def test_a_block_list_never_becomes_an_allow_list_by_itself(self):
        self.mode('Yes')
        shown = self.add()
        source = dict(self.sources.settings()['sources'][0], kind='allow')
        shown = self.post('/sources', action='change', id=source['id'], source=source, revision=shown['revision'])
        self.assertEqual((shown['sources'][0]['waiting']['reason'], self.content()), ('first', OWN))

    def test_the_filter_mode_cannot_change_under_active_lists(self):
        shown = self.add()
        config = self.config.read_text()
        self.assertEqual(web.mode_conflict(main.whitelist_manager, config, config.replace('FilterDefaultDeny No', 'FilterDefaultDeny Yes')), web.MODE_CHANGE)
        self.assertEqual(web.mode_conflict(main.whitelist_manager, config, config.replace('FilterType ere', 'FilterType fnmatch')), web.MODE_CHANGE)
        self.assertIsNone(web.mode_conflict(main.whitelist_manager, config, config + 'Timeout 30\n'))
        self.post('/sources', action='remove', id=shown['sources'][0]['id'], revision=shown['revision'])
        self.assertIsNone(web.mode_conflict(main.whitelist_manager, config, config.replace('FilterDefaultDeny No', 'FilterDefaultDeny Yes')))
        # Someone changed the file by hand: the timer takes the rules out, because they now mean the opposite.
        self.add(url='https://lists.example/ads.txt')
        self.mode('Yes')
        self.later()
        self.assertEqual(self.content(), OWN)

    def test_tinyproxy_that_refuses_the_rules_keeps_the_previous_ones(self):
        shown = self.add()
        before = self.content()
        with patch('app.web.proxy.activation_supported', return_value=True), \
                patch.object(main.whitelist_manager, 'restart_tinyproxy', side_effect=[(False, 'failed'), (True, None)]) as restart:
            self.later(LIST + 'ads99.example\n')
        self.assertEqual((restart.call_count, self.content()), (2, before))
        self.assertIn('restored', self.get()['applied']['error'])
        self.later()  # Tried again, and now it works.
        self.assertIn('ads99\\.', self.content())
        self.assertEqual((self.get()['applied']['error'], shown['sources'][0]['count']), ('', 40))

    def test_the_limit_stops_the_whole_change(self):
        self.add()
        before = self.content()
        with patch.object(web.FilterSources, 'combine', side_effect=ListError('The lists together contain more domains than the limit. Nothing was changed.')):
            self.later(LIST + 'ads99.example\n')
        self.assertEqual(self.content(), before)
        self.assertIn('limit', self.get()['applied']['error'])
        self.post('/sources', 400, action='options', limit=500, night=True, revision=self.get()['revision'])
        self.assertEqual(self.post('/sources', action='options', limit=3000, night=False, revision=self.get()['revision'])['limit'], 3000)

    def test_a_list_that_needs_too_much_memory_is_not_applied(self):
        self.add()
        before = self.content()
        with patch.object(web.lists, 'fits_memory', return_value=False):
            self.later(LIST + 'ads99.example\n')
        self.assertEqual(self.content(), before)
        self.assertIn('memory', self.get()['applied']['error'])

    def test_exclusions_win_and_a_conflict_is_shown(self):
        self.add()
        self.post('/exclusions', action='add', name='ADS1.example', revision=self.get()['revision'])
        self.assertTrue(self.check('ads1.example')['allowed'])
        shown = self.post('/exclusions', action='add', name='www.ads2.example', revision=self.get()['revision'])
        self.assertEqual(shown['conflicts'], [dict(name='www.ads2.example', above=['ads2.example'], decided=False, effective=False)])
        self.assertFalse(self.check('www.ads2.example')['allowed'])  # Undecided: the least access.
        shown = self.post('/exclusions', action='decide', name='www.ads2.example', parents='drop', revision=shown['revision'])
        self.assertEqual((shown['conflicts'][0]['effective'], self.check('www.ads2.example')['allowed']), (True, True))
        shown = self.post('/exclusions', action='remove', name='www.ads2.example', revision=shown['revision'])
        self.assertFalse(self.check('ads2.example')['allowed'])
        self.assertIn('already excluded', self.post('/exclusions', 400, action='add', name='ads1.example', revision=shown['revision'])['error'])
        self.assertIn('domain name', self.post('/exclusions', 400, action='add', name='^ads', revision=shown['revision'])['error'])

    def test_stale_and_foreign_requests_are_refused(self):
        shown = self.add()
        self.assertEqual(self.client.post('/api/filter-lists/refresh', json=dict(id='x')).status_code, 403)
        self.post('/sources', 409, action='remove', id=shown['sources'][0]['id'], revision='old')
        self.post('/refresh', 400, id='nothing')
        self.post('/decide', 400, id=shown['sources'][0]['id'], action='accept', digest='x')
        for source in (None, 7, dict(name='x'), dict(self.sources.settings()['sources'][0], url='http://lists.example/ads.txt')):
            self.post('/sources', 400, action='add', source=source, revision=shown['revision'])
        self.assertEqual(self.client.get('/api/filter-lists/../secret/changes').status_code, 404)
        self.assertEqual(self.client.get('/api/filter-lists/000000000000/changes').status_code, 400)

    def test_node_b_shows_the_reason_and_changes_nothing(self):
        self.add()
        with patch.dict(os.environ, DEPLOYMENT_MODE='ha', PROXYPERMIT_HA_NODE='b'), patch('app.web.proxy.managed_ha', return_value=True), \
                patch('app.web.proxy.policy_obstacle', return_value='Node A manages the rules.'):
            shown = self.get()
            self.assertEqual((shown['locked'], shown['problem']), (True, 'Node A manages the rules.'))
            self.post('/refresh', 409, id=shown['sources'][0]['id'])
            before = self.content()
            self.later('ads1.example\nads2.example\n')
            self.assertEqual(self.content(), before)

    def test_rules_from_another_node_stay_until_someone_decides(self):
        self.rules.write_text(lists.join(OWN, lists.block({'ads.example': 'tree'})), encoding='utf-8', newline='')
        before = self.content()
        # B manages the rules while A is off. The lists still belong to A.
        with patch.dict(os.environ, PROXYPERMIT_HA_NODE='b'), patch('app.web.proxy.managed_ha', return_value=True), \
                patch('app.web.proxy.policy_obstacle', return_value=None):
            self.assertEqual((self.get()['locked'], self.get()['problem']), (True, web.NODE_A))
            self.post('/exclusions', 409, action='add', name='x.example', revision=self.get()['revision'])
            self.later()
        self.assertEqual(self.content(), before)
        # The node continues alone, without lists of its own.
        self.later()
        self.assertEqual((self.content(), self.get()['problem']), (before, web.FOREIGN))
        self.post('/sources', action='options', limit=20000, night=True, revision=self.get()['revision'])
        self.assertEqual((self.content(), self.get()['problem']), (OWN, None))

    def test_a_pending_draft_is_not_overwritten(self):
        self.add()
        before = self.content()
        with patch('app.web.proxy.has_pending_changes', return_value=True):
            self.later(LIST + 'ads99.example\n')
        self.assertEqual(self.content(), before)
        self.assertTrue(self.get()['applied']['error'])

    def test_large_lists_apply_in_reasonable_time(self):
        self.served['https://lists.example/ads.txt'] = '\n'.join(f'host-{number}.ads-{number % 700}.example' for number in range(20000))
        started = time.monotonic()
        shown = self.add()
        self.assertEqual(shown['applied']['count'], 20000)
        self.check('host-19999.ads-399.example')
        self.assertLess(time.monotonic() - started, 60)


if __name__ == '__main__':
    unittest.main()
