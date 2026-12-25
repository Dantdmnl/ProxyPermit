"""Sign in with a company account, and its settings. Local accounts keep working next to it."""
import hashlib
import json
import os
import secrets
import time
from typing import Any

from flask import Blueprint, jsonify, redirect, render_template, request, session

from ..core import accounts, oidc
from ..core.files import file_lock
from .settings import secure_access

SESSION_HOURS = 8  # The directory is asked again after this time.
FLOW_AGE = 600
DISCOVERY_AGE = 600
DESTINATIONS = ('/', '/lists', '/proxy', '/settings')
REASONS = {
    'expired': 'The sign-in took too long or was started in another tab. Try again.',
    'denied': 'The identity provider did not sign you in.',
    'provider': 'The identity provider could not complete the sign-in. Use a local account or try again later.',
    'token': 'The answer of the identity provider could not be verified. Ask your administrator to review the audit log.',
    'clock': 'The clock of this server or of the identity provider is wrong. Ask your administrator to check the time.',
    'role': 'Your company account has no access to this console. Ask your administrator for a role.',
    'groups': 'Your account is in too many groups. Ask your administrator to use app roles.',
    'secure': 'Open this console over HTTPS to use your company account.',
    'other': 'You confirmed with another account. Use the account you are signed in with.',
    'unavailable': 'The sign-in could not be saved on this server. Use a local account.',
}


