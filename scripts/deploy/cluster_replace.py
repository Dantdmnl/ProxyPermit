"""Guided, root-only steps to permanently replace standby B of a protected Proxmox cluster.

Run every step on node A from its active release. Each step re-reads the live
cluster and refuses to continue until the previous step is proven. No step
starts, stops or fences a VM; Proxmox credentials are changed on the Proxmox
host with scripts/dev/proxmox_fencing.py --replace-b.

  status            Read-only: what is proven and which step comes next.
  recover-quorum    A is blocked by WaitForAll while the retired B is gone.
  retarget-fencing  Point A's fencing at the replacement VM after the
                    Proxmox helper moved A's token scope.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

from app.core import cluster_setup
from app.core.tinyproxy import atomic_write
from scripts.deploy import cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native, cluster_status, install

CREDENTIAL = Path('/etc/proxypermit/proxmox-fencing.json')
FENCE = '/usr/sbin/fence_proxypermit_pve'
HOST_MAP = "configuration/resources/primitive[@id='proxypermit-fence']/instance_attributes/nvpair[@name='pcmk_host_map']"
RECOVERY_TIMEOUT = 120
MIN_SCOPE_LIFETIME = 3600


class StepRefused(ValueError):
    """A precondition is not proven; the message tells the administrator what to do."""


def members_online(quorum_text):
    """Names in Corosync's current membership, from corosync-quorumtool -s."""
    names, listing = set(), False
    for line in quorum_text.splitlines():
        if line.strip().startswith('Nodeid'):
            listing = True
            continue
        if listing:
            fields = line.split()
            if len(fields) >= 3 and fields[0].isdigit() and fields[0] != '0':
                names.add(fields[-1] if fields[-1] != '(local)' else fields[-2])
    return names


def fence_status(credential, target):
    result = bootstrap.run(FENCE, '--action=status', '--ip=' + credential['host'], '--pve-node=' + credential['pveNode'],
                           '--plug=' + str(target), check=False, timeout=20)
    return {(0, 'Status: ON'): 'on', (2, 'Status: OFF'): 'off'}.get((result.returncode, result.stdout.strip()), 'unverified')


def audit(event, operation):
    native.audit(event, operation)


def survivor(operation):
    if operation is None:
        operation = cluster_setup.protected(native.STATE, private=True)['operation']
    plan, topology, folder, state = native.load(operation)
    if state['phase'] != 'active' or topology['node'] != 'a':
        raise StepRefused('Run standby replacement on node A of an active protected cluster.')
    return operation, plan, folder


def facts(plan):
    credential = cluster_setup.protected(CREDENTIAL, private=True)
    targets = cluster_setup.fence_targets(plan)
    quorum = bootstrap.run('/usr/sbin/corosync-quorumtool', '-s', check=False).stdout
    evidence = cluster_status.evidence()
    peer = plan['nodes'][1]['name']
    return dict(credential=credential, targets=targets, evidence=evidence, peer=peer,
                peerMember=peer in members_online(quorum), profileTarget=str(credential.get('target')))


def status(operation=None):
    operation, plan, _ = survivor(operation)
    seen = facts(plan)
    evidence = seen['evidence']
    report = dict(operation=operation, protection=evidence.get('state'), quorate=evidence.get('quorate') is True,
                  waitingForAll=evidence.get('waitingForAll') is True, peerMember=seen['peerMember'],
                  standbyTarget=seen['targets'][1], profileTarget=seen['profileTarget'],
                  enrolledStandbyTarget=plan['nodes'][1]['target'])
    if seen['profileTarget'] != seen['targets'][1]:
        report['next'] = 'review-fencing-profile'
    elif report['waitingForAll'] and not seen['peerMember']:
        report['next'] = 'recover-quorum'
    elif not report['quorate']:
        report['next'] = 'inspect-quorum'
    elif seen['peerMember']:
        report['next'] = 'complete' if evidence.get('state') == 'protected' else 'inspect-protection'
    else:
        report['next'] = 'replace-fencing-scope-then-retarget-fencing'
    return report


def recover_quorum(operation, retired):
    """Release WaitForAll on A only after the authenticated agent proves the retired B is off."""
    operation, plan, _ = survivor(operation)
    seen = facts(plan)
    evidence, credential, target = seen['evidence'], seen['credential'], seen['targets'][1]
    if evidence.get('waitingForAll') is not True or evidence.get('quorate'):
        raise StepRefused('Quorum is not blocked by WaitForAll. Nothing needs to be recovered.')
    if seen['peerMember']:
        raise StepRefused('Node B is a Corosync member. Let the cluster form quorum normally instead.')
    if retired != target:
        raise StepRefused(f'The standby VM recorded for this cluster is {target}. Check which VM you retired.')
    if seen['profileTarget'] != target:
        raise StepRefused('The local fencing profile does not target the recorded standby VM.')
    if evidence.get('witnessConnected') is not True:
        raise StepRefused('Reconnect the quorum witness first: A needs its vote to regain quorum.')
    power = fence_status(credential, target)
    if power != 'off':
        raise StepRefused(f'Proxmox did not confirm that VM {target} is powered off ({power}). '
                          'Power it off on the Proxmox host and keep it off.')
    audit('cluster_quorum_recovered', operation)
    # Runtime only: corosync.conf keeps wait_for_all for every later cold start.
    bootstrap.run('/usr/sbin/corosync-cmapctl', '-s', 'quorum.cancel_wait_for_all', 'u8', '1')
    deadline = time.monotonic() + RECOVERY_TIMEOUT
    while time.monotonic() < deadline:
        evidence = cluster_status.evidence()
        if evidence.get('state') == 'protected' and evidence.get('owners') == 1:
            return dict(operation=operation, quorate=True, protection='protected', retiredOff=target)
        time.sleep(2)
    raise StepRefused('Quorum was released, but A is not yet serving the VIP under protection. '
                      'Run status and inspect Pacemaker before any further step.')


