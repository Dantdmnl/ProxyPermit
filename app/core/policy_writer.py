"""Which protected node may change the filter rules, and the proof needed to take over.

The writer is recorded in Pacemaker's replicated configuration. Without a record,
node A is the writer. Callers apply a transition with a version-checked CIB replace,
so only a partition with quorum can change the writer.
"""
from datetime import datetime, timezone
import re
from xml.etree import ElementTree as ET

from . import cluster_lease
from .cluster_evidence import enabled
from .tinyproxy import ConfigError

WRITER_ID = 'proxypermit-policy-writer'
PREFIX = 'proxypermit-policy-'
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


def peer_fenced(monitor, local_name, peer, last_online):
    """True only with proof that the peer was powered off after it was last online.

    An absent or cleanly stopped peer is no proof: its console may still run. The
    local node must have performed the fencing, so both times use the same clock.
    """
    nodes = [item for item in monitor.findall('nodes/node') if item.get('name') == peer]
    if (len(nodes) != 1 or enabled(nodes[0].get('online'))
            or any(enabled(nodes[0].get(key)) for key in ('unclean', 'pending'))):
        return False
    if type(last_online) not in (int, float) or last_online <= 0:
        return False
    confirmed = False
    for event in monitor.findall('fence_history/fence_event'):
        if event.get('target') != peer:
            continue
        if event.get('status') not in ('success', 'failed'):
            return False  # An operation is still running, or its state is unknown.
        completed = moment(event.get('completed'))
        if (event.get('status') == 'success' and event.get('action') in ('off', 'reboot')
                and event.get('delegate') == local_name and completed is not None and completed > last_online):
            confirmed = True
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


def may_write(node, local_name, recorded, *, confirmed_since_boot):
    """Whether this protected node may change rules, given the writer in the CIB.

    ``confirmed_since_boot`` means that a quorate cluster reported ``recorded``
    after this node started. Before that, node B may have taken over meanwhile.
    """
    if not confirmed_since_boot:
        return False
    return node == 'a' if recorded is None else recorded['owner'] == local_name


def handback(recorded, published, offered):
    """How node A handles rules that node B offers when A is back."""
    if recorded is None or offered.get('token') != recorded['token'] or offered.get('base') != recorded['base']:
        return 'refuse'
    if published == offered.get('revision'):
        return 'complete'  # A repeated offer after a lost response.
    return 'accept' if published == recorded['base'] else 'conflict'
