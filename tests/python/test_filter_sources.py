"""Refreshes of subscribed lists and the guards between a download and the proxy."""
import io
from datetime import datetime
import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path

from app.core import filter_lists as lists
from app.core import filter_sources as sources
from app.core.filter_sources import FilterSources, ListError


def source(**changes):
    return dict(dict(id='0123456789ab', name='Ads', url='https://lists.example/ads.txt', kind='block', hours=24,
                     enabled=True, subdomains=True, automatic=True), **changes)


def answer(text, etag='"1"', modified=''):
    return lambda *_: dict(text=text, etag=etag, modified=modified)


def many(count, prefix='n'):
    return '\n'.join(f'{prefix}{n}.example' for n in range(count))


class SourceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = FilterSources(directory.name, '1.5.0')

    def save(self, *items, exclusions=(), limit=20000, night=False):
        saved = self.store.write(dict(limit=limit, night=night, sources=list(items), exclusions=[dict(name=name, parents=parents) for name, parents in exclusions]))
        self.store.tidy()
        return saved

    def accept(self, item, text):
        entry = self.store.refresh(item, fetch=answer(text))
        if entry.get('waiting'):
            self.store.decide(item, 'accept', entry['waiting']['digest'])

    def names(self, kind='block'):
        return sorted(self.store.combine(kind)[0])

    def test_settings_are_checked_and_kept_private(self):
        saved = self.save(source(), exclusions=[('Good.Example', None)])
        self.assertEqual(self.store.settings(), saved)
        self.assertEqual(saved['exclusions'][0]['name'], 'good.example')
        for change in (dict(url='http://lists.example/a'), dict(url='https://user:secret@lists.example/a'), dict(url='file:///etc/passwd'),
                       dict(url='https://'), dict(url='https://lists.example/a b'), dict(name=''), dict(name='a\nb'), dict(hours=0),
                       dict(hours=True), dict(kind='other'), dict(id='../../etc'), dict(enabled='yes')):
            with self.subTest(change=change), self.assertRaises(ListError):
                self.save(source(**change))
        with self.assertRaises(ListError):
            self.save(source(), source(id='ba9876543210'))
        for exclusion in ('.*', 'com', 'exa mple.com', '192.0.2.1'):
            with self.subTest(exclusion=exclusion), self.assertRaises(ListError):
                self.save(exclusions=[(exclusion, None)])
        with self.assertRaises(ListError):
            self.save(limit=150001)
        self.assertEqual(self.store.settings(), saved)

    def test_damaged_settings_are_reported_and_never_treated_as_empty(self):
        self.store.settings_path.write_text('{', encoding='utf-8')
        with self.assertRaises(ListError):
            self.store.settings()
        self.store.settings_path.write_text(json.dumps(dict(limit=1, night=True, sources=[], exclusions=[])), encoding='utf-8')
        with self.assertRaises(ListError):
            self.store.combine('block')

    def test_the_first_version_waits_for_a_person(self):
        item = source()
        self.save(item)
        entry = self.store.refresh(item, fetch=answer('ads.example\n/regex/'))
        self.assertEqual((entry['waiting']['reason'], entry['waiting']['count'], entry['skipped']), ('first', 1, 1))
        self.assertEqual(self.names(), [])
        with self.assertRaises(ListError):
            self.store.decide(item, 'accept', 'another')
        self.store.decide(item, 'accept', entry['waiting']['digest'])
        self.assertEqual(self.names(), ['ads.example'])

    def test_small_changes_of_a_blocklist_apply_and_large_ones_wait(self):
        item = source()
        self.save(item)
        self.accept(item, many(1000))
        self.store.refresh(item, fetch=answer(many(1010)))
        self.assertEqual(len(self.names()), 1010)
        entry = self.store.refresh(item, fetch=answer(many(500)))
        self.assertEqual((entry['waiting']['reason'], entry['waiting']['removed']), ('large', 510))
        self.assertEqual(len(self.names()), 1010)
        # A rejected version does not come back until the list changes again.
        self.store.decide(item, 'reject', entry['waiting']['digest'])
        self.assertNotIn('waiting', self.store.refresh(item, fetch=answer(many(500))))
        self.assertIn('waiting', self.store.refresh(item, fetch=answer(many(501))))
        self.assertEqual(len(self.names()), 1010)

    def test_every_change_of_an_allowlist_waits_unless_the_administrator_chose_otherwise(self):
        item = source(kind='allow', automatic=False)
        self.save(item)
        self.accept(item, many(100))
        entry = self.store.refresh(item, fetch=answer(many(101)))
        self.assertEqual((entry['waiting']['reason'], entry['waiting']['added']), ('review', 1))
        self.assertEqual(len(self.names('allow')), 100)
        self.assertEqual(self.names('block'), [])

    def test_a_failed_or_strange_download_keeps_the_last_good_version(self):
        item = source()
        self.save(item)
        self.accept(item, 'ads.example')

        def fails(*_):
            raise ListError('The server could not be reached. Check the address, DNS and the certificate.')
        for fetch in (fails, answer(''), answer('# nothing here'), answer('.*\n(a|b)')):
            entry = self.store.refresh(item, fetch=fetch)
            self.assertTrue(entry['error'])
            self.assertEqual(self.names(), ['ads.example'])
        self.assertEqual(self.store.refresh(item, fetch=lambda *_: None)['error'], '')
        self.assertEqual(self.names(), ['ads.example'])

    def test_returning_to_the_previous_version_holds_later_ones(self):
        item = source()
        self.save(item)
        self.accept(item, 'a.example')
        self.store.refresh(item, fetch=answer('a.example\nwrong.example'))
        self.assertEqual(self.names(), ['a.example', 'wrong.example'])
        self.store.decide(item, 'previous')
        self.assertEqual(self.names(), ['a.example'])
        self.assertNotIn('waiting', self.store.refresh(item, fetch=answer('a.example\nwrong.example')))
        entry = self.store.refresh(item, fetch=answer('a.example\nwrong.example\nb.example'))
        self.assertEqual(entry['waiting']['reason'], 'hold')
        self.store.decide(item, 'accept', entry['waiting']['digest'])
        self.store.refresh(item, fetch=answer('a.example\nb.example'))
        self.assertEqual(self.names(), ['a.example', 'b.example'])
        with self.assertRaises(ListError):
            self.store.decide(source(id='ffffffffffff'), 'previous')

    def test_exclusions_win_and_an_unsolved_conflict_gives_the_least_access(self):
        block, allow = source(), source(id='ba9876543210', url='https://lists.example/allow.txt', kind='allow', automatic=False)
        self.save(block, allow, exclusions=[('good.example', None), ('cdn.wide.example', None)])
        for item in (block, allow):
            self.accept(item, 'good.example\nwww.good.example\nwide.example\nother.example')
        names, notes = self.store.combine('block')
        self.assertEqual(sorted(names), ['other.example', 'wide.example'])
        self.assertEqual(notes['conflicts'], [dict(name='cdn.wide.example', above=['wide.example'], decided=False, effective=False)])
        names, notes = self.store.combine('allow')
        self.assertEqual(sorted(names), ['other.example'])
        self.assertTrue(notes['conflicts'][0]['effective'])
        self.save(block, allow, exclusions=[('cdn.wide.example', 'drop')])
        self.assertNotIn('wide.example', self.names())
        self.save(block, allow, exclusions=[('cdn.wide.example', 'keep')])
        self.assertIn('wide.example', self.names('allow'))

    def test_dropping_a_wide_entry_keeps_the_names_below_it(self):
        item = source()
        self.save(item, exclusions=[('cdn.wide.example', 'drop')])
        self.accept(item, 'wide.example\nads.wide.example')
        self.assertEqual(self.names(), ['ads.wide.example'])

    def test_an_exception_inside_an_allowlist_never_opens_more(self):
        # Blocking a star includes the domain itself; allowing it opens only what is below it.
        self.assertEqual([sources.interpret('*.a.example', source(kind=kind))[0]['a.example'] for kind in ('block', 'allow')], ['tree', 'below'])
        self.assertEqual(sources.interpret('||wide.example^\n@@||bad.wide.example^\n||a.example^', source(kind='allow'))[0], {'a.example': 'tree'})
        self.assertEqual(sources.interpret('||wide.example^\n@@||good.wide.example^', source())[0], {'wide.example': 'tree'})

    def test_the_limit_stops_everything(self):
        item = source()
        self.save(item, limit=1000)
        self.accept(item, many(1001))
        with self.assertRaisesRegex(ListError, 'limit'):
            self.store.combine('block')

    def test_disabled_and_removed_lists_no_longer_count(self):
        item = source()
        self.save(item)
        self.accept(item, 'ads.example')
        self.assertEqual(self.store.origins('block', 'www.ads.example'), ['Ads'])
        self.save(source(enabled=False))
        self.assertEqual(self.names(), [])
        self.save()
        self.assertEqual(list((self.store.folder / sources.FOLDER).iterdir()), [])
        self.assertEqual(self.store.state()['sources'], {})
        self.assertIsNone(self.store.refresh(item, fetch=answer('ads.example')))
        self.assertEqual(self.store.state()['sources'], {})

    def test_refresh_times(self):
        item = source(hours=6)
        self.save(item, source(id='ba9876543210', url='https://lists.example/off.txt', enabled=False))
        self.assertEqual([entry['id'] for entry in self.store.due(1000000)], [item['id']])
        self.store.refresh(item, now=1000000, fetch=answer('ads.example'))
        self.assertEqual(self.store.due(1000000 + 5 * 3600), [])
        self.assertEqual(len(self.store.due(1000000 + 6 * 3600)), 1)
        self.assertEqual(len(self.store.due(900000)), 1)
        self.store.refresh(item, now=2000000, fetch=answer(''))
        self.assertEqual(self.store.due(2000000 + 1800), [])
        self.assertEqual(len(self.store.due(2000000 + 3600)), 1)

    def test_automatic_refreshes_stay_in_the_night(self):
        item, day = source(hours=1), datetime(2026, 6, 1).timestamp()
        self.save(item, night=True)
        self.assertTrue(self.store.due(day + 12 * 3600))  # A new list comes in by day; its first version waits anyway.
        self.store.refresh(item, now=day - 86400, fetch=answer('ads.example'))
        self.assertEqual([hour for hour in range(24) if self.store.due(day + hour * 3600)], [1, 2, 3, 4])

    def test_validators_are_only_sent_for_the_same_list(self):
        item, sent = source(), []
        self.save(item)

        def fetch(url, _version, etag, modified):
            sent.append((url, etag, modified))
            return dict(text='ads.example', etag='"v"', modified='yesterday')
        self.store.refresh(item, fetch=fetch)
        self.store.refresh(item, fetch=fetch)
        self.store.refresh(dict(item, subdomains=False), fetch=fetch)
        self.assertEqual([entry[1:] for entry in sent], [('', ''), ('"v"', 'yesterday'), ('', '')])

    def test_stored_versions_cannot_bring_in_an_expression(self):
        item = source()
        self.save(item)
        self.accept(item, 'ads.example')
        path = self.store.folder / sources.FOLDER / f'{item["id"]}.json'
        path.write_text(json.dumps(dict(accepted={'.*': 'tree'})), encoding='utf-8')
        self.assertEqual(self.names(), [])


