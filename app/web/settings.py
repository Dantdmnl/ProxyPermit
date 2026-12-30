"""Authenticated account administration and local authenticator enrollment."""
import hashlib
import base64
import io
import ipaddress
import json
import os
import re
import secrets
import shlex
import socket
import subprocess
import time
from pathlib import Path

import pyotp
import segno
from flask import Blueprint, jsonify, render_template, request, session
from ..core.management_tls import status as management_tls_status
from ..core.management_https import available as https_control_available
from werkzeug.security import generate_password_hash

from ..core.accounts import ROLES, account_for, account_role, admin_count, consume_totp, is_company, is_shared, load_accounts, matching_totp_step
from ..core.files import file_lock
from ..core.access_safety import read_profile
from ..core import cluster, cluster_setup, cluster_topology
from ..core.ha import HA_SETUP_ENV, HA_SETUP_REQUEST, HA_SETUP_RESULT, ha_firewall_rules, ha_proxy_config, ha_setup_firewall_rules, ha_topology, setup_revision
from ..core.tinyproxy import ConfigError, atomic_write
from .proxy import activation_supported, ha_enabled, has_pending_changes, managed_ha
from . import ha_replication
from .ha_network import discover_network
from .settings_overview import recommended_steps

HA_RETIRE_COMMAND = ('/usr/bin/sudo', '-n', '/usr/bin/systemctl', 'start', 'proxypermit-ha-retire.service')
HA_SETUP_COMMAND = ('/usr/bin/sudo', '-n', '/usr/bin/systemctl', 'start', '--no-block', 'proxypermit-ha-setup.service')


def ha_setup_available():
    return (not cluster.reserved() and not ha_enabled() and activation_supported()
            and Path('/etc/systemd/system/proxypermit-ha-setup.service').is_file())


def setup_topology(data):
    code = data.get('joinCode', '')
    if code:
        if not isinstance(code, str) or len(code) > 2048:
            raise ValueError('Invalid HA pairing code.')
        invite = json.loads(code)
        topology = invite.get('topology') if isinstance(invite, dict) else None
        if not isinstance(topology, dict):
            raise ValueError('Create a new pairing code on the primary node.')
        topology = ha_topology('b', data.get('interface'), topology.get('nodeA'), topology.get('nodeB'),
                               topology.get('vip'), topology.get('clients'), topology.get('vrid'))
        cluster = '/'.join((topology['nodeA'], topology['nodeB'], topology['vip'].split('/')[0]))
        ha_replication.parse_pairing_code(code, cluster)
        return topology
    if data.get('node') != 'a':
        raise ValueError('Create a primary cluster or join using its pairing code.')
    keys = ('interface', 'nodeA', 'nodeB', 'vip', 'clients', 'vrid')
    if any(not isinstance(data.get(key), str) or len(data[key]) > 64 for key in keys):
        raise ValueError('Invalid input.')
    return ha_topology('a', *(data[key].strip() for key in keys[:-1]), int(data['vrid']))


def setup_fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def ha_retirement_available():
    return (not cluster.reserved() and managed_ha() and Path('/etc/proxypermit/ha-firewall.json').is_file()
            and Path('/etc/systemd/system/proxypermit-ha-retire.service').is_file())


def secure_access():
    if request.is_secure:
        return True
    try:
        return ipaddress.ip_address(request.remote_addr or '').is_loopback
    except ValueError:
        return False


