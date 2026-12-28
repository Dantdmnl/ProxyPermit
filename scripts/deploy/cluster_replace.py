"""Guided, root-only steps to permanently replace standby B of a protected Proxmox cluster.

Run every step on node A from its active release. Each step re-reads the live
cluster and refuses to continue until the previous step is proven. No step
starts, stops or fences a VM; Proxmox credentials are changed on the Proxmox
host with scripts/dev/proxmox_fencing.py --replace-b.

  status            Read-only: what is proven and which step comes next.
  recover-quorum    A is blocked by WaitForAll while the retired B is gone.
  retarget-fencing  Point A's fencing at the replacement VM after the
                    Proxmox helper moved A's token scope.
  bundle            Write a root-only transfer bundle for the replacement B.
  prepare-key       Generate the next cluster key for the rotation.
  rotate-key        Switch A to the new key under maintenance mode, so the
                    retired B can never rejoin, and wait for B.
  finish            Leave maintenance mode and wait for full protection.

On the replacement B, installed from the same release and paired with A:

  join              Check B and install the cluster files from the bundle.
                    Corosync stays stopped: B has no cluster key yet.
  install-key       Install the new key and start Corosync; B waits for A.
  start-cluster     Start Pacemaker once both nodes and the witness agree.
"""
import argparse
import base64
import binascii
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import subprocess
import time

from app._version import __version__
from app.core import cluster, cluster_setup, cluster_topology, policy_writer
from app.core.files import sync_directory
from app.core.tinyproxy import atomic_write
from scripts.deploy import (cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native,
                            cluster_preflight as preflight, cluster_setup as setup_script, cluster_status, install)

CREDENTIAL = Path('/etc/proxypermit/proxmox-fencing.json')
FENCING_CA = Path('/etc/proxypermit/proxmox-fencing-ca.pem')
FENCE = '/usr/sbin/fence_proxypermit_pve'
HOST_MAP = "configuration/resources/primitive[@id='proxypermit-fence']/instance_attributes/nvpair[@name='pcmk_host_map']"
RECOVERY_TIMEOUT = 120
MIN_SCOPE_LIFETIME = 3600
KIND = 'proxypermit-standby-replacement'
BUNDLE_LIFETIME = 3600
BUNDLE_MAX = 512 * 1024
NSS_FILES = ('cert9.db', 'key4.db', 'pkcs11.txt', 'pwdfile.txt')
NSS_MAX = 128 * 1024
POLICY_AGE = 600
CLOCK_SKEW = 60
STACK = ('corosync.service', 'corosync-qdevice.service', 'pacemaker.service')
MAINTENANCE = "configuration/crm_config/cluster_property_set[@id='proxypermit-bootstrap-options']/nvpair[@name='maintenance-mode']"
NEXT_KEY = 'next-authkey'
PREVIOUS_KEY = 'previous-authkey'
JOIN_TIMEOUT = 120
PREPARE = 'cd /opt/proxypermit/current && sudo .venv/bin/python -m scripts.deploy.cluster_bootstrap --role node --apply'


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
    operation, plan, folder = survivor(operation)
    seen = facts(plan)
    evidence = seen['evidence']
    report = dict(operation=operation, protection=evidence.get('state'), quorate=evidence.get('quorate') is True,
                  waitingForAll=evidence.get('waitingForAll') is True, peerMember=seen['peerMember'],
                  standbyTarget=seen['targets'][1], profileTarget=seen['profileTarget'],
                  enrolledStandbyTarget=plan['nodes'][1]['target'])
    try:
        cib = cluster_maintenance.query()
    except ValueError:
        cib = None  # Pacemaker is stopped on A, for example while the key is rotated.
    duplicates = duplicate_properties(cib) if cib is not None else []
    if cib is None and (folder / NEXT_KEY).exists():
        report['next'] = 'install-key-on-b-then-rotate-key'
        return report
    if duplicates:
        # Pacemaker evidence ignores ambiguous properties, which reads as "degraded".
        report.update(duplicateProperties=duplicates, next='remove-duplicate-cluster-properties',
                      hint='Keep the proxypermit-bootstrap-options value and delete the other with: crm_attribute '
                           '--type crm_config --set-name cib-bootstrap-options --name NAME --delete')
        return report
    if seen['profileTarget'] != seen['targets'][1]:
        report['next'] = 'review-fencing-profile'
    elif report['waitingForAll'] and not seen['peerMember']:
        report['next'] = 'recover-quorum'
    elif not report['quorate']:
        report['next'] = 'inspect-quorum'
    elif seen['peerMember']:
        if evidence.get('state') == 'protected':
            report['next'] = 'complete'
        elif cib is not None and (cib.find(MAINTENANCE) is not None and cib.find(MAINTENANCE).get('value') == 'true'):
            report['next'] = 'start-cluster-on-b-then-finish'
        else:
            report['next'] = 'inspect-protection'
    elif (folder / NEXT_KEY).exists():
        report['next'] = 'install-key-on-b-then-rotate-key'
    else:
        # Before retargeting, the recorded standby is the retired VM and must be off;
        # afterwards it is the running replacement that still has to join.
        power = fence_status(seen['credential'], seen['targets'][1])
        report['standbyPower'] = power
        report['next'] = {'off': 'replace-fencing-scope-then-retarget-fencing',
                          'on': 'bundle-then-join-on-new-b'}.get(power, 'review-fencing-profile')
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