class DownloadTests(unittest.TestCase):
    def fetch(self, body=b'ads.example\n', headers=(), error=None):
        def opener(request, timeout):
            self.request = request
            if error:
                raise error
            response = io.BytesIO(body)
            response.headers = Message()
            for key, value in headers:
                response.headers[key] = value
            response.length = max(0, int(response.headers.get('Content-Length', 0)) - len(body))
            return response
        return sources.download('https://lists.example/a', '1.5.0', '"old"', 'then', opener)

    def test_reads_a_list_and_sends_validators(self):
        result = self.fetch(headers=[('ETag', '"new"')])
        self.assertEqual((result['text'], result['etag'], result['modified']), ('ads.example\n', '"new"', ''))
        self.assertEqual(self.request.get_header('If-none-match'), '"old"')
        self.assertEqual(self.request.get_header('If-modified-since'), 'then')

    def test_explains_what_went_wrong(self):
        def http(code):
            return urllib.error.HTTPError('https://lists.example/a', code, '', Message(), io.BytesIO())
        self.assertIsNone(self.fetch(error=http(304)))
        for options, message in ((dict(error=http(403)), 'refused'), (dict(error=http(404)), 'no list at this address'), (dict(error=http(500)), 'answered with an error'),
                                 (dict(error=urllib.error.URLError('name')), 'could not be reached'), (dict(error=TimeoutError()), 'did not answer'),
                                 (dict(body=b'\n<!DOCTYPE html><title>x'), 'web page'), (dict(headers=[('Content-Length', '99')]), 'completely'),
                                 (dict(body=b'a' * (lists.MAX_BYTES + 1)), '16 MB')):
            with self.subTest(message=message), self.assertRaisesRegex(ListError, message):
                self.fetch(**options)


if __name__ == '__main__':
    unittest.main()
