"""Give a protected node that runs alone its quorum back after it briefly lost the witness.

Corosync applies wait_for_all again as soon as quorum is lost. A node running
alone that loses the witness for a few seconds therefore stays blocked, without
a VIP, until the other node returns. With VIP_SURVIVOR_RECOVERY=true in
/etc/proxypermit/.env, a timer on that node releases the wait when:

- this node had quorum earlier in the same Corosync run, so a cold start still
  waits for both nodes;
- the other node is not a Corosync member and the witness is connected;
- no cluster maintenance is in progress;
- this node's own fencing agent confirms through Proxmox that the other VM is off.

A returning node starts a new Corosync run and cannot use this itself.
"""
import json
from pathlib import Path
import subprocess
import time

from app.core import cluster, cluster_lease, cluster_setup
from app.core.cluster_evidence import enabled, waiting_for_all
from app.core.tinyproxy import atomic_write
from scripts.deploy import cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native, cluster_status, install
from scripts.deploy.cluster_replace import CREDENTIAL, MAINTENANCE, StepRefused, fence_status, members_online
from scripts.deploy.cluster_vip import env_values

STATE = Path('/run/proxypermit-survivor.json')  # Runtime only: a restarted node must see its peer first.
ATTEMPTS = 3
CONFIRM = 20


def is_enabled(values):
    return str(values.get('VIP_SURVIVOR_RECOVERY') or 'false').strip().lower() == 'true'


def corosync_run():
    """Identify the current Corosync run by its monotonic start time, or None."""
    result = bootstrap.run('/usr/bin/systemctl', 'show', 'corosync.service', '--property=ActiveEnterTimestampMonotonic',
                           '--property=ActiveState', check=False)
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    started = fields.get('ActiveEnterTimestampMonotonic', '')
    if result.returncode or fields.get('ActiveState') != 'active' or not started.isdigit() or started == '0':
        return None
    return started


def read_state():
    try:
        value = cluster_setup.protected(STATE, private=True)
    except (OSError, ValueError, RecursionError):
        return {}  # Without proof of earlier quorum nothing is released.
    return value if isinstance(value, dict) else {}


def write_state(value):
    if value != read_state():
        atomic_write(STATE, json.dumps(value), 0o600)


def quorum():
    """(quorate, blocked by wait_for_all, member names) as Corosync reports them now."""
    text = bootstrap.run('/usr/sbin/corosync-quorumtool', '-s', check=False).stdout
    cmap = bootstrap.run('/usr/sbin/corosync-cmapctl', 'runtime.votequorum.wait_for_all_status', check=False).stdout
    quorate = any(line.split() == ['Quorate:', 'Yes'] for line in text.splitlines())
    return quorate, waiting_for_all(text, cmap), members_online(text)


def in_maintenance():
    cib = cluster_maintenance.query()
    mode = cib.find(MAINTENANCE)
    return cluster_lease.marker(cib) is not None or (mode is not None and enabled(mode.get('value')))


def auto(values):
    """One timer tick: remember quorum, or release wait_for_all when every condition is proven."""
    if not is_enabled(values) or not cluster.reserved():
        return dict(action='none')
    run = corosync_run()
    if run is None:
        return dict(action='none')
    quorate, waiting, members = quorum()
    if quorate:
        write_state(dict(run=run, attempts=0))
        return dict(action='none')
    state = read_state()
    if not waiting or state.get('run') != run:
        return dict(action='none')
    attempts = state.get('attempts')
    if type(attempts) is not int or attempts >= ATTEMPTS:
        return dict(action='exhausted')
    operation = cluster_setup.protected(native.STATE, private=True)['operation']
    plan, topology, _, setup = native.load(operation)
    if setup['phase'] != 'active':
        return dict(action='none')
    index = 1 if topology['node'] == 'a' else 0
    peer, target = plan['nodes'][index]['name'], str(cluster_setup.fence_targets(plan)[index])
    credential = cluster_setup.protected(CREDENTIAL, private=True)
    if (peer in members or str(credential.get('target')) != target or in_maintenance()
            or cluster_status.evidence().get('witnessConnected') is not True):
        return dict(action='waiting')
    if fence_status(credential, target) != 'off':
        return dict(action='waiting')
    _, waiting, members = quorum()  # The checks above take seconds; the peer may have joined meanwhile.
    if not waiting or peer in members or corosync_run() != run:
        return dict(action='waiting')
    write_state(dict(run=run, attempts=attempts + 1))
    native.audit('cluster_quorum_auto_recovery_requested', operation)
    # Runtime only: corosync.conf keeps wait_for_all for every later cold start.
    bootstrap.run('/usr/sbin/corosync-cmapctl', '-s', 'quorum.cancel_wait_for_all', 'u8', '1')
    deadline = time.monotonic() + CONFIRM
    while time.monotonic() < deadline:
        if quorum()[0]:
            native.audit('cluster_quorum_auto_recovered', operation)
            return dict(action='recovered', peerOff=target)
        time.sleep(1)
    raise StepRefused('Quorum was released, but Corosync did not confirm it.')


def main():
    try:
        values = env_values()
        if not is_enabled(values):
            return 0
        install.require_linux_root('Quorum recovery')
        try:
            with install.maintenance_lock():
                result = auto(values)
        except TimeoutError:
            return 0  # Maintenance in progress; try again on the next tick.
        if result['action'] == 'recovered':
            print(json.dumps(result), flush=True)
        return 0
    except StepRefused as exc:
        print(f'Quorum recovery stopped: {exc}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('Quorum recovery stopped. Run the cluster_replace status step and review the cluster.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