def read_scope(path):
    scope = cluster_setup.protected(path, private=True)
    if (not isinstance(scope, dict) or set(scope) != {'version', 'tokenId', 'target', 'expires'}
            or scope['version'] != 1 or not isinstance(scope['tokenId'], str)
            or type(scope['target']) is not int or type(scope['expires']) is not int):
        raise StepRefused('Use the node-a-scope.json file written by the Proxmox helper, copied as a root-only file.')
    if scope['expires'] < time.time() + MIN_SCOPE_LIFETIME:
        raise StepRefused('The new fencing scope expires within an hour. Renew it on the Proxmox host first.')
    return scope


def host_map(plan, targets):
    return ';'.join(node['name'] + ':' + target for node, target in zip(plan['nodes'], targets))


def retarget_fencing(operation, scope_path):
    """Point A's profile, the member record and Pacemaker's host map at the replacement VM."""
    operation, plan, folder = survivor(operation)
    scope = read_scope(scope_path)
    seen = facts(plan)
    credential, targets = seen['credential'], seen['targets']
    new = str(scope['target'])
    if scope['tokenId'] != credential.get('tokenId'):
        raise StepRefused('The scope file belongs to a different fencing token than node A uses.')
    if new == targets[1] and seen['profileTarget'] == new:
        return dict(operation=operation, standbyTarget=new, changed=False)
    if seen['peerMember']:
        raise StepRefused('Node B is still a Corosync member. Retarget fencing only while the retired B is gone.')
    if seen['evidence'].get('quorate') is not True or seen['evidence'].get('owners') != 1:
        raise StepRefused('A must have quorum and serve the VIP first. Run recover-quorum if status suggests it.')
    previous = cluster_setup.protected(cluster_setup.MEMBERS, private=True) if cluster_setup.MEMBERS.exists() else None
    retired = [*(previous['retiredTargets'] if previous else []), targets[1]]
    members = cluster_setup.validate_members(plan, dict(version=1, planHash=cluster_setup.plan_hash(plan),
        standbyTarget=new, retiredTargets=retired, changed=int(time.time())))
    cib = cluster_maintenance.query()
    if not native.configuration_matches(cib, plan, credential['host'], credential['pveNode'], 'Started', targets):
        raise StepRefused('The live cluster configuration differs from the enrolled plan. Review it before replacing B.')
    backup = folder / 'fencing-profile-before-replacement.json'
    atomic_write(backup, json.dumps(credential), 0o600)
    atomic_write(CREDENTIAL, json.dumps({**credential, 'target': scope['target'], 'expires': scope['expires']}), 0o600)
    power = fence_status(credential, new)
    if power == 'unverified':
        atomic_write(CREDENTIAL, json.dumps(credential), 0o600)
        raise StepRefused(f'Proxmox did not accept node A\'s token for VM {new}. The previous profile was restored. '
                          'Run the Proxmox helper with --replace-b first.')
    atomic_write(cluster_setup.MEMBERS, json.dumps(members), 0o600)
    for _ in range(3):
        cib = cluster_maintenance.query()
        pair = cib.find(HOST_MAP)
        if pair is None or pair.get('value') not in (host_map(plan, targets), host_map(plan, [targets[0], new])):
            raise StepRefused('The fencing host map changed concurrently. Review the cluster configuration.')
        pair.set('value', host_map(plan, [targets[0], new]))
        if cluster_maintenance.replace(cib):
            break
    if not native.configuration_matches(cluster_maintenance.query(), plan, credential['host'], credential['pveNode'],
                                        'Started', [targets[0], new]):
        raise StepRefused('The new fencing host map was not confirmed. Run status before continuing.')
    audit('cluster_standby_fencing_retargeted', operation)
    return dict(operation=operation, retired=targets[1], standbyTarget=new, replacementPower=power, changed=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('status', 'recover-quorum', 'retarget-fencing'))
    parser.add_argument('--operation', help='Setup operation ID; read from the local checkpoint by default.')
    parser.add_argument('--retired-vm', help='recover-quorum: the VM ID of the standby you retired.')
    parser.add_argument('--scope', type=Path, help='retarget-fencing: root-only node-a-scope.json from the Proxmox helper.')
    args = parser.parse_args(argv)
    try:
        install.require_linux_root('Standby replacement')
        if args.step == 'status':
            print(json.dumps(status(args.operation), indent=2))
            return 0
        if args.step == 'recover-quorum' and not (args.retired_vm and re.fullmatch(r'[0-9]{3,9}', args.retired_vm)):
            parser.error('recover-quorum requires --retired-vm with the VM ID you retired.')
        if args.step == 'retarget-fencing' and args.scope is None:
            parser.error('retarget-fencing requires --scope.')
        with install.maintenance_lock():
            result = (recover_quorum(args.operation, args.retired_vm) if args.step == 'recover-quorum'
                      else retarget_fencing(args.operation, args.scope))
        print(json.dumps(result, indent=2))
        return 0
    except StepRefused as exc:
        print(f'Step refused: {exc}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('Standby replacement stopped. Nothing further was changed; run the status step and review the cluster.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
