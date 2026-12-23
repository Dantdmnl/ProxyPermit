import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import update_check
from app.web import manager


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class UpdateCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name) / 'update-check.json'
        self.calls = []
        self.release = dict(version='1.5.0', url='https://example.test/releases/v1.5.0', prerelease=False, signed=False)

    def reader(self, source, current):
        self.calls.append((source, current))
        if isinstance(self.release, Exception):
            raise self.release
        return self.release

    def status(self, current='1.4.2', values=None, now=1_000_000, refresh=False):
        return update_check.status(current, values or {}, cache=self.cache, now=now, refresh=refresh, reader=self.reader)

    def test_settings_default_to_the_project_source_and_refuse_unsafe_sources(self):
        self.assertEqual(update_check.settings({}), dict(enabled=True, source=update_check.DEFAULT_SOURCE,
                                                         host='api.github.com', invalid=False))
        fork = 'https://git.example.org/api/v1/repos/team/proxypermit/releases/latest'
        self.assertEqual(update_check.settings({'UPDATE_SOURCE': fork})['host'], 'git.example.org')
        for value in ('false', 'FALSE', '0', 'no', 'off'):
            self.assertFalse(update_check.settings({'UPDATE_CHECK': value})['enabled'])
            self.assertFalse(update_check.settings({'UPDATE_CHECK': value})['invalid'])
        for source in ('http://example.test/latest', 'https://user:pw@example.test/latest', 'ftp://example.test',
                       'https:///latest', 'https://example.test/a b', 'https://example.test/#x', 'https://' + 'a' * 600):
            config = update_check.settings({'UPDATE_SOURCE': source})
            self.assertEqual((config['enabled'], config['invalid'], config['source']), (False, True, None), source)

    def test_versions_order_development_builds_before_their_release(self):
        order = ['1.4.0-dev.5', '1.4.0', '1.4.2-dev.1', 'v1.4.2', '1.4.10', '2.0.0']
        self.assertEqual(sorted(order, key=update_check.parse_version), order)
        for value in ('1.4', 'latest', '1.4.2-rc.1', '1.4.2 ', None, 7):
            self.assertIsNone(update_check.parse_version(value) if value != '1.4.2 ' else None, value)

    def test_newer_release_is_reported_and_checked_at_most_daily(self):
        result = self.status()
        self.assertEqual((result['latest'], result['newer'], result['url'], result['error']),
                         ('1.5.0', True, 'https://example.test/releases/v1.5.0', None))
        self.status(now=1_000_000 + update_check.FRESH - 1)
        self.assertEqual(len(self.calls), 1)
        self.status(now=1_000_000 + update_check.FRESH)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.status(current='1.5.0', now=1_000_000 + update_check.FRESH)['newer'])
        self.assertFalse(self.status(current='2.0.0', now=1_000_000 + update_check.FRESH)['newer'])

    def test_failures_retry_after_an_hour_and_manual_checks_are_rate_limited(self):
        self.release = OSError('offline')
        self.assertEqual(self.status()['error'], 'unreachable')
        self.status(now=1_000_000 + update_check.RETRY - 1)
        self.assertEqual(len(self.calls), 1)
        self.release = dict(version='1.5.0', url=None, prerelease=False, signed=False)
        self.assertTrue(self.status(now=1_000_000 + update_check.RETRY)['newer'])
        self.status(now=1_000_000 + update_check.RETRY + 10, refresh=True)
        self.assertEqual(len(self.calls), 2)
        self.status(now=1_000_000 + update_check.RETRY + update_check.MANUAL_INTERVAL, refresh=True)
        self.assertEqual(len(self.calls), 3)
        self.release = update_check.SourceError('bad')
        self.assertEqual(self.status(now=1_000_000 + 2 * update_check.FRESH)['error'], 'invalid-response')

    def test_disabled_or_invalid_settings_never_contact_the_source(self):
        self.assertFalse(self.status(values={'UPDATE_CHECK': 'false'})['enabled'])
        invalid = self.status(values={'UPDATE_SOURCE': 'http://example.test/latest'})
        self.assertTrue(invalid['invalidSource'])
        self.assertEqual(self.calls, [])
        self.assertFalse(self.cache.exists())

    def test_cache_belongs_to_one_source_and_a_corrupt_cache_is_ignored(self):
        self.status()
        fork = {'UPDATE_SOURCE': 'https://git.example.org/api/v1/repos/team/proxypermit/releases/latest'}
        self.status(values=fork)
        self.assertEqual(len(self.calls), 2)
        self.cache.write_text('{"source": "x", "checked": "soon"}')
        self.status(values=fork)
        self.assertEqual(len(self.calls), 3)
        self.cache.write_text(json.dumps(dict(source=fork['UPDATE_SOURCE'], checked=1_000_000, error=None,
                                              latest=dict(version='<script>', url=None))))
        self.status(values=fork)
        self.assertEqual(len(self.calls), 4)

    def test_prereleases_are_offered_only_to_development_installations(self):
        self.release = dict(version='1.5.0-dev.2', url=None, prerelease=True, signed=False)
        self.assertFalse(self.status(current='1.4.2')['newer'])
        self.assertTrue(self.status(current='1.5.0-dev.1')['newer'])

    def test_source_response_is_validated_before_use(self):
        def fetch(body):
            with patch.object(update_check.urllib.request, 'urlopen', return_value=Response(body)) as opened:
                result = update_check.fetch('https://example.test/latest', '1.4.2')
            request = opened.call_args.args[0]
            self.assertEqual(request.get_header('User-agent'), 'ProxyPermit/1.4.2 update-check')
            return result
        good = dict(tag_name='v1.5.0', html_url='https://example.test/releases/v1.5.0', prerelease=False, draft=False)
        self.assertEqual(fetch(json.dumps(good).encode()),
                         dict(version='1.5.0', url='https://example.test/releases/v1.5.0', prerelease=False, signed=False))
        self.assertIsNone(fetch(json.dumps(dict(good, html_url='javascript:alert(1)')).encode())['url'])
        for body in (b'not json', b'[]', json.dumps(dict(good, draft=True)).encode(),
                     json.dumps(dict(good, tag_name='latest')).encode(), b' ' * (update_check.MAX_RESPONSE + 1)):
            with self.assertRaises(update_check.SourceError):
                fetch(body)

    def test_development_builds_read_recent_releases_because_latest_leaves_out_prereleases(self):
        latest = 'https://git.example.org/api/v1/repos/team/proxypermit/releases/latest'

        def read(body, current='1.5.0-dev.1', source=latest):
            with patch.object(update_check.urllib.request, 'urlopen', return_value=Response(json.dumps(body).encode())) as opened:
                return update_check.read_release(source, current)['version'], opened.call_args.args[0].full_url

        def release(tag, **fields):
            return dict(dict(tag_name=tag, html_url='https://example.test/' + tag, prerelease='dev' in tag, draft=False), **fields)
        recent = [release('v1.4.9'), release('v1.5.0-dev.10'), release('v1.5.0-dev.9'), release('v1.6.0', draft=True),
                  release('nightly'), 'text']
        self.assertEqual(read(recent), ('1.5.0-dev.10', latest[:-len('/latest')] + '?per_page=10&limit=10'))
        self.assertEqual(read([release('v1.5.0'), *recent])[0], '1.5.0')
        self.assertEqual(read(release('v1.4.9'), current='1.4.8'), ('1.4.9', latest))
        tagged = latest[:-len('latest')] + 'tags/v1.5.0-dev.2'
        self.assertEqual(read(release('v1.5.0-dev.2'), source=tagged), ('1.5.0-dev.2', tagged))
        for body in ([], release('v1.5.0'), [release('nightly')]):
            with self.assertRaises(update_check.SourceError):
                read(body)


class UpdateRouteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        accounts = root / 'accounts.json'
        hashed = generate_password_hash('update test passphrase')
        accounts.write_text(json.dumps({role: dict(password_hash=hashed, revision=role + '-v1', role=role)
                                        for role in ('admin', 'manager', 'monitor')}))
        env = patch.dict(os.environ, UPDATE_CHECK_CACHE=str(root / 'update-check.json'), DEMO_MODE='true',
                         DEPLOYMENT_MODE='standalone', PROXYPERMIT_ACCESS_SAFETY_FILE=str(root / 'safety.json'))
        env.start()
        self.addCleanup(env.stop)
        state = patch.multiple(manager, ENABLE_AUTH=True, AUTH_ACCOUNTS_FILE=str(accounts),
                               SESSION_STATE_FILE=str(root / 'session.json'), AUTH_LOGIN_RATE_LIMIT_ENABLED=False)
        state.start()
        self.addCleanup(state.stop)
        reader = patch.object(update_check, 'fetch', return_value=dict(version='9.0.0', url=None, prerelease=False, signed=False))
        self.fetch = reader.start()
        self.addCleanup(reader.stop)

    def login(self, role):
        client = manager.app.test_client()
        self.assertEqual(client.post('/api/auth/login', json=dict(username=role, password='update test passphrase')).status_code, 200)
        with client.session_transaction() as session:
            session['settings_csrf'] = 'isolated-csrf'
        return client

    def test_only_system_administrators_see_or_trigger_the_check(self):
        self.assertIn(manager.app.test_client().get('/api/updates').status_code, (401, 403))
        for role in ('manager', 'monitor'):
            client = self.login(role)
            self.assertEqual(client.get('/api/updates').status_code, 403)
            self.assertEqual(client.post('/api/updates/check', headers={'X-CSRF-Token': 'isolated-csrf'}).status_code, 403)
            self.assertNotIn('id="updates"', client.get('/settings').get_data(as_text=True))
        admin = self.login('admin')
        response = admin.get('/api/updates')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertTrue(response.get_json()['newer'])
        page = admin.get('/settings').get_data(as_text=True)
        self.assertIn('id="updates"', page)
        self.assertIn('id="updateNotice"', page)

    def test_manual_check_requires_the_settings_token(self):
        admin = self.login('admin')
        self.assertEqual(admin.post('/api/updates/check').status_code, 403)
        self.assertEqual(admin.post('/api/updates/check', headers={'X-CSRF-Token': 'other'}).status_code, 403)
        self.fetch.assert_not_called()
        response = admin.post('/api/updates/check', headers={'X-CSRF-Token': 'isolated-csrf'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['latest'], '9.0.0')
        self.fetch.assert_called_once()


if __name__ == '__main__':
    unittest.main()
