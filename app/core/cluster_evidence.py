"""Reduce local cluster evidence to a small status without CIB credentials."""
import re
import time
from xml.etree import ElementTree as ET

RESOURCE = 'proxypermit-vip'
FENCERS = frozenset(('fence_xvm', 'fence_pve', 'fence_proxypermit_pve', 'fence_vmware_rest', 'fence_ipmilan', 'fence_virsh'))
HTTPS_FENCERS = frozenset(('fence_pve', 'fence_proxypermit_pve', 'fence_vmware_rest'))


def xml(text):
    if (not isinstance(text, str) or len(text.encode('utf-8')) > 2 * 1024 * 1024
            or '<!DOCTYPE' in text or '<!ENTITY' in text):
        raise ValueError('Invalid cluster XML evidence.')
    try:
        return ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError('Invalid cluster XML evidence.') from error


def waiting_for_all(quorum_text, cmap_text):
    return bool(re.search(r'^Quorate:[ \t]+No[ \t]*$', quorum_text, re.M)
        and re.search(r'^runtime\.votequorum\.wait_for_all_status \(u8\) = 1$', cmap_text, re.M))


def properties(parent):
    if parent is None:
        return {}
    pairs = list(parent.iter('nvpair'))
    if any(True for _ in parent.iter('rule')) or len({item.get('name') for item in pairs}) != len(pairs):
        return {}  # Ambiguous/rule-driven policy needs explicit operator review.
    return {item.get('name'): item.get('value') for item in pairs}


def enabled(value):
    return value in ('true', '1', 'yes', 'on')


def fencing_coverage(fencers, ready, members):
    covered, available = set(), set()
    targets = {}
    for item in fencers:
        values = properties(item.find('instance_attributes'))
        metadata = item.findall('meta_attributes')
        if (len(item.findall('instance_attributes')) != 1 or len(metadata) > 1
                or any(True for _ in item.iter('rule'))):
            return False, False
        meta = properties(metadata[0]) if metadata else {}
        if meta.get('target-role', '').lower() == 'stopped' or meta.get('is-managed') in ('false', '0', 'no', 'off'):
            continue
        hosts = set(values.get('pcmk_host_list', '').split())
        entries = [entry.strip().split(':', 1) for entry in values.get('pcmk_host_map', '').split(';') if entry.strip()]
        if item.get('type') == 'fence_ipmilan' and 'pcmk_host_map' not in values:
            entries = [[host, host] for host in hosts]  # The address of the BMC already names the only target.
        if (values.get('pcmk_host_check') != 'static-list' or not hosts or not hosts <= members
                or any(len(entry) != 2 or not entry[1].strip() for entry in entries)
                or len({entry[0] for entry in entries}) != len(entries)
                or {entry[0] for entry in entries} != hosts
                or len({entry[1] for entry in entries}) != len(entries)):
            return False, False
        # Fence agents renamed ipaddr to ip and still accept both. Two different addresses are ambiguous.
        addresses = {values[key].strip().lower() for key in ('ip', 'ipaddr') if values.get(key)}
        if len(addresses) > 1:
            return False, False
        endpoint = addresses.pop() if addresses else (values.get('multicast_address') or '').strip().lower()
        agent = item.get('type')
        if agent in HTTPS_FENCERS:
            # A running fencer is insufficient evidence if its management
            # credential would be sent over an unverified TLS connection.
            if (not endpoint or {'ssl_insecure', 'ssl-insecure'} & values.keys()
                    or not any(enabled(values.get(key)) for key in ('ssl', 'ssl_secure', 'ssl-secure'))):
                return False, False
        if agent in ('fence_pve', 'fence_proxypermit_pve') and values.get('vmtype', 'qemu') not in ('qemu', 'lxc'):
            return False, False
        if agent == 'fence_ipmilan':
            # One directly addressed BMC controls one physical chassis.
            if (not endpoint or len(hosts) != 1 or 'target' in values or not enabled(values.get('lanplus'))
                    or values.get('cipher') != '17' or values.get('method', 'onoff') != 'onoff'):
                return False, False
        for host, target in entries:
            target = target.strip()
            if agent in ('fence_pve', 'fence_proxypermit_pve'):
                if not re.fullmatch(r'[1-9][0-9]{2,8}', target):
                    return False, False
            normalized = 'fence_pve' if agent == 'fence_proxypermit_pve' else agent
            default_port = {'fence_ipmilan': '623', 'fence_pve': '8006', 'fence_vmware_rest': '443'}.get(normalized, '')
            identity = (normalized, endpoint, values.get('ipport', default_port),
                        values.get('vmtype', 'qemu') if normalized == 'fence_pve' else '',
                        '' if agent == 'fence_ipmilan' else target)
            if identity in targets and targets[identity] != host:
                return False, False
            targets[identity] = host
        covered.update(hosts)
        if item.get('id') in ready:
            available.update(hosts)
    return covered == members and len(members) == 2, available == members and len(members) == 2


