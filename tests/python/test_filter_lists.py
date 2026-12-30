"""Reading, excluding and grouping subscribed filter lists."""
import os
import random
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from app.core import filter_lists as lists
from app.core.native_filter import matching_lines, validate_filter


def matches(names, host):
    content = lists.block(names)
    return bool(matching_lines(content, 'ere', host)[0])


class FilterListTests(unittest.TestCase):
    def test_reads_plain_hosts_and_adblock_lines(self):
        names, exceptions, skipped = lists.parse(
            '\ufeff# Title\n! comment\n[Adblock Plus 2.0]\nExample.COM\n0.0.0.0 ads.example.net tracker.example.net # note\n'
            '127.0.0.1 localhost\n::1 ip6-localhost\n||banner.example.org^\n||*.cdn.example.org^\n||shop.example.org^$important\n'
            '@@||good.example.org^\n*.wild.example\nbücher.example\n')
        self.assertEqual(names, {'example.com': 'tree', 'ads.example.net': 'tree', 'tracker.example.net': 'tree',
                                 'banner.example.org': 'tree', 'cdn.example.org': 'below', 'shop.example.org': 'tree',
                                 'wild.example': 'below', 'xn--bcher-kva.example': 'tree'})
        self.assertEqual(exceptions, {'good.example.org'})
        self.assertEqual(skipped, 0)

    def test_a_comment_ends_only_at_a_real_line_break(self):
        self.assertEqual(lists.parse('# See\u2028example.com\nads.example\r\n# a\x85example.org\rtrack.example')[0],
                         lists.parse('ads.example\ntrack.example')[0])

    def test_never_turns_list_text_into_an_expression(self):
        hostile = ['.*', '(^|\\.)', 'com', '||com^', '||*^', '|', 'a|b.example', 'example.com|', '/ads[0-9]+/', '||example.com^/path',
                   '||example.com^$domain=other.example', '||example.com^$third-party', 'example.com/path', 'https://example.com', '##.advert', 'example.com##.ad',
                   '#@#.ad', 'a..example', '-bad.example', '192.0.2.1', 'example.com$important', 'name with spaces.example', '||exa(mple.com^',
                   'a' * 64 + '.example', '.'.join(['abcdefgh'] * 40) + '.com', 'x' * 3000 + '.example', 'exam\x00ple.com', '^example.com$']
        names, exceptions, skipped = lists.parse('\n'.join(hostile))
        self.assertEqual((names, exceptions), ({}, set()))
        self.assertEqual(skipped, len(hostile))

    def test_a_list_can_apply_to_the_named_hosts_only(self):
        names, _, _ = lists.parse('example.com\n||wide.example^\n*.below.example', subdomains=False)
        for host, expected in (('example.com', True), ('www.example.com', False), ('www.wide.example', True),
                               ('below.example', False), ('a.below.example', True), ('example.com:443', True),
                               ('notexample.com', False), ('example.com.evil.example', False), ('examplexcom', False)):
            with self.subTest(host=host):
                self.assertEqual(matches(names, host), expected)

    def test_a_star_can_mean_the_domain_itself_as_well(self):
        # Lists for Blocky and OPNsense, such as those of HaGeZi, name a malicious domain only as *.name.
        names = lists.parse('*.malware.example\n||*.cdn.example^', wildcard=lists.TREE)[0]
        self.assertEqual(names, {'malware.example': 'tree', 'cdn.example': 'below'})
        self.assertTrue(matches(names, 'malware.example'))

    def test_the_number_of_domains_in_a_filter_file(self):
        names = {**{f'site{number}.example': 'tree' for number in range(90)}, 'one.example': 'exact', 'two.example': 'below', 'three.example': 'below'}
        own = '# own | rules\n^(a|b)[.]example$\n'
        self.assertEqual(lists.generated_domains(lists.join(own, lists.block(names))), 93)
        self.assertEqual(lists.generated_domains(own), 0)

    def test_a_large_list_needs_free_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'meminfo'
            source.write_text('MemTotal: 2000000 kB\nMemAvailable: 600000 kB\n')
            for domains, before, expected in ((100000, 0, True), (130000, 0, False), (130000, 100000, True), (90000, 130000, True)):
                with self.subTest(domains=domains, before=before):
                    self.assertEqual(lists.fits_memory(domains, before, source), expected)
            source.write_text('unexpected')
            self.assertTrue(lists.fits_memory(150000, 0, source))
        self.assertTrue(lists.fits_memory(150000, 0, Path(folder) / 'missing'))

    def test_the_rules_for_one_host_give_the_same_answer_as_all_rules(self):
        chooser = random.Random(7)
        names = {f'n{chooser.randrange(3000)}.{chooser.choice("abc")}.example': chooser.choice(('tree', 'exact', 'below')) for _ in range(900)}
        content, found = lists.block(names), 0
        for _ in range(60):
            host = chooser.choice(('', 'www.', 'N')) + chooser.choice([*names, 'other.example', 'a.example'])
            part = lists.possible_rules(content, host)
            expected = bool(matching_lines(content, 'ere', host)[0])
            found += expected
            self.assertEqual(bool(matching_lines(part, 'ere', host)[0]), expected, host)
            self.assertLessEqual(part.count('\n'), 2)
        self.assertGreater(found, 10)

    def test_a_repeated_name_keeps_its_widest_meaning(self):
        self.assertEqual(lists.parse('*.a.example\na.example', subdomains=False)[0], {'a.example': 'tree'})
        self.assertEqual(lists.compact({'a.example': 'tree', 'b.a.example': 'tree', 'c.b.a.example': 'exact', 'x.example': 'exact',
                                        'y.x.example': 'exact'}), {'a.example': 'tree', 'x.example': 'exact', 'y.x.example': 'exact'})

    def test_exclusions_remove_a_domain_and_what_is_below_it(self):
        names = {'example.com': 'tree', 'ads.example.net': 'tree', 'a.ads.example.net': 'tree', 'other.example': 'below'}
        kept, covered = lists.exclude(names, ['ads.example.net'])
        self.assertEqual((kept, covered), ({'example.com': 'tree', 'other.example': 'below'}, {}))
        kept, covered = lists.exclude(names, ['cdn.example.com', 'shop.other.example'])
        self.assertEqual(covered, {'cdn.example.com': ['example.com'], 'shop.other.example': ['other.example']})
        self.assertIn('example.com', kept)
        kept, covered = lists.exclude(names, ['cdn.example.com'], drop=['example.com'])
        self.assertEqual(covered, {})
        self.assertFalse(matches(kept, 'cdn.example.com'))

    def test_generated_rules_fit_tinyproxy_and_match_like_separate_rules(self):
        chooser = random.Random(7)
        names = {f'{"".join(chooser.choices("abcdefghij-xyz0123456789", k=chooser.randint(1, 40))).strip("-") or "a"}.example{n % 9}.net':
                 chooser.choice(('tree', 'exact', 'below')) for n in range(1500)}
        names = {name: shape for name, shape in names.items() if lists.host_name(name)}
        lines = lists.rules(names)
        self.assertLessEqual(max(len(line.encode()) for line in lines), 510)
        self.assertLess(len(lines), len(names) / 5)
        self.assertTrue(validate_filter(lists.block(names), 'ere')['valid'])
        expressions = [re.compile(line) for line in lines]
        for name, shape in chooser.sample(sorted(names.items()), 200):
            for host in (name, 'www.' + name, 'x' + name):
                with self.subTest(host=host, shape=shape):
                    self.assertEqual(any(expression.search(host) for expression in expressions), lists.covering(names, host) is not None)

    def test_the_longest_possible_name_still_fits_one_rule(self):
        name = '.'.join(['a' * 63, 'b' * 63, 'c' * 63, 'd' * 57, 'com'])
        self.assertEqual(len(name), 253)
        self.assertEqual(lists.host_name(name), name)
        self.assertLessEqual(len(lists.rules({name: 'tree'})[0]), 510)

    def test_own_rules_and_generated_rules_stay_separate(self):
        generated = lists.block({'example.com': 'tree'})
        for own in ('', '^own\\.example$\n', '# note\n^own\\.example$'):
            with self.subTest(own=own):
                content = lists.join(own, generated)
                self.assertEqual(lists.own_part(content).rstrip('\n'), own.rstrip('\n'))
                self.assertEqual(lists.generated_part(content), generated)
                self.assertEqual(lists.join(content, generated), content)
                self.assertEqual(lists.join(content, '').rstrip('\n'), own.rstrip('\n'))
        # Rules written below the generated part by hand belong to the administrator.
        self.assertEqual(lists.split('^a$\n' + generated + '^b$\n'), ('^a$\n^b$\n', generated))
        damaged = '^a$\n' + generated.replace(lists.END, '')
        with self.assertRaises(ValueError):
            lists.split(damaged)
        self.assertEqual(lists.own_part(damaged), '^a$\n')
        self.assertEqual(lists.block({}), '')

    def test_large_or_empty_refreshes_need_a_look(self):
        before = {f'n{n}.example': 'tree' for n in range(1000)}
        fewer = dict(list(before.items())[:700])
        self.assertFalse(lists.suspicious({}, before))
        self.assertFalse(lists.suspicious(before, dict(before, **{'new.example': 'tree'})))
        self.assertTrue(lists.suspicious(before, fewer))
        self.assertTrue(lists.suspicious({'a.example': 'tree'}, {}))
        self.assertFalse(lists.suspicious({'a.example': 'tree'}, {'b.example': 'tree'}))
        self.assertEqual(lists.changes({'a.example': 'tree', 'b.example': 'tree'}, {'b.example': 'exact', 'c.example': 'tree'}),
                         (['b.example', 'c.example'], ['a.example', 'b.example']))
        self.assertNotEqual(lists.digest({'a.example': 'tree'}), lists.digest({'a.example': 'exact'}))

    def test_a_long_list_is_read_quickly(self):
        content = '\n'.join(f'0.0.0.0 host{n}.sub{n % 97}.example{n % 11}.com' for n in range(100000))
        started = time.process_time()
        names, _, skipped = lists.parse(content)
        lists.rules(lists.exclude(lists.compact(names), ['sub5.example1.com'])[0])
        self.assertEqual((len(names), skipped), (100000, 0))
        self.assertLess(time.process_time() - started, 20)


if __name__ == '__main__':
    unittest.main()
