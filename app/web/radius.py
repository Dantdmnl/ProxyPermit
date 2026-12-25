"""Sign in through a RADIUS server, and its settings. Local accounts keep working next to it."""
import hashlib
import json
import os
import secrets
import time

from flask import Blueprint, g, jsonify, request, session

from ..core import accounts, radius
from ..core.files import file_lock
from .settings import secure_access

SESSION_HOURS = 8  # The server is asked again after this time.
TEST_INTERVAL = 2
SHOWN_VALUES = 20


def register_radius(app, requires_auth, *, folder, accounts_path, audit, client_address):
    routes = Blueprint('radius', __name__)
    tested = dict(time=0.0)

    def path():
        return folder() / 'radius.json'

    def current():
        return radius.read(path()) if accounts_path() else None

    def signed_in_account():
        try:
            return accounts.account_for(accounts_path(), session.get('user')) if accounts_path() and session.get('user') else None
        except (OSError, ValueError):
            return None

    def sign_in(name, password):
        """None when RADIUS does not decide about this name; otherwise the reason of a refusal, or the account."""
        settings = current()
        if settings is None:
            return None
        name = name.lower()  # A directory ignores case; one person is one account here.
        local = accounts.load_accounts(accounts_path())
        if any(key.lower() == name and not accounts.is_company(item) for key, item in local.items()):
            return None  # The password of a local account never leaves this node.
        try:
            answer = radius.ask(settings, name, password, client_address())
            if not answer['accepted']:
                return dict(name=name, reason='refused')
            role = radius.role_of(settings, answer['values'])
            account = accounts.save_company(accounts_path(), name, dict(radius=True, subject=name), role)
        except radius.RadiusError as error:
            app.logger.warning('RADIUS sign-in failed (%s): %s', error.reason, error)
            return dict(name=name, reason=error.reason)
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The RADIUS sign-in could not be saved.')
            return dict(name=name, reason='unavailable')
        if account is None:
            app.logger.warning('RADIUS accepted a user, but no value of %s gives a role.', settings['attribute'])
            return dict(name=name, reason='role')
        return dict(name=name, reason=None, account=account, until=int(time.time()) + SESSION_HOURS * 3600)

    def confirm(password):
        """Check the password before a sensitive change. Call it before the accounts are locked: the server can be slow."""
        account = signed_in_account()
        if not accounts.is_radius(account) or not isinstance(password, str):
            return
        settings = current()
        g.radius_confirmed = 'refused'
        if settings is None:
            return
        try:
            answer = radius.ask(settings, session['user'], password, client_address())
        except radius.RadiusError as error:
            app.logger.warning('RADIUS confirmation failed (%s): %s', error.reason, error)
            g.radius_confirmed = 'unavailable'
            return
        # The role may have changed since this person signed in.
        if answer['accepted'] and radius.role_of(settings, answer['values']) == accounts.account_role(account):
            g.radius_confirmed = 'yes'

    app.extensions['radius_sign_in'], app.extensions['radius_confirm'] = sign_in, confirm

    @app.context_processor
    def context():
        settings = current()
        return dict(radius_wait=len(settings['servers']) * settings['wait'] if settings else 0, radius_user=accounts.is_radius(signed_in_account()))

    def revision(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()

    @routes.before_request
    def limits():
        request.max_content_length = 64 * 1024
        if request.method == 'POST':
            token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
            if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
                return jsonify(error='The form expired. Reload the page and try again.'), 403
            if not accounts_path() or not os.access(accounts_path().parent, os.W_OK):
                return jsonify(error='RADIUS requires local user accounts.'), 409
            if not secure_access():
                return jsonify(error='Open this console over HTTPS to change RADIUS.'), 403
        return None

    @routes.errorhandler(radius.CompanyError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    def local_only():
        """Someone from the directory may not widen their own access, and cannot lock the console this way."""
        return (jsonify(error='Use a local administrator account to change RADIUS.'), 403) if accounts.is_company(signed_in_account()) else None

    def shown(value):
        # Only a digest of the revision leaves the server; the secrets never do.
        return jsonify(settings=radius.public(value), revision=revision(value)), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/radius')
    @requires_auth
    def status():
        return shown(current())

    @routes.post('/api/settings/radius/test')
    @requires_auth
    def test():
        """Try a name and password with every server, using the settings in the form."""
        refused = local_only()
        if refused:
            return refused
        data = request.get_json(silent=True)
        value = radius.clean(data, current())
        name, password = data.get('testName'), data.get('testPassword')
        if (value is None or not isinstance(name, str) or not isinstance(password, str) or not password
                or not radius.NAME.fullmatch(name := name.strip().lower())):
            return jsonify(error='Enter the name and password of a test user.'), 400
        now = time.monotonic()
        if tested['time'] and now - tested['time'] < TEST_INTERVAL:
            return jsonify(error='Wait a few seconds before testing again.'), 429
        tested['time'] = now
        results = []
        for server in value['servers']:
            result = dict(server=server['address'], accepted=False, values=[], role=None, error=None)
            try:
                answer = radius.ask(dict(value, servers=[server]), name, password, client_address())
                values = [item if item.isprintable() and '\ufffd' not in item else None for item in answer['values']]
                result.update(accepted=answer['accepted'], role=radius.role_of(value, answer['values']),
                              values=[item[:256] for item in values if item][:SHOWN_VALUES])
            except radius.RadiusError as error:
                result['error'] = str(error)
            results.append(result)
        audit('radius_tested', username=session.get('user') or '-', test_user=name, accepted=' '.join(item['server'] for item in results if item['accepted']) or '-')
        return jsonify(results=results), 200, {'Cache-Control': 'no-store'}

    def store(value):
        """Save the settings. Roles may mean something else now, so everyone signs in again."""
        radius.write(path(), value)
        ended = accounts.remove_company(accounts_path(), radius=True)
        audit('radius_changed', username=session.get('user') or '-', enabled=value is not None, ended_accounts=ended,
              servers=' '.join(item['address'] for item in value['servers']) if value else '-')

    def restore(value):
        with file_lock(str(path()) + '.lock'):
            store(value)

    app.extensions.setdefault('connections', {})['radius'] = (current, restore)

    @routes.post('/api/settings/radius')
    @requires_auth
    def save():
        refused = local_only()
        if refused:
            return refused
        data = request.get_json(silent=True)
        previous = current()
        value = radius.clean(data, previous)
        if data.get('revision') != revision(previous):
            return jsonify(error='Someone else changed RADIUS. Reload the page and try again.'), 409
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            with file_lock(str(path()) + '.lock'):
                if revision(current()) != revision(previous):
                    return jsonify(error='Someone else changed RADIUS. Reload the page and try again.'), 409
                if value != previous:
                    store(value)
        except (OSError, TimeoutError, ValueError):
            app.logger.exception('RADIUS could not be saved.')
            return jsonify(error='RADIUS could not be saved. Review the system log.'), 500
        return shown(value)

    app.register_blueprint(routes)
