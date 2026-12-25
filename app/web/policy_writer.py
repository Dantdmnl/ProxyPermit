"""Temporary rule management on node B: request it, return the rules to A and settle conflicts.

Node B offers its rules through the internal HA endpoint of A. That endpoint only stores
the offer; ``process_offer`` runs in its own service on A, which may restart Tinyproxy.
"""
import hashlib
import json
import os
import re
import secrets
import subprocess
import time

from flask import Blueprint, jsonify, request, session

from ..core import cluster, ha_certificates, policy_writer as control
from ..core.accounts import account_for, account_role
from ..core.files import file_lock
from ..core.filter_history import differences
from ..core.filter_lists import generated_part, own_part
from ..core.ha_policy import MAX_TRANSFER, baseline
from ..core.tinyproxy import ConfigError, TinyproxyConfigStore, atomic_write
from . import ha_replication as replication

A_WAITING = 'Node A stays read only until the cluster confirms that it manages the filter rules.'
B_STANDBY = 'Publish shared proxy policy on the primary HA node.'
# A claim that was never recorded gives way after this time.
CLAIM_AGE = 180
PROTOCOL = 1


def digest(filters):
    return hashlib.sha256(filters.encode('utf-8')).hexdigest()


def local_writer():
    """True while node B may change the filter rules."""
    takeover = replication.read_state('takeover') or {}
    return control.may_write('b', control.read(), offered=takeover.get('offered'))


def primary_waits():
    return cluster.reserved() and not control.may_write('a', control.read())


def queue(value):
    """Hand a request to the fixed root job."""
    atomic_write(control.REQUEST, json.dumps(value), 0o600)
    try:
        subprocess.run(control.COMMAND, check=True, capture_output=True, timeout=5)
    except subprocess.TimeoutExpired:
        pass  # The job may already have started; its own status decides.
    except (OSError, subprocess.SubprocessError):
        control.REQUEST.unlink(missing_ok=True)
        raise


def pending():
    """A request the job never picked up gives way after two minutes."""
    try:
        if time.time() - control.REQUEST.lstat().st_mtime <= 120:
            return True
        control.REQUEST.unlink()
    except FileNotFoundError:
        pass
    return False


def last_job():
    try:
        return control.result()
    except (OSError, ValueError):
        return None


def claiming(takeover, job):
    """The root job has the request, but the exported cluster state may not show its result yet."""
    if not takeover or takeover.get('recorded') or time.time() - takeover['created'] >= CLAIM_AGE:
        return False
    return not job or job['id'] != takeover['token'] or job['phase'] == 'running'


def request_release(token):
    with file_lock(str(control.REQUEST) + '.lock'):
        if not pending():
            queue(dict(id=secrets.token_hex(16), action='release', token=token, created=int(time.time())))


def receive_offer(data):
    """Node A, internal endpoint: keep an offer for the publishing job and report where it stands."""
    if (not isinstance(data, dict) or set(data) != {'token', 'base', 'filters', 'digest'}
            or any(not isinstance(value, str) for value in data.values())
            or not re.fullmatch(control.FORMATS['token'], data['token']) or not re.fullmatch(control.FORMATS['base'], data['base'])
            or len(data['filters'].encode('utf-8')) > MAX_TRANSFER - 1024 or digest(data['filters']) != data['digest']):
        raise ConfigError('Invalid rules offer.')
    state = control.read()
    if (not control.fresh(state) or not state['confirmed'] or state['owner'] != 'peer'
            or data['token'] != state['token'] or data['base'] != state['base']):
        return 'waiting'
    saved = replication.read_state('handback') or {}
    known = saved.get('token') == data['token'] and saved.get('digest') == data['digest']
    if known and saved.get('state') == 'conflict':
        return 'conflict'  # Only an administrator settles this.
    replication.write_state('handback-offer', data)
    return saved.get('state', 'received') if known else 'received'