def register_settings(app, requires_auth, authenticated, paths, reauthenticate, audit, service_status):
    settings = Blueprint('settings', __name__)

    @settings.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    def cluster_web_available():
        return bool(session.get('user') and secure_access() and managed_ha() and activation_supported()
                    and not cluster.reserved() and cluster_setup.web_enabled())

    def settings_csrf_valid():
        token = session.get('settings_csrf', '')
        supplied = request.headers.get('X-CSRF-Token', '')
        return bool(token and supplied.isascii() and secrets.compare_digest(token, supplied))

    @settings.get('/api/settings/diagnostics')
    @requires_auth
    def diagnostics():
        if not session.get('user') or not app.extensions['has_permission']('admin'):
            return jsonify(error='A system administrator session is required.'), 403
        evidence = cluster.read_status()
        # Export only normalized status fields. Do not serialize raw runtime files or logs.
        fields = ('state', 'checked', 'validFor', 'owners', 'quorate', 'witnessConnected',
                  'fencingConfigured', 'fencingReady', 'policySafe', 'localFencingCredential', 'waitingForAll',
                  'evidenceUnavailable', 'standby', 'ownerLost')
        service = service_status()
        running = service.get('running') if not service.get('error') else None
        response = jsonify(schema=1, capturedAt=int(time.time()),
                           mode='ha' if ha_enabled() else 'standalone',
                           tinyproxyRunning=running if type(running) is bool else None,
                           protection={key: evidence[key] for key in fields if key in evidence})
        response.headers['Content-Disposition'] = 'attachment; filename="proxypermit-diagnostics.json"'
        return response

    @settings.get('/api/settings/cluster-readiness')
    @requires_auth
    def cluster_readiness():
        if cluster.reserved():
            status = cluster.read_status(include_migration=True)
            reference = cluster.migration_reference(status.get('operation'), status.get('planHash'))
            return jsonify(state='migration', phase=status.get('migrationPhase'), validFor=status.get('validFor', 0), **reference)
        web = cluster_web_available()
        readiness = cluster_setup.read_readiness(include_plan=web)
        if web:
            app.extensions['settle_operations'](force=True)
            readiness.update(webAvailable=True, job=cluster_setup.web_result())
        return jsonify(readiness)

    @settings.post('/api/settings/cluster-plan/preview')
    @requires_auth
    def preview_cluster_plan():
        if not session.get('user') or not secure_access() or not managed_ha() or cluster.reserved():
            return jsonify(error='Protected HA planning is unavailable on this node.'), 403
        if not settings_csrf_valid():
            return jsonify(error='Session expired. Reload the page.'), 403
        try:
            body = request.stream.read(4097) if request.is_json else b''
            data = json.loads(body) if len(body) <= 4096 else None
        except (ValueError, RecursionError):
            data = None
        keys = ('nodeAName', 'nodeBName', 'nodeATarget', 'nodeBTarget', 'witness', 'fenceAddress')
        imported = isinstance(data, dict) and set(data) == {'plan'}
        try:
            if imported:
                plan = cluster_setup.validate_plan(data['plan'])
                if plan['platform'] != 'proxmox':
                    raise ValueError('This workflow supports Proxmox plans only.')
            else:
                if not isinstance(data, dict) or set(data) != set(keys) or any(
                        not isinstance(data[key], str) or len(data[key]) > 128 for key in keys):
                    return jsonify(error='Enter two hostnames, two distinct VM IDs, and two infrastructure IPv4 addresses.'), 400
                nodes = [dict(name=data[f'node{node}Name'].strip(), target=data[f'node{node}Target'].strip(),
                              address=os.environ[f'NODE{index}_ADDRESS']) for index, node in enumerate(('A', 'B'))]
                plan = cluster_setup.validate_plan(dict(version=1, platform='proxmox', nodes=nodes,
                    witness=data['witness'].strip(), fenceAddress=data['fenceAddress'].strip()))
            cluster_setup.require_installed_pair(plan, os.environ)
        except (KeyError, ValueError):
            if imported:
                return jsonify(error='This plan is invalid or does not match the configured HA pair.'), 400
            return jsonify(error='Check the hostnames, distinct VM IDs and infrastructure addresses. Use a separate witness and never use the virtual IP.'), 400
        fingerprint = cluster_setup.plan_hash(plan)
        readiness = {}
        firewall_preview = []
        if cluster_web_available():
            role = os.getenv('PROXYPERMIT_HA_NODE')
            if role not in ('a', 'b') or plan['nodes'][0 if role == 'a' else 1]['name'] != socket.gethostname().split('.')[0]:
                return jsonify(error='The local hostname in the plan does not match this node.'), 400
            interface = os.getenv('PROXYPERMIT_HA_INTERFACE', '')
            if re.fullmatch(r'[A-Za-z0-9_.:-]{1,15}', interface):
                firewall_preview = [shlex.join(['ufw', *rule]) for rule in cluster_topology.firewall_rules(plan, role, interface)]
            readiness = cluster_setup.read_readiness()
        expected = readiness.get('planRevision')
        can_stage = cluster_setup.plan_revision(expected) and readiness.get('planLocked') is not True
        if can_stage:
            session['cluster_plan_review'] = dict(planHash=fingerprint, expected=expected, reviewed=int(time.time()))
        else:
            session.pop('cluster_plan_review', None)
        return jsonify(plan=plan, planHash=fingerprint, canStage=can_stage, firewallPreview=firewall_preview)

    @settings.post('/api/settings/cluster-plan/jobs')
    @requires_auth
    def queue_cluster_plan():
        if not cluster_web_available():
            return jsonify(error='Local cluster preparation is unavailable on this node.'), 403
        if not settings_csrf_valid():
            return jsonify(error='Session expired. Reload the page.'), 403
        try:
            body = request.stream.read(8193) if request.is_json else b''
            data = json.loads(body) if len(body) <= 8192 else None
        except (ValueError, RecursionError):
            data = None
        if (not isinstance(data, dict) or data.get('action') not in cluster_setup.WEB_ACTIONS
                or data.get('confirmed') is not True or not cluster_setup.plan_revision(data.get('planHash'))
                or not data['planHash']):
            return jsonify(error='Review the cluster plan and confirm the local change first.'), 400
        action, fingerprint = data['action'], data['planHash']
        expected = fingerprint
        plan = None
        try:
            if action == 'stage':
                review = session.get('cluster_plan_review') or {}
                plan = cluster_setup.validate_plan(data.get('plan'))
                cluster_setup.require_installed_pair(plan, os.environ)
                if (plan['platform'] != 'proxmox' or review.get('planHash') != fingerprint
                        or cluster_setup.plan_hash(plan) != fingerprint or not cluster_setup.plan_revision(review.get('expected'))
                        or not 0 <= time.time() - review.get('reviewed', 0) < 600):
                    raise ValueError('Invalid reviewed plan.')
                expected = review['expected']
            elif cluster_setup.read_readiness().get('planRevision') != fingerprint:
                raise ValueError('A different local plan is staged.')
        except (ValueError, TypeError, RecursionError):
            return jsonify(error='The reviewed cluster plan expired or changed. Review it again.'), 409

        actor = session['user']
        path, _ = paths()
        account = account_for(path, actor) if path else None
        if not account or account_role(account) != 'admin' or not isinstance(account.get('revision'), str):
            return jsonify(error='Authentication required'), 403
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            with file_lock(str(cluster_setup.WEB_REQUEST) + '.lock'):
                service = subprocess.run(('/usr/bin/systemctl', 'show', '--property=ActiveState', '--value',
                    cluster_setup.WEB_UNIT), check=True, capture_output=True, text=True, timeout=3)
                if service.stdout.strip() not in ('inactive', 'failed'):
                    return jsonify(error='Local cluster preparation is already queued or running.'), 409
                pending = cluster_setup.WEB_REQUEST
                try:
                    if time.time() - pending.lstat().st_mtime <= cluster_setup.REQUEST_AGE:
                        return jsonify(error='Local cluster preparation is already queued or running.'), 409
                    pending.unlink()
                except FileNotFoundError:
                    pass
                identifier = secrets.token_hex(16)
                job = dict(id=identifier, action=action, plan=plan, expected=expected, username=actor,
                           accountRevision=account['revision'], created=int(time.time()))
                atomic_write(pending, json.dumps(job), 0o600)
                try:
                    audit('cluster_web_preparation_queued', request_id=identifier, action=action, plan_hash=fingerprint)
                    subprocess.run(cluster_setup.WEB_COMMAND, check=True, capture_output=True, timeout=5)
                except subprocess.TimeoutExpired:
                    pass  # systemd may have accepted the job before the connection timed out.
                except (OSError, subprocess.SubprocessError):
                    pending.unlink(missing_ok=True)
                    raise
                app.extensions['track_operation'](identifier, 'cluster_web_preparation', action)
            if action == 'stage':
                session.pop('cluster_plan_review', None)
            return jsonify(id=identifier), 202
        except (OSError, ValueError, TimeoutError, subprocess.SubprocessError):
            return jsonify(error='Local cluster preparation could not be started. Check the system service.'), 409

    @settings.get('/settings')
    def page():
        path, session_state = paths()
        actor = session.get('user')
        if not authenticated():
            return render_template('signin.html', destination='/settings'), 403
        if not actor:
            return render_template('settings.html', sign_in=True), 403
        accounts = load_accounts(path) if path else {}
        can_admin = app.extensions['has_permission']('admin')
        if not can_admin:
            accounts = {actor: accounts[actor]} if actor in accounts else {}
        access_safety, editable = read_profile(), bool(path and secure_access() and os.access(path.parent, os.W_OK))
        overview = recommended_steps(session_state, accounts, actor, editable=editable, access_safety=access_safety) if can_admin else {}
        return render_template('settings.html', access_safety=access_safety, overview=overview, actor=actor, accounts=accounts, account_roles={name: account_role(account) for name, account in accounts.items()},
                               management_tls=management_tls_status(),
                               https_control=bool(can_admin and secure_access() and https_control_available()),
                               editable=editable,
                               ha_enabled=ha_enabled(), managed_ha=managed_ha(),
                               cluster_reserved=cluster.reserved(),
                               cluster_web_available=bool(can_admin and cluster_web_available()),
                               cluster_local_role=os.getenv('PROXYPERMIT_HA_NODE'),
                               cluster_local_name=socket.gethostname().split('.')[0] if can_admin else '',
                               cluster_plan_addresses=[os.getenv('NODE0_ADDRESS', ''), os.getenv('NODE1_ADDRESS', '')] if can_admin else [],
                               ha_policy_role=os.getenv('PROXYPERMIT_HA_NODE') if managed_ha() and secure_access() and activation_supported() else None,
                               ha_policy_csrf=session.setdefault('proxy_csrf', secrets.token_urlsafe(32)) if managed_ha() else None,
                               ha_retire_available=bool(can_admin and path and secure_access() and ha_retirement_available()),
                               ha_setup_available=bool(can_admin and path and secure_access() and ha_setup_available()),
                               csrf=session.setdefault('settings_csrf', secrets.token_urlsafe(32)))

    @settings.get('/api/settings/ha/network')
    @requires_auth
    def ha_network():
        if not session.get('user') or not secure_access():
            return jsonify(error='Use HTTPS or a local SSH tunnel for HA policy transfer.'), 403
        try:
            return jsonify(networks=discover_network())
        except (OSError, ValueError, subprocess.SubprocessError):
            return jsonify(error='Network detection is unavailable. Enter the network settings manually.'), 503

    @settings.post('/api/settings/ha/preview')
    @requires_auth
    def preview_ha():
        if not session.get('user'):
            return jsonify(error='Authentication required'), 403
        csrf = session.get('settings_csrf', '')
        supplied = request.headers.get('X-CSRF-Token', '')
        if not csrf or not supplied.isascii() or not secrets.compare_digest(csrf, supplied):
            return jsonify(error='Session expired. Reload the page.'), 403
        data = request.get_json(silent=True)
        if ha_setup_available() and secure_access():
            try:
                if not isinstance(data, dict):
                    raise ValueError('Invalid input.')
                topology = setup_topology(data)
                config = Path(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))
                filters = Path(os.getenv('WHITELIST_PATH', '/etc/tinyproxy/whitelist.txt'))
                if has_pending_changes(filters):
                    raise ValueError('Publish or discard saved drafts before HA setup.')
                ha_proxy_config(config.read_text(encoding='utf-8-sig'), topology)
                revision = setup_revision(config, filters)
                session['ha_setup_plan'] = dict(revision=revision, fingerprint=setup_fingerprint(data), created=int(time.time()))
                return jsonify(topology=topology, firewallRules=ha_setup_firewall_rules(topology),
                               canApply=True, revision=revision)
            except (ValueError, ConfigError, TypeError, KeyError, OSError):
                return jsonify(error='Cannot prepare HA setup. Check the pairing code, network settings, and saved drafts.'), 400
        keys = ('node', 'interface', 'nodeA', 'nodeB', 'vip', 'clients', 'vrid')
        if not isinstance(data, dict) or any(not isinstance(data.get(key), str) or len(data[key]) > 64 for key in keys):
            return jsonify(error='Invalid input.'), 400
        try:
            vrid = data['vrid']
            if not vrid.isascii() or not vrid.isdecimal() or not 1 <= int(vrid) <= 255:
                raise ValueError('Choose a restricted client network and a VRRP ID between 1 and 255.')
            topology = ha_topology(*(data[key].strip() for key in keys[:-1]), int(vrid))
        except (ipaddress.AddressValueError, ipaddress.NetmaskValueError):
            return jsonify(error='Enter valid IPv4 addresses and network prefixes.'), 400
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(topology=topology, firewallRules=ha_firewall_rules(topology))

    @settings.post('/api/settings/ha/setup')
    @requires_auth
    def apply_ha_setup():
        path, _ = paths()
        if not path or not secure_access() or not ha_setup_available() or not session.get('user'):
            return jsonify(error='HA setup is unavailable on this node.'), 403
        csrf, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not csrf or not supplied.isascii() or not secrets.compare_digest(csrf, supplied):
            return jsonify(error='Session expired. Reload the page.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('confirmed') is not True or not isinstance(data.get('plan'), dict):
            return jsonify(error='Review and confirm the HA setup plan first.'), 400
        approved = session.get('ha_setup_plan', {})
        if (data.get('revision') != approved.get('revision') or setup_fingerprint(data['plan']) != approved.get('fingerprint')
                or time.time() - approved.get('created', 0) > 300):
            return jsonify(error='The HA setup plan expired or changed. Review it again.'), 409
        password, otp = data.get('password'), data.get('otp', '')
        if not isinstance(password, str) or len(password) > 256 or not isinstance(otp, str) or len(otp) > 6:
            return jsonify(error='Invalid input.'), 400
        app.extensions['confirm_with_radius'](password)
        with file_lock(str(path) + '.lock'):
            account = load_accounts(path).get(session['user'])
            if not account or not authenticated():
                return jsonify(error='Authentication required'), 403
            error, _ = reauthenticate(session['user'], account, password, otp)
        if error is not None:
            return error
        try:
            topology = setup_topology(data['plan'])
            with file_lock(str(HA_SETUP_REQUEST) + '.lock'):
                try:
                    if time.time() - HA_SETUP_REQUEST.lstat().st_mtime <= 300:
                        return jsonify(error='HA setup is already running.'), 409
                    HA_SETUP_REQUEST.unlink()  # The helper never picked it up, and refuses it by now.
                except FileNotFoundError:
                    pass
                if HA_SETUP_RESULT.is_file():
                    previous = json.loads(HA_SETUP_RESULT.read_text())
                    if previous.get('phase') in ('queued', 'running', 'activating') and time.time() - HA_SETUP_RESULT.stat().st_mtime < 330:
                        return jsonify(error='HA setup is already running.'), 409
                identifier = secrets.token_hex(16)
                atomic_write(HA_SETUP_REQUEST, json.dumps(dict(id=identifier, topology=topology,
                    revision=approved['revision'], created=int(time.time()), joinCode=data['plan'].get('joinCode', ''))))
                # The helper writes its own result. An application-owned initial record is only a progress indicator.
                atomic_write(HA_SETUP_RESULT, json.dumps(dict(id=identifier, phase='queued')), 0o644)
                try:
                    subprocess.run(HA_SETUP_COMMAND, check=True, capture_output=True, timeout=10)
                except subprocess.TimeoutExpired:
                    # The service may already have been queued. Keep its request and
                    # concurrency guard intact; the status endpoint reports the outcome.
                    pass
                except (OSError, subprocess.SubprocessError):
                    HA_SETUP_REQUEST.unlink(missing_ok=True)
                    HA_SETUP_RESULT.unlink(missing_ok=True)
                    raise
            session.pop('ha_setup_plan', None)
            audit('ha_setup_requested', setup_id=identifier, node=topology['node'])
            app.extensions['track_operation'](identifier, 'ha_setup', 'setup')
            return jsonify(success=True, id=identifier), 202
        except (ValueError, OSError, TimeoutError, subprocess.SubprocessError):
            return jsonify(error='HA setup could not be started. Check the host service log.'), 409

    @settings.get('/api/settings/ha/setup-status')
    @requires_auth
    def ha_setup_status():
        app.extensions['settle_operations'](force=True)
        try:
            state = json.loads(HA_SETUP_RESULT.read_text()) if HA_SETUP_RESULT.is_file() else dict(phase='idle')
            if (state.get('phase') in ('queued', 'running', 'activating')
                    and time.time() - HA_SETUP_RESULT.stat().st_mtime > 420):
                state = {**state, 'phase': 'failed', 'error': 'HA setup failed. Check the host service log.'}
            return jsonify(state)
        except (OSError, ValueError):
            return jsonify(error='Cannot read HA setup status.'), 500

    @settings.post('/api/settings/ha/retire')
    @requires_auth
    def retire_ha():
        path, _ = paths()
        actor = session.get('user')
        if not path or not actor or not secure_access() or not ha_retirement_available():
            return jsonify(error='HA retirement is unavailable on this node.'), 403
        csrf = session.get('settings_csrf', '')
        supplied = request.headers.get('X-CSRF-Token', '')
        if not csrf or not supplied.isascii() or not secrets.compare_digest(csrf, supplied):
            return jsonify(error='Session expired. Reload the page.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('confirmed') is not True:
            return jsonify(error='Confirm that the peer is serving the virtual IP.'), 400
        password, otp = data.get('password'), data.get('otp', '')
        if not isinstance(password, str) or len(password) > 256 or not isinstance(otp, str) or len(otp) > 6:
            return jsonify(error='Invalid input.'), 400
        app.extensions['confirm_with_radius'](password)
        with file_lock(str(path) + '.lock'):
            account = load_accounts(path).get(actor)
            if not account or not authenticated():
                return jsonify(error='Authentication required'), 403
            error, _ = reauthenticate(actor, account, password, otp)
        if error is not None:
            return error
        try:
            subprocess.run(HA_RETIRE_COMMAND, check=True, capture_output=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            audit('ha_retire_failed', level='warning')
            return jsonify(error='HA retirement failed. Check the retirement service log on the host.'), 409
        audit('ha_node_retired')
        return jsonify(success=True)

    @settings.post('/api/settings/accounts')
    @requires_auth
    def change():
        path, state = paths()
        actor = session.get('user')
        if not path or not actor or not secure_access() or not os.access(path.parent, os.W_OK):
            return jsonify(error='Browser-based account management is unavailable here.'), 403
        csrf = session.get('settings_csrf', '')
        supplied = request.headers.get('X-CSRF-Token', '')
        if not csrf or not supplied.isascii() or not secrets.compare_digest(csrf, supplied):
            return jsonify(error='Session expired. Reload the page.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='Invalid input.'), 400
        action = data.get('action')
        if action not in ('create', 'remove', 'role', 'password', 'totp-start', 'totp-confirm', 'totp-disable'):
            return jsonify(error='Invalid input.'), 400
        pending = state.with_name('enroll-' + hashlib.sha256(actor.encode()).hexdigest() + '.json')
        target = data.get('username') if action in ('create', 'remove', 'role') else actor
        company = action == 'remove' and isinstance(target, str) and is_company(account_for(path, target))
        if not isinstance(target, str) or not (company or re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', target)):
            return jsonify(error='Enter a valid username.'), 400
        requested_role = data.get('role', 'monitor')
        if action in ('create', 'role') and (not isinstance(requested_role, str) or requested_role not in ROLES):
            return jsonify(error='Choose a valid role.'), 400
        new_password = data.get('newPassword')
        if action in ('create', 'password') and (
            not isinstance(new_password, str) or not 12 <= len(new_password) <= 256
        ):
            return jsonify(error='Use a password of 12–256 characters.'), 400
        if action in ('create', 'remove', 'role'):
            app.extensions['confirm_with_radius'](data.get('password'))
        try:
            with file_lock(str(path) + '.lock'):
                accounts = load_accounts(path)
                current = accounts.get(actor)
                if not current or current['revision'] != session.get('account_revision'):
                    return jsonify(error='Session expired. Reload the page.'), 401
                if action in ('create', 'remove', 'role') and account_role(current) != 'admin':
                    audit('permission_denied', required='admin', target_account=target)
                    return jsonify(error='Your role does not permit this action.'), 403
                if is_company(current) and target == actor:
                    return jsonify(error='Your organization manages this account.'), 409
                if action == 'role' and is_company(accounts.get(target)):
                    return jsonify(error='Your organization manages this account.'), 409
                if action != 'create' and is_shared(accounts.get(target)) and os.getenv('PROXYPERMIT_HA_NODE') == 'b':
                    return jsonify(error='Node A manages this account. Change it there.'), 409
                step = None
                if action != 'totp-confirm':
                    error, step = reauthenticate(actor, current, data.get('password'), data.get('otp'))
                    if error:
                        return error
                if action == 'totp-start':
                    if 'totp_secret' in current:
                        return jsonify(error='2FA is already enabled.'), 409
                    secret = pyotp.random_base32()
                    token = secrets.token_urlsafe(24)
                    atomic_write(pending, json.dumps(dict(secret=secret, token=token, revision=current['revision'],
                                                          expires=time.time() + 300)))
                    session['settings_enrollment'] = token
                    uri = pyotp.TOTP(secret).provisioning_uri(name=actor, issuer_name='ProxyPermit')
                    image = io.BytesIO()
                    segno.make_qr(uri).save(image, kind='png', scale=5)
                    return jsonify(secret=secret, qr='data:image/png;base64,' + base64.b64encode(image.getvalue()).decode('ascii'))
                if action == 'totp-confirm':
                    if not pending.is_file() or not session.get('settings_enrollment'):
                        return jsonify(error='Start 2FA setup again.'), 409
                    setup = json.loads(pending.read_text(encoding='utf-8'))
                    if (setup['token'] != session['settings_enrollment'] or setup['revision'] != current['revision']
                            or setup['expires'] < time.time() or setup.get('attempts', 0) >= 5 or 'totp_secret' in current):
                        return jsonify(error='Start 2FA setup again.'), 409
                    step = matching_totp_step(setup['secret'], data.get('code'))
                    if step is None:
                        setup['attempts'] = setup.get('attempts', 0) + 1
                        atomic_write(pending, json.dumps(setup))
                        return jsonify(error='The authenticator code is incorrect.'), 400
                    current['totp_secret'] = setup['secret']
                elif action == 'totp-disable':
                    if 'totp_secret' not in current:
                        return jsonify(error='2FA is already disabled.'), 409
                    del current['totp_secret']
                elif action == 'create':
                    if target in accounts:
                        return jsonify(error='This account already exists.'), 409
                    accounts[target] = {'password_hash': generate_password_hash(new_password),
                                        'revision': secrets.token_hex(16), 'role': requested_role}
                elif action in ('remove', 'role'):
                    if target == actor or target not in accounts:
                        return jsonify(error='This account cannot be removed.'), 409
                    if (not is_company(accounts[target]) and account_role(accounts[target]) == 'admin' and admin_count(accounts) <= 1
                            and (action == 'remove' or requested_role != 'admin')):
                        return jsonify(error='Keep at least one system administrator.'), 409
                    if action == 'remove':
                        del accounts[target]
                    else:
                        accounts[target]['role'] = requested_role
                        accounts[target]['revision'] = secrets.token_hex(16)
                else:
                    current['password_hash'] = generate_password_hash(new_password)
                if target in accounts:
                    accounts[target].pop('shared', None)  # Only still set after this node stopped being node B.
                if target == actor:
                    current['revision'] = secrets.token_hex(16)
                    if step is not None and 'totp_secret' in current:
                        consume_totp(state.with_name('totp-steps.json'), actor, current['revision'], step)
                atomic_write(path, json.dumps(accounts, indent=2))
                if target == actor:
                    session['account_revision'] = current['revision']
                    session.pop('settings_enrollment', None)
                    try:
                        pending.unlink(missing_ok=True)
                    except OSError:
                        app.logger.warning('Could not remove expired 2FA enrollment')
        except (OSError, ValueError):
            app.logger.exception('Account update failed')
            return jsonify(error='The account change failed.'), 503
        audit('account_' + action.replace('-', '_'), target_account=target, target_role=requested_role if action in ('create', 'role') else None)
        return jsonify(success=True)

    app.register_blueprint(settings)