def environment():
    from dotenv import dotenv_values
    from scripts.deploy.management_tls import ENVIRONMENT, protected as text
    return dotenv_values(stream=io.StringIO(text(ENVIRONMENT)), interpolate=False)


def policy_state(values, name):
    """Read a local HA replication record without loading the web application."""
    path = Path(values.get('SESSION_STATE_FILE') or '/var/lib/proxypermit/session-state.json').with_name(f'ha-{name}.json')
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    return value if isinstance(value, dict) else None


def nss_file(path):
    """Bytes and mode of one root-owned qdevice NSS file."""
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        # The OS packages create the store as root:root 0660; nobody else may read or write it.
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_gid != 0 or info.st_nlink != 1
                or info.st_mode & 0o007 or info.st_size > NSS_MAX):
            raise ValueError('The qdevice certificate store must be controlled by root.')
        content = source.read(NSS_MAX + 1)
        if len(content) > NSS_MAX:
            raise ValueError('The qdevice certificate store is too large.')
        return content, stat.S_IMODE(info.st_mode)


def witness_hashes(name):
    ca = bootstrap.run('/usr/bin/certutil', '-L', '-d', 'sql:' + str(preflight.NSS), '-n', 'QNet CA', '-a').stdout
    ca_hash = hashlib.sha256(ssl.PEM_cert_to_DER_cert(ca)).hexdigest()
    return dict(caHash=ca_hash, certificateHash=preflight.certificate_material(name, ca_hash))


def bundle(operation, target):
    """On A: package the secret-free plan, member record and shared witness certificate for the new B."""
    operation, plan, folder = survivor(operation)
    seen = facts(plan)
    evidence = seen['evidence']
    if seen['targets'][1] != target or seen['profileTarget'] != target:
        raise StepRefused(f'Fencing on A does not target VM {target} yet. Run retarget-fencing first.')
    if seen['peerMember']:
        raise StepRefused('A node B is still a Corosync member. Bundle only for a replacement while the retired B is gone.')
    if evidence.get('quorate') is not True or evidence.get('owners') != 1:
        raise StepRefused('A must have quorum and serve the VIP first. Run status.')
    bootstrap.plan('node')  # Confirms working network time on A.
    from scripts.deploy.management_tls import protected as text
    if text(bootstrap.CONFIG) != cluster_topology.corosync_config(plan):
        raise StepRefused('The Corosync configuration on A differs from the enrolled plan. Review it first.')
    published = policy_state(environment(), 'published-policy')
    if not published or not isinstance(published.get('revision'), str):
        raise StepRefused('A has no published policy. Publish the policy on A first.')
    name = cluster_topology.name(plan)
    nss = {}
    for item in NSS_FILES:
        content, mode = nss_file(preflight.NSS / item)
        nss[item] = dict(mode=mode, data=base64.b64encode(content).decode('ascii'))
    now = int(time.time())
    value = dict(version=1, kind=KIND, operation=operation, planHash=cluster_setup.plan_hash(plan), cluster=name,
                 standbyTarget=target, release=__version__, policyRevision=published['revision'],
                 created=now, expires=now + BUNDLE_LIFETIME, plan=plan,
                 members=cluster_setup.protected(cluster_setup.MEMBERS, private=True),
                 witness=witness_hashes(name), nss=nss,
                 fencing=dict(host=seen['credential']['host'], pveNode=seen['credential']['pveNode'], ca=fencing_ca()))
    path = folder / f'replacement-{target}.json'
    atomic_write(path, json.dumps(value), 0o600)
    audit('cluster_standby_bundle_created', operation)
    return dict(operation=operation, bundle=str(path), standbyTarget=target, expires=value['expires'],
                next='Copy the bundle to the new B as a root-only file and run join there within an hour.')


