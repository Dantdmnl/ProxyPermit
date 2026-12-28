"""Set up protected HA step by step; run the same command on A, B and the witness.

Every run does the next safe step on this host and says what to do after it. The
hosts exchange text blocks that the administrator pastes, so no host needs SSH
access to another one. The block with the cluster keys is encrypted for node B.
This is a root command on purpose: no web request can start any of these steps.
"""
import argparse
import base64
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import zlib

from app.core import cluster, cluster_setup, cluster_topology
from app.core.proxy_health import probe_settings
from app.core.tinyproxy import atomic_write
from scripts.deploy import (cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native, cluster_preflight as preflight,
                            cluster_setup as planning, cluster_status, cluster_witness, ha_resource, install)

STATE = bootstrap.FOLDER / 'guide.json'
ENVIRONMENT = Path('/etc/proxypermit/.env')
FENCE_CA = Path('/etc/proxypermit/proxmox-fencing-ca.pem')
SIGNED = Path('/etc/corosync/qnetd/nssdb')
COMMAND = 'cluster_guide'
MAX_BLOCK = 32768
OFF_WAIT, ON_WAIT, PEER_WAIT = 90, preflight.OFF_AGE, 900
REQUEST, REPLY, JOIN, KEYS, RESERVED = 'WITNESS REQUEST', 'WITNESS REPLY', 'NODE B', 'CLUSTER KEYS', 'NODE RESERVED'


def say(text=''):
    print(text, flush=True)


# Text blocks

def block(kind, value):
    data = zlib.compress(json.dumps(value, sort_keys=True).encode('utf-8'))
    text = base64.b64encode(hashlib.sha256(data).digest()[:8] + data).decode('ascii')
    lines = [text[start:start + 76] for start in range(0, len(text), 76)]
    return '\n'.join([f'-----BEGIN PROXYPERMIT {kind}-----', *lines, f'-----END PROXYPERMIT {kind}-----'])


def read_block(kind, source=None):
    """Read one pasted block; skip anything around it, such as a prompt that was copied too."""
    source, lines, found = source or sys.stdin, [], None
    say(f'Paste the block "{kind}", from its BEGIN line up to and including its END line:')
    size = 0
    for line in source:
        size += len(line)
        if size > MAX_BLOCK:
            raise ValueError('The pasted text is too long.')
        line = line.strip()
        begin = re.fullmatch(r'-----BEGIN PROXYPERMIT ([A-Z ]+)-----', line)
        if begin:
            found, lines = begin[1], []
        elif line.startswith('-----END PROXYPERMIT') and found:
            break
        elif found:
            lines.append(line)
    else:
        raise ValueError('No complete block was pasted.')
    if found != kind:
        raise ValueError(f'This is the block "{found}". This step needs "{kind}".')
    try:
        raw = base64.b64decode(''.join(lines), validate=True)
        data = raw[8:]
        if hashlib.sha256(data).digest()[:8] != raw[:8]:
            raise ValueError
        unpack = zlib.decompressobj()
        value = json.loads(unpack.decompress(data, MAX_BLOCK))
        if unpack.unconsumed_tail or not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, zlib.error, RecursionError):
        raise ValueError('The pasted block is incomplete or changed. Copy it again.') from None


def binary(value, maximum):
    try:
        data = base64.b64decode(value, validate=True)
    except (TypeError, ValueError):
        raise ValueError('The pasted block has invalid contents.') from None
    if not 0 < len(data) <= maximum:
        raise ValueError('The pasted block has invalid contents.')
    return data


def text(data):
    return base64.b64encode(data).decode('ascii')


def confirm(question, word):
    say(question)
    if input(f'Type {word} to continue: ').strip() != word:
        raise ValueError('Stopped. Nothing was changed in this step.')


def wait(message, check, limit, pause=5):
    """Poll until check() gives a result; an error counts as not ready yet."""
    say(message)
    deadline = time.monotonic() + limit
    while True:
        try:
            value = check()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            value = None
        if value:
            return value
        if time.monotonic() >= deadline:
            raise ValueError('This took too long. Look at the other hosts, and then run this command again: it continues here.')
        time.sleep(pause)


def locked(action, *args, **options):
    with install.maintenance_lock():
        return action(*args, **options)


