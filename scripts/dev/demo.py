#!/usr/bin/env python3
"""Try the console on your own computer, without Tinyproxy, systemd or root rights.

Everything that you change is stored in .demo/console and stays there until you use --reset.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / '.demo' / 'console'
USER = 'admin'
RULES = r'''# Business applications
^github\.com(:[0-9]+)?$ # Source control
^(.+\.)?office\.com(:[0-9]+)?$ # Email and documents
^api\.example\.com(:[0-9]+)?$ # Order system
#[off] ^old\.example\.com(:[0-9]+)?$ # Switched off: the supplier moved
# Package mirrors
^mirror[0-9]+\.example\.net(:[0-9]+)?$ # A regular expression
'''


def environment(state):
    """Settings that keep every file of the console inside the demo folder."""
    def file(name):
        return str(state / name)
    return dict(
        FLASK_SECRET_KEY=secrets.token_hex(32), ENABLE_AUTH='true', AUTH_ACCOUNTS_FILE=file('accounts.json'),
        DEMO_MODE='true', DEPLOYMENT_MODE='standalone', MANAGER_SCHEME='http', SESSION_COOKIE_SECURE='false',
        PROXYPERMIT_MANAGED_LOGGING='true', UPDATE_CHECK='false', UPDATE_CHECK_CACHE=file('update-check.json'),
        WHITELIST_PATH=file('whitelist.txt'), TINYPROXY_CONFIG_PATH=file('tinyproxy.conf'),
        WHITELIST_ENTRY_LOG_PATH=file('whitelist-entries.json'), TINYPROXY_LOGFILE=file('tinyproxy.log'),
        AUDIT_LOG_PATH=file('audit.log'), SESSION_STATE_FILE=file('session-state.json'),
        NONCE_STORE_FILE=file('sync-nonces.json'), SYNC_SECRET_FILE=file('sync-secret.key'),
        SYNC_STATE_FILE=file('sync-state.json'), MANUAL_SYNC_STATE_FILE=file('manual-sync.json'),
        PROXYPERMIT_ACCESS_SAFETY_FILE=file('access-safety.json'))


def prepare(state, password, hash_password):
    """Create the example files that are missing, and give the administrator a new password."""
    state.mkdir(parents=True, exist_ok=True)
    rules, config, accounts = state / 'whitelist.txt', state / 'tinyproxy.conf', state / 'accounts.json'
    if not rules.exists():
        rules.write_text(RULES, encoding='utf-8', newline='\n')
    if not config.exists():
        config.write_text('# This demo configuration is never activated.\nPort 3128\nListen 127.0.0.1\nAllow 127.0.0.1\n'
                          f'LogLevel Warning\nConnectPort 443\nFilter "{rules.as_posix()}"\nFilterType ere\nFilterDefaultDeny Yes\nFilterURLs No\n',
                          encoding='utf-8', newline='\n')
    known = json.loads(accounts.read_text(encoding='utf-8')) if accounts.exists() else {}
    known[USER] = dict(password_hash=hash_password(password), revision=secrets.token_hex(16), role='admin')
    accounts.write_text(json.dumps(known), encoding='utf-8', newline='\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--host', default='127.0.0.1', help='Address to listen on; 0.0.0.0 also lets other devices in (default: %(default)s)')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--reset', action='store_true', help='Start again with the example rules and settings')
    args = parser.parse_args(argv)
    if sys.version_info < (3, 10):
        parser.error('Use Python 3.10 or later.')
    if Path('/etc/proxypermit').exists():
        parser.error('ProxyPermit is installed on this computer. Use the demo on another one.')
    with socket.socket() as probe:
        if os.name != 'nt':
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((args.host, args.port))
        except (OSError, OverflowError) as exc:
            parser.error(f'Cannot use {args.host}:{args.port} ({exc}). Choose another port with --port.')
    try:
        from werkzeug.security import generate_password_hash
        import flask  # noqa: F401  # pylint: disable=unused-import
    except ImportError:
        parser.error('Install the requirements first: python -m pip install -r requirements/base.txt')
    if args.reset and STATE.exists():
        shutil.rmtree(STATE)
    password = secrets.token_urlsafe(12)
    prepare(STATE, password, generate_password_hash)

    # Settings of another installation in this shell must not reach the demo.
    known = re.findall(r'(?m)^#?([A-Z][A-Z0-9_]+)=', (ROOT / '.env.example').read_text(encoding='utf-8'))
    for name in list(os.environ):
        if name in known or name.startswith('PROXYPERMIT_'):
            del os.environ[name]
    os.environ.update(environment(STATE), MANAGER_PORT=str(args.port))
    sys.path.insert(0, str(ROOT))
    from wsgi import app
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
    print(f'''
ProxyPermit demo
  Address:   http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}
  User name: {USER}
  Password:  {password}   (new after every start)
  Data:      {STATE}
Changes do not reach a proxy. Press Ctrl+C to stop.
''', flush=True)
    app.run(host=args.host, port=args.port, threaded=True)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('Demo stopped.')