def register_policy_writer(app, requires_auth, manager, accounts_path, audit, describe):
    from . import proxy, settings
    routes = Blueprint('policy_writer', __name__)
    tools = app.extensions['ha_policy_tools']

    def role():
        return os.getenv('PROXYPERMIT_HA_NODE') if proxy.managed_ha() and proxy.activation_supported() else None

    def live():
        config = proxy.config_store().path.read_text(encoding='utf-8-sig')
        return config, manager.whitelist_path.read_text(encoding='utf-8-sig')

    # Node B

    def obstacle(state):
        """Why this node may not take over now; root checks the cluster conditions again."""
        if not control.fresh(state):
            return 'cluster-unconfirmed'
        if state['obstacle']:
            return state['obstacle']
        applied, peer = replication.read_state('applied-policy'), replication.read_state('peer')
        if not peer or not applied:
            return 'no-policy'
        if peer.get('writerProtocol') != PROTOCOL:
            return 'peer-version'
        if (proxy.has_pending_changes(manager.whitelist_path)
                or proxy.policy_recovery_required(proxy.config_store(), TinyproxyConfigStore(manager.whitelist_path))):
            return 'pending-changes'
        return None if baseline(*live()) == applied['baseline'] else 'local-changes'

    def offer_rules(peer, takeover, previous):
        # Mark the offer first: a change waiting for the lock is then refused instead of lost.
        takeover = {**takeover, 'offered': time.time()}
        replication.write_state('takeover', takeover)
        with file_lock(str(manager.whitelist_path) + '.lock'):
            filters = live()[1]
        try:
            reply = replication.fetch_primary(
                ha_certificates.allowed_pins(peer), peer['key'], 'handback', previous['revision'] if previous else '',
                payload=dict(token=takeover['token'], base=takeover['base'], filters=filters, digest=digest(filters)))
            result = reply.get('state') if isinstance(reply, dict) else None
            if result not in ('waiting', 'received', 'accepted', 'blocked', 'conflict'):
                raise ConfigError('Invalid reply to the rules offer.')
        except (OSError, ValueError, KeyError, EOFError):
            result = 'unreachable'
        if result != takeover.get('result'):
            app.logger.info('Returning the filter rules to node A: %s.', result)
        replication.write_state('takeover', {**takeover, 'result': result})

    def standby_step(peer):
        """Part of the reconciliation on node B. True while B must not fetch the rules of A."""
        if not cluster.reserved():
            return False
        # Read the job first: a job that completes meanwhile must not make the older state look final.
        job = last_job()
        state, takeover = control.read(), replication.read_state('takeover')
        previous = replication.read_state('applied-policy')
        if state and state['owner'] == 'local':
            if not takeover or takeover.get('token') != state['token']:
                takeover = dict(token=state['token'], base=state['base'], created=int(time.time()))
            if not takeover.get('recorded'):
                takeover = {**takeover, 'recorded': True}
                replication.write_state('takeover', takeover)
            status = replication.read_state('replication-status') or {}
            replication.write_state('replication-status', {**status, 'state': 'pending', 'reason': 'local-writer',
                                                           'checked': int(time.time())})
            if control.fresh(state) and state['peerOnline']:
                offer_rules(peer, takeover, previous)
            return True
        if not takeover:
            return False
        phase = job['phase'] if job and job['id'] == takeover['token'] else None
        failed = phase == 'failed'
        recorded = takeover.get('recorded') or phase == 'complete'
        if not failed and not recorded and time.time() - takeover['created'] < CLAIM_AGE:
            return True  # The root job may still record it.
        if not control.fresh(state) or not state['confirmed'] or not state['quorate']:
            return True  # Without quorum, the end of the takeover is not certain.
        with file_lock(str(manager.whitelist_path) + '.lock'):
            current = baseline(*live())
            if previous and current != previous['baseline']:
                # The rules of A replace these, also when A kept its own; the activation keeps a backup.
                replication.write_state('applied-policy', {**previous, 'baseline': current, 'diverged': True})
        replication.delete_state('takeover')
        if not failed:
            audit('policy_takeover_finished', request_id=takeover['token'])
        return False

    app.extensions['ha_writer_step'] = standby_step

    # Node A

    def process_offer():
        if role() != 'a':
            return
        with file_lock(replication.state('handback-lock')):
            offer = replication.read_state('handback-offer')
            replication.delete_state('handback-offer')
            if not offer:
                return
            saved = replication.read_state('handback') or {}
            if saved.get('token') != offer['token']:
                saved = {}
            result = dict(token=offer['token'], base=offer['base'], digest=offer['digest'], accepted=saved.get('accepted'),
                          approved=saved.get('approved'))
            release = False
            with file_lock(str(manager.whitelist_path) + '.lock'):
                store, state = proxy.config_store(), control.read()
                if (proxy.policy_recovery_required(store, TinyproxyConfigStore(manager.whitelist_path))
                        or proxy.has_pending_changes(manager.whitelist_path)):
                    decision = 'blocked'
                else:
                    config, content = live()
                    current, offered = (replication.policy_revision(config, text) for text in (content, offer['filters']))
                    decision = control.handback(state, token=offer['token'], base=offer['base'], live=current,
                                                offered=offered, accepted=result['accepted'])
                    if decision == 'conflict' and result['approved'] == offer['digest']:
                        decision = 'accept'
                if decision == 'refuse':
                    return
                if decision == 'accept':
                    if current != offered:
                        filters, _ = tools['filter_store'](config)
                        tools['activate'](store, filters, config, content, config, offer['filters'])
                        proxy.record_published_policy(manager.whitelist_path, app.logger)
                        audit('policy_handback_accepted', request_id=offer['token'])
                    if (replication.read_state('published-policy') or {}).get('revision') != offered:
                        proxy.record_published_policy(manager.whitelist_path, app.logger)
                        if (replication.read_state('published-policy') or {}).get('revision') != offered:
                            raise ConfigError('The returned rules could not be recorded for replication.')
                    result.update(state='accepted', accepted=offered)
                elif decision == 'complete':
                    result['state'], release = 'accepted', True
                else:
                    result['state'] = decision
                    if decision == 'conflict':
                        result['filters'] = offer['filters']
                        audit('policy_handback_conflict', 'warning', request_id=offer['token'])
            replication.write_state('handback', result)
            if release:
                request_release(offer['token'])

    app.extensions['ha_policy_handback'] = process_offer

    # Console

    def summary(node):
        """What the overview shows about who manages the rules; None in the normal situation."""
        if not cluster.reserved():
            return None
        state, job = control.read(), last_job()
        admin = app.extensions['has_permission']('admin')
        if node == 'a':
            if state is None or (state['enforced'] and not state['confirmed']):
                return dict(state='waiting')
            if state['owner'] != 'peer':
                return None
            saved = replication.read_state('handback') or {}
            known = saved.get('state') if saved.get('token') == state['token'] else None
            return dict(state='conflict' if known == 'conflict' else 'returning' if state['peerOnline'] else 'peer',
                        blocked=known == 'blocked', since=state.get('created'), canResolve=admin)
        if state is None or not state['enforced'] or not replication.state('peer').is_file():
            return None
        takeover = replication.read_state('takeover')
        if state['owner'] == 'local':
            result = (takeover or {}).get('result')
            return dict(state='writer' if local_writer() else 'conflict' if result == 'conflict'
                        else 'returning' if state['peerOnline'] else 'paused', blocked=result == 'blocked',
                        since=state.get('created'))
        if claiming(takeover, job):
            return dict(state='starting')
        if state['peerOnline']:
            return None
        reason = obstacle(state)
        failed = job['error'] if job and job['action'] == 'claim' and job['phase'] == 'failed' and time.time() - job['created'] < 600 else None
        return dict(state='unavailable' if reason else 'available', reason=reason, failed=failed, canTakeOver=admin and not reason)

    def token():
        if 'proxy_csrf' not in session:
            session['proxy_csrf'] = secrets.token_urlsafe(32)
        return session['proxy_csrf']

    def overview(node):
        try:
            value = summary(node)
        except (OSError, ValueError, KeyError, TimeoutError):
            app.logger.warning('The policy writer status could not be read.')
            value = dict(state='unknown')
        if value and app.extensions['has_permission']('admin'):
            value['csrf'] = token()
            path = accounts_path()
            account = account_for(path, session.get('user')) if path else None
            value['otp'] = bool(account and 'totp_secret' in account)
        return value

    app.extensions['policy_writer_overview'] = overview

    @routes.before_request
    def protect():
        if request.method == 'GET':
            return None
        supplied, expected = request.headers.get('X-CSRF-Token', ''), session.get('proxy_csrf', '')
        if not expected or not supplied.isascii() or not secrets.compare_digest(expected, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        return None

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    def refused(node):
        if role() != node or not cluster.reserved():
            return jsonify(error='This action is not available on this HA node.'), 409
        if not session.get('user') or not settings.secure_access():
            return jsonify(error='Use HTTPS or a local SSH tunnel for this action.'), 403
        return None

    @routes.post('/api/policy-writer/takeover')
    @requires_auth
    def take_over():
        error = refused('b')
        if error:
            return error
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('confirmed') is not True:
            return jsonify(error='Review and confirm the takeover first.'), 400
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        path = accounts_path()
        account = account_for(path, session['user']) if path else None
        if not account or account_role(account) != 'admin':
            return jsonify(error='Authentication required'), 403
        try:
            # The reconciliation must not fetch rules of A between this check and the takeover.
            with file_lock(replication.state('pull-lock')), file_lock(str(control.REQUEST) + '.lock'):
                if pending() or claiming(replication.read_state('takeover'), last_job()):
                    return jsonify(error='A change of the rule manager is already in progress.'), 409
                reason = obstacle(control.read())
                if reason:
                    return jsonify(error='Node B cannot take over rule management now.', reason=reason), 409
                identifier, now = secrets.token_hex(16), int(time.time())
                base = replication.read_state('applied-policy')['revision']
                replication.write_state('takeover', dict(token=identifier, base=base, created=now))
                audit('policy_takeover_queued', 'warning', request_id=identifier)
                try:
                    queue(dict(id=identifier, action='claim', base=base, username=session['user'],
                               accountRevision=account['revision'], created=now))
                except (OSError, subprocess.SubprocessError):
                    replication.delete_state('takeover')
                    raise
                app.extensions['track_operation'](identifier, 'policy_writer', 'claim')
            return jsonify(id=identifier, queued=True), 202
        except (OSError, ValueError, KeyError, TimeoutError, subprocess.SubprocessError):
            return jsonify(error='The takeover could not be started. Review the system log.'), 409

    @routes.get('/api/policy-writer/conflict')
    @requires_auth
    def conflict():
        error = refused('a')
        if error:
            return error
        try:
            state, saved = control.read(), replication.read_state('handback') or {}
            if not state or state['owner'] != 'peer':
                return jsonify(error='Node B no longer manages the filter rules.'), 409
            offered = saved.get('filters') if saved.get('token') == state['token'] and saved.get('state') == 'conflict' else None
            here = live()[1]
            return jsonify(token=state['token'], digest=saved.get('digest') if offered is not None else None,
                           received=saved.get('accepted') is not None and saved.get('token') == state['token'],
                           difference=describe(differences(own_part(here), own_part(offered))) if offered is not None else None,
                           # Thousands of domains would hide the rules that people wrote. Node A rebuilds this part itself.
                           lists=offered is not None and generated_part(here) != generated_part(offered))
        except (OSError, ValueError, KeyError):
            return jsonify(error='The rules of both nodes could not be compared.'), 500

    @routes.post('/api/policy-writer/resolve')
    @requires_auth
    def resolve():
        """An administrator on A chooses which rules continue; both nodes then use them."""
        error = refused('a')
        if error:
            return error
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or data.get('choice') not in ('a', 'b') or not isinstance(data.get('token'), str)
                or not isinstance(data.get('digest'), (str, type(None)))):
            return jsonify(error='Choose which rules to keep.'), 400
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            with file_lock(replication.state('handback-lock')):
                state, saved = control.read(), replication.read_state('handback') or {}
                current = (saved.get('digest') if saved.get('state') == 'conflict' and state
                           and saved.get('token') == state.get('token') else None)
                if (not control.fresh(state) or not state['confirmed'] or state['owner'] != 'peer'
                        or data['token'] != state['token'] or data.get('digest') != current):
                    return jsonify(error='The situation changed. Review both versions again.'), 409
                if data['choice'] == 'b':
                    if current is None:
                        return jsonify(error='Node B has not returned its rules yet.'), 409
                    filters = saved.pop('filters')
                    replication.write_state('handback', {**saved, 'approved': current, 'state': 'received'})
                    replication.write_state('handback-offer', dict(token=saved['token'], base=saved['base'],
                                                                   filters=filters, digest=current))
                else:
                    request_release(state['token'])
                audit('policy_handback_resolved', 'warning', choice=data['choice'], request_id=state['token'],
                      returned=current is not None)
            return jsonify(success=True), 202
        except (OSError, ValueError, KeyError, TimeoutError, subprocess.SubprocessError):
            return jsonify(error='The choice could not be processed. Review the system log.'), 409

    app.register_blueprint(routes)