def clock_synchronized():
    result = bootstrap.run('/usr/bin/timedatectl', 'show', '--property=NTP', '--property=NTPSynchronized').stdout.split()
    if 'NTP=yes' not in result:
        raise ValueError('Time synchronization is off on this server. Turn it on with: sudo timedatectl set-ntp true')
    return 'NTPSynchronized=yes' in result


def require_clock():
    """After a restart, such as in the fencing test, the clock needs a moment."""
    if not clock_synchronized():
        wait('Waiting until the clock of this server is synchronized. This can take a few minutes after a restart.', clock_synchronized, 600)


# Keys that only node B can read

def shared_cipher(private, public, salt):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    secret = private.exchange(X25519PublicKey.from_public_bytes(public))
    return ChaCha20Poly1305(HKDF(hashes.SHA256(), 32, salt, b'proxypermit cluster keys').derive(secret))


def seal(value, recipient, bound):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    private = X25519PrivateKey.generate()
    public, nonce = private.public_key().public_bytes_raw(), secrets.token_bytes(12)
    sealed = shared_cipher(private, recipient, public + recipient).encrypt(nonce, json.dumps(value).encode('utf-8'), bound.encode())
    return dict(sender=text(public), nonce=text(nonce), sealed=text(sealed))


def unseal(value, private_bytes, bound):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    private = X25519PrivateKey.from_private_bytes(private_bytes)
    sender = binary(value.get('sender'), 32)
    try:
        return json.loads(shared_cipher(private, sender, sender + private.public_key().public_bytes_raw()).decrypt(
            binary(value.get('nonce'), 12), binary(value.get('sealed'), 16384), bound.encode()))
    except InvalidTag:
        raise ValueError('These keys were made for another run of this command on B. Paste the newest block of B on A.') from None


# Retained progress

def load_state(stamp):
    """Progress of this setup; the keys in it stay in a folder that only root can read."""
    if not (STATE.exists() or STATE.is_symlink()):
        return dict(version=1, planHash=stamp)
    value = cluster_setup.protected(STATE, private=True)
    if not isinstance(value, dict) or value.get('version') != 1 or value.get('planHash') != stamp:
        raise ValueError(f'{STATE} belongs to another cluster plan. Review it before you move it away.')
    return value


def save_state(value):
    atomic_write(STATE, json.dumps(value), 0o600)


def same_plan(value, stamp):
    if value.get('planHash') != stamp:
        raise ValueError('That host has a different cluster plan. Compare the plan fingerprints in the console.')


def enrolled(plan, stamp, state):
    """True after this node has the certificate of the witness and the cluster key."""
    if not state.get('operation'):
        return False
    folder = bootstrap.FOLDER / state['operation']
    if not (folder / 'qdevice-ready.json').exists() or not (folder / 'authkey').exists():
        return False
    native.prepared_transport(plan, stamp, folder, required=True)
    return True


def existing_operation(stamp):
    """Continue an operation that was prepared with the separate commands."""
    try:
        value = cluster_setup.protected(bootstrap.FOLDER / 'preflight-current.json', private=True)
    except FileNotFoundError:
        return None
    if not isinstance(value, dict) or value.get('planHash') != stamp or not re.fullmatch(r'[0-9a-f]{32}', str(value.get('operation'))):
        raise ValueError('An earlier preparation belongs to another plan. Review it first.')
    return value['operation']


# Certificates

def new_request(folder, name):
    """Make the private key of the cluster on A, and a request that the witness signs."""
    key, request = folder / 'witness-client.key', folder / 'witness-client.crq'
    if not key.exists():
        bootstrap.run('/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:3072', '-out', str(key))
        key.chmod(0o600)
    native.private_bytes(key)
    bootstrap.run('/usr/bin/openssl', 'req', '-new', '-key', str(key), '-subj', '/CN=' + name, '-outform', 'DER', '-out', str(request))
    return request.read_bytes()


def fingerprint(der):
    return hashlib.sha256(der).hexdigest()


def readable(value):
    return ':'.join(value[start:start + 2] for start in range(0, len(value), 2)).upper()


def stored(nickname):
    """One certificate from the store of corosync-qdevice, or None."""
    if not (preflight.NSS / 'cert9.db').exists():
        return None
    result = bootstrap.run('/usr/bin/certutil', '-L', '-d', 'sql:' + str(preflight.NSS), '-n', nickname, '-a', check=False)
    return ssl.PEM_cert_to_DER_cert(result.stdout) if result.returncode == 0 else None


