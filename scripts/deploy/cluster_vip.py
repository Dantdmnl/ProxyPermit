"""Return the VIP of a protected cluster to node A with one explicit, checked action.

After a failover the VIP deliberately stays on B: resource stickiness prevents
it from moving back and forth while A is unstable. Run this on node A as root
from the active release once A is healthy again.

  status       Read-only: where the VIP runs and what blocks a return.
  return-to-a  Move the VIP to A only when the cluster is fully protected,
               both nodes are online, A has no recorded VIP failure and its
               proxy passes the health check. A temporary location rule is
               always removed again, whatever the outcome.
"""
import argparse
import json
import subprocess
import time
from xml.etree import ElementTree as ET

from app.core import cluster_lease, cluster_setup
from app.core.cluster_evidence import RESOURCE, enabled, xml
from scripts.deploy import cluster_bootstrap as bootstrap, cluster_maintenance, cluster_native as native, cluster_status, install
from scripts.deploy.cluster_replace import CREDENTIAL, StepRefused, duplicate_properties

RULE = 'proxypermit-return-a'
HEALTH = '/etc/keepalived/proxypermit-health'
TIMEOUT = 90
UNAVAILABLE = ('standby', 'maintenance', 'unclean', 'pending', 'shutdown')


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
                  leftoverRule=cib.find(f".//rsc_location[@id='{RULE}']") is not None)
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


def return_to_a(operation=None):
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
    native.audit('cluster_vip_return_requested', operation)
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
    native.audit('cluster_vip_returned', operation)
    return dict(operation=operation, owner=first, changed=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('status', 'return-to-a'))
    parser.add_argument('--operation', help='Setup operation ID; read from the local checkpoint by default.')
    args = parser.parse_args(argv)
    try:
        install.require_linux_root('VIP return')
        if args.step == 'status':
            result = status(args.operation)
        else:
            with install.maintenance_lock():
                result = return_to_a(args.operation)
        print(json.dumps(result, indent=2))
        return 0
    except StepRefused as exc:
        print(f'Step refused: {exc}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('VIP return stopped. Run the status step and review the cluster.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
