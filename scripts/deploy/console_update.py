"""Root job for updates requested in the console; the web worker selects no command or path.

prepare downloads the release, verifies the maintainer's signature and unpacks it
in a root-only folder in /run. install runs the regular installer from exactly that
folder, after the administrator has seen the plan and signed in again. The installer
keeps its own backup and restores the previous release when it fails.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

from app.core import cluster, console_settings, console_update as control, update_check
from app.core.tinyproxy import ConfigError
from scripts.deploy import management_tls as tls, release_package
from scripts.deploy.management_tls_web import verify_actor

MARKER = '# Managed by ProxyPermit console update\n'
SUDOERS = Path('/etc/sudoers.d/proxypermit-console-update')
RULE = 'proxypermit ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block proxypermit-console-update.service\n'
STAGE = control.RESULT_FOLDER / 'stage'
PLAN = control.RESULT_FOLDER / 'plan.json'


def assets(base):
    return {Path('/etc/systemd/system') / control.UNIT: MARKER + (
        '[Unit]\nDescription=Verify or install a signed ProxyPermit release\nAfter=network-online.target\n'
        '[Service]\nType=oneshot\nUser=root\nGroup=proxypermit\nUMask=0022\nLogNamespace=proxypermit\n'
        'RuntimeDirectory=proxypermit-console-update\nRuntimeDirectoryMode=0750\nRuntimeDirectoryPreserve=yes\n'
        f'WorkingDirectory={base}/current\nExecStart={base}/current/.venv/bin/python '
        f'-m scripts.deploy.console_update --install-dir {base}\nTimeoutStartSec={control.JOB_TIMEOUT}\n'),
        SUDOERS: RULE, control.CAPABILITY: '{"version":1}\n'}


def read_request(uid):
    descriptor = os.open(control.REQUEST, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(descriptor, encoding='utf-8') as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_mode & 0o077
                or info.st_nlink != 1 or info.st_size > 4096 or not -5 <= time.time() - info.st_mtime <= 120):
            raise ConfigError('Invalid console update request file.')
        value = json.load(source)
    if (not isinstance(value, dict) or set(value) != {'id', 'action', 'version', 'plan', 'username', 'accountRevision', 'created'}
            or value['action'] not in ('prepare', 'install')
            or not isinstance(value['id'], str) or not re.fullmatch(r'[0-9a-f]{32}', value['id'])
            or not isinstance(value['version'], str) or update_check.parse_version(value['version']) is None
            or value['version'].startswith('v')
            or not isinstance(value['plan'], str) or not re.fullmatch(r'(?:[0-9a-f]{32})?', value['plan'])
            or not isinstance(value['username'], str) or not 1 <= len(value['username']) <= 128 or not value['username'].isprintable()
            or not isinstance(value['accountRevision'], str) or not 1 <= len(value['accountRevision']) <= 256
            or type(value['created']) is not int or not -5 <= time.time() - value['created'] <= 120):
        raise ConfigError('Invalid console update request.')
    return value


def publish(request, phase, gid, **fields):
    tls.directory(control.RESULT_FOLDER, gid)
    tls.write(control.RESULT, json.dumps(dict(id=request['id'], action=request['action'], version=request['version'],
              phase=phase, created=request['created'], **fields)), 0o640, gid)


def installed_version(base):
    return (base / 'current/VERSION').read_text(encoding='ascii').strip()


def clear():
    PLAN.unlink(missing_ok=True)
    if STAGE.is_symlink():
        raise ConfigError('The update folder is not a protected directory.')
    if STAGE.exists():
        shutil.rmtree(STAGE)


def require_suitable(version, current, prerelease=False):
    """Decide this again with root rights, whatever the console asked for."""
    if not update_check.suits(current, version, prerelease):
        raise release_package.PackageError('The release is not newer than the installed version, or it is a test version '
                                           'and this installation is stable.')


def installer(source, base, *arguments, capture=False):
    command = ['/usr/bin/bash', str(source / 'install.sh'), '--upgrade', '--install-dir', str(base), *arguments]
    return subprocess.run(command, cwd=source, check=True, stdin=subprocess.DEVNULL, text=True,
                          stdout=subprocess.PIPE if capture else None, timeout=120 if capture else None)


def prepare(request, base, uid):
    clear()
    try:
        return verified_plan(request, base, uid)
    except BaseException:
        clear()
        raise


def source_settings(uid):
    """The source chosen in the console, or the one in .env. The signature decides what may be installed."""
    values = tls.deploy.env_values(tls.ENVIRONMENT)
    state = values.get('SESSION_STATE_FILE') or '/var/lib/proxypermit/session-state.json'
    return update_check.settings(console_settings.effective(values, console_settings.location(state), uid))


def verified_plan(request, base, uid):
    current = installed_version(base)
    require_suitable(request['version'], current)
    config = source_settings(uid)
    if not config['enabled']:
        raise ConfigError('The update check is turned off.')
    release = update_check.read_release(config['source'], current)
    sources = release['assets'] or {}
    if release['version'] != request['version'] or not sources:
        raise release_package.PackageError('The release source no longer offers this signed release.')
    require_suitable(release['version'], current, release['prerelease'])
    trusted = release_package.signers((base / 'current' / release_package.SIGNERS).read_text(encoding='utf-8'))
    signature = release_package.download(sources.get('signature', ''), release_package.MAX_SIGNATURE, current)
    archive = release_package.download(sources.get('archive', ''), release_package.MAX_ARCHIVE, current)
    fingerprint = release_package.verify_signature(archive, signature, trusted)
    files = release_package.contents(archive, request['version'])
    STAGE.mkdir(mode=0o700)
    source = STAGE / f"proxypermit-{request['version']}"
    release_package.unpack(files, source)
    review = json.loads(installer(source, base, '--plan', capture=True).stdout)
    plan = dict(id=request['id'], version=request['version'], current=current, username=request['username'],
                expires=int(time.time()) + control.PLAN_LIFETIME)
    tls.write(PLAN, json.dumps(plan))
    return dict(phase='prepared', current=current, signer=fingerprint, expires=plan['expires'],
                steps=[str(step)[:500] for step in review['steps'][:40]], notes=[str(note)[:1000] for note in review['notes'][:40]])


def install(request, base):
    plan = json.loads(tls.protected(PLAN, 4096, private=True))
    now = time.time()
    if (plan.get('id') != request['plan'] or plan.get('version') != request['version']
            or plan.get('username') != request['username'] or type(plan.get('expires')) is not int
            or not now < plan['expires'] <= now + control.PLAN_LIFETIME + 5 or plan.get('current') != installed_version(base)):
        raise ConfigError('The verified update expired or changed. Verify the release again.')
    source = STAGE / f"proxypermit-{request['version']}"
    tls.deploy.require_trusted_path(STAGE, directory=True)
    tls.deploy.require_trusted_path(source, directory=True)
    PLAN.unlink()  # One confirmation starts one installation.
    try:
        installer(source, base, '--apply', '--reviewed-action', 'upgrade')
    finally:
        clear()
    if installed_version(base) != request['version']:
        raise ConfigError('The installer finished without activating the new release.')
    return dict(phase='complete', previous=plan['current'])


def execute(request, base, uid):
    verify_actor(request, uid)
    cluster.require_independent_control('updating this node from the console')
    return prepare(request, base, uid) if request['action'] == 'prepare' else install(request, base)


def failure(error, action):
    """A fixed reason for the console; details stay in the private service log."""
    if isinstance(error, release_package.PackageError):
        return 'verification'
    if action == 'prepare' and isinstance(error, (OSError, update_check.SourceError)):
        return 'download'
    return 'installer' if isinstance(error, subprocess.SubprocessError) else 'refused'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install-dir', default='/opt/proxypermit')
    args = parser.parse_args(argv)
    request = None
    gid = 0
    try:
        tls.deploy.require_linux_root('Console update')
        import pwd  # pylint: disable=import-error
        base = Path(args.install_dir)
        release = (base / 'current').resolve()
        for path in (release, *release.parents, control.REQUEST.parent.parent, tls.ENVIRONMENT.parent):
            tls.deploy.require_trusted_path(path, directory=True)
        user = pwd.getpwnam('proxypermit')
        gid = user.pw_gid
        request = read_request(user.pw_uid)
        publish(request, 'running', gid)
        control.REQUEST.unlink()
        outcome = execute(request, base, user.pw_uid)
        publish(request, outcome.pop('phase'), gid, **outcome)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f'Console update stopped: {error}', flush=True)
        if request:
            publish(request, 'failed', gid, error=failure(error, request['action']))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