def import_certificate(folder, name, ca, certificate, key):
    """Put the CA, the certificate and its key in the store of corosync-qdevice, and check them."""
    existing = stored('QNet CA'), stored('Cluster Cert')
    if existing[0] not in (None, ca) or existing[1] not in (None, certificate) or ((preflight.NSS / 'cert9.db').exists() and existing[0] is None):
        raise ValueError(f'{preflight.NSS} already has other certificates. Find out which cluster uses them; this command does not replace them.')
    if existing[1] is None:
        with tempfile.TemporaryDirectory(prefix='enroll-', dir=folder) as temporary:
            paths = {item: Path(temporary) / item for item in ('ca.pem', 'client.pem', 'client.key', 'client.p12')}
            paths['client.key'].touch(0o600)
            paths['client.key'].write_bytes(key)
            paths['ca.pem'].write_text(ssl.DER_cert_to_PEM_cert(ca), encoding='ascii')
            paths['client.pem'].write_text(ssl.DER_cert_to_PEM_cert(certificate), encoding='ascii')
            try:
                bootstrap.run('/usr/bin/openssl', 'verify', '-trusted', str(paths['ca.pem']), '-purpose', 'sslclient', str(paths['client.pem']))
                bootstrap.run('/usr/bin/openssl', 'pkcs12', '-export', '-name', 'Cluster Cert', '-inkey', str(paths['client.key']),
                              '-in', str(paths['client.pem']), '-passout', 'pass:', '-out', str(paths['client.p12']))
            except ValueError:
                raise ValueError('The certificate, its key and the CA of the witness do not belong together. '
                                 'Make sure that all blocks are from the same setup.') from None
            tool = '/usr/sbin/corosync-qdevice-net-certutil'
            if existing[0] is None:
                bootstrap.run(tool, '-i', '-c', str(paths['ca.pem']))
            # Some versions report an error although the import worked; the check below decides.
            bootstrap.run(tool, '-m', '-c', str(paths['client.p12']), check=False)
    if preflight.certificate_material(name, fingerprint(ca)) != fingerprint(certificate):
        raise ValueError('The certificate was not stored as expected.')


# Witness

def requested_by(output, name):
    """OpenSSL 3.5 also reports the check of the signature on stdout, before the subject."""
    return [line.strip() for line in output.splitlines() if line.startswith('subject=')] == ['subject=CN=' + name]


def witness():
    say('This host becomes the witness of a protected HA pair. It gets the package corosync-qnetd and two firewall rules.')
    request = read_block(REQUEST)
    plan = cluster_setup.validate_plan(request.get('plan'))
    stamp, name = cluster_setup.plan_hash(plan), cluster_topology.name(plan)
    nodes = ' and '.join(f"{node['name']} ({node['address']})" for node in plan['nodes'])
    confirm(f'Witness {plan["witness"]} for {nodes}. Plan fingerprint {stamp[:16]}.', 'yes')
    if not cluster_setup.PLAN.parent.exists():
        cluster_setup.PLAN.parent.mkdir(mode=0o755)
    require_clock()
    planning.stage_plan(plan, 'witness')
    say('Installing the package. This can take a few minutes.')
    bootstrap.prepare('witness')
    cluster_witness.configure()
    with tempfile.TemporaryDirectory(prefix='sign-', dir=bootstrap.FOLDER) as temporary:
        path = Path(temporary) / 'node.crq'
        path.write_bytes(binary(request.get('request'), 8192))
        subject = bootstrap.run('/usr/bin/openssl', 'req', '-inform', 'DER', '-in', str(path), '-verify', '-noout',
                                '-subject', '-nameopt', 'RFC2253').stdout
        if not requested_by(subject, name):
            raise ValueError('The certificate request belongs to another cluster.')
        bootstrap.run('/usr/bin/corosync-qnetd-certutil', '-s', '-c', str(path), '-n', name)
    certificate = (SIGNED / f'cluster-{name}.crt').read_bytes()
    ca = ssl.PEM_cert_to_DER_cert(bootstrap.run('/usr/bin/openssl', 'x509', '-in', str(cluster_witness.CA)).stdout)
    say(f'\nThe witness is ready. Fingerprint of its CA: {readable(fingerprint(ca))}')
    say(f'Run this command on {plan["nodes"][0]["name"]} again and paste this block:\n')
    say(block(REPLY, dict(planHash=stamp, ca=text(ca), certificate=text(certificate))))