INFINITY = 1000000
STANDBY_STATES = frozenset(('available', 'offline', 'standby', 'maintenance', 'excluded'))


def duration(value):
    """Seconds in a Pacemaker interval such as 600, 600s, 10min or 1h; None when unknown."""
    match = re.fullmatch(r'\s*([0-9]{1,9})\s*(ms|msec|s|sec|m|min|h|hr)?\s*', value or '')
    if not match:
        return None
    unit = match.group(2) or 's'
    if unit in ('ms', 'msec'):
        return int(match.group(1)) // 1000
    return int(match.group(1)) * {'s': 1, 'sec': 1, 'm': 60, 'min': 60, 'h': 3600, 'hr': 3600}[unit]


def vip_excluded(cib, node, resource_options, now):
    """True when unexpired VIP failures on a node reach the migration threshold."""
    threshold = resource_options.get('migration-threshold', 'INFINITY')
    threshold = INFINITY if threshold.upper() in ('INFINITY', '+INFINITY') else int(threshold) if threshold.isdigit() else None
    if threshold is None or threshold <= 0:
        return False  # 0 disables the threshold; anything else is not proof of exclusion.
    failures, last = 0, 0
    for state in cib.findall('status/node_state'):
        if state.get('uname') != node:
            continue
        for pair in state.iter('nvpair'):
            name, value = pair.get('name') or '', pair.get('value') or ''
            if name.startswith(f'fail-count-{RESOURCE}#'):
                failures += INFINITY if value.upper() in ('INFINITY', '+INFINITY') else int(value) if value.isdigit() else 0
            elif name.startswith(f'last-failure-{RESOURCE}#') and value.isdigit():
                last = max(last, int(value))
    expiry = duration(resource_options.get('failure-timeout', '0'))
    if expiry and last and last + expiry <= now:
        return False
    return failures >= threshold


def standby(cib, monitor, members, owner, resource_options, now):
    """Whether the node that does not hold the VIP could take it over now.

    Returns None when crm_mon does not describe the peer, so missing evidence
    never produces a warning of its own.
    """
    peers = members - {owner}
    if len(peers) != 1:
        return None
    peer = peers.pop()
    node = next((item for item in monitor.findall('nodes/node') if item.get('name') == peer), None)
    if node is None:
        return None
    if (not enabled(node.get('online')) or any(enabled(node.get(key)) for key in ('unclean', 'pending', 'shutdown'))):
        return 'offline'
    if enabled(node.get('standby')) or enabled(node.get('standby_onfail')):
        return 'standby'
    if enabled(node.get('maintenance')):
        return 'maintenance'
    if vip_excluded(cib, peer, resource_options, now):
        return 'excluded'
    return 'available'


def owner_lost(monitor, owner):
    """True when the cluster still lists the VIP on a node that it cannot reach.

    Pacemaker keeps the VIP there until fencing confirms that the node is off.
    The other node does not take over, so nobody may be serving clients.
    """
    node = next((item for item in monitor.findall('nodes/node') if item.get('name') == owner), None)
    return node is not None and (enabled(node.get('unclean')) or not enabled(node.get('online')))


