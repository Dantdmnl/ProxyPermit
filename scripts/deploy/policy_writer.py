"""Root side of temporary rule management on node B; the web worker selects no command or node.

export   Runs with the cluster status timer and tells the console whether this node may
         change filter rules (app/core/policy_writer.py explains the rules).
claim    On node B: record B as the writer, after proof that A is powered off.
release  On node A: make A the writer again, after A has published the rules or an
         administrator chose to continue with those of A.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from app.core import cluster, cluster_lease, cluster_setup, policy_writer as control
from app.core.cluster_evidence import enabled, xml
from app.core.tinyproxy import ConfigError, atomic_write
from scripts.deploy import cluster_maintenance as maintenance, ha_resource, management_tls as tls
from scripts.deploy.management_tls_web import verify_actor

MARKER = '# Managed by ProxyPermit policy writer\n'
SUDOERS = Path('/etc/sudoers.d/proxypermit-policy-writer')
RULE = f'proxypermit ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block {control.UNIT}\n'
HANDBACK = 'proxypermit-policy-handback'
REQUEST_AGE = 120
ATTEMPTS = 5


class Refused(ConfigError):
    """A takeover condition is not met; the code is shown in the console."""


def assets(base):
    units = Path('/etc/systemd/system')
    return {
        units / control.UNIT: MARKER + (
            '[Unit]\nDescription=Change which ProxyPermit node manages the filter rules\nAfter=network.target pacemaker.service\n'
            '[Service]\nType=oneshot\nUser=root\nGroup=proxypermit\nUMask=0077\nLogNamespace=proxypermit\n'
            'RuntimeDirectory=proxypermit-policy-writer\nRuntimeDirectoryMode=0750\nRuntimeDirectoryPreserve=yes\n'
            f'WorkingDirectory={base}/current\nExecStart={base}/current/.venv/bin/python '
            f'-m scripts.deploy.policy_writer --job\nTimeoutStartSec={control.JOB_TIMEOUT}\n'),
        # Node A: the internal HA endpoint only stores an offer of node B. This job, which may
        # restart Tinyproxy, checks and publishes it. It always removes the offer.
        units / (HANDBACK + '.service'): MARKER + (
            '[Unit]\nDescription=Publish filter rules returned by the other ProxyPermit node\n'
            '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\nLogNamespace=proxypermit\n'
            f'EnvironmentFile=/etc/proxypermit/.env\nWorkingDirectory={base}/current\n'
            f'ExecStart={base}/current/.venv/bin/python -m app.runtime.policy_handback\nTimeoutStartSec=90\n'),
        units / (HANDBACK + '.path'): MARKER + (
            '[Unit]\nDescription=Watch for filter rules returned by the other ProxyPermit node\n'
            '[Path]\nPathExists=/var/lib/proxypermit/ha-handback-offer.json\n'
            '[Install]\nWantedBy=multi-user.target\n'),
        SUDOERS: RULE}


def enforced():
    """Only an activated protected cluster decides who may write; setup leaves A in charge."""
    if not cluster.reserved():
        return False
    try:
        checkpoint = cluster_setup.protected(cluster.SETUP_CHECKPOINT, private=True)
    except FileNotFoundError:
        return True
    return not isinstance(checkpoint, dict) or checkpoint.get('phase') == 'active'


def cluster_view(status, previous=None, now=None):
    """The writer, the fencing proof and what blocks a takeover, from live cluster state."""
    now = time.time() if now is None else now
    root = maintenance.query()
    name = maintenance.local_name()
    output = maintenance.command('crm_mon', '--one-shot', '--as-xml', '--fence-history=2')
    if output.returncode:
        raise ConfigError('The cluster state could not be read.')
    monitor = xml(output.stdout.decode('utf-8'))
    peer = next((node.get('uname') for node in cluster_lease.nodes(root) if node.get('uname') != name), None)
    nodes = {item.get('name'): item for item in monitor.findall('nodes/node')}
    if peer is None or name not in nodes or peer not in nodes:
        raise ConfigError('The cluster membership could not be read.')
    online = enabled(nodes[peer].get('online'))
    # Without an earlier observation, only fencing from now on is proof.
    last_online = now if online or not previous or not previous.get('lastOnline') else previous['lastOnline']
    quorate = status.get('quorate') is True
    joined = enabled(nodes[name].get('online')) and not enabled(nodes[name].get('pending'))
    recorded = control.marker(root)
    fenced = control.fenced_at(monitor, name, peer, last_online)
    obstacle = control.takeover_obstacle(status, holds_vip=ha_resource.owns_vip(ha_resource.profile()),
                                         fenced=fenced is not None, applied='0' * 64, recorded=recorded)
    if obstacle is None and cluster_lease.marker(root) is not None:
        obstacle = 'maintenance'
    view = dict(quorate=quorate, peerOnline=online, lastOnline=last_online, fencedAt=fenced, obstacle=obstacle,
                confirmed=bool(quorate and joined), owner=None)
    if recorded:
        view.update(owner='local' if recorded['owner'] == name else 'peer', token=recorded['token'],
                    base=recorded['base'], created=int(recorded['created']))
    return view


def previous_state():
    try:
        value = json.loads(tls.protected(control.STATE, 4096))
        return value if isinstance(value, dict) and value.get('version') == 1 else {}
    except (OSError, ValueError, RecursionError):
        return {}


def export(status, now=None):
    """Write what this node may do. Runs every five seconds, after the cluster status."""
    import grp  # pylint: disable=import-error
    now = time.time() if now is None else now
    if not cluster.reserved():
        control.STATE.unlink(missing_ok=True)
        return None
    previous = previous_state()
    required = enforced()
    blank = dict(confirmed=False, quorate=False, peerOnline=False, lastOnline=None, fencedAt=None,
                 obstacle='cluster-unconfirmed', owner=None)
    try:
        view = cluster_view(status, previous, now)
        if not view['confirmed'] and previous.get('confirmed'):
            # Without quorum this copy of the configuration may be old. The confirmed record stays
            # valid until a restart, which clears /run; a takeover needs a restart of this node.
            view.update({key: previous.get(key) for key in ('confirmed', 'owner', 'token', 'base', 'created')})
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        kept = {key: previous[key] for key in ('confirmed', 'owner', 'token', 'base', 'created', 'lastOnline') if key in previous}
        view = {**blank, **kept}
    value = dict(version=1, checked=int(now), enforced=required, **view)
    atomic_write(control.STATE, json.dumps(value), 0o640)
    os.chown(control.STATE, 0, grp.getgrnam('proxypermit').gr_gid)  # pylint: disable=no-member
    return value


def refresh():
    from scripts.deploy import cluster_status
    status = cluster_status.evidence()
    cluster_status.publish(status)
    return export(status)


def node_role():
    return tls.deploy.env_values(tls.ENVIRONMENT).get('PROXYPERMIT_HA_NODE')


def change(transition, reached):
    """Apply a transition with a version-checked replace and confirm it by reading it back."""
    for _ in range(ATTEMPTS):
        root = maintenance.query()
        transition(root)
        maintenance.replace(root)
        if reached(control.marker(maintenance.query())):
            return
        time.sleep(.5)
    raise ConfigError('The cluster kept changing; the policy writer was not changed.')


def claim(request):
    from scripts.deploy import cluster_status
    if node_role() != 'b' or not enforced():
        raise Refused('cluster-unconfirmed')

    def transition(root):
        # Prove every condition again for each attempt; a returning A changes the version.
        view = cluster_view(cluster_status.evidence(), previous_state())
        if view['obstacle']:
            raise Refused(view['obstacle'])
        control.claim(root, maintenance.local_name(), request['id'], request['base'], int(time.time()))

    change(transition, lambda current: current is not None and current['token'] == request['id'])


def release(request):
    if node_role() != 'a':
        raise Refused('cluster-unconfirmed')
    current = control.marker(maintenance.query())
    if current is None:
        return  # An earlier job already finished this.
    from scripts.deploy import cluster_status
    if not cluster_view(cluster_status.evidence())['confirmed']:
        raise Refused('cluster-unconfirmed')
    change(lambda root: control.release(root, request['token']), lambda current: current is None)


def read_request(uid):
    descriptor = os.open(control.REQUEST, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(descriptor, encoding='utf-8') as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_mode & 0o077
                or info.st_nlink != 1 or info.st_size > 4096 or not -5 <= time.time() - info.st_mtime <= REQUEST_AGE):
            raise ConfigError('Invalid policy writer request file.')
        value = json.load(source)
    claimed = {'id', 'action', 'base', 'username', 'accountRevision', 'created'}
    if (not isinstance(value, dict) or value.get('action') not in ('claim', 'release')
            or set(value) != (claimed if value['action'] == 'claim' else {'id', 'action', 'token', 'created'})
            or not isinstance(value['id'], str) or not re.fullmatch(r'[0-9a-f]{32}', value['id'])
            or type(value['created']) is not int or not -5 <= time.time() - value['created'] <= REQUEST_AGE):
        raise ConfigError('Invalid policy writer request.')
    if value['action'] == 'release':
        valid = isinstance(value['token'], str) and re.fullmatch(r'[0-9a-f]{32}', value['token'])
    else:
        valid = (isinstance(value['base'], str) and re.fullmatch(r'[0-9a-f]{64}', value['base'])
                 and all(isinstance(value[key], str) and 1 <= len(value[key]) <= limit and value[key].isprintable()
                         for key, limit in (('username', 128), ('accountRevision', 256))))
    if not valid:
        raise ConfigError('Invalid policy writer request.')
    return value


def publish(request, phase, gid, **fields):
    tls.directory(control.RESULT_FOLDER, gid)
    tls.write(control.RESULT, json.dumps(dict(id=request['id'], action=request['action'], phase=phase,
              created=request['created'], **fields)), 0o640, gid)


def job():
    import pwd  # pylint: disable=import-error
    request = None
    user = pwd.getpwnam('proxypermit')
    try:
        tls.deploy.require_trusted_path(control.REQUEST.parent.parent, directory=True)
        request = read_request(user.pw_uid)
        control.REQUEST.unlink()
        publish(request, 'running', user.pw_gid)
        if request['action'] == 'claim':
            # Only an administrator can start a takeover. Its end returns the default writer.
            verify_actor(request, user.pw_uid)
            claim(request)
        else:
            release(request)
        refresh()
        publish(request, 'complete', user.pw_gid)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f'The policy writer was not changed: {error}', flush=True)
        if request:
            code = str(error) if isinstance(error, Refused) else 'refused' if isinstance(error, ConfigError) else 'unconfirmed'
            publish(request, 'failed', user.pw_gid, error=code)
        return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--job', action='store_true', help='Perform the request queued by the console.')
    actions.add_argument('--status', action='store_true', help='Show who manages the filter rules, without changing anything.')
    args = parser.parse_args(argv)
    try:
        tls.deploy.require_linux_root('Policy writer')
        if args.job:
            return job()
        from scripts.deploy import cluster_status
        print(json.dumps(dict(node=node_role(), enforced=enforced(),
                              **cluster_view(cluster_status.evidence(), previous_state())), indent=2))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'Policy writer: {error}', flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