# Nodes: certificates and keys

def enroll_a(plan, stamp, state, peer):
    name = cluster_topology.name(plan)
    if not state.get('operation'):
        state['operation'] = existing_operation(stamp) or secrets.token_hex(16)
        save_state(state)
    operation = state['operation']
    locked(preflight.perform, 'workspace', operation)
    folder = bootstrap.FOLDER / operation
    if not state.get('requested'):
        request = new_request(folder, name)
        state['requested'] = True
        save_state(state)
        show_request(plan, request, peer)
        return False
    say('Do you have the block of the witness? Press Enter. To see the request for the witness again, type show.')
    if input('> ').strip().lower() == 'show':
        show_request(plan, (folder / 'witness-client.crq').read_bytes(), peer)
        return False
    reply = read_block(REPLY)
    same_plan(reply, stamp)
    ca, certificate = binary(reply.get('ca'), 8192), binary(reply.get('certificate'), 8192)
    say(f'Fingerprint of the CA of the witness: {readable(fingerprint(ca))}')
    join = read_block(JOIN)
    same_plan(join, stamp)
    key = native.private_bytes(folder / 'witness-client.key')
    import_certificate(folder, name, ca, certificate, key)
    locked(preflight.perform, 'witness', operation, fingerprint(ca))
    locked(preflight.perform, 'key', operation)
    say('\nThis node has its certificate.')
    show_keys(stamp, operation, join, peer)
    return True


def show_keys(stamp, operation, join, peer):
    """The certificate, its key and the cluster key, encrypted for the node that made the JOIN block."""
    folder = bootstrap.FOLDER / operation
    keys = dict(ca=text(stored('QNet CA')), certificate=text(stored('Cluster Cert')),
                key=text(native.private_bytes(folder / 'witness-client.key')), authkey=text(native.private_bytes(folder / 'authkey', 1024)))
    say(f'Run this command on {peer["name"]} again and paste this block. Only that node can read it:\n')
    say(block(KEYS, dict(planHash=stamp, operation=operation, **seal(keys, binary(join.get('key'), 32), stamp + operation))))
    say('\nTo see this block again later, add --keys to the command on this node.')


def show_request(plan, request, peer):
    say(f'\n1. On the witness ({plan["witness"]}), extract the ProxyPermit release and run in that folder:')
    say(f'     sudo python3 -m scripts.deploy.{COMMAND}')
    say('   Paste this block there:\n')
    say(block(REQUEST, dict(plan=plan, request=text(request))))
    say(f'\n2. Run this command on {peer["name"]} too.')
    say('3. Both hosts show a block. Run this command here again and paste them.')


def enroll_b(plan, stamp, state, peer):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    if not state.get('private'):
        state['private'] = text(X25519PrivateKey.generate().private_bytes_raw())
        save_state(state)
        show_join(stamp, state, peer)
        return False
    say(f'Do you have the block "{KEYS}" of {peer["name"]}? Press Enter. To see the block of this node again, type show.')
    if input('> ').strip().lower() == 'show':
        show_join(stamp, state, peer)
        return False
    value = read_block(KEYS)
    same_plan(value, stamp)
    operation = value.get('operation')
    if not isinstance(operation, str) or not re.fullmatch(r'[0-9a-f]{32}', operation):
        raise ValueError('The pasted block has invalid contents.')
    keys = unseal(value, binary(state['private'], 32), stamp + operation)
    ca, certificate = binary(keys.get('ca'), 8192), binary(keys.get('certificate'), 8192)
    locked(preflight.perform, 'workspace', operation)
    folder = bootstrap.FOLDER / operation
    import_certificate(folder, cluster_topology.name(plan), ca, certificate, binary(keys.get('key'), 8192))
    authkey = binary(keys.get('authkey'), 1024)
    if not (folder / 'authkey').exists():
        native.write_key(folder / 'authkey', authkey)
    elif native.private_bytes(folder / 'authkey', 1024) != authkey:
        raise ValueError('This node already has another cluster key for this setup. Review it first.')
    locked(preflight.perform, 'witness', operation, fingerprint(ca))
    locked(preflight.perform, 'key', operation)
    state['operation'] = operation
    save_state(state)
    return True


