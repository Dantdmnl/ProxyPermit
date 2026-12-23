import base64
import json
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from app.core import branding
from app.web import manager as main


def png(width, height):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\0' + b'\xff' * width * 3) * height)) + chunk(b'IEND', b''))


def encoded(data):
    return base64.b64encode(data).decode()


class PaletteTests(unittest.TestCase):
    def test_every_colour_becomes_readable_in_both_themes(self):
        for accent in ('#000000', '#ffffff', '#ffff00', '#0000ff', '#ff0000', '#00ff00', '#808080', '#1a5fb4'):
            with self.subTest(accent=accent):
                colors = branding.palette(accent)
                self.assertGreaterEqual(branding.contrast(colors['light'], '#ffffff'), 4.5)
                self.assertGreaterEqual(branding.contrast(colors['strong'], '#ffffff'), 4.5)
                self.assertGreaterEqual(branding.contrast(colors['dark'], branding.DARK), 4.5)
                self.assertGreaterEqual(branding.contrast(colors['dark'], colors['onDark']), 4.5)
                self.assertGreaterEqual(branding.contrast(colors['darkStrong'], colors['onDark']), 4.5)
                self.assertGreaterEqual(branding.contrast('#eef5f7', colors['navigation']), 4.5)
        self.assertEqual(branding.palette('#1a5fb4')['light'], '#1a5fb4')

    def test_image_type_and_size_come_from_the_file(self):
        self.assertEqual(branding.image(png(3, 2)), dict(type='image/png', width=3, height=2))
        jpeg = b'\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08\x00\x05\x00\x07' + b'\0' * 12
        self.assertEqual(branding.image(jpeg), dict(type='image/jpeg', width=7, height=5))
        webp = b'RIFF\0\0\0\0WEBPVP8X' + b'\0' * 8 + (299).to_bytes(3, 'little') + (99).to_bytes(3, 'little')
        self.assertEqual(branding.image(webp), dict(type='image/webp', width=300, height=100))
        for data in (b'', b'<svg xmlns="http://www.w3.org/2000/svg"/>', b'GIF89a' + b'\0' * 30, b'\xff\xd8\xff', png(1, 1)[:14]):
            with self.assertRaises(branding.BrandingError):
                branding.image(data)
        with self.assertRaises(branding.BrandingError):
            branding.image(png(5000, 1))


class BrandingApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'branding.json'
        self.audit = []
        for item in (patch.object(main, 'SESSION_STATE_FILE', str(self.path.with_name('session.json'))),
                     patch.object(main, 'ENABLE_AUTH', False),
                     patch.object(main.audit_logger, 'info', side_effect=lambda message, *a, **k: self.audit.append(str(message)))):
            item.start()
            self.addCleanup(item.stop)
        self.client = main.app.test_client()
        with self.client.session_transaction() as session:
            session['settings_csrf'] = 'token'

    def revision(self):
        value = json.loads(self.path.read_text()) if self.path.exists() else dict(branding.DEFAULT)
        return branding.revision(value)

    def save(self, status=200, headers=None, **changes):
        response = self.client.post('/api/settings/branding', headers={'X-CSRF-Token': 'token'} if headers is None else headers,
                                    json={**dict(name='', accent='', plate=False, size='small', showName=True, message='', revision=self.revision()), **changes})
        self.assertEqual(response.status_code, status, response.json)
        return response.json

    def page(self, path='/signin'):
        return self.client.get(path + '?lang=en').get_data(as_text=True)

    def test_the_default_console_does_not_change(self):
        page = self.client.get('/?lang=en').get_data(as_text=True)
        self.assertNotIn('/branding.css', page)
        self.assertIn('/static/logo.svg', page)
        self.assertEqual(self.client.get('/branding/logo').status_code, 404)
        self.assertEqual(self.client.get('/branding.css').get_data(as_text=True), '')

    def test_name_colour_and_logo_appear_and_can_be_removed_separately(self):
        brand = self.save(name='  Example   <b>Co</b> ', accent='#1A5FB4', logo=encoded(png(30, 30)))['brand']
        page = self.client.get('/?lang=en').get_data(as_text=True)
        self.assertIn('Example &lt;b&gt;Co&lt;/b&gt;', page)
        self.assertIn(brand['logo'], page)
        self.assertIn(brand['styles'], page)
        self.assertIn('ProxyPermit</small>', page)
        self.assertIn('#1a5fb4', self.client.get(brand['styles']).get_data(as_text=True))
        logo = self.client.get(brand['logo'])
        self.assertEqual((logo.data, logo.mimetype), (png(30, 30), 'image/png'))
        self.assertIn('immutable', logo.headers['Cache-Control'])
        self.assertEqual(logo.headers['X-Content-Type-Options'], 'nosniff')
        self.assertIn('sandbox', logo.headers['Content-Security-Policy'])
        self.assertEqual(self.client.get('/branding/logo?v=old').headers['Cache-Control'], 'no-store')
        kept = self.save(name='Example')['brand']
        self.assertTrue(kept['logo'])
        self.assertIsNone(kept['styles'])
        self.assertIsNone(self.save(logo=None)['brand']['logo'])
        self.assertEqual(sum('branding_changed' in line for line in self.audit), 3)

    def test_size_name_and_sign_in_text_appear_on_the_pages(self):
        brand = self.save(name='Example', size='large', showName=False, message=' Call <b>1234</b> ', logo=encoded(png(90, 30)))['brand']
        self.assertEqual((brand['size'], brand['logoOnly'], brand['icon'], brand['message']), ('large', True, None, 'Call <b>1234</b>'))
        shell = self.client.get('/').get_data(as_text=True)
        with patch.object(main, 'ENABLE_AUTH', True):
            signin = main.app.test_client().get('/').get_data(as_text=True)
        self.assertIn('id="loginForm"', signin)
        for page in (shell, signin):
            self.assertIn('data-logo-size="large"', page)
            self.assertIn('alt="Example"', page)
            self.assertIn('Example</title>', page)
        self.assertIn('logo-only', shell)
        self.assertIn('Call &lt;b&gt;1234&lt;/b&gt;', signin)
        self.assertNotIn('1234', shell)

    def test_only_a_small_narrow_logo_stands_next_to_the_name(self):
        for shape, size, named, row in ((30, 'small', True, False), (90, 'small', True, True), (90, 'small', False, False),
                                        (30, 'medium', True, True), (30, 'large', False, True)):
            with self.subTest(shape=shape, size=size, named=named):
                brand = self.save(logo=encoded(png(shape, 30)), size=size, showName=named)['brand']
                self.assertEqual(brand['ownRow'], row)
                self.assertEqual('shell-top logo-row' in self.client.get('/').get_data(as_text=True), row)

    def test_only_a_roughly_square_logo_becomes_the_tab_icon(self):
        for size, used in (((30, 30), True), ((30, 38), True), ((60, 30), False)):
            brand = self.save(logo=encoded(png(*size)))['brand']
            self.assertEqual(f'<link rel="icon" type="image/png" href="{brand["logo"]}">' in self.page(), used)

    def test_an_earlier_file_keeps_its_appearance(self):
        picture = branding.logo(encoded(png(90, 30)))
        self.path.write_text(json.dumps(dict(name='Example', accent='', plate=False, logo=picture)))
        value = branding.read(self.path)
        self.assertEqual((value['size'], value['showName'], value['message']), ('small', False, ''))
        self.path.write_text(json.dumps(dict(name='Example', accent='', plate=False, logo=None)))
        self.assertTrue(branding.read(self.path)['showName'])

    def test_invalid_values_change_nothing(self):
        for changes in (dict(name='x' * 41), dict(name='a\u202eb'), dict(name=None), dict(accent='red'), dict(accent='#12345'),
                        dict(accent='#123456;}body{'), dict(plate='yes'), dict(size='huge'), dict(size=None), dict(size=['small']),
                        dict(showName='no'), dict(message='x' * 201), dict(message=None), dict(message='a\u202eb'), dict(logo='%%%'), dict(logo=5),
                        dict(logo=encoded(b'<svg onload="alert(1)"/>')), dict(logo=encoded(png(2, 2) + b'\0' * branding.MAX_LOGO))):
            with self.subTest(changes=list(changes)):
                self.assertIn('error', self.save(400, **changes))
        self.save(403, headers={}, name='Example')
        self.save(409, name='Example', revision='0' * 16)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.client.get('/api/settings/branding/colors?accent=blue').status_code, 400)

    def test_the_preview_says_when_a_colour_is_adjusted(self):
        for accent, adjusted in (('', False), ('%231a5fb4', False), ('%23f5c211', True)):
            colors = self.client.get('/api/settings/branding/colors?accent=' + accent).get_json()
            self.assertEqual((set(colors), colors['adjusted']), ({'light', 'dark', 'navigation', 'adjusted'}, adjusted))

    def test_a_damaged_file_falls_back_to_the_default(self):
        self.save(name='Example')
        for content in ('{', '[]', '{"name": 5, "accent": "", "plate": false}', '{"name": "", "accent": "url(x)", "plate": false}'):
            self.path.write_text(content)
            os.utime(self.path, ns=(1, len(content)))
            self.assertEqual(self.client.get('/').status_code, 200)
            self.assertEqual(self.client.get('/branding.css').get_data(as_text=True), '')


if __name__ == '__main__':
    unittest.main()
