"""House style of the console: a name, a logo and an accent colour that stays readable in both themes."""
import base64
import binascii
import colorsys
import hashlib
import json
import re
from pathlib import Path

from .tinyproxy import atomic_write

MAX_NAME, MAX_LOGO, MAX_MESSAGE = 40, 256 * 1024, 200
MAX_SIDE = 4096
SIZES = ('small', 'medium', 'large')
DEFAULT = dict(name='', accent='', plate=False, size='small', showName=True, message='', logo=None)
COLOR = re.compile(r'#[0-9a-f]{6}')
# Backgrounds from the style sheets that text or controls in the accent colour appear on.
LIGHT, DARK, SIDEBAR = '#f4f6f8', '#223039', '#142b34'


class BrandingError(ValueError):
    """The message is shown to the administrator."""


def _rgb(color):
    return tuple(int(color[index:index + 2], 16) / 255 for index in (1, 3, 5))


def _hex(rgb):
    return '#' + ''.join(f'{round(min(1, max(0, value)) * 255):02x}' for value in rgb)


def contrast(first, second):
    """WCAG contrast ratio of two colours."""
    def luminance(color):
        channels = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in _rgb(color)]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def mix(first, second, share):
    return _hex(tuple(a * share + b * (1 - share) for a, b in zip(_rgb(first), _rgb(second))))


def readable(color, background, ratio, lighter):
    """The same hue, made darker or lighter until it stands out enough."""
    hue, lightness, saturation = colorsys.rgb_to_hls(*_rgb(color))
    while contrast(color, background) < ratio and (lightness < 1 if lighter else lightness > 0):
        lightness = min(1, lightness + 0.01) if lighter else max(0, lightness - 0.01)
        color = _hex(colorsys.hls_to_rgb(hue, lightness, saturation))
    return color


def palette(accent):
    light = readable(accent, LIGHT, 4.6, lighter=False)
    dark = readable(accent, DARK, 5.5, lighter=True)
    return dict(light=light, strong=mix(light, '#000000', 0.8), dark=dark, darkStrong=mix(dark, '#000000', 0.88),
                navigation=mix(dark, SIDEBAR, 0.2), onDark='#0d1a20')


def stylesheet(value):
    if not value['accent']:
        return ''
    colors = palette(value['accent'])
    return (':root:root{{--accent:{light};--brand-pink:{light};--brand-pink-dark:{strong};--accent-strong:{strong};--focus:{light};'
            '--nav-current:{navigation};--nav-mark:{dark};--nav-ink:#eef5f7}}\n'
            ':root:root[data-theme="dark"]{{--accent:{dark};--primary:{dark};--on-primary:{onDark};--brand-pink:{dark};'
            '--brand-pink-dark:{darkStrong};--accent-strong:{darkStrong};--focus:{dark}}}\n').format(**colors)


def image(data):
    """Type and size from the file itself; the name and declared type are not trusted."""
    kind = width = height = None
    if data.startswith(b'\x89PNG\r\n\x1a\n') and data[12:16] == b'IHDR':
        kind, width, height = 'image/png', int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    elif data.startswith(b'\xff\xd8\xff'):
        position = 2
        while position + 9 <= len(data) and data[position] == 0xFF:
            marker, length = data[position + 1], int.from_bytes(data[position + 2:position + 4], 'big')
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                kind = 'image/jpeg'
                height, width = (int.from_bytes(data[position + offset:position + offset + 2], 'big') for offset in (5, 7))
                break
            position += 2 + max(length, 2)
    elif data[:4] == b'RIFF' and data[8:12] == b'WEBP' and len(data) >= 30:
        kind = 'image/webp'
        if data[12:16] == b'VP8X':
            width, height = (int.from_bytes(data[start:start + 3], 'little') + 1 for start in (24, 27))
        elif data[12:16] == b'VP8L':
            bits = int.from_bytes(data[21:25], 'little')
            width, height = (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        elif data[12:16] == b'VP8 ':
            width, height = (int.from_bytes(data[start:start + 2], 'little') & 0x3FFF for start in (26, 28))
    if not kind or not width or not height:
        raise BrandingError('Use a PNG, JPEG or WebP image.')
    if max(width, height) > MAX_SIDE:
        raise BrandingError('The logo may be at most 4096 pixels wide or high.')
    return dict(type=kind, width=width, height=height)


def wide(picture):
    """A wide logo usually contains the name already."""
    return bool(picture and picture['width'] > picture['height'] * 1.7)


def clean(name, accent, plate, size='small', show_name=True, message=''):
    if (any(not isinstance(item, str) for item in (name, accent, message)) or size not in SIZES
            or not isinstance(plate, bool) or not isinstance(show_name, bool)):
        raise BrandingError('Invalid house style.')
    name, accent, message = ' '.join(name.split()), accent.strip().lower(), ' '.join(message.split())
    if len(message) > MAX_MESSAGE or not message.isprintable():
        raise BrandingError('Use a sign-in text of at most 200 characters.')
    if len(name) > MAX_NAME or not name.isprintable():
        raise BrandingError('Use a name of at most 40 characters.')
    if accent and not COLOR.fullmatch(accent):
        raise BrandingError('Enter a colour as # and six digits, for example #1a5fb4.')
    return dict(name=name, accent=accent, plate=plate, size=size, showName=show_name, message=message)


def logo(encoded):
    try:
        data = base64.b64decode(encoded, validate=True) if isinstance(encoded, str) and len(encoded) <= MAX_LOGO * 2 else None
    except (binascii.Error, ValueError):
        data = b''
    if data is None or len(data) > MAX_LOGO:
        raise BrandingError('The logo may be at most 256 KB.')
    return dict(image(data), data=base64.b64encode(data).decode('ascii'))


def read(path):
    """The saved house style, or the default when it is absent or damaged."""
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(value, dict):
            raise BrandingError('Invalid house style.')
        picture = logo(value['logo']['data']) if value.get('logo') else None
        # Files from before these choices existed keep their appearance.
        return dict(clean(value['name'], value['accent'], value['plate'], value.get('size', 'small'),
                          value.get('showName', not wide(picture)), value.get('message', '')), logo=picture)
    except FileNotFoundError:
        return dict(DEFAULT)


def write(path, value):
    atomic_write(path, json.dumps(value), 0o640)


def revision(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()[:16]
