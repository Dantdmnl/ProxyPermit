"""Return the VIP of a protected cluster to node A with one explicit, checked action.

After a failover the VIP deliberately stays on B: resource stickiness prevents
it from moving back and forth while A is unstable. Run this on node A as root
from the active release once A is healthy again.

  status       Read-only: where the VIP runs and what blocks a return.
  return-to-a  Move the VIP to A only when the cluster is fully protected,
               both nodes are online, A has no recorded VIP failure and its
               proxy passes the health check. A temporary location rule is
               always removed again, whatever the outcome.
  auto         Run by a timer on every managed node. With VIP_AUTO_RETURN=true
               in /etc/proxypermit/.env, node A returns the VIP to itself after
               every check has passed for VIP_AUTO_RETURN_DELAY minutes and B
               has the current policy. When the VIP leaves A again within an
               hour of an automatic return, automatic return is suspended
               until an administrator runs return-to-a.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time
from xml.etree import ElementTree as ET

from app.core import cluster, cluster_lease, cluster_setup
from app.core.tinyproxy import atomic_write
from app.core.cluster_evidence import RESOURCE, enabled, xml
from scripts.deploy import cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native, cluster_status, install
from scripts.deploy.cluster_replace import CREDENTIAL, StepRefused, duplicate_properties

RULE = 'proxypermit-return-a'
HEALTH = '/etc/keepalived/proxypermit-health'
TIMEOUT = 90
UNAVAILABLE = ('standby', 'maintenance', 'unclean', 'pending', 'shutdown')
ENV = Path('/etc/proxypermit/.env')
AUTO_STATE = Path('/etc/proxypermit/cluster-vip-return.json')
DEFAULT_DELAY = 15  # Minutes every check must keep passing before an automatic return.
DELAY_RANGE = (5, 1440)
BOUNCE = 3600  # A VIP that leaves A this soon after an automatic return suspends the feature.
PEER_CONTACT_WINDOW = 90  # Same freshness the console requires for a synchronized policy.


def primary(operation):
    if operation is None:
        operation = cluster_setup.protected(native.STATE, private=True)['operation']
    plan, topology, _, state = native.load(operation)
    if state['phase'] != 'active' or topology['node'] != 'a':
        raise StepRefused('Run this on node A of an active protected cluster.')
    return operation, plan


def observe():
    """VIP owners, nodes that can run resources, and recorded VIP failures per node."""
    result = bootstrap.run('/usr/sbin/crm_mon', '--one-shot', '--as-xml', check=False)
    if result.returncode:
        raise StepRefused('Pacemaker is not running on this node. Run status after starting the cluster.')
    monitor = xml(result.stdout)
    resource = monitor.find(f"resources/resource[@id='{RESOURCE}']")
    owners = sorted(node.get('name') for node in resource.findall('node')) if resource is not None else []
    online = {node.get('name') for node in monitor.iterfind('nodes/node')
              if enabled(node.get('online')) and not any(enabled(node.get(key)) for key in UNAVAILABLE)}
    failures = {}
    for node in monitor.iterfind('node_history/node'):
        for history in node.iterfind(f"resource_history[@id='{RESOURCE}']"):
            count = history.get('fail-count', '0')
            failures[node.get('name')] = 1000000 if count == 'INFINITY' else int(count)
    return owners, online, failures


def proxy_healthy():
    return bootstrap.run('/usr/sbin/runuser', '-u', 'proxypermit', '--', HEALTH, check=False).returncode == 0


def blockers(plan, cib, online, failures, evidence):
    """Reasons a return to A is not safe now, as (code, advice)."""
    first, second = (node['name'] for node in plan['nodes'])
    found = []
    if duplicate_properties(cib):
        found.append(('duplicate-properties', 'Remove duplicate cluster properties first; see cluster_replace status.'))
    if cluster_lease.marker(cib) is not None:
        found.append(('maintenance-reserved', 'Finish the cluster maintenance operation first.'))
    if evidence.get('state') != 'protected' or evidence.get('owners') != 1:
        found.append(('not-protected', 'The cluster must be fully protected, with the VIP on exactly one node.'))
    if online != {first, second}:
        found.append(('node-unavailable', 'Both nodes must be online in Pacemaker and not in standby.'))
    if failures.get(first, 0):
        found.append(('failure-on-a', f'Pacemaker recorded a VIP failure on {first}. Find the cause, then clear it with: '
                                      f'crm_resource --cleanup --resource {RESOURCE} --node {first}'))
    if not proxy_healthy():
        found.append(('proxy-unhealthy', 'The proxy on A does not pass its health check.'))
    return found


def status(operation=None):
    operation, plan = primary(operation)
    owners, online, failures = observe()
    cib = cluster_maintenance.query()
    first = plan['nodes'][0]['name']
    evidence = cluster_status.evidence()
    report = dict(operation=operation, owner=owners, online=sorted(online), protection=evidence.get('state'),
                  leftoverRule=cib.find(f".//rsc_location[@id='{RULE}']") is not None,
                  automaticReturn=auto_status(env_values()))
    if owners == [first]:
        report['next'] = 'none'
        return report
    found = blockers(plan, cib, online, failures, evidence)
    report['blocked'] = [code for code, _ in found]
    report['next'] = found[0][1] if found else 'return-to-a'
    return report


def change_rule(node=None):
    """Add the temporary location rule for node, or remove it when node is None."""
    for _ in range(3):
        cib = cluster_maintenance.query()
        constraints = cib.find('configuration/constraints')
        for item in constraints.findall(f"rsc_location[@id='{RULE}']"):
            constraints.remove(item)
        if node is not None:
            ET.SubElement(constraints, 'rsc_location', id=RULE, rsc=RESOURCE, node=node, score='INFINITY')
        if cluster_maintenance.replace(cib):
            break
    present = cluster_maintenance.query().find(f".//rsc_location[@id='{RULE}']") is not None
    if present != (node is not None):
        raise StepRefused('The temporary location rule was not confirmed. Run status before continuing.')


def return_to_a(operation=None, events=('cluster_vip_return_requested', 'cluster_vip_returned')):
    operation, plan = primary(operation)
    first, second = (node['name'] for node in plan['nodes'])
    owners, online, failures = observe()
    cib = cluster_maintenance.query()
    if owners == [first]:
        if cib.find(f".//rsc_location[@id='{RULE}']") is not None:
            change_rule(None)
        return dict(operation=operation, owner=first, changed=False)
    if owners != [second]:
        raise StepRefused('The VIP does not run on exactly one node. Run status and inspect the cluster first.')
    found = blockers(plan, cib, online, failures, cluster_status.evidence())
    if found:
        raise StepRefused(found[0][1])
    credential = cluster_setup.protected(CREDENTIAL, private=True)
    pristine = ET.fromstring(ET.tostring(cib))
    for item in pristine.findall(f"configuration/constraints/rsc_location[@id='{RULE}']"):
        pristine.find('configuration/constraints').remove(item)
    targets = cluster_setup.fence_targets(plan)
    if not native.configuration_matches(pristine, plan, credential['host'], credential['pveNode'], 'Started', targets):
        raise StepRefused('The live cluster configuration differs from the enrolled plan. Review it first.')
    native.audit(events[0], operation)
    arrived = False
    try:
        change_rule(first)
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            evidence = cluster_status.evidence()
            if observe()[0] == [first] and evidence.get('state') == 'protected' and evidence.get('owners') == 1:
                arrived = True
                break
            time.sleep(2)
    finally:
        change_rule(None)  # Stickiness keeps the VIP where it now runs; never leave a forced placement behind.
    if not arrived:
        raise StepRefused('The VIP did not reach A under full protection. The temporary rule was removed; '
                          'Pacemaker keeps the VIP where it can run safely. Run status.')
    native.audit(events[1], operation)
    return dict(operation=operation, owner=first, changed=True)


def auto_settings(values):
    """(enabled, delay in minutes); delay is None when the configured value is invalid."""
    enabled = str(values.get('VIP_AUTO_RETURN') or 'false').strip().lower() == 'true'
    raw = str(values.get('VIP_AUTO_RETURN_DELAY') or DEFAULT_DELAY).strip()
    delay = int(raw) if raw.isdigit() and DELAY_RANGE[0] <= int(raw) <= DELAY_RANGE[1] else None
    return enabled, delay


def policy_current(values, now):
    """True when B recently reported the revision A has published, without a publication error."""
    folder = Path(values.get('SESSION_STATE_FILE') or '/var/lib/proxypermit/session-state.json').parent
    def read(name):
        try:
            value = json.loads((folder / f'ha-{name}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}
    published, reported = read('published-policy'), read('replication-status')
    checked = reported.get('checked')
    return (isinstance(published.get('revision'), str) and reported.get('revision') == published['revision']
            and type(checked) is int and 0 <= now - checked < PEER_CONTACT_WINDOW
            and not (folder / 'ha-publication-error.json').exists())


def pacemaker_since():
    """Wall-clock start of the local Pacemaker service, or None. A fenced or restarted A starts over."""
    result = bootstrap.run('/usr/bin/systemctl', 'show', 'pacemaker.service', '--property=ActiveEnterTimestampMonotonic',
                           '--property=ActiveState', check=False)
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    started = fields.get('ActiveEnterTimestampMonotonic', '')
    if result.returncode or fields.get('ActiveState') != 'active' or not started.isdigit() or started == '0':
        return None
    return time.time() - (time.monotonic() - int(started) / 1000000)


def planned(cib, node):
    """True while A is in standby or the cluster is reserved for maintenance: a deliberate move."""
    try:
        if cluster_lease.marker(cib) is not None:
            return True
    except ValueError:
        return False
    return any(enabled(pair.get('value')) for entry in cib.iterfind('configuration/nodes/node')
               if entry.get('uname') == node for pair in entry.iter('nvpair') if pair.get('name') == 'standby')


def read_auto_state():
    try:
        value = cluster_setup.protected(AUTO_STATE, private=True)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        return dict(suspended=0)  # Unreadable state never permits a move.
    return value if isinstance(value, dict) else dict(suspended=0)


def write_auto_state(value):
    if value != read_auto_state():
        atomic_write(AUTO_STATE, json.dumps(value), 0o600)


def planned_departure():
    """Maintenance moved the VIP on purpose. Its lock kept the timer from seeing that, so say it here."""
    write_auto_state({key: value for key, value in read_auto_state().items() if key != 'returned'})


def auto_status(values, now=None):
    """Read-only summary of automatic return for the status step."""
    enabled, delay = auto_settings(values)
    state = read_auto_state()
    report = dict(enabled=enabled, delayMinutes=delay)
    if 'suspended' in state:
        report['suspended'] = True
    if type(state.get('clearSince')) is int and delay:
        report['returnAfter'] = state['clearSince'] + delay * 60
    return report


def auto(values, now=None):
    """One timer tick on A: track a continuous healthy window and return the VIP at its end."""
    now = int(time.time() if now is None else now)
    enabled, delay = auto_settings(values)
    if not enabled or not cluster.reserved():
        return dict(enabled=enabled, action='none')
    if delay is None:
        return dict(enabled=True, action='invalid-delay')
    try:
        operation, plan = primary(None)
    except (StepRefused, OSError, ValueError, KeyError):
        return dict(enabled=True, action='not-node-a')
    first, second = (node['name'] for node in plan['nodes'])
    state = read_auto_state()
    if 'suspended' in state:
        return dict(enabled=True, action='remains-suspended')  # Reported once, when it started.
    owners, online, failures = observe()
    if owners != [second]:
        if owners == [first]:
            write_auto_state({key: value for key, value in state.items() if key == 'returned'})
        else:
            write_auto_state({key: value for key, value in state.items() if key != 'clearSince'})
        return dict(enabled=True, action='none')
    cib = cluster_maintenance.query()
    returned = state.get('returned')
    if type(returned) is int and 0 <= now - returned < BOUNCE and not planned(cib, first):
        write_auto_state(dict(suspended=now, returned=returned))
        native.audit('cluster_vip_auto_return_suspended', operation)
        return dict(enabled=True, action='suspended')
    found = [code for code, _ in blockers(plan, cib, online, failures, cluster_status.evidence())]
    if not policy_current(values, now):
        found.append('policy-not-current')
    since = pacemaker_since()
    if since is None:
        found.append('a-start-unknown')
    if found:
        write_auto_state({key: value for key, value in state.items() if key != 'clearSince'})
        return dict(enabled=True, action='waiting', blocked=found)
    clear = state.get('clearSince')
    # Checks from before the last start of A do not count towards the window.
    if type(clear) is not int or clear > now or clear < since:
        write_auto_state({**state, 'clearSince': now})
        return dict(enabled=True, action='waiting', returnAfter=now + delay * 60)
    if now - clear < delay * 60:
        return dict(enabled=True, action='waiting', returnAfter=clear + delay * 60)
    try:
        result = return_to_a(operation, ('cluster_vip_auto_return_requested', 'cluster_vip_auto_returned'))
    except StepRefused:
        # Something changed during the move; require an administrator to look first.
        write_auto_state(dict(suspended=now))
        native.audit('cluster_vip_auto_return_suspended', operation)
        raise
    write_auto_state(dict(returned=now))
    return dict(enabled=True, action='returned', **result)


def env_values():
    from dotenv import dotenv_values
    return dotenv_values(ENV, interpolate=False) if ENV.is_file() else {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('status', 'return-to-a', 'auto'))
    parser.add_argument('--operation', help='Setup operation ID; read from the local checkpoint by default.')
    args = parser.parse_args(argv)
    try:
        install.require_linux_root('VIP return')
        if args.step == 'status':
            result = status(args.operation)
        elif args.step == 'auto':
            values = env_values()
            if not auto_settings(values)[0]:
                return 0  # Disabled: stay silent on every tick.
            try:
                with install.maintenance_lock():
                    result = auto(values)
            except TimeoutError:
                return 0  # Maintenance in progress; try again on the next tick.
            if result['action'] in ('returned', 'suspended', 'invalid-delay'):
                print(json.dumps(result), flush=True)
            return 0
        else:
            with install.maintenance_lock():
                result = return_to_a(args.operation)
                if result['changed'] or 'suspended' in read_auto_state():
                    write_auto_state({})  # An administrator's return ends a suspension.
        print(json.dumps(result, indent=2))
        return 0
    except StepRefused as exc:
        print(f'Step refused: {exc}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('VIP return stopped. Run the status step and review the cluster.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
