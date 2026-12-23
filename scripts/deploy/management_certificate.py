"""Replace an administrator-provided management certificate, for example after an ACME renewal.

Each certificate gets its own directory. A single atomic environment write selects the new
pair, so an interruption leaves either the old or the new, fully validated pair in place.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import sys
import time

from app.core import tls_policy
from app.core.files import file_lock
from app.core.tinyproxy import ConfigError
from scripts.deploy import install as deploy
from scripts.deploy import management_tls as tls

CONTENTS = {'cert.pem', 'key.pem', 'info.json'}


def fingerprint(text):
    match = re.match(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', text.lstrip(), re.S)
    if not match:
        raise ConfigError('Start the PEM chain with the server certificate.')
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(match[0])).hexdigest()


def identities(path):
    """Return the names and addresses for which clients accept the certificate."""
    output = tls.run('openssl', 'x509', '-in', str(path), '-noout', '-ext', 'subjectAltName').stdout
    return {name.lower() for name in re.findall(r'(?:DNS|IP Address):[^,\s]+', output)}


def presented(values, expected):
    """Check the live listener by exact fingerprint; its issuer need not be trusted by this host."""
    host, port = tls.endpoint(values)
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = tls_policy.management_version(values)
    connection = http.client.HTTPSConnection(host, port, timeout=2, context=context)
    try:
        connection.connect()
        if hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest() != expected:
            return False
        connection.request('GET', '/')
        response = connection.getresponse()
        response.read(1024 * 1024)
        return response.status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def wait(values, expected, seconds=25):
    deadline = time.monotonic() + seconds
    while not presented(values, expected):
        if time.monotonic() >= deadline:
            return False
        time.sleep(.3)
    return True


def remove(folder):
    """Remove only a directory with exactly the files this module creates."""
    if folder.is_symlink() or not folder.is_dir() or {item.name for item in folder.iterdir()} - CONTENTS:
        return
    for item in folder.iterdir():
        item.unlink()
    folder.rmdir()


def prune(keep):
    for folder in tls.FOLDER.glob('custom-*'):
        if re.fullmatch(r'custom-[0-9a-f]{32}', folder.name) and folder not in keep:
            remove(folder)


def review(cert, key, values, allow_name_change=False):
    """Check the request without changing anything."""
    if (tls.FOLDER / 'profile.json').exists():
        raise ConfigError('This node uses its local CA, which renews automatically. This command is only for your own certificate.')
    if values.get('MANAGER_SCHEME') != 'https' or not deploy.console_tls(values) or not values.get('MANAGER_CERT'):
        raise ConfigError('The console does not serve HTTPS with your own certificate. Replace the certificate in your reverse proxy, or enable HTTPS first.')
    cert, key = tls.source_path(cert), tls.source_path(key)
    offered = fingerprint(tls.protected(cert, 128 * 1024))
    tls.protected(key, 32 * 1024, private=True)
    current = tls.source_path(values['MANAGER_CERT'])
    missing = sorted(identities(current) - identities(cert))
    if missing and not allow_name_change:
        raise ConfigError('The new certificate does not cover: ' + ', '.join(missing)
                          + '. Check that this is the console certificate, or pass --allow-name-change.')
    return cert, key, offered, offered == fingerprint(tls.protected(current, 128 * 1024))


def replace(cert, key, offered, values, base, gid):
    before = tls.protected(tls.ENVIRONMENT)
    tls.directory(tls.FOLDER, gid)
    operation = dict(id=secrets.token_hex(16), actor=int(os.getenv('SUDO_UID', str(os.getuid()))))  # pylint: disable=no-member
    target = tls.FOLDER / ('custom-' + operation['id'])
    tls.directory(target, gid)
    try:
        if tls.custom_certificate(cert, key, target, gid) != offered:
            raise ConfigError('The certificate changed during the replacement. Try again.')
        updates = dict(MANAGER_CERT=str(target / 'cert.pem'), MANAGER_KEY=str(target / 'key.pem'))
        tls.run('systemctl', 'is-active', '--quiet', tls.UNIT)
        tls.audit('management_tls_requested', operation, base)
    except (Exception, KeyboardInterrupt):
        remove(target)
        raise
    try:
        tls.write(tls.ENVIRONMENT, tls.rewrite_environment(before, updates), 0o640, gid)
        tls.run('systemctl', 'restart', tls.UNIT)
        if not wait(dict(values, **updates), offered):
            raise ConfigError('The console did not present the new certificate.')
    except (Exception, KeyboardInterrupt) as error:
        tls.write(tls.ENVIRONMENT, before, 0o640, gid)
        tls.run('systemctl', 'restart', tls.UNIT)
        remove(target)
        tls.audit('management_tls_recovered', operation, base)
        if isinstance(error, KeyboardInterrupt):
            raise
        raise ConfigError('The console did not start with the new certificate. The previous certificate is active again. Check the service log.') from error
    tls.audit('management_tls_renewed', operation, base)
    prune((target, Path(values['MANAGER_CERT']).parent))
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cert', required=True, help='PEM chain that starts with the server certificate.')
    parser.add_argument('--key', required=True, help='Matching unencrypted PEM key, readable only by root.')
    parser.add_argument('--allow-name-change', action='store_true',
                        help='Accept a certificate that no longer covers all current names.')
    parser.add_argument('--install-dir', default='/opt/proxypermit')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args(argv)
    try:
        deploy.require_linux_root('Management certificate replacement')
        os.umask(0o077)
        if not re.fullmatch(r'/[A-Za-z0-9_./-]+', args.install_dir) or '..' in Path(args.install_dir).parts:
            raise ConfigError('Use an absolute installation path without spaces or parent traversal.')
        base = Path(args.install_dir) / 'current'
        for parent in (tls.ENVIRONMENT.parent, *tls.ENVIRONMENT.parent.parents, base.resolve(), *base.resolve().parents):
            deploy.require_trusted_path(parent, directory=True)
        _, gid, _ = deploy.service_ownership()
        with deploy.maintenance_lock(), file_lock(tls.ENVIRONMENT.parent / 'management-certificate.lock'):
            tls.protected(tls.ENVIRONMENT)
            values = deploy.manager_values(tls.ENVIRONMENT, tls.SERVICE_UNIT)
            tls.endpoint(values)
            cert, key, offered, unchanged = review(args.cert, args.key, values, args.allow_name_change)
            if args.apply and not unchanged:
                replace(cert, key, offered, values, base, gid)
            print(json.dumps(dict(applied=bool(args.apply and not unchanged), alreadyActive=unchanged,
                                  names=sorted(identities(cert)), fingerprint=offered), indent=2))
        return 0
    except ConfigError as error:
        print(str(error), file=sys.stderr)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        print('The certificate was not replaced. Check that the files belong to root, that the key is private, and the service log.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
