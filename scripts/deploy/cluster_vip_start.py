"""Shorter VIP start for clusters where Pacemaker decides which node runs Keepalived.

Keepalived waits three advertisement intervals for another master before it
serves the VIP. An unprotected pair needs that wait: both nodes run Keepalived
and choose the owner with it. On a protected cluster, Pacemaker starts
Keepalived only after quorum and confirmed fencing, so no other master can
answer. A second configuration with VRRP version 3 and a short interval is used
there. keepalived.conf stays unchanged, so earlier releases, migration checks
and retirement keep recognizing it.
"""
from pathlib import Path

from app.core.tinyproxy import atomic_write
from scripts.deploy import logging_policy

SOURCE_CONFIG = Path('/etc/keepalived/keepalived.conf')
CONFIG = Path('/etc/keepalived/proxypermit-protected.conf')
DROP_IN = Path('/etc/systemd/system/keepalived.service.d/proxypermit-protected-start.conf')
INTERVAL = '0.2'
MARKER = '# Managed by ProxyPermit protected VIP start\n'
UNIT = (MARKER + '[Service]\nExecStart=\n'
        f'ExecStart=/usr/sbin/keepalived --dont-fork -f {CONFIG} $DAEMON_ARGS\n')


def protected_text(standard):
    """Derive the protected configuration from the exact generated one."""
    result = MARKER + standard
    for old, new in (('    state BACKUP\n', '    state BACKUP\n    version 3\n'),
                     ('    advert_int 1\n', f'    advert_int {INTERVAL}\n')):
        if result.count(old) != 1:
            raise ValueError('The Keepalived configuration does not have the generated form.')
        result = result.replace(old, new)
    return result


def review(standard):
    """Return the files to write; refuse files that someone else made or changed."""
    files = {CONFIG: protected_text(standard), DROP_IN: UNIT}
    for path, content in files.items():
        if path.is_symlink() or (path.exists() and path.read_text(encoding='utf-8') != content):
            raise ValueError(f'An existing protected VIP start file differs; preserve it for review: {path}')
    return files


def write(files, check):
    """Publish and test the configuration before the unit can refer to it."""
    atomic_write(CONFIG, files[CONFIG], 0o640)
    check('/usr/sbin/keepalived', '--config-test', '-f', str(CONFIG))
    logging_policy.write_asset(DROP_IN, files[DROP_IN])


def upgrade(transaction, standard, check):
    """Add the shorter start during protected maintenance, while this node has no VIP.

    An administrator's own Keepalived configuration or start files stay as they are.
    """
    if (SOURCE_CONFIG.is_symlink() or not SOURCE_CONFIG.is_file()
            or SOURCE_CONFIG.read_text(encoding='utf-8') != standard):
        return False
    try:
        files = review(standard)
    except ValueError:
        return False
    if all(path.exists() for path in files):
        return False
    for path in files:
        transaction.track(path)
    write(files, check)
    return True
