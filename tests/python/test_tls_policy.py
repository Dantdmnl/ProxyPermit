import importlib.util
import os
import ssl
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import tls_policy

ROOT = Path(__file__).resolve().parents[2]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Factory:
    def __call__(self):
        return ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)


class TlsPolicyTests(unittest.TestCase):
    def test_management_requires_tls13_unless_an_explicit_fallback_is_set(self):
        self.assertEqual(tls_policy.management_version({}), ssl.TLSVersion.TLSv1_3)
        self.assertEqual(tls_policy.management_version({'MANAGER_TLS_MIN_VERSION': ''}), ssl.TLSVersion.TLSv1_3)
        self.assertEqual(tls_policy.management_version({'MANAGER_TLS_MIN_VERSION': ' 1.2 '}), ssl.TLSVersion.TLSv1_2)
        for invalid in ('1.1', '1.0', 'TLSv1.2', 'tls1.3', 'none'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                tls_policy.management_version({'MANAGER_TLS_MIN_VERSION': invalid})

    def test_ha_replication_has_no_fallback(self):
        self.assertEqual(tls_policy.HA_MINIMUM, ssl.TLSVersion.TLSv1_3)

    def test_release_default_gunicorn_config_gives_the_ha_endpoint_tls13(self):
        # proxypermit-ha-tls.service runs Gunicorn in the release directory without --config.
        config = load('gunicorn.conf.py', 'release_gunicorn_conf')
        with patch.dict(os.environ, {'MANAGER_TLS_MIN_VERSION': '1.2'}):
            context = config.ssl_context(None, Factory())
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_3)
        self.assertEqual([name for name in dir(config) if not name.startswith('_')
                          and name not in ('BASE_DIR', 'os', 'sys', 'tls_policy', 'ssl_context')], [])

    @unittest.skipUnless(importlib.util.find_spec('fcntl'), 'Gunicorn requires a POSIX host.')
    def test_management_gunicorn_config_follows_the_setting_and_refuses_invalid_values(self):
        values = {'MANAGER_SCHEME': 'https', 'MANAGER_CERT': '/tmp/cert.pem', 'MANAGER_KEY': '/tmp/key.pem',
                  'GUNICORN_USE_TLS': ''}
        with patch.dict(os.environ, values), patch('dotenv.load_dotenv'):
            config = load('deploy/gunicorn.conf.py', 'management_gunicorn_conf')
            self.assertEqual(config.ssl_context(None, Factory()).minimum_version, ssl.TLSVersion.TLSv1_3)
            with patch.dict(os.environ, {'MANAGER_TLS_MIN_VERSION': '1.2'}):
                self.assertEqual(config.ssl_context(None, Factory()).minimum_version, ssl.TLSVersion.TLSv1_2)
            with patch.dict(os.environ, {'MANAGER_TLS_MIN_VERSION': '1.0'}), self.assertRaises(ValueError):
                load('deploy/gunicorn.conf.py', 'management_gunicorn_conf_invalid')


if __name__ == '__main__':
    unittest.main()