def summarize(cib_text, monitor_text, device_text, crypto_text, local_vip, local_name, *,
              quorum_text, native_credential='unknown', now=None):
    cib, monitor = xml(cib_text), xml(monitor_text)
    configuration = cib.find('configuration')
    if configuration is None:
        raise ValueError('Missing cluster configuration.')
    options = properties(configuration.find('crm_config'))
    resource = configuration.find(f"resources/primitive[@id='{RESOURCE}']")
    resource_options = properties(resource.find('meta_attributes')) if resource is not None else {}
    primitives = configuration.findall('.//primitive')
    fencers = [item for item in primitives if item.get('class') == 'stonith' and item.get('type') in FENCERS]
    agents = {item.get('id'): 'stonith:' + item.get('type') for item in fencers}
    ready = {item.get('id') for item in monitor.findall('resources/resource')
        if item.get('id') in agents
        and item.get('resource_agent') == agents[item.get('id')] and enabled(item.get('active'))
        and enabled(item.get('managed'))
        and not any(enabled(item.get(key)) for key in ('failed', 'blocked', 'orphaned', 'maintenance'))}
    members = {node.get('uname') for node in configuration.findall('nodes/node')}
    fencing_configured, fencer_ready = fencing_coverage(fencers, ready, members)
    credential_status = {}
    if any(item.get('type') == 'fence_proxypermit_pve' for item in fencers):
        if native_credential not in ('current', 'expiring', 'expired', 'unknown'):
            native_credential = 'unknown'
        credential_status['localFencingCredential'] = native_credential
        fencer_ready = fencer_ready and native_credential in ('current', 'expiring')
    policy_safe = bool(enabled(options.get('stonith-enabled')) and enabled(options.get('startup-fencing'))
        and len(configuration.findall('nodes/node')) == 2
        and options.get('no-quorum-policy') == 'stop'
        and not enabled(options.get('maintenance-mode')) and not enabled(options.get('stop-all-resources'))
        and resource is not None and resource.get('class') == 'ocf' and resource.get('provider') == 'proxypermit'
        and len(resource.findall('meta_attributes')) == 1
        and resource.get('type') == 'vip' and resource_options.get('requires') == 'fencing'
        and re.search(r'^totem\.crypto_cipher \(str\) = aes(?:128|192|256)$', crypto_text, re.M)
        and re.search(r'^totem\.crypto_hash \(str\) = sha(?:256|384|512)$', crypto_text, re.M))
    dc = monitor.find('summary/current_dc')
    quorate = bool(dc is not None and enabled(dc.get('present')) and enabled(dc.get('with_quorum'))
        and re.search(r'^Quorate:[ \t]+Yes[ \t]*$', quorum_text, re.M))
    quorum_status = {}
    if waiting_for_all(quorum_text, crypto_text):
        quorum_status['waitingForAll'] = True
    # qdevice can retain an earlier expected-vote snapshot after rejoining.
    expected_witness = (re.search(r'^Expected votes:[ \t]+3[ \t]*$', quorum_text, re.M)
        and re.search(r'^Quorum:[ \t]+2(?:[ \t]+Activity blocked)?[ \t]*$', quorum_text, re.M)
        and re.search(r'^Flags:[ \t]+[^\n]*\bQdevice\b', quorum_text, re.M))
    witness = bool(expected_witness and re.search(r'^State:\s+Connected\s*$', device_text, re.M)
        and re.search(r'^TLS active:\s+Yes \(client certificate sent\)\s*$', device_text, re.M))
    reported = monitor.find(f"resources/resource[@id='{RESOURCE}']")
    if reported is None:
        return dict(state='unknown', owners=0, quorate=quorate, witnessConnected=witness,
                    fencingConfigured=fencing_configured, fencingReady=fencer_ready, policySafe=False,
                    **quorum_status, **credential_status)
    nodes = reported.findall('node')
    owners = max(int(reported.get('nodes_running_on', '0')), len(nodes))
    if not 0 <= owners <= 2:
        raise ValueError('Unexpected cluster resource ownership.')
    local_owner = any(node.get('name') == local_name for node in nodes)
    foreign_vip = local_vip and not local_owner
    healthy_resource = (enabled(reported.get('active')) and enabled(reported.get('managed'))
        and not any(enabled(reported.get(key)) for key in ('failed', 'blocked', 'orphaned', 'maintenance')))
    lost = len(nodes) == 1 and not local_vip and owner_lost(monitor, nodes[0].get('name'))
    if owners > 1 or foreign_vip:
        state = 'unsafe'
    elif owners == 0:
        state = 'stopped'
    elif (len(nodes) != 1 or nodes[0].get('name') not in members
          or local_name not in members or local_owner != local_vip
          or not (policy_safe and quorate and witness and fencing_configured and fencer_ready and healthy_resource) or lost):
        state = 'degraded'
    else:
        state = 'protected'
    standby_status = {'ownerLost': True} if lost and state == 'degraded' else {}
    if not standby_status and state in ('protected', 'degraded') and len(nodes) == 1 and len(members) == 2:
        peer = standby(cib, monitor, members, nodes[0].get('name'), resource_options,
                       time.time() if now is None else now)
        if peer is not None:
            standby_status['standby'] = peer
    return dict(state=state, owners=max(owners, 1 if local_vip else 0), quorate=quorate,
                witnessConnected=witness, fencingConfigured=fencing_configured, fencingReady=fencer_ready,
                policySafe=policy_safe, **quorum_status, **credential_status, **standby_status)
