"""Verify a signed release archive before anything in it is unpacked or run.

The maintainer signs the archive with an SSH key that exists only on their own
machine. The installed release carries the matching public keys, so a changed
download, release page or CI system cannot provide an accepted update.
"""
import hashlib
import http.client
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from urllib.parse import urlsplit

from app.core.connection import receive

NAMESPACE = 'proxypermit-release'
PRINCIPAL = 'release'
SIGNERS = Path('deploy/release-signers')
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_SIGNATURE = 16 * 1024
MAX_MEMBER = 8 * 1024 * 1024
MAX_CONTENT = 64 * 1024 * 1024
DOWNLOAD_SECONDS = 900  # Also enough on a slow connection.
SIGNER = re.compile(r'release namespaces="proxypermit-release" '
                    r'(ssh-ed25519|sk-ssh-ed25519@openssh\.com) ([A-Za-z0-9+/]{60,200}={0,2})(?: [\x20-\x7e]{0,120})?')


class PackageError(ValueError):
    pass


def signer_line(public_key):
    """Accept one Ed25519 public key, also from a hardware token, and nothing else."""
    parts = public_key.strip().split(None, 2)
    line = f'{PRINCIPAL} namespaces="{NAMESPACE}" ' + ' '.join(parts)
    if '\n' in public_key.strip() or not SIGNER.fullmatch(line):
        raise PackageError('Use the .pub file of an Ed25519 key, not the private key.')
    return line


def signers(text):
    """Return the signer lines; an unexpected line invalidates the whole file."""
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line and not line.startswith('#')]
    if any(not SIGNER.fullmatch(line) for line in lines):
        raise PackageError('The list of release signing keys is invalid.')
    return lines


def key_tool():
    path = shutil.which('ssh-keygen')
    if path is None:
        raise PackageError('ssh-keygen is missing. Install the openssh-client package.')
    return path


def verify_signature(archive, signature, trusted):
    """Return the fingerprint of the trusted key that signed exactly these bytes."""
    if not trusted:
        raise PackageError('No release signing key is installed.')
    if not signature.startswith(b'-----BEGIN SSH SIGNATURE-----') or len(signature) > MAX_SIGNATURE:
        raise PackageError('The release signature is invalid.')
    with tempfile.TemporaryDirectory(prefix='proxypermit-verify-') as directory:
        allowed, detached = Path(directory, 'signers'), Path(directory, 'signature')
        allowed.write_text('\n'.join(trusted) + '\n', encoding='ascii', newline='\n')
        detached.write_bytes(signature)
        result = subprocess.run([key_tool(), '-Y', 'verify', '-f', str(allowed), '-I', PRINCIPAL, '-n', NAMESPACE,
                                 '-s', str(detached)], input=archive, capture_output=True, timeout=60, check=False)
    match = re.search(rb'^Good "proxypermit-release" signature for release with \S+ key (SHA256:[A-Za-z0-9+/]{43})\s*$',
                      result.stdout, re.M)
    if result.returncode != 0 or match is None:
        raise PackageError('The release signature does not match a trusted key.')
    return match[1].decode('ascii')


def safe_name(name):
    path = PurePosixPath(name)
    return (bool(name) and len(name) <= 255 and name.isascii() and name.isprintable() and '\\' not in name and ':' not in name
            and not path.is_absolute() and path.as_posix() == name and '..' not in path.parts)


def contents(archive, version):
    """Return {name: (data, executable)} after checking every member against the manifest."""
    prefix = f'proxypermit-{version}/'
    files, total = {}, 0
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as bundle:
            for member in bundle:
                name = member.name.removeprefix(prefix)
                total += member.size
                if (not member.isfile() or not member.name.startswith(prefix) or not safe_name(name) or name in files
                        or member.size > MAX_MEMBER or total > MAX_CONTENT):
                    raise PackageError('The release archive contains an unsafe entry.')
                source = bundle.extractfile(member)
                if source is None:
                    raise PackageError('The release archive contains an unsafe entry.')
                files[name] = (source.read(), bool(member.mode & 0o111))
        manifest = json.loads(files.pop('release-manifest.json')[0])
        records = manifest['sha256']
        valid = (manifest['version'] == version and isinstance(records, dict) and set(records) == set(files)
                 and all(hashlib.sha256(data).hexdigest() == records[name] for name, (data, _) in files.items())
                 and files['VERSION'][0].decode('ascii').strip() == version and 'install.sh' in files)
    except (tarfile.TarError, OSError, EOFError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError('The release archive is damaged or incomplete.') from exc
    if not valid:
        raise PackageError('The release archive does not match its manifest or version.')
    return files


def unpack(files, target):
    """Write checked contents to a new directory, without links or preserved ownership."""
    target.mkdir(mode=0o755)
    for name, (data, executable) in files.items():
        path = target / name
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(descriptor, 'wb') as output:
            output.write(data)
        path.chmod(0o755 if executable else 0o644)


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != 'https':
            raise PackageError('The release source redirected to an unsafe address.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, limit, current):
    """Download at most limit bytes over HTTPS; the signature decides whether they are used."""
    if urlsplit(url).scheme != 'https':
        raise PackageError('The release source offered an unsafe address.')
    request = urllib.request.Request(url, headers={'User-Agent': f'ProxyPermit/{current} update'})
    try:
        with urllib.request.build_opener(HttpsOnly).open(request, timeout=30) as response:
            data = receive(response, limit, DOWNLOAD_SECONDS)
    except ConnectionError:
        raise
    except http.client.HTTPException:
        raise ConnectionError('The release was not received completely.') from None
    if len(data) > limit:
        raise PackageError('The release download is too large.')
    return data
