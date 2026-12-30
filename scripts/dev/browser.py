#!/usr/bin/env python3
"""Run the browser tests at the same time, or make the screenshots of the documentation again.

Run this once first:  python scripts/dev/browser.py --install
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / '.browser'
PARTS = {
    'console': ('settings', 'console'), 'accessibility': ('settings', 'accessibility'), 'spoken': ('settings', 'spoken'),
    'workspace-1': ('settings', 'workspace-1'), 'workspace-2': ('settings', 'workspace-2'), 'workspace-3': ('settings', 'workspace-3'),
    'lists': ('filter-lists', None), 'takeover': ('ha-security', 'takeover'), 'cluster': ('ha-security', 'cluster'),
    'company': ('company', None), 'radius': ('radius', None), 'touch': ('touch', None),
    'website': ('docs', None)}
WEBSITE = 'http://127.0.0.1:8000/ProxyPermit/'  # The address of scripts/docs/site.py serve.
SCREENSHOTS = ('console', 'workspace-1', 'workspace-2', 'workspace-3', 'lists')


def packages():
    """The versions that CI uses, so that they are written down in one place."""
    workflow = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
    return sorted({f'{name}@{version}' for name, version in re.findall(r'\b(playwright|axe-core)@([0-9.]+)', workflow)})


def install():
    npm, node = shutil.which('npm'), shutil.which('node')
    if not npm or not node:
        raise SystemExit('Install Node.js 24 or later first.')
    TOOLS.mkdir(parents=True, exist_ok=True)
    subprocess.run([npm, 'install', '--prefix', str(TOOLS), '--no-audit', '--no-fund', *packages()], check=True)
    subprocess.run([node, str(TOOLS / 'node_modules/playwright/cli.js'), 'install', 'chromium', 'webkit'], check=True)


def run(part, extra):
    file, half = PARTS[part]
    environment = dict(os.environ, PP_TEST_PYTHON=sys.executable, **extra)
    environment.setdefault('NODE_PATH', str(TOOLS / 'node_modules'))
    environment.setdefault('PP_DOCS_URL', WEBSITE)
    if half:
        environment['PP_BROWSER_PART'] = half
    log, started = TOOLS / 'logs' / f'{part}.log', time.monotonic()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as output:
        code = subprocess.run([shutil.which('node') or 'node', f'tests/browser/{file}.cjs'], cwd=ROOT, env=environment,
                              stdout=output, stderr=subprocess.STDOUT, check=False).returncode
    print(f"{'passed' if code == 0 else 'FAILED'}  {part}  ({time.monotonic() - started:.0f} s)", flush=True)
    return part, code, log


def image_sizes(root=ROOT):
    """Give every image in the guides the width and height of its file. Returns the changed pages."""
    changed = []
    for page in [root / 'README.md', *sorted((root / 'docs/en').glob('*.md')), *sorted((root / 'docs/nl').glob('*.md'))]:
        if not page.exists():
            continue

        def size(match, page=page):
            width, height = struct.unpack('>II', (page.parent / match[1]).read_bytes()[16:24])
            return f'({match[1]}){{ loading=lazy width="{width}" height="{height}" }}'
        text = page.read_text(encoding='utf-8')
        updated = re.sub(r'\((\S+?\.png)\)\{ loading=lazy width="\d+" height="\d+" \}', size, text)
        if updated != text:
            page.write_text(updated, encoding='utf-8', newline='\n')
            changed.append(page.relative_to(root).as_posix())
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('parts', nargs='*', metavar='PART', help='Only these parts: ' + ', '.join(PARTS) +
                        '. The part website needs a running preview (scripts/docs/site.py serve) and runs only when you name it.')
    parser.add_argument('--install', action='store_true', help='Install the test tools in .browser, without changing the system')
    parser.add_argument('--screenshots', action='store_true', help='Replace the images in docs/assets and update their sizes in the guides')
    parser.add_argument('--jobs', type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2)), help='Parts at the same time (default: %(default)s)')
    args = parser.parse_args(argv)
    if unknown := [part for part in args.parts if part not in PARTS]:
        parser.error(f"Unknown part: {', '.join(unknown)}. Choose from: {', '.join(PARTS)}.")
    if args.install:
        install()
        return 0
    if 'NODE_PATH' not in os.environ and not (TOOLS / 'node_modules/playwright').is_dir():
        parser.error('Run this first: python scripts/dev/browser.py --install')
    parts = args.parts or (SCREENSHOTS if args.screenshots else tuple(part for part in PARTS if part != 'website'))
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(lambda part: run(part, {'PP_DOC_SCREENSHOTS': '1'} if args.screenshots else {}), parts))
    failed = [(part, log) for part, code, log in results if code]
    for part, log in failed:
        lines = [line for line in log.read_text(encoding='utf-8', errors='replace').splitlines() if 'node:internal' not in line]
        print(f'\n--- {part}: {log}\n' + '\n'.join(lines[-15:]))
    if args.screenshots and not failed:
        pages = image_sizes()
        print('Sizes updated in: ' + ', '.join(pages) if pages else 'The sizes in the guides are right.')
        print('Look at the changed images before you commit them: git status docs/assets')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
