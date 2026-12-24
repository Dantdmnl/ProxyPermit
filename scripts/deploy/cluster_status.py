"""Export redacted root cluster evidence; never grant the web user haclient access."""
import json
import os
from pathlib import Path
import stat
import subprocess
import time

from app.core import cluster, cluster_setup
from app.core.cluster_evidence import summarize, waiting_for_all
from app.core.files import sync_directory
from app.core.tinyproxy import atomic_write
from scripts.deploy import ha_resource

MARKER = '# Managed by ProxyPermit cluster status\n'
FENCING_PROFILE = Path('/etc/proxypermit/proxmox-fencing.json')
# Warn this long before the local fencing credential stops working.
CREDENTIAL_WARNING = 7 * 86400
NEEDRESTART = Path('/etc/needrestart/conf.d')


def command(*args, accepted=(0,)):
    result = subprocess.run(args, capture_output=True, text=True, timeout=3,
                            env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'})
    if result.returncode not in accepted:
        result.check_returncode()
    return result.stdout


def native_credential_status(now=None):
    """Report only local expiry, using the same private file the agent reads."""
    try:
        profile = cluster_setup.protected(FENCING_PROFILE, private=True)
        if isinstance(profile, dict) and type(profile.get('version')) is int and profile['version'] == 1:
            expires = profile.get('expires')
            if type(expires) is int and expires > 0:
                now = time.time() if now is None else now
                if expires <= now:
                    return 'expired'
                return 'expiring' if expires - now <= CREDENTIAL_WARNING else 'current'
    except (OSError, ValueError, RecursionError):
        pass
    return 'unknown'


def evidence():
    if not cluster.reserved():
        return dict(state='not-configured', owners=0, quorate=False, witnessConnected=False,
                    fencingConfigured=False, fencingReady=False, policySafe=False)
    stage = 'local-resource'
    quorum = cmap = ''
    try:
        profile = ha_resource.profile()
        ha_resource.validate_service()
        local_vip = ha_resource.owns_vip(profile)
        stage = 'corosync'
        quorum = command('corosync-quorumtool', '-s', accepted=(0, 2))
        cmap = command('corosync-cmapctl', 'totem.crypto_cipher', 'totem.crypto_hash',
                       'runtime.votequorum.wait_for_all_status')
        stage = 'pacemaker'
        cib = command('cibadmin', '--query')
        monitor = command('crm_mon', '--one-shot', '--as-xml')
        name = command('crm_node', '--name').strip()
        stage = 'witness'
        device = command('corosync-qdevice-tool', '-s', '-v')
        stage = 'status-data'
        return summarize(cib, monitor, device, cmap, local_vip, name, quorum_text=quorum,
                         native_credential=native_credential_status())
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(state='unknown', owners=0, quorate=False, witnessConnected=False,
                    fencingConfigured=False, fencingReady=False, policySafe=False,
                    evidenceUnavailable=stage, waitingForAll=waiting_for_all(quorum, cmap))


def publish(value):
    import grp  # pylint: disable=import-error
    folder = cluster.STATUS.parent
    folder.mkdir(mode=0o750, parents=False, exist_ok=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError('The cluster status directory must be protected by root.')
    os.chown(folder, 0, grp.getgrnam('proxypermit').gr_gid)  # pylint: disable=no-member
    os.chmod(folder, 0o750)
    if cluster.STATUS.exists() or cluster.STATUS.is_symlink():
        info = cluster.STATUS.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_nlink != 1:
            raise ValueError('The cluster status file must be protected by root.')
    previous = None
    try:
        previous = json.loads(cluster.STATUS.read_text()).get('state')
    except (OSError, ValueError, AttributeError):
        pass
    exported = dict(version=1, checked=int(time.time()), **value)
    try:
        checkpoint = cluster_setup.protected(cluster.SETUP_CHECKPOINT, private=True)
        if (isinstance(checkpoint, dict) and type(checkpoint.get('version')) is int
                and checkpoint['version'] == 1 and checkpoint.get('phase') in cluster.MIGRATION_PHASES):
            exported['migrationPhase'] = checkpoint['phase']
            exported.update(cluster.migration_reference(checkpoint.get('operation'), checkpoint.get('planHash')))
    except (OSError, ValueError, RecursionError):
        pass
    atomic_write(cluster.STATUS, json.dumps(exported), 0o640)
    os.chown(cluster.STATUS, 0, grp.getgrnam('proxypermit').gr_gid)  # pylint: disable=no-member
    with cluster.STATUS.open('rb') as source:
        os.fsync(source.fileno())
    sync_directory(folder)
    if value['state'] != previous:
        print('Cluster protection status changed: ' + value['state'], flush=True)


VIP_RELEASE = 'proxypermit-vip-release.service'
# systemd also reports a crash that it recovers from; only then may the VIP stay. After releasing it,
# start Pacemaker again: while only Corosync runs here, the other node waits and serves no VIP either.
RELEASE_VIP = (
    'up=0; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do sleep 1; '
    'case $$(systemctl is-active pacemaker.service) in '
    'active) up=$$((up+1)); [ $$up -lt 3 ] || exit 0;; '
    'inactive|failed) break;; *) up=0;; esac; done; '
    'echo "Pacemaker stopped after a failure. Stopping Keepalived, because the cluster no longer controls the VIP." >&2; '
    'systemctl stop keepalived.service || exit 1; '
    'systemctl is-enabled --quiet pacemaker.service || exit 0; '
    'sleep 30; exec systemctl --no-block start pacemaker.service')


# These timers run on every node. Without HA there is nothing to check, so systemd skips the service.
PROTECTED = ''.join(f'ConditionPathExists=|{path.as_posix()}\n' for path in cluster.RESERVATIONS)
MANAGED = PROTECTED + f'ConditionPathExists=|{cluster.MANAGED_HA.as_posix()}\n'
# systemd reports every start and finish. Several runs a minute would fill the system journal;
# messages of the service itself, warnings and failures stay.
QUIET = 'SyslogLevel=notice\nLogLevelMax=notice\n'


def assets(release):
    result = {
        Path('/etc/systemd/system/proxypermit-cluster-status.service'): (
            '[Unit]\nDescription=Export private ProxyPermit cluster status\nAfter=network.target\n'
            f'{MANAGED}[Service]\nType=oneshot\nUser=root\nGroup=proxypermit\nLogNamespace=proxypermit\n{QUIET}'
            f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m scripts.deploy.cluster_status\n'
            'RuntimeDirectory=proxypermit-cluster\nRuntimeDirectoryMode=0750\nRuntimeDirectoryPreserve=yes\n'
            'UMask=0027\nNoNewPrivileges=yes\nProtectHome=yes\nPrivateTmp=yes\nProtectSystem=strict\n'
            'ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\n'
            'RestrictAddressFamilies=AF_UNIX AF_NETLINK AF_INET AF_INET6\n'
            'ReadWritePaths=/run/proxypermit-cluster\nTimeoutStartSec=20\n'),
        Path('/etc/systemd/system/proxypermit-cluster-status.timer'): (
            '[Unit]\nDescription=Refresh ProxyPermit cluster evidence\n[Timer]\n'
            'OnBootSec=5s\nOnUnitActiveSec=5s\nAccuracySec=1s\n'
            '[Install]\nWantedBy=timers.target\n'),
        # Exits at once unless VIP_AUTO_RETURN=true on node A of a protected cluster.
        Path('/etc/systemd/system/proxypermit-vip-return.service'): (
            '[Unit]\nDescription=Return the ProxyPermit VIP to node A when enabled\nAfter=network.target pacemaker.service\n'
            f'{PROTECTED}[Service]\nType=oneshot\nUser=root\nLogNamespace=proxypermit\n{QUIET}'
            f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m scripts.deploy.cluster_vip auto\n'
            'UMask=0077\nProtectHome=yes\nPrivateTmp=yes\nTimeoutStartSec=180\n'),
        Path('/etc/systemd/system/proxypermit-vip-return.timer'): (
            '[Unit]\nDescription=Check whether the ProxyPermit VIP can return to node A\n[Timer]\n'
            'OnBootSec=2min\nOnUnitActiveSec=1min\nAccuracySec=5s\n'
            '[Install]\nWantedBy=timers.target\n'),
        # Exits at once unless VIP_SURVIVOR_RECOVERY=true on a node of a protected cluster.
        Path('/etc/systemd/system/proxypermit-survivor.service'): (
            '[Unit]\nDescription=Recover ProxyPermit quorum on a node running alone when enabled\n'
            'After=network.target corosync.service\n'
            f'{PROTECTED}[Service]\nType=oneshot\nUser=root\nLogNamespace=proxypermit\n{QUIET}'
            f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m scripts.deploy.cluster_survivor\n'
            'UMask=0077\nProtectHome=yes\nPrivateTmp=yes\nTimeoutStartSec=90\n'),
        Path('/etc/systemd/system/proxypermit-survivor.timer'): (
            '[Unit]\nDescription=Check whether a ProxyPermit node running alone lost its quorum\n[Timer]\n'
            'OnBootSec=1min\nOnUnitActiveSec=15s\nAccuracySec=1s\n'
            '[Install]\nWantedBy=timers.target\n'),
        # Pacemaker stays down after a fatal error (exit status 100) and leaves Keepalived running.
        # A planned stop, such as during key rotation, keeps the VIP.
        Path('/etc/systemd/system/pacemaker.service.d/proxypermit-vip-release.conf'): (
            f'[Unit]\nOnFailure={VIP_RELEASE}\n'
            '[Service]\nExecStopPost=-/bin/sh -c \'[ "$$EXIT_STATUS" != 100 ] || '
            f'exec /usr/bin/systemctl --no-block start {VIP_RELEASE}\'\n'),
        Path('/etc/systemd/system') / VIP_RELEASE: (
            '[Unit]\nDescription=Release the ProxyPermit VIP after Pacemaker failed\n'
            f'ConditionPathExists={cluster.SERVICE_RESERVATION.as_posix()}\n'
            '[Service]\nType=oneshot\nUser=root\nLogNamespace=proxypermit\n'
            f"ExecStart=/bin/sh -c '{RELEASE_VIP}'\nTimeoutStartSec=120\n")}
    if NEEDRESTART.is_dir():
        # An automatic restart releases the virtual IP, and a protected node may then be
        # unable to take it over; restart these services only during planned maintenance.
        result[NEEDRESTART / 'proxypermit-cluster.conf'] = (
            '# Keep automatic package updates from restarting cluster and VRRP services.\n'
            '$nrconf{override_rc}->{qr(^(?:pacemaker|corosync|corosync-qdevice|keepalived)\\.service$)} = 0;\n')
    return {path: MARKER + content for path, content in result.items()}


def main():
    if os.name != 'posix' or os.geteuid() != 0:  # pylint: disable=no-member
        return 1
    try:
        from scripts.deploy import policy_writer
        status = evidence()
        publish(status)
        policy_writer.export(status)
        if not cluster.reserved():
            from dotenv import dotenv_values
            from scripts.deploy.cluster_setup import refresh
            refresh(cluster.STATUS.parent, dotenv_values('/etc/proxypermit/.env', interpolate=False))
        return 0
    except (OSError, ValueError):
        print('Cluster status could not be exported. Review root-owned status storage.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