def read_bundle(path):
    try:
        value = json.loads(native.private_bytes(path, BUNDLE_MAX))
        if (not isinstance(value, dict) or value.get('version') != 1 or value.get('kind') != KIND
                or set(value) != {'version', 'kind', 'operation', 'planHash', 'cluster', 'standbyTarget', 'release',
                                  'policyRevision', 'created', 'expires', 'plan', 'members', 'witness', 'nss', 'fencing'}):
            raise ValueError('Not a replacement bundle.')
        plan = cluster_setup.validate_plan(value['plan'])
        members = cluster_setup.validate_members(plan, value['members'])
        if (cluster_setup.plan_hash(plan) != value['planHash'] or cluster_topology.name(plan) != value['cluster']
                or members['standbyTarget'] != value['standbyTarget'] or plan['platform'] != 'proxmox'
                or not re.fullmatch(r'[0-9a-f]{32}', value['operation'])
                or any(type(value[key]) is not int for key in ('created', 'expires'))
                or not isinstance(value['release'], str) or not isinstance(value['policyRevision'], str)
                or set(value['witness']) != {'caHash', 'certificateHash'}
                or any(not re.fullmatch(r'[0-9a-f]{64}', str(item)) for item in value['witness'].values())
                or set(value['nss']) != set(NSS_FILES)
                or set(value['fencing']) != {'host', 'pveNode', 'ca'}
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}', str(value['fencing']['host']))
                or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,62}', str(value['fencing']['pveNode']))
                or not str(value['fencing']['ca']).startswith('-----BEGIN CERTIFICATE-----')
                or len(value['fencing']['ca']) > 16384):
            raise ValueError('Inconsistent replacement bundle.')
        nss = {}
        for item, entry in value['nss'].items():
            if set(entry) != {'mode', 'data'} or type(entry['mode']) is not int or entry['mode'] & ~0o770:
                raise ValueError('Invalid certificate store entry.')
            nss[item] = (base64.b64decode(entry['data'], validate=True), entry['mode'])
            if len(nss[item][0]) > NSS_MAX:
                raise ValueError('Certificate store entry is too large.')
    except (OSError, ValueError, KeyError, TypeError, AttributeError, binascii.Error) as exc:
        raise StepRefused('Use the replacement bundle from node A, copied unchanged as a root-only file (mode 0600).') from exc
    now = time.time()
    if value['created'] > now + CLOCK_SKEW:
        raise StepRefused('The bundle was created in the future: the clock on this node is behind node A. Fix network time first.')
    if value['expires'] < now:
        raise StepRefused('The bundle has expired, or the clock on this node is ahead. Create a new bundle on node A.')
    return value, plan, nss


def joined_state(operation, target):
    """The retained checkpoint of an earlier join with this bundle, or None if this node holds no cluster state."""
    if not cluster.reserved():
        return None
    try:
        state = cluster_setup.protected(native.STATE, private=True)
    except (OSError, ValueError):
        state = None
    if (isinstance(state, dict) and state.get('operation') == operation
            and (state.get('replacement') or {}).get('target') == target):
        return state
    raise StepRefused('This node already holds cluster configuration. Use a freshly installed VM as the replacement.')


def check_standby(value, plan, values):
    """Refuse until this node is the paired, prepared replacement B that can fence A."""
    if value['release'] != __version__:
        raise StepRefused(f"Install ProxyPermit {value['release']} on this node, the release that node A runs (this node runs {__version__}).")
    if values.get('PROXYPERMIT_MANAGED_HA') != 'true' or values.get('PROXYPERMIT_HA_NODE') != 'b':
        raise StepRefused('Run join on the replacement node B, installed with --mode ha --ha-node b.')
    try:
        cluster_setup.require_installed_pair(plan, values)
    except ValueError as exc:
        raise StepRefused('This node was installed with other HA addresses than the cluster plan.') from exc
    name = plan['nodes'][1]['name']
    if socket.gethostname().split('.')[0] != name:
        raise StepRefused(f'Set the hostname of this node to {name} first.')
    status = policy_state(values, 'replication-status') or {}
    if (status.get('state') != 'synchronized' or status.get('revision') != value['policyRevision']
            or type(status.get('checked')) is not int or not -CLOCK_SKEW <= time.time() - status['checked'] <= POLICY_AGE):
        raise StepRefused('Pair this node with A in Settings and wait until the policy is synchronized. '
                          'If A published a newer policy since the bundle was made, create a new bundle.')
    if 'Status: active' not in bootstrap.run('/usr/sbin/ufw', 'status').stdout:
        raise StepRefused('Enable UFW with working management access first.')
    for unit in STACK:
        if bootstrap.run('/usr/bin/systemctl', 'show', unit, '--property=ActiveState', '--value').stdout.strip() != 'inactive':
            raise StepRefused(f'{unit} is running on this node. A replacement B must join with its cluster services stopped.')


