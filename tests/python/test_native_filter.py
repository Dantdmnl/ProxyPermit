"""Native validation must check the patterns that Tinyproxy actually reads."""
import os
import unittest
from unittest.mock import patch

from app.core import native_filter
from app.core.native_filter import matching_lines, native_patterns, validate_filter


class NativeFilterTests(unittest.TestCase):
    def test_comments_are_removed_before_regex_validation(self):
        self.assertEqual(native_patterns(' # comment [\n^example\\.com$ # description [\n^other$# [\n'),
                         ['^example\\.com$', '^other$'])
        self.assertTrue(validate_filter('^example$ # comment with unmatched [\n', 'ere')['valid'])

    def test_escaped_hash_remains_part_of_pattern(self):
        self.assertEqual(native_patterns(r'^example\#fragment$ # comment'), [r'^example\#fragment$'])

    def test_white_space_ends_a_pattern(self):
        self.assertEqual(native_patterns('\t^a$ ^b$\n^c$\x0b^d$\r\n#\n\\#e#f\n'), ['^a$', '^c$', '\\#e'])

    @unittest.skipIf(os.name == 'nt', 'Needs the regular expressions of a Linux system.')
    def test_only_patterns_that_tinyproxy_can_read_are_valid(self):
        # Each of these was given to the real Tinyproxy.
        good = ['^a$', 'x**', '(^|\\.)a\\.example$', 'a{1,2}', 'é+', '^x\\#y$', '[(?]']
        bad = ['a{1', '(a|*b)', '[[:foo:]]', '(', 'zz\\', 'a{2,1}', '[b-a]']
        self.assertEqual(native_filter.broken_patterns(good + bad), set(bad))
        self.assertEqual(native_filter.broken_patterns(['a{1', '\\(a'], 'bre'), {'\\(a'})

    @unittest.skipIf(os.name == 'nt', 'Needs the regular expressions of a Linux system.')
    def test_a_long_filter_is_checked_in_parts(self):
        rules = [f'^host{number}\\.example$' for number in range(3 * native_filter.PART)]
        self.assertTrue(validate_filter('\n'.join(rules), 'ere')['valid'])
        with patch('subprocess.run', side_effect=AssertionError):  # The same text again needs no other check.
            self.assertTrue(validate_filter('\n'.join(rules), 'ere')['valid'])
        for position in (0, native_filter.PART, -1):
            with self.subTest(position=position):
                broken = list(rules)
                broken[position] = '^(host$'
                self.assertFalse(validate_filter('\n'.join(broken), 'ere')['valid'])

    def test_a_rule_is_found_in_every_part(self):
        rules = [f'^host{number}\\.example$' for number in range(3 * native_filter.PART)]
        for number in (0, native_filter.PART, len(rules) - 1):
            self.assertEqual(matching_lines('\n'.join(rules), 'ere', f'host{number}.example'), ([rules[number]], False))
        self.assertEqual(matching_lines('^a\n' * 3 * native_filter.PART, 'ere', 'a', limit=2), (['^a', '^a'], True))

    def test_oversize_lines_are_rejected_instead_of_silently_split(self):
        self.assertFalse(validate_filter('x' * 511, 'fnmatch')['valid'])
        self.assertFalse(validate_filter('# ' + 'x' * 511, 'fnmatch')['valid'])
        self.assertFalse(validate_filter('é' * 256, 'fnmatch')['valid'])