def show_join(stamp, state, peer):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    public = X25519PrivateKey.from_private_bytes(binary(state['private'], 32)).public_key().public_bytes_raw()
    say(f'\nPaste this block on {peer["name"]}, together with the block of the witness:\n')
    say(block(JOIN, dict(planHash=stamp, key=text(public))))


# Nodes: fencing

def fence(credential, action, timeout=20):
    return bootstrap.run(preflight.FENCE, '--action=' + action, '--ip=' + credential['host'], '--pve-node=' + credential['pveNode'],
                         '--plug=' + str(credential['target']), check=False, timeout=timeout)


def power(credential):
    return fence(credential, 'status').stdout.strip().removeprefix('Status: ')


def ask(question, pattern, hint, hidden=False):
    value = (getpass.getpass if hidden else input)(question + ': ').strip()
    if not re.fullmatch(pattern, value):
        raise ValueError(hint)
    return value


def read_pem(source=None):
    lines = []
    for line in source or sys.stdin:
        line = line.strip()
        if line or lines:
            lines.append(line)
        if line == '-----END CERTIFICATE-----':
            break
        if len(lines) > 100:
            break
    value = '\n'.join(lines) + '\n'
    try:
        ssl.PEM_cert_to_DER_cert(value)
    except ValueError:
        raise ValueError('Paste one certificate, from its BEGIN line up to and including its END line.') from None
    return value


def configure_fencing(peer):
    """Ask for the token once and keep it only when it can read the power state of the other node."""
    from scripts.deploy import proxmox_fence
    proxmox_fence.require_library()  # Before the questions, so that nobody has to answer them twice.
    say(f'\nThis node needs an API token of Proxmox that can switch off only {peer["name"]} (VM {peer["target"]}).')
    say('The guide explains how to make it: "Fencing credentials on Proxmox".')
    credential = dict(version=1, target=int(peer['target']),
        host=ask('Name of the Proxmox server in its certificate, such as pve1.example.net', r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}', 'Enter a hostname.'),
        pveNode=ask('Name of the node in Proxmox', r'[a-zA-Z0-9][a-zA-Z0-9-]{0,62}', 'Enter the name that Proxmox shows for the node.'),
        tokenId=ask('Token ID, such as fence-a@pve!proxypermit', r'[a-zA-Z0-9_.-]+@pve![a-zA-Z0-9_.-]+', 'Use a token of a user in the realm pve.'),
        token=ask('Token secret (not shown)', r'[a-fA-F0-9-]{36}', 'The secret has 36 characters.', hidden=True))
    day = ask('Last day that the token is valid (YYYY-MM-DD)', r'\d{4}-\d\d-\d\d', 'Enter a date such as 2027-06-30.')
    credential['expires'] = int(datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp())
    if credential['expires'] <= time.time():
        raise ValueError('This date is not in the future.')
    say('Paste the CA certificate of Proxmox, the contents of /etc/pve/pve-root-ca.pem:')
    authority = read_pem()
    proxmox_fence.install()
    atomic_write(FENCE_CA, authority, 0o644)
    atomic_write(preflight.CREDENTIAL, json.dumps(credential), 0o600)
    if power(credential) != 'ON':
        preflight.CREDENTIAL.unlink()
        raise ValueError('Proxmox did not confirm the power state with this token. Check the names, the token, its permission for that VM, '
                         'the certificate and the firewall (TCP 8006). The token was not kept.')
    say(f'Proxmox confirms that {peer["name"]} is on.')