def check_fencing(plan):
    """B's own token must reach only A, through the agent, the pinned CA and the planned endpoint."""
    primary = plan['nodes'][0]['target']
    try:
        credential = cluster_setup.protected(CREDENTIAL, private=True)
    except FileNotFoundError as exc:
        raise StepRefused('Install the fencing profile of this node (node-b.json from the Proxmox helper) first.') from exc
    if not isinstance(credential, dict) or str(credential.get('target')) != primary:
        raise StepRefused(f'The fencing profile of this node must target node A (VM {primary}).')
    if type(credential.get('expires')) is not int or credential['expires'] < time.time() + MIN_SCOPE_LIFETIME:
        raise StepRefused('The fencing token of this node expires within an hour. Renew it on the Proxmox host.')
    try:
        install.require_trusted_path(Path(FENCE), directory=False)
    except (OSError, ValueError) as exc:
        raise StepRefused('Install the fencing agent first: sudo apt install fence-agents-common python3-pycurl (on Debian 12: fence-agents python3-pycurl), then '
                          'cd /opt/proxypermit/current && sudo .venv/bin/python -m scripts.deploy.proxmox_fence --apply.') from exc
    try:
        endpoints = {item[4][0] for item in socket.getaddrinfo(credential['host'], 8006, socket.AF_INET, socket.SOCK_STREAM)}
    except OSError:
        endpoints = set()
    if endpoints != {plan['fenceAddress']}:
        raise StepRefused(f"{credential['host']} must resolve to {plan['fenceAddress']} only. Add it to /etc/hosts.")
    power = fence_status(credential, primary)
    if power != 'on':
        raise StepRefused(f'The fencing agent of this node could not confirm that node A (VM {primary}) is on ({power}). '
                          'Check the package fence-agents-common, the token and the CA file.')
    return credential


def fencing_ca():
    """The public Proxmox CA that A's fencing agent trusts."""
    fd = os.open(FENCING_CA, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, encoding='ascii') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > 16384:
            raise ValueError('The Proxmox fencing CA must be controlled by root.')
        return source.read(16385)


def install_fencing(value, plan, token):
    """Build B's profile from the Proxmox helper's node-b.json and the endpoint A already uses."""
    present = CREDENTIAL.exists() or CREDENTIAL.is_symlink()
    if present and token is None:
        return
    if token is None:
        raise StepRefused('Pass --token with node-b.json from the Proxmox helper (replace-VMID/node-b.json), '
                          'copied as a root-only file.')
    try:
        issued = json.loads(native.private_bytes(token, 16384))
        if (not isinstance(issued, dict) or set(issued) != {'version', 'tokenId', 'token', 'target', 'expires'}
                or issued['version'] != 1 or type(issued['target']) is not int or type(issued['expires']) is not int
                or not re.fullmatch(r'[a-zA-Z0-9_.-]+@pve![a-zA-Z0-9_.-]+', str(issued['tokenId']))
                or not re.fullmatch(r'[a-fA-F0-9-]{36}', str(issued['token']))):
            raise ValueError('Not a node-b token file.')
    except (OSError, ValueError) as exc:
        raise StepRefused('Use node-b.json from the Proxmox helper, copied unchanged as a root-only file.') from exc
    primary = plan['nodes'][0]['target']
    if str(issued['target']) != primary:
        raise StepRefused(f'The token file is for VM {issued["target"]}, not for node A (VM {primary}).')
    fencing = value['fencing']
    profile = dict(version=1, host=fencing['host'], pveNode=fencing['pveNode'], target=issued['target'],
                   expires=issued['expires'], tokenId=issued['tokenId'], token=issued['token'])
    if present:
        # Repeating join with the same token is fine; a different profile needs review.
        if cluster_setup.protected(CREDENTIAL, private=True) != profile:
            raise StepRefused('This node already has a different fencing profile. Review and remove it, '
                              'or leave out --token to keep it.')
        return
    write_once(FENCING_CA, fencing['ca'], 0o644, 'A different Proxmox fencing CA is installed. Review it first.')
    atomic_write(CREDENTIAL, json.dumps(profile), 0o600)


def write_nss(nss):
    for directory in (preflight.NSS.parent.parent, preflight.NSS.parent, preflight.NSS):
        directory.mkdir(mode=0o700, exist_ok=True)
        install.require_trusted_path(directory, directory=True)
    for item, (content, mode) in nss.items():
        path = preflight.NSS / item
        if path.exists() or path.is_symlink():
            if nss_file(path)[0] != content:
                raise StepRefused('This node already has a different qdevice certificate store. Use a freshly installed VM.')
            continue
        native.write_key(path, content)
        path.chmod(mode)
    sync_directory(preflight.NSS)


def write_once(path, text, mode, message):
    if path.exists() or path.is_symlink():
        from scripts.deploy.management_tls import protected as read
        if read(path) != text:
            raise StepRefused(message)
        return
    atomic_write(path, text, mode)


