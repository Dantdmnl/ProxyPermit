"""Node B can use the accounts of node A. Both nodes have to allow it, and B asks for them over the paired TLS channel."""
import json
import os
import secrets
import time

from flask import Blueprint, jsonify, request, session

from ..core import ha_certificates, shared_accounts as sharing
from ..core.accounts import is_company, is_shared, load_accounts
from ..core.files import file_lock
from ..core.tinyproxy import atomic_write
from . import ha_replication as replication
from .proxy import managed_ha

UNREACHABLE = 'unreachable'


def register_shared_accounts(app, requires_auth, *, folder, accounts_path, audit):
    routes = Blueprint('shared_accounts', __name__)

    def role():
        value = os.getenv('PROXYPERMIT_HA_NODE')
        return value if managed_ha() and value in ('a', 'b') and accounts_path() else None

    def outgoing():
        """The answer of node A to its paired node B."""
        if not sharing.enabled(folder()) or not accounts_path():
            return dict(shared=False)
        result = sharing.outgoing(load_accounts(accounts_path()))
        sharing.write_state(folder(), state='sent', checked=int(time.time()))
        return dict(shared=True, accounts=result)

    def store(change):
        """Change the accounts of this node in one step and report the names that changed."""
        path = accounts_path()
        with file_lock(str(path) + '.lock'):
            current = load_accounts(path)
            updated, conflicts = change(current)
            if updated != current:
                atomic_write(path, json.dumps(updated, indent=2))
        names = dict(added=set(updated) - set(current), removed=set(current) - set(updated),
                     changed={name for name in updated if name in current and updated[name] != current[name]})
        if any(names.values()):
            audit('shared_accounts_updated', **{key: ' '.join(sorted(value)) for key, value in names.items() if value})
        return sum(map(is_shared, updated.values())), conflicts

    def receive(force=False):
        if role() != 'b' or not sharing.enabled(folder()):
            return
        with file_lock(folder() / (sharing.STATE + '.lock')):
            previous = sharing.read_state(folder())
            elapsed = time.time() - previous.get('asked', 0)
            peer = replication.read_state('peer')
            if not peer or not force and 0 <= elapsed < sharing.EVERY:
                return
            asked = int(time.time())
            try:
                offered = sharing.received(replication.fetch_primary(ha_certificates.allowed_pins(peer), peer['key'], 'accounts'))
            except (OSError, ValueError, KeyError, EOFError, TimeoutError):
                # What arrived earlier keeps working: that is what these accounts are for when A is down.
                sharing.write_state(folder(), **{**previous, 'state': UNREACHABLE, 'asked': asked})
                return
            count, conflicts = store(lambda current: sharing.merge(current, offered))
            sharing.write_state(folder(), state='received' if offered is not None else 'not-shared',
                                asked=asked, checked=asked, count=count, conflicts=conflicts)

    app.extensions['outgoing_accounts'] = outgoing
    app.extensions['receive_accounts'] = receive

    @app.context_processor
    def context():
        return dict(sharing_role=role())

    def shown():
        node, state = role(), sharing.read_state(folder()) if role() else {}
        return jsonify(role=node, enabled=bool(node) and sharing.enabled(folder()), paired=bool(node and replication.read_state('peer')),
                       **{key: state.get(key) for key in ('state', 'checked', 'count', 'conflicts')}), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/shared-accounts')
    @requires_auth
    def status():
        return shown()

    @routes.post('/api/settings/shared-accounts')
    @requires_auth
    def save():
        request.max_content_length = 16 * 1024
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or type(data.get('enabled')) is not bool or type(data.get('keep', False)) is not bool:
            return jsonify(error='Invalid input.'), 400
        node = role()
        if not node:
            return jsonify(error='Sharing accounts requires two paired nodes.'), 409
        account = load_accounts(accounts_path()).get(session.get('user'))
        if is_company(account) or is_shared(account):
            return jsonify(error='Use an administrator account of this node itself to change this.'), 403
        if data['enabled'] and not replication.read_state('peer'):
            return jsonify(error='Pair the two nodes first.'), 409
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        path = folder() / sharing.SETTINGS
        try:
            # Under the lock of the exchange, so that a running one cannot bring accounts back.
            with file_lock(folder() / (sharing.STATE + '.lock'), timeout=30):
                changed = path.is_file() != data['enabled']
                if data['enabled']:
                    atomic_write(path, '{}', 0o600)
                else:
                    path.unlink(missing_ok=True)
                    if node == 'b':
                        store(lambda current: (sharing.keep(current), []) if data.get('keep') else sharing.merge(current, None))
                if changed:
                    (folder() / sharing.STATE).unlink(missing_ok=True)
                    audit('account_sharing_changed', enabled=data['enabled'])
            if data['enabled'] and node == 'b':
                receive(force=True)
        except (OSError, TimeoutError, ValueError):
            app.logger.exception('The sharing of accounts could not be changed.')
            return jsonify(error='The setting could not be saved. Review the system log.'), 500
        return shown()

    app.register_blueprint(routes)