def fencing_tested(stamp, folder):
    try:
        native.verify_power_receipt(folder, stamp)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def test_fencing(operation, peer):
    credential = cluster_setup.protected(preflight.CREDENTIAL, private=True)
    folder = bootstrap.FOLDER / operation
    off_seen = (folder / 'fencing-off-observed.json').exists() and power(credential) == 'OFF'
    if not off_seen:
        confirm(f'\nTest of fencing: this switches off {peer["name"]} (VM {credential["target"]}) at once, as if the power failed.\n'
                'Do this in a maintenance window, and only when you can start that VM in Proxmox yourself.\n'
                'If that node has the shared address, this node takes it over.', peer['name'])
        if power(credential) != 'ON':
            raise ValueError(f'{peer["name"]} is not on. Start it first, and wait until its services run.')
        fence(credential, 'off', timeout=60)
        wait('Waiting until Proxmox reports that it is off.', lambda: power(credential) == 'OFF', OFF_WAIT, 2)
    locked(preflight.perform, 'fence-off', operation)
    say(f'{peer["name"]} is off. Start VM {credential["target"]} in Proxmox now.')
    wait('Waiting until it is on again. You have ten minutes.', lambda: power(credential) == 'ON', ON_WAIT - 30)
    locked(preflight.perform, 'fence-on', operation)
    say(f'Fencing of {peer["name"]} works.')


# Nodes: move the shared address to the cluster

def address_in_use(topology):
    """True while some node still has the shared address; a refused connection also proves that."""
    try:
        with socket.create_connection((topology['vip'].split('/')[0], probe_settings('/etc/tinyproxy/tinyproxy.conf')[0]), timeout=3):
            return True
    except ConnectionRefusedError:
        return True
    except OSError:
        return False


def reserve(topology, operation, folder, stamp, peer):
    vip = dict(interface=topology['interface'], address=topology['vip'].split('/')[0])
    owner = ha_resource.owns_vip(vip)
    if owner and not native.STATE.exists():
        say(f'\nThis node has the shared address {vip["address"]}. Run this command on {peer["name"]} first; it shows a block that is valid for five minutes.')
        report = read_block(RESERVED)
        same_plan(report, stamp)
        atomic_write(folder / 'peer-reserved.json', json.dumps(report), 0o600)
        confirm('Next, this node releases the shared address. Clients cannot use the proxy until the cluster runs, usually one or two minutes.', 'yes')
    elif not native.STATE.exists():
        confirm(f'\nNext, the cluster takes over Keepalived on this node. {peer["name"]} keeps serving clients. From here on, finish the setup on both nodes.', 'yes')
    result = locked(native.reserve, operation)
    if owner:
        return True
    show_reservation(result, peer)
    return False


def show_reservation(result, peer):
    say(f'\nThis node is ready. Within five minutes, run this command on {peer["name"]} and paste this block:\n')
    say(block(RESERVED, {key: result[key] for key in (*native.REPORT_FIELDS, 'checked') if key in result}))
    say('\nThen run this command here once more.')


def matching(plan, role=None):
    credential = cluster_setup.protected(preflight.CREDENTIAL, private=True)
    return native.configuration_matches(cluster_maintenance.query(), plan, credential['host'], credential['pveNode'], *([role] if role else []))


def bring_up(plan, side, operation, peer):
    """From reserved to active. Both nodes run this at the same time and wait for each other."""
    require_clock()
    phase = native.load(operation)[3]['phase']
    if phase in ('reserved', 'transport'):
        say('Starting the encrypted connection between the nodes and with the witness.')
        locked(native.transport, operation)
        locked(native.start, operation)
        phase = 'running'
    if phase == 'running':
        wait(f'Waiting for {peer["name"]} and the witness. Run this command on {peer["name"]} now, if it does not run there yet.',
             lambda: locked(native.pacemaker, operation), PEER_WAIT)
        if side == 'b':
            wait(f'Waiting for {peer["name"]} to add the shared address and fencing to the cluster.',
                 lambda: matching(plan) or matching(plan, 'Started'), PEER_WAIT)
        wait('Saving the cluster configuration.', lambda: locked(native.seed, operation), 180)
        phase = 'configured'
    if side == 'a' and phase == 'configured':
        wait('Waiting until fencing and the witness are ready.', lambda: native.activation_ready(cluster_status.evidence()), 300)
        say('Starting the shared address.')
        locked(native.activate, operation)
    elif phase == 'activating' and native.status(operation)['next'] == 'retry-activation':
        say('The earlier start of the shared address was interrupted. Trying again.')
        locked(native.activate, operation, retry=True)
    elif phase != 'active':
        wait('Waiting until the shared address runs under protection.', lambda: cluster_status.evidence()['state'] == 'protected', PEER_WAIT)
        locked(native.finalize, operation)