def join(path, token=None):
    """On the replacement B: verify every prerequisite, then install the cluster files without starting Corosync."""
    value, plan, nss = read_bundle(path)
    operation, target, stamp = value['operation'], value['standbyTarget'], value['planHash']
    values = environment()
    state = joined_state(operation, target)
    if state is not None and state.get('phase') == 'transport':
        return dict(operation=operation, standbyTarget=target, phase='transport', changed=False,
                    next='Rotate the cluster key from node A.')
    check_standby(value, plan, values)
    if native.KEY.exists() or native.KEY.is_symlink():
        raise StepRefused('This node already has a Corosync key. Use a freshly installed VM as the replacement.')
    if cluster_setup.PLAN.exists() or cluster_setup.PLAN.is_symlink():
        if cluster_setup.protected(cluster_setup.PLAN, private=True) != plan:
            raise StepRefused('This node has a different cluster plan. Use a freshly installed VM as the replacement.')
    else:
        if setup_script.check_host(plan, 'node') != 'b':
            raise StepRefused('Run join on the replacement node B.')
        install.require_trusted_path(cluster_setup.PLAN.parent, directory=True)
        atomic_write(cluster_setup.PLAN, json.dumps(plan), 0o600)
        os.chown(cluster_setup.PLAN, 0, 0)  # pylint: disable=no-member
        sync_directory(cluster_setup.PLAN.parent)
    try:
        native.require_prepared(stamp)
    except (OSError, ValueError) as exc:  # A fresh node has no preparation record yet.
        raise StepRefused(f'Prepare the cluster packages with network time working: {PREPARE}. '
                          'Then run join again with the same bundle.') from exc
    install_fencing(value, plan, token)
    plan, topology, stamp, folder = native.context(operation)
    native.open_fencing(plan, topology)
    check_fencing(plan)
    local = dict(version=1, interface=topology['interface'], vip=topology['vip'], address=topology['vip'].split('/')[0])
    if native.ha_resource.owns_vip(local):
        raise StepRefused('This node holds the VIP. Let A serve the VIP before the replacement joins.')
    preflight.operation_directory(folder)
    write_nss(nss)
    if witness_hashes(value['cluster']) != value['witness']:
        raise StepRefused('The installed witness certificate does not match the bundle.')
    if state is None:
        state = dict(version=1, operation=operation, planHash=stamp, phase='reserving', name=plan['nodes'][1]['name'],
                     hostHash=hashlib.sha256(json.dumps(topology, sort_keys=True).encode()).hexdigest(), vipPresent=False,
                     replacement=dict(target=target, bundleCreated=value['created']),
                     keepalivedEnabled=bootstrap.run('/usr/bin/systemctl', 'is-enabled', 'keepalived.service',
                                                     check=False).stdout.strip())
        native.save(state)
        audit('cluster_standby_joining', operation)
    profile = dict(version=1, interface=topology['interface'], vip=topology['vip'])
    write_once(cluster.PROFILE, json.dumps(profile), 0o600, 'The Keepalived reservation profile differs. Review it.')
    if cluster.SERVICE_RESERVATION.exists() or cluster.SERVICE_RESERVATION.is_symlink():
        write_once(cluster.SERVICE_RESERVATION, native.RESERVATION, 0o644, 'The Keepalived reservation differs. Review it.')
    else:
        native.logging_policy.write_asset(cluster.SERVICE_RESERVATION, native.RESERVATION)
    bootstrap.run('/usr/bin/systemctl', 'daemon-reload')
    bootstrap.run('/usr/bin/systemctl', 'disable', 'keepalived.service')
    bootstrap.run('/usr/bin/systemctl', 'stop', 'keepalived.service', timeout=25)
    native.verify_reservation(local)
    state['phase'] = 'reserved'
    native.save(state)
    before = state.setdefault('beforeRules', native.rules_before(plan, topology))
    native.save(state)
    install.apply_ha_firewall(cluster_topology.firewall_rules(plan, 'b', topology['interface']))
    current = install.ufw_added_rules()
    if set(before) - current:
        raise StepRefused('Existing firewall rules changed while joining. Review UFW.')
    state['ownedRules'] = sorted(current - set(before))
    native.save(state)
    configuration = cluster_topology.corosync_config(plan)
    if bootstrap.CONFIG.exists() or bootstrap.CONFIG.is_symlink():
        from scripts.deploy.management_tls import protected as read
        existing = read(bootstrap.CONFIG)
        if existing != configuration:
            conffiles = bootstrap.run('/usr/bin/dpkg-query', '-W', '-f=${Conffiles}', 'corosync').stdout
            default = next((row.split()[1] for row in conffiles.splitlines()
                            if row.split() and row.split()[0] == str(bootstrap.CONFIG)), None)
            if hashlib.md5(existing.encode(), usedforsecurity=False).hexdigest() != default:
                raise StepRefused('The Corosync configuration on this node was changed. Use a freshly installed VM.')
            atomic_write(folder / 'before-corosync.conf', existing, 0o600)
    atomic_write(bootstrap.CONFIG, configuration, 0o640)
    native.install_assets()
    write_once(cluster_setup.MEMBERS, json.dumps(value['members']), 0o600,
               'This node has a different member record. Use a freshly installed VM.')
    state.update(phase='transport', configHash=native.digest(bootstrap.CONFIG))
    native.save(state)
    audit('cluster_standby_joined', operation)
    return dict(operation=operation, standbyTarget=target, phase='transport', changed=True,
                next='Rotate the cluster key from node A. Corosync stays stopped on this node until then.')


