import unittest

from app.core.validators import WhitelistValidator


class WhitelistValidatorTests(unittest.TestCase):
    def test_normalizes_url_to_domain(self):
        self.assertEqual(
            WhitelistValidator.normalize_domain_input('HTTPS://Example.COM:443/path'),
            'example.com',
        )

    def test_exact_domain_pattern(self):
        self.assertEqual(
            WhitelistValidator.domain_to_regex('example.com'),
            r'^example\.com(:[0-9]+)?$',
        )

    def test_wildcard_includes_root_and_subdomains(self):
        self.assertEqual(
            WhitelistValidator.domain_to_regex('*.example.com'),
            r'^(.+\.)?example\.com(:[0-9]+)?$',
        )

    def test_rejects_match_everything_pattern(self):
        valid, error = WhitelistValidator.validate_regex_pattern(r'^.*$')
        self.assertFalse(valid)
        self.assertIn('too broad', error)

    def test_rejects_every_form_that_matches_all_destinations(self):
        for pattern in ('||ads.example.com^', 'ads|', '(a|)', '^', '.', 'a*', '.*'):
            with self.subTest(pattern=pattern):
                self.assertFalse(WhitelistValidator.validate_whitelist_entry(pattern)[0])
        for pattern in (r'^mirror[0-9]+\.example\.net$', r'\.nl$', r'(^|\.)example\.com$', r'.*:443$', r'^[0-9.]+$'):
            with self.subTest(pattern=pattern):
                self.assertEqual(WhitelistValidator.validate_whitelist_entry(pattern), (True, None, 'regex'))

    def test_rejects_input_that_would_silently_mean_something_else(self):
        for entry, reason in (('||ads.example.com^', 'ad blocker'), ('@@||example.com^', 'ad blocker'),
                              ('10.0.0.0/24', 'network range'), ('m\u00fcnchen.de', 'xn--'), (r'^cdn\d+\.example\.com$', '[0-9]')):
            with self.subTest(entry=entry):
                valid, error, _ = WhitelistValidator.validate_whitelist_entry(entry)
                self.assertFalse(valid)
                self.assertIn(reason, error)
        self.assertTrue(WhitelistValidator.validate_whitelist_entry('xn--mnchen-3ya.de')[0])
        self.assertTrue(WhitelistValidator.validate_whitelist_entry(r'^a\\d$')[0])

    def test_rejects_partial_ipv4_as_domain(self):
        valid, _, entry_type = WhitelistValidator.validate_whitelist_entry('192.168.1')
        self.assertFalse(valid)
        self.assertEqual(entry_type, 'domain')


if __name__ == '__main__':
    unittest.main()