def register_company(app, requires_auth, *, folder, accounts_path, audit, start_session):
    routes = Blueprint('company', __name__)
    known: dict[str, Any] = dict(settings=None, time=0.0)

    def path():
        return folder() / 'company-sign-in.json'

    def current():
        return oidc.read(path()) if accounts_path() else None

    def discovery(settings):
        """The provider description changes rarely; do not ask for it on every anonymous request."""
        found = known.get('found') or {}
        if known['settings'] != settings or time.monotonic() - known['time'] > DISCOVERY_AGE:
            found = oidc.discover(settings)
            known.update(found=found, settings=settings, time=time.monotonic())
        return found

    def redirect_address():
        return request.url_root.rstrip('/') + '/auth/company/callback'

    def destination(value):
        return value if value in DESTINATIONS else '/'

    def finished(flow, reason=None):
        if flow.get('confirm'):
            return render_template('company_confirm.html', error=REASONS.get(reason) if reason else None), 200, {'Cache-Control': 'no-store'}
        target = destination(flow.get('next'))
        response = redirect(target + ('?company=' + reason if reason else ''))
        response.headers['Cache-Control'] = 'no-store'
        return response

    def signed_in():
        return app.extensions['signed_in']()

    @routes.get('/auth/company/start')
    def start():
        confirm = request.args.get('confirm') == '1'
        flow = dict(confirm=confirm, next=destination(request.args.get('next')))
        settings = current()
        if settings is None or (confirm and not signed_in()):
            return redirect('/')
        if not secure_access():
            return finished(flow, 'secure')
        try:
            found = discovery(settings)
        except oidc.CompanyError as error:
            app.logger.warning('Company sign-in could not start: %s', error)
            return finished(flow, 'provider')
        flow.update(oidc.begin(), redirect=redirect_address())
        session['company_flow'] = flow
        response = redirect(oidc.authorization_address(settings, found, flow, flow['redirect'], confirm=confirm,
                                                       hint=session.get('user', '') if confirm else ''))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.get('/auth/company/callback')
    def callback():
        flow = session.pop('company_flow', None)
        state = request.args.get('state', '')
        if (not isinstance(flow, dict) or not state.isascii() or not secrets.compare_digest(flow.get('state', ''), state)
                or not 0 <= time.time() - flow.get('created', 0) <= FLOW_AGE):
            return finished(flow if isinstance(flow, dict) else {}, 'expired')
        settings, name = current(), None
        try:
            if settings is None:
                raise oidc.SignInError('provider', 'Company sign-in is off.')
            if request.args.get('error') or not request.args.get('code'):
                raise oidc.SignInError('denied', 'Provider answer: ' + str(request.args.get('error', '-'))[:64])
            found = discovery(settings)
            if request.args.get('iss', found['issuer']) != found['issuer']:
                raise oidc.SignInError('token', 'The answer came from another provider.')
            token = oidc.exchange(settings, found, request.args['code'][:4096], flow['redirect'], flow['verifier'])
            claims = oidc.verify(settings, found, token, flow['nonce'])
            name = oidc.person(claims)
            identity = dict(issuer=found['issuer'], subject=claims['sub'])
            if flow['confirm']:
                confirm(identity, claims, name)
                return finished(flow)
            role = oidc.role_of(settings, claims)
            account = accounts.save_company(accounts_path(), name, identity, role)
            if account is None:
                raise oidc.SignInError('role', 'No value of the claim gives a role.', name)
        except oidc.CompanyError as error:
            reason = getattr(error, 'reason', 'provider')
            app.logger.warning('Company sign-in failed (%s): %s', reason, error)
            audit('login_failed', level='warning', reason='company_' + reason, auth_method='company',
                  username=getattr(error, 'name', None) or name or '-')
            return finished(flow, reason)
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The company sign-in could not be saved.')
            return finished(flow, 'unavailable')
        start_session(name, account, 'company')
        session['company_until'] = int(time.time()) + SESSION_HOURS * 3600
        return finished(flow)

    def confirm(identity, claims, name):
        """A fresh sign-in replaces the password question before a sensitive change."""
        account = accounts.account_for(accounts_path(), session.get('user')) if signed_in() else None
        if not account or account.get('company') != identity:
            raise oidc.SignInError('other', 'The confirmation used another account.', name)
        if not oidc.recently(claims):
            raise oidc.SignInError('denied', 'The identity provider did not ask for a new sign-in.', name)
        session['company_confirmed'] = int(time.time())
        audit('company_confirmed', username=session['user'])

    @app.context_processor
    def context():
        settings = current()
        user = session.get('user')
        try:
            account = accounts.account_for(accounts_path(), user) if settings and user else None
        except (OSError, ValueError):
            account = None
        return dict(company_label=settings['label'] if settings and secure_access() else '',
                    company_error=REASONS.get(request.args.get('company', '')), company_user=accounts.is_company(account) and not accounts.is_radius(account))

    def revision(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()

    @routes.before_request
    def limits():
        request.max_content_length = 64 * 1024
        if request.method == 'POST':
            token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
            if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
                return jsonify(error='The form expired. Reload the page and try again.'), 403
        return None

    @routes.errorhandler(oidc.CompanyError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    def shown(value):
        # Only a digest of the revision leaves the server; the secret itself never does.
        return dict(settings=oidc.public(value), revision=revision(value), redirect=redirect_address())

    @routes.get('/api/settings/company')
    @requires_auth
    def status():
        return jsonify(shown(current())), 200, {'Cache-Control': 'no-store'}

    def store(value):
        """Save the settings. Roles may mean something else now, so everyone signs in again."""
        oidc.write(path(), value)
        ended = accounts.remove_company(accounts_path())
        audit('company_sign_in_changed', enabled=value is not None, issuer=value['issuer'] if value else '-', ended_accounts=ended)

    def restore(value):
        with file_lock(str(path()) + '.lock'):
            store(value)

    app.extensions.setdefault('connections', {})['company'] = (current, restore)

    @routes.post('/api/settings/company')
    @requires_auth
    def save():
        folder_path = accounts_path()
        if not folder_path or not os.access(folder_path.parent, os.W_OK):
            return jsonify(error='Company sign-in requires local user accounts.'), 409
        if not secure_access():
            return jsonify(error='Open this console over HTTPS to use your company account.'), 403
        data = request.get_json(silent=True)
        previous = current()
        value = oidc.clean(data, previous)
        if data.get('revision') != revision(previous):
            return jsonify(error='Someone else changed company sign-in. Reload the page and try again.'), 409
        # A company account may not widen its own access, and cannot lock the console this way.
        if accounts.is_company(accounts.account_for(folder_path, session.get('user'))):
            return jsonify(error='Use a local administrator account to change company sign-in.'), 403
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        if value is not None:
            oidc.discover(value)  # Refuse settings that cannot work.
        try:
            with file_lock(str(path()) + '.lock'):
                if revision(current()) != revision(previous):
                    return jsonify(error='Someone else changed company sign-in. Reload the page and try again.'), 409
                if value != previous:
                    store(value)
        except (OSError, TimeoutError, ValueError):
            app.logger.exception('Company sign-in could not be saved.')
            return jsonify(error='Company sign-in could not be saved. Review the system log.'), 500
        return jsonify(shown(value)), 200, {'Cache-Control': 'no-store'}

    app.register_blueprint(routes)
