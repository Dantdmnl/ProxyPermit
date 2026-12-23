"""Which protected node may change the filter rules, and the proof needed to take over.

The writer is recorded in Pacemaker's replicated configuration. Without a record,
node A is the writer. Callers apply a transition with a version-checked CIB replace,
so only a partition with quorum can change the writer.

The root status job exports what this node may do to ``STATE``; the web service only
reads it. A takeover and its end are requested through ``REQUEST`` and a fixed root job.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from xml.etree import ElementTree as ET

from . import cluster, cluster_lease
from .cluster_evidence import enabled
from .management_https import root_text
from .tinyproxy import ConfigError

WRITER_ID = 'proxypermit-policy-writer'
PREFIX = 'proxypermit-policy-'
STATE = Path('/run/proxypermit-cluster/writer.json')
REQUEST = Path('/var/lib/proxypermit/policy-writer-request.json')
RESULT_FOLDER = Path('/run/proxypermit-policy-writer')
RESULT = RESULT_FOLDER / 'result.json'
UNIT = 'proxypermit-policy-writer.service'
COMMAND = ['sudo', '-n', '/usr/bin/systemctl', 'start', '--no-block', UNIT]
JOB_TIMEOUT = 90
OBSTACLES = ('writer-recorded', 'cluster-unconfirmed', 'vip-elsewhere', 'peer-unconfirmed', 'maintenance', 'no-policy',
             'pending-changes', 'local-changes')
FORMATS = dict(owner=r'[A-Za-z0-9_.:-]{1,253}', token=r'[0-9a-f]{32}', base=r'[0-9a-f]{64}', created=r'[0-9]{1,12}')


class WriterConflict(ConfigError):
    pass


def marker(root):
    """The recorded temporary writer, or None while node A is the writer."""
    members = cluster_lease.nodes(root)
    found = root.findall(f".//*[@id='{WRITER_ID}']")
    if not found:
        return None
    pairs = found[0].findall('nvpair')
    values = {(item.get('name') or '').removeprefix(PREFIX): item.get('value') or '' for item in pairs}
    if (len(found) != 1 or found[0] not in list(members[0]) or len(list(found[0])) != len(FORMATS)
            or len(pairs) != len(FORMATS) or set(values) != set(FORMATS)
            or any(not re.fullmatch(FORMATS[key], values[key]) for key in FORMATS)
            or values['owner'] not in {node.get('uname') for node in members}):
        raise WriterConflict('The recorded policy writer is invalid. Review the cluster configuration.')
    return values


def claim(root, local_name, token, base, created):
    """Record this node as the temporary writer, starting from the policy revision ``base``."""
    members = cluster_lease.nodes(root)
    if marker(root) is not None:
        raise WriterConflict('A temporary policy writer is already recorded.')
    if cluster_lease.marker(root) is not None:
        raise WriterConflict('Finish cluster maintenance before changing the policy writer.')
    values = dict(owner=local_name, token=token, base=base, created=str(created))
    if (any(not isinstance(value, str) or not re.fullmatch(FORMATS[key], value) for key, value in values.items())
            or local_name not in {node.get('uname') for node in members}):
        raise WriterConflict('Invalid policy writer request.')
    record = ET.SubElement(members[0], 'instance_attributes', id=WRITER_ID)
    for key, value in values.items():
        ET.SubElement(record, 'nvpair', id=f'{WRITER_ID}-{key}', name=PREFIX + key, value=value)
    return values


def release(root, token):
    """Make node A the writer again; only the operation that claimed it may do so."""
    current = marker(root)
    if current is None or current['token'] != token:
        raise WriterConflict('The recorded policy writer changed. Nothing was released.')
    members = cluster_lease.nodes(root)
    members[0].remove(members[0].find(f"instance_attributes[@id='{WRITER_ID}']"))


def moment(text):
    """Seconds since 1970 for a Pacemaker time with an explicit UTC offset, or None."""
    match = re.fullmatch(r'(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:\.(\d{1,6}))?\s*(Z|[+-]\d\d:?\d\d)', text or '')
    if not match:
        return None
    try:
        offset = '+0000' if match[4] == 'Z' else match[4].replace(':', '')
        parsed = datetime.strptime(f'{match[1]} {match[2]} {offset}', '%Y-%m-%d %H:%M:%S %z')
        return parsed.astimezone(timezone.utc).timestamp() + int((match[3] or '0').ljust(6, '0')) / 1e6
    except (ValueError, OverflowError):
        return None


def fenced_at(monitor, local_name, peer, last_online):
    """When the peer was proven powered off after it was last online, or None.

    An absent or cleanly stopped peer is no proof: its console may still run. The
    local node must have performed the fencing, so both times use the same clock.
    """
    nodes = [item for item in monitor.findall('nodes/node') if item.get('name') == peer]
    if (len(nodes) != 1 or enabled(nodes[0].get('online'))
            or any(enabled(nodes[0].get(key)) for key in ('unclean', 'pending'))):
        return None
    if type(last_online) not in (int, float) or last_online <= 0:
        return None
    confirmed = None
    for event in monitor.findall('fence_history/fence_event'):
        if event.get('target') != peer:
            continue
        if event.get('status') not in ('success', 'failed'):
            return None  # An operation is still running, or its state is unknown.
        completed = moment(event.get('completed'))
        if (event.get('status') == 'success' and event.get('action') in ('off', 'reboot')
                and event.get('delegate') == local_name and completed is not None and completed > last_online):
            confirmed = max(completed, confirmed or 0)
    return confirmed


def takeover_obstacle(status, *, holds_vip, fenced, applied, recorded):
    """Why this standby may not become the temporary writer now, or None."""
    if recorded is not None:
        return 'writer-recorded'
    if (status.get('state') not in ('protected', 'degraded') or status.get('quorate') is not True
            or status.get('policySafe') is not True or status.get('owners') != 1):
        return 'cluster-unconfirmed'
    if not holds_vip:
        return 'vip-elsewhere'
    if not fenced:
        return 'peer-unconfirmed'
    if not isinstance(applied, str) or not re.fullmatch(FORMATS['base'], applied):
        return 'no-policy'
    return None


def read():
    """The state exported by root on this node, or None when it is missing or unusable."""
    try:
        value = json.loads(root_text(STATE))
    except (OSError, ValueError, RecursionError):
        return None
    if (not isinstance(value, dict) or value.get('version') != 1 or type(value.get('checked')) is not int
            or any(type(value.get(key)) is not bool for key in ('enforced', 'confirmed', 'quorate', 'peerOnline'))
            or value.get('owner') not in (None, 'local', 'peer')
            or value.get('obstacle') not in (None, *OBSTACLES)
            or type(value.get('fencedAt')) not in (type(None), int, float)):
        return None
    if value['owner'] and any(not isinstance(value.get(key), str) or not re.fullmatch(FORMATS[key], value[key])
                              for key in ('token', 'base')):
        return None
    return value


def fresh(state, now=None):
    now = time.time() if now is None else now
    return state is not None and -5 <= now - state['checked'] <= cluster.MAX_STATUS_AGE


def may_write(node, state, *, offered=None, now=None):
    """Whether this protected node may change rules, given the state exported by root.

    Node A may write once a quorate cluster has reported it as the writer since it
    started. That stays valid until it restarts, because node B can only take over
    after A was powered off. Node B needs current proof, and stops as soon as it has
    offered its rules to A, until A is proven off again.
    """
    if state is None:
        return False
    if node == 'a':
        return not state['enforced'] or (state['confirmed'] and state['owner'] is None)
    return bool(state['owner'] == 'local' and fresh(state, now) and state['quorate'] and state['fencedAt'] is not None
                and (offered is None or state['fencedAt'] > offered))


def handback(state, *, token, base, live, offered, accepted=None):
    """How node A handles rules that node B offers when A is back.

    ``live`` and ``offered`` are policy revisions; ``accepted`` is the last offer of
    this takeover that A published. A takeover ends only when the same offer arrives
    twice, so a change that was still being saved on B is not lost.
    """
    if (state is None or not fresh(state) or state['owner'] != 'peer' or not state['confirmed']
            or token != state['token'] or base != state['base']):
        return 'refuse'
    if live == offered:
        return 'complete' if accepted == offered else 'accept'
    return 'accept' if live in (base, accepted) else 'conflict'


def result():
    """The last job of this node, or None."""
    try:
        value = json.loads(root_text(RESULT))
    except FileNotFoundError:
        return None
    if (not isinstance(value, dict) or not re.fullmatch(r'[0-9a-f]{32}', str(value.get('id', '')))
            or value.get('action') not in ('claim', 'release') or value.get('phase') not in ('running', 'complete', 'failed')
            or value.get('error') not in (None, 'refused', 'unconfirmed', *OBSTACLES)):
        raise ValueError('Invalid policy writer status.')
    return value
