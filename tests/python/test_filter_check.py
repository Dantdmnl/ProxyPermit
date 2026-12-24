import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import native_filter
from app.core.native_filter import matching_lines
from app.web import manager as main
from app.web.filter_check import host_of

RULES = ('# Office\n^(.+\\.)?example\\.com(:[0-9]+)?$  # Portal\n\n^www\\.example\\.com$\n'
         '^192\\.0\\.2\\.10(:[0-9]+)?$\n^Upper\\.example\\.net$ # capitals\n')


class MatchingTests(unittest.TestCase):
    def test_matching_rules_are_found_in_the_order_of_the_file(self):
        self.assertEqual(matching_lines(RULES, 'ere', 'www.example.com'),
                         (['^(.+\\.)?example\\.com(:[0-9]+)?$  # Portal', '^www\\.example\\.com$'], False))
        self.assertEqual(matching_lines(RULES, 'ere', 'badexample.com'), ([], False))
        self.assertEqual(matching_lines('# only a comment\n', 'ere', 'example.com'), ([], False))
        self.assertEqual(matching_lines(RULES, 'ere', 'www.example.com', limit=1)[1], True)

    def test_case_follows_the_proxy_configuration(self):
        self.assertEqual(len(matching_lines(RULES, 'ere', 'upper.example.net')[0]), 1)
        self.assertEqual(matching_lines(RULES, 'ere', 'upper.example.net', case_sensitive=True), ([], False))
        self.assertEqual(matching_lines('*.Example.com\n', 'fnmatch', 'www.example.com')[0], ['*.Example.com'])
        self.assertEqual(matching_lines('*.Example.com\n', 'fnmatch', 'www.example.com', case_sensitive=True)[0], [])

    def test_one_rule_among_thousands_takes_few_comparisons(self):
        content = ''.join(f'^host{number}\\.example$\n' for number in range(5000))
        with patch.object(native_filter, '_matches', wraps=native_filter._matches) as compared:  # pylint: disable=protected-access
            self.assertEqual(matching_lines(content, 'ere', 'host4321.example'), (['^host4321\\.example$'], False))
        self.assertLess(compared.call_count, 30)
        with self.assertRaises(TimeoutError):
            matching_lines(content, 'ere', 'host4321.example', seconds=-1)

    @unittest.skipIf(os.name == 'nt', 'POSIX patterns are compared with the tools of Linux.')
    def test_posix_patterns_and_invalid_rules(self):
        self.assertEqual(len(matching_lines('^mirror[[:digit:]]+\\.example\\.net$\n', 'ere', 'mirror25.example.net')[0]), 1)
        self.assertEqual(len(matching_lines('^a\\(b\\)*\\.example$\n', 'bre', 'abb.example')[0]), 1)
        with self.assertRaises(ValueError):
            matching_lines('^(broken\n', 'ere', 'example.com')

    def test_addresses_are_read_like_a_browser_sends_them(self):
        for text, host in (('https://user@WWW.Example.com:8443/page?q=1', 'www.example.com'), (' example.com. ', 'example.com'),
                           ('münchen.de', 'xn--mnchen-3ya.de'), ('192.0.2.10:443', '192.0.2.10'), ('http://[2001:DB8::1]/', '2001:db8::1')):
            self.assertEqual(host_of(text), host, text)
        for text in ('', '*.example.com', 'two words', '^example$', '-f/etc/passwd', 'a..b', 'x' * 300 + '.example'):
            self.assertIsNone(host_of(text), text)


class CheckApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config, self.rules = Path(temporary.name) / 'tinyproxy.conf', Path(temporary.name) / 'filter.txt'
        self.rules.write_text(RULES, encoding='utf-8', newline='')
        self.configure('FilterDefaultDeny Yes')
        for patcher in (patch.object(main, 'ENABLE_AUTH', False), patch.object(main.whitelist_manager, 'whitelist_path', self.rules),
                        patch.dict(os.environ, TINYPROXY_CONFIG_PATH=str(self.config), DEPLOYMENT_MODE='standalone')):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main.app.test_client()
        self.client.environ_base['HTTP_ACCEPT_LANGUAGE'] = 'en'

    def configure(self, extra, rules=True):
        lines = ['Port 3128', *([f'Filter "{self.rules.as_posix()}"', 'FilterType ere'] if rules else []), extra]
        self.config.write_text('\n'.join(lines) + '\n')

    def check(self, address, status=200):
        response = self.client.post('/api/filter/check', json=dict(address=address))
        self.assertEqual((response.status_code, response.headers['Cache-Control']), (status, 'no-store'), response.get_data(as_text=True))
        return response.get_json()

    def test_the_mode_decides_what_a_match_means(self):
        shown = self.check('https://www.example.com/page')
        self.assertEqual((shown['host'], shown['allowed'], shown['mode'], shown['more']), ('www.example.com', True, 'allowlist', False))
        self.assertEqual(shown['rules'][0]['description'], 'Portal')
        self.assertFalse(self.check('other.example')['allowed'])
        self.configure('FilterDefaultDeny No')
        self.assertEqual([self.check(name)['allowed'] for name in ('www.example.com', 'other.example')], [False, True])
        self.configure('Timeout 600', rules=False)
        self.assertEqual((self.check('other.example')['mode'], self.check('other.example')['allowed']), ('disabled', True))

    def test_what_cannot_be_checked_is_said(self):
        for address in (None, 7, '', 'two words', 'x' * 3000):
            self.assertIn('Enter a host name', self.check(address, 400)['error'])
        self.configure('FilterURLs On')
        self.assertIn('complete URLs', self.check('example.com', 409)['error'])
        self.config.write_text('Port 3128\nFilter "/etc/other-filter"\n')
        self.assertIn('differs', self.check('example.com', 409)['error'])
        self.config.unlink()
        self.assertIn('Review the system log', self.check('example.com', 500)['error'])


if __name__ == '__main__':
    unittest.main()