def node(keys=False):
    from dotenv import dotenv_values
    environment = dotenv_values(ENVIRONMENT, interpolate=False)
    side = environment.get('PROXYPERMIT_HA_NODE')
    if environment.get('PROXYPERMIT_MANAGED_HA') != 'true' or side not in ('a', 'b'):
        raise ValueError('Protected HA needs two paired nodes. Set up high availability in the console first.')
    try:
        plan = cluster_setup.validate_plan(cluster_setup.protected(cluster_setup.PLAN, private=True))
    except FileNotFoundError:
        raise ValueError('This node has no cluster plan yet. In the console, open Settings, High availability (HA), '
                         'Prepare split-brain protection, and finish steps 1 and 2 on both nodes.') from None
    stamp, peer = cluster_setup.plan_hash(plan), plan['nodes'][1 if side == 'a' else 0]
    state = load_state(stamp)
    if keys:
        if side != 'a' or not enrolled(plan, stamp, state) or not (bootstrap.FOLDER / state['operation'] / 'witness-client.key').exists():
            raise ValueError('Only node A can show the keys, after it has its certificate and before the setup is finished.')
        join = read_block(JOIN)
        same_plan(join, stamp)
        show_keys(stamp, state['operation'], join, peer)
        return
    if native.STATE.exists():
        operation = cluster_setup.protected(native.STATE, private=True)['operation']
        _, topology, folder, current = native.load(operation)
        if current['phase'] == 'active':
            show_status(native.status(operation), peer)
            return
    else:
        if cluster.reserved():
            raise ValueError('This node already belongs to a protected cluster.')
        require_clock()
        native.require_prepared(stamp)
        if not state.get('operation') and enrolled(plan, stamp, {'operation': existing_operation(stamp)}):
            state['operation'] = existing_operation(stamp)
        if not enrolled(plan, stamp, state):
            if not (enroll_a if side == 'a' else enroll_b)(plan, stamp, state, peer):
                return
            if side == 'a':
                say('\nAfter that, run this command here again to test fencing.')
                return
        operation = state['operation']
        _, topology, _, folder = native.context(operation)
        say('Certificates and keys: ready.')
        native.open_fencing(plan, topology)
        if not preflight.CREDENTIAL.exists():
            configure_fencing(peer)
        if not fencing_tested(stamp, folder):
            test_fencing(operation, peer)
            say(f'\nCheck that {peer["name"]} works. Then run this command there, until it has tested fencing too.')
            say('When both nodes have been tested, run it first on the node that does not have the shared address.')
            return
        say(f'Fencing of {peer["name"]}: tested.')
        current = dict(phase='reserving')
    if current['phase'] == 'reserving' and not reserve(topology, operation, folder, stamp, peer):
        return
    if current['phase'] == 'reserved' and address_in_use(topology):
        say(f'{peer["name"]} still has the shared address.')
        show_reservation(locked(native.reserve, operation), peer)
        return
    bring_up(plan, side, operation, peer)
    discard_keys(folder)
    say('\nProtected HA is active on this node. In the console, Failover protection shows the state of the cluster.')


def show_status(report, peer):
    say('The setup of protected HA is finished on this node.')
    say('Shared address: ' + ('on this node' if report['vipPresent'] else f'not on this node; it belongs on {peer["name"]}'))
    if report.get('protection') == 'protected':
        say('Protection: active. The witness, fencing and the shared address are healthy.')
    else:
        say(f'Protection: needs attention ({report.get("protection", "unknown")}). See "Check a stopped or failing VIP" in the guide.')


def discard_keys(folder):
    """The cluster services have their own copies; the ones for the exchange are no longer needed."""
    for path in (STATE, folder / 'witness-client.key', folder / 'witness-client.crq'):
        path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--keys', action='store_true', help='On node A: show the block with the cluster keys for node B again.')
    args = parser.parse_args(argv)
    os.umask(0o022)  # Packages are installed too; files with keys get their own mode.
    try:
        install.require_linux_root('The guided cluster setup')
        if ENVIRONMENT.exists():
            node(args.keys)
        else:
            witness()
        return 0
    except ValueError as exc:
        say(f'\nStopped: {exc}')
    except (EOFError, KeyboardInterrupt):
        say('\nStopped. Run this command again to continue.')
    except (OSError, KeyError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError) as exc:
        say(f'\nStopped: a check of this host failed ({type(exc).__name__}). Look in the log of ProxyPermit and run this command again.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