def duplicate_properties(cib):
    names = [pair.get('name') for pair in cib.iterfind('configuration/crm_config/cluster_property_set/nvpair')]
    return sorted({name for name in names if names.count(name) > 1})


def maintenance_enabled():
    pair = cluster_maintenance.query().find(MAINTENANCE)
    return pair is not None and pair.get('value') == 'true'


def change_cluster(enabled, standby=None):
    """Set maintenance mode in ProxyPermit's own property set and optionally clear a node's standby flag."""
    for _ in range(3):
        cib = cluster_maintenance.query()
        if duplicate_properties(cib):
            raise StepRefused('The cluster has duplicate properties. Run status and remove them first.')
        pair = cib.find(MAINTENANCE)
        if pair is None:
            raise StepRefused('The ProxyPermit cluster properties are missing. Review the cluster configuration.')
        pair.set('value', 'true' if enabled else 'false')
        for node in cib.iterfind('configuration/nodes/node'):
            if standby is not None and node.get('uname') == standby:
                for attributes in node.findall('instance_attributes'):
                    for item in attributes.findall('nvpair'):
                        if item.get('name') == 'standby':
                            attributes.remove(item)
        if cluster_maintenance.replace(cib):
            break
    if maintenance_enabled() != enabled:
        raise StepRefused('Maintenance mode was not confirmed. Run status before continuing.')


def quorum_with_peer(peer):
    """Both nodes and the certificate-authenticated witness form quorum."""
    quorum = bootstrap.run('/usr/sbin/corosync-quorumtool', '-s', check=False).stdout
    device = bootstrap.run('/usr/sbin/corosync-qdevice-tool', '-s', '-v', check=False).stdout
    return (peer in members_online(quorum) and re.search(r'^Quorate:\s+Yes\s*$', quorum, re.M) is not None
            and re.search(r'^State:\s+Connected\s*$', device, re.M) is not None
            and re.search(r'^TLS active:\s+Yes \(client certificate sent\)\s*$', device, re.M) is not None)


def pacemaker_online():
    monitor = cluster_maintenance.xml(bootstrap.run('/usr/sbin/crm_mon', '--one-shot', '--as-xml', check=False).stdout or '<crm_mon/>')
    return {node.get('name') for node in monitor.iterfind('nodes/node') if node.get('online') == 'true'}


def key_hash(value):
    return hashlib.sha256(value).hexdigest()


def prepare_key(operation):
    """On A: generate the next Corosync key once the replacement has been bundled."""
    operation, plan, folder = survivor(operation)
    seen = facts(plan)
    if seen['peerMember']:
        raise StepRefused('Node B is a Corosync member. Rotate the key only to replace a retired B.')
    if not (cluster_setup.MEMBERS.exists() and seen['profileTarget'] == seen['targets'][1]
            and (folder / f"replacement-{seen['targets'][1]}.json").exists()):
        raise StepRefused('Run retarget-fencing and bundle for the replacement first.')
    path = folder / NEXT_KEY
    if not (path.exists() or path.is_symlink()):
        native.write_key(path, os.urandom(1024))
    key = native.private_bytes(path, 1024)
    if len(key) != 1024:
        raise StepRefused('The prepared key is damaged. Remove it and run prepare-key again.')
    return dict(operation=operation, key=str(path), keySha256=key_hash(key),
                next='Copy the key file to the new B as a root-only file and run install-key there.')


def replacement_state():
    """The local checkpoint of a joined replacement B."""
    state = cluster_setup.protected(native.STATE, private=True)
    plan, topology, folder, state = native.load(state['operation'])
    if topology['node'] != 'b' or not state.get('replacement'):
        raise StepRefused('Run this step on the replacement B after join.')
    return plan, folder, state


def install_key(path):
    """On B: install the key from A and start Corosync. B cannot reach quorum until A rotates."""
    plan, _, state = replacement_state()
    try:
        key = native.private_bytes(path, 1024)
    except (OSError, ValueError) as exc:
        raise StepRefused('Use the key file from prepare-key on A, copied unchanged as a root-only file.') from exc
    if len(key) != 1024:
        raise StepRefused('Use the key file from prepare-key on A, copied unchanged as a root-only file.')
    if state['phase'] == 'running' and state.get('keyHash') == key_hash(key) == native.digest(native.KEY):
        return dict(keySha256=key_hash(key), changed=False,
                    next=f'On node A run: rotate-key --peer-key-sha256 {key_hash(key)}')
    if state['phase'] != 'transport' or state.get('configHash') != native.digest(bootstrap.CONFIG):
        raise StepRefused('Run join with the bundle from A first.')
    if native.KEY.exists() or native.KEY.is_symlink():
        raise StepRefused('This node already has a different Corosync key. Review it before continuing.')
    check_fencing(plan)
    native.write_key(native.KEY, key)
    state['keyHash'] = native.digest(native.KEY)
    native.save(state)
    native.start(state['operation'])  # Checks time and the reservation, tests and starts Corosync and the qdevice.
    audit('cluster_standby_key_installed', state['operation'])
    return dict(keySha256=key_hash(key), changed=True,
                next=f'On node A run: rotate-key --peer-key-sha256 {key_hash(key)}')


def rotate_key(operation, peer_hash):
    """On A: switch to the new key under maintenance mode and wait until B and the witness form quorum."""
    operation, plan, folder = survivor(operation)
    _, _, _, state = native.load(operation)
    try:
        key = native.private_bytes(folder / NEXT_KEY, 1024)
    except FileNotFoundError as exc:
        raise StepRefused('Run prepare-key first.') from exc
    if peer_hash != key_hash(key):
        raise StepRefused('B reported a different key. Run install-key on B with the key from prepare-key.')
    peer = plan['nodes'][1]['name']
    if native.digest(native.KEY) != key_hash(key):
        seen = facts(plan)
        evidence = seen['evidence']
        if seen['peerMember']:
            raise StepRefused('A node B is a Corosync member with the current key. Retire it before rotating.')
        if evidence.get('quorate') is not True or evidence.get('owners') != 1:
            raise StepRefused('A must have quorum and serve the VIP first. Run status.')
        credential = seen['credential']
        cib = cluster_maintenance.query()
        if policy_writer.marker(cib) is not None:
            raise StepRefused('Node B is still recorded as the manager of the filter rules. On the Overview page of A, '
                              'choose to continue with the rules of this node, then run rotate-key again.')
        if (native.cluster_lease.marker(cib) is not None
                or not native.configuration_matches(cib, plan, credential['host'], credential['pveNode'], 'Started', seen['targets'])):
            raise StepRefused('The live cluster configuration differs or is reserved. Review it before rotating.')
        bootstrap.plan('node')
        audit('cluster_standby_key_rotation_started', operation)
        change_cluster(True)  # The VIP keeps running while Pacemaker stops.
        bootstrap.run('/usr/bin/systemctl', 'stop', 'pacemaker.service', timeout=180)
        bootstrap.run('/usr/bin/systemctl', 'stop', 'corosync-qdevice.service', 'corosync.service', timeout=60)
        native.write_key(folder / PREVIOUS_KEY, native.private_bytes(native.KEY, 1024))
        native.write_key(native.KEY, key)
        bootstrap.run('/usr/sbin/corosync', '-t')
        state['keyHash'] = native.digest(native.KEY)
        native.save(state)
        bootstrap.run('/usr/bin/systemctl', 'start', 'corosync.service')
        bootstrap.run('/usr/bin/systemctl', 'start', 'corosync-qdevice.service')
    deadline = time.monotonic() + JOIN_TIMEOUT
    while not quorum_with_peer(peer):
        if time.monotonic() > deadline:
            raise StepRefused('B has not joined with the new key. The VIP stays on A under maintenance mode. '
                              'Check install-key on B, then run rotate-key again to keep waiting.')
        time.sleep(2)
    bootstrap.run('/usr/bin/systemctl', 'start', 'pacemaker.service')
    return dict(operation=operation, quorate=True, peer=peer, next='On B run start-cluster, then run finish on A.')


def start_cluster():
    """On B: start Pacemaker after both nodes and the witness agree, then keep the stack enabled at boot."""
    plan, _, state = replacement_state()
    operation = state['operation']
    if state['phase'] == 'active':
        return dict(operation=operation, phase='active', changed=False, next='On node A run finish.')
    if state['phase'] != 'running' or state.get('keyHash') != native.digest(native.KEY):
        raise StepRefused('Run install-key on this node first.')
    primary = plan['nodes'][0]['name']
    if not quorum_with_peer(primary):
        raise StepRefused('Node A has not joined with the new key. Run rotate-key on A first.')
    native.pacemaker(operation)
    deadline = time.monotonic() + JOIN_TIMEOUT
    while pacemaker_online() != {node['name'] for node in plan['nodes']}:
        if time.monotonic() > deadline:
            raise StepRefused('Pacemaker did not see both nodes online. Run start-cluster again or inspect crm_mon.')
        time.sleep(2)
    bootstrap.run('/usr/bin/systemctl', 'enable', 'corosync.service', 'corosync-qdevice.service', 'pacemaker.service')
    state.update(phase='active', vipPresent=False)
    native.save(state)
    audit('cluster_standby_started', operation)
    return dict(operation=operation, phase='active', changed=True, next='On node A run finish.')


def finish(operation):
    """On A: clear the replaced node's standby flag, leave maintenance mode and wait for protection."""
    operation, plan, folder = survivor(operation)
    seen = facts(plan)
    if not seen['peerMember'] or pacemaker_online() != {node['name'] for node in plan['nodes']}:
        raise StepRefused('Both nodes must be online in Pacemaker. Run start-cluster on B first.')
    credential = seen['credential']
    change_cluster(False, standby=plan['nodes'][1]['name'])
    if not native.configuration_matches(cluster_maintenance.query(), plan, credential['host'], credential['pveNode'],
                                        'Started', seen['targets']):
        raise StepRefused('The cluster configuration differs from the plan after maintenance. Review it.')
    deadline = time.monotonic() + JOIN_TIMEOUT
    while True:
        evidence = cluster_status.evidence()
        if evidence.get('state') == 'protected' and evidence.get('owners') == 1:
            break
        if time.monotonic() > deadline:
            raise StepRefused('Maintenance mode is off, but protection is not confirmed yet. Run status.')
        time.sleep(2)
    for name in (NEXT_KEY, PREVIOUS_KEY):
        (folder / name).unlink(missing_ok=True)
    audit('cluster_standby_replaced', operation)
    return dict(operation=operation, protection='protected', standbyTarget=seen['targets'][1],
                next='Destroy the retired VM when you no longer need it.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('status', 'recover-quorum', 'retarget-fencing', 'bundle', 'join', 'prepare-key',
                                         'install-key', 'rotate-key', 'start-cluster', 'finish'))
    parser.add_argument('--operation', help='Setup operation ID; read from the local checkpoint by default.')
    parser.add_argument('--retired-vm', help='recover-quorum: the VM ID of the standby you retired.')
    parser.add_argument('--scope', type=Path, help='retarget-fencing: root-only node-a-scope.json from the Proxmox helper.')
    parser.add_argument('--target', help='bundle: the VM ID of the replacement B.')
    parser.add_argument('--bundle', type=Path, help='join: root-only bundle file created on node A.')
    parser.add_argument('--token', type=Path, help="join: root-only node-b.json from the Proxmox helper, if B has no fencing profile yet.")
    parser.add_argument('--key', type=Path, help='install-key: root-only key file from prepare-key on node A.')
    parser.add_argument('--peer-key-sha256', help='rotate-key: the keySha256 value install-key printed on B.')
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
        if args.step == 'bundle' and not (args.target and re.fullmatch(r'[0-9]{3,9}', args.target)):
            parser.error('bundle requires --target with the VM ID of the replacement B.')
        if args.step == 'join' and args.bundle is None:
            parser.error('join requires --bundle.')
        if args.step == 'install-key' and args.key is None:
            parser.error('install-key requires --key.')
        if args.step == 'rotate-key' and not (args.peer_key_sha256 and re.fullmatch(r'[0-9a-f]{64}', args.peer_key_sha256)):
            parser.error('rotate-key requires --peer-key-sha256 with the value install-key printed on B.')
        steps = {'recover-quorum': lambda: recover_quorum(args.operation, args.retired_vm),
                 'retarget-fencing': lambda: retarget_fencing(args.operation, args.scope),
                 'bundle': lambda: bundle(args.operation, args.target),
                 'join': lambda: join(args.bundle, args.token),
                 'prepare-key': lambda: prepare_key(args.operation),
                 'install-key': lambda: install_key(args.key),
                 'rotate-key': lambda: rotate_key(args.operation, args.peer_key_sha256),
                 'start-cluster': start_cluster,
                 'finish': lambda: finish(args.operation)}
        with install.maintenance_lock():
            result = steps[args.step]()
        print(json.dumps(result, indent=2))
        return 0
    except StepRefused as exc:
        print(f'Step refused: {exc}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('Standby replacement stopped. Nothing further was changed; run the status step and review the cluster.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
