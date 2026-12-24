"""Release update notice and installation of signed releases for system administrators."""
import json
import os
import secrets
import subprocess
import time

from flask import Blueprint, jsonify, request, session

from .._version import __version__
from ..core import console_settings, console_update as control, update_check
from ..core.accounts import account_for, account_role
from ..core.files import file_lock
from ..core.tinyproxy import atomic_write
from .settings import secure_access

BUSY = 'An update is already being verified or installed.'
PROBLEMS = {
    'unreachable': 'This server did not answer. Nothing was saved. Check the address and the connection of this node.',
    'invalid-response': 'This address has no ProxyPermit releases. Nothing was saved.',
}


def register_updates(app, requires_auth, accounts_path, audit, *, settings_path):
    routes = Blueprint('updates', __name__)

    def cache():
        return os.getenv('UPDATE_CHECK_CACHE') or update_check.CACHE

    def values():
        try:
            return console_settings.effective(os.environ, settings_path())
        except (OSError, ValueError):
            app.logger.warning('The saved console settings could not be read; using the settings of the server.')
            return dict(os.environ)

    def current(**options):
        return update_check.status(__version__, values(), cache=cache(), **options)

    def obstacle():
        return control.obstacle() or (None if session.get('user') and secure_access() else 'insecure')

    def valid_token():
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        return bool(token and supplied.isascii() and secrets.compare_digest(token, supplied))

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.get('/api/updates')
    @requires_auth
    def status():
        return jsonify(current())

    @routes.post('/api/updates/check')
    @requires_auth
    def check():
        if not valid_token():
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        result = current(refresh=True)
        audit('update_check_requested', 'info' if not result['error'] else 'warning',
              source=result['host'] or '-', newer=result['newer'], outcome=result['error'] or 'checked')
        return jsonify(result)

    @routes.post('/api/updates/source')
    @requires_auth
    def configure():
        if not valid_token():
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or not isinstance(data.get('enabled'), bool) or not isinstance(data.get('source'), str)
                or len(data['source']) > 512):
            return jsonify(error='Invalid input.'), 400
        source = update_check.release_address(data['source'])
        config = update_check.settings({'UPDATE_SOURCE': source})
        if config['invalid']:
            return jsonify(error='Enter an address that starts with https:// and has no user name or password.'), 400
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        if data['enabled']:
            # An address that does not work would silently stop the update notices.
            problem = update_check.try_source(config['source'], __version__, cache=cache())
            if problem:
                return jsonify(error=PROBLEMS[problem]), 409
        try:
            path = settings_path()
            with file_lock(str(path) + '.lock'):
                saved = console_settings.read(path)
                # The official source is saved as an empty value, so that it can move with a new version.
                console_settings.write(path, dict(saved, UPDATE_CHECK='true' if data['enabled'] else 'false',
                                                  UPDATE_SOURCE='' if config['source'] == update_check.DEFAULT_SOURCE else source))
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The update settings could not be saved.')
            return jsonify(error='The settings could not be saved. Review the system log.'), 500
        audit('update_source_changed', source=config['host'], enabled=data['enabled'])
        return jsonify(current())

    @routes.get('/api/updates/job')
    @requires_auth
    def job():
        reason = obstacle()
        if reason:
            return jsonify(obstacle=reason, current=__version__, job=None)
        try:
            app.extensions['settle_operations'](force=True)
            return jsonify(obstacle=None, current=__version__, job=control.job())
        except (OSError, ValueError, subprocess.SubprocessError):
            return jsonify(error='Cannot read the update status. Review the system log.'), 503

    @routes.post('/api/updates/job')
    @requires_auth
    def queue():
        if not valid_token():
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        if obstacle():
            return jsonify(error='This node cannot be updated from the console.'), 409
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or data.get('action') not in ('prepare', 'install')
                or not isinstance(data.get('version'), str) or len(data['version']) > 32
                or (data['action'] == 'install' and data.get('confirmed') is not True)):
            return jsonify(error='Review and confirm the update first.'), 400
        # Verifying changes nothing on the node; installing requires a fresh sign-in.
        if data['action'] == 'install':
            error = app.extensions['reauthenticate_admin_change'](data)
            if error is not None:
                return error
        path = accounts_path()
        account = account_for(path, session['user']) if path else None
        if not account or account_role(account) != 'admin':
            return jsonify(error='Authentication required'), 403
        try:
            with file_lock(str(control.REQUEST) + '.lock'):
                last = control.job()
                if pending() or control.unit_busy() or (last and last['phase'] == 'running'):
                    return jsonify(error=BUSY), 409
                plan = ''
                if data['action'] == 'prepare':
                    known = current()
                    if not known['newer'] or known['latest'] != data['version'] or not known['signed']:
                        return jsonify(error='This release is not available as a signed update.'), 409
                else:
                    if (not last or last['phase'] != 'prepared' or last['version'] != data['version']
                            or not last.get('expires', 0) > time.time()):
                        return jsonify(error='The verified update expired. Verify the release again.'), 409
                    plan = last['id']
                identifier = secrets.token_hex(16)
                atomic_write(control.REQUEST, json.dumps(dict(
                    id=identifier, action=data['action'], version=data['version'], plan=plan,
                    username=session['user'], accountRevision=account['revision'], created=int(time.time()))), 0o600)
                audit('console_update_queued', request_id=identifier, action=data['action'],
                      installed=__version__, version=data['version'])
                try:
                    subprocess.run(control.COMMAND, check=True, capture_output=True, timeout=5)
                except subprocess.TimeoutExpired:
                    pass  # The job may already have started; its own status decides.
                except (OSError, subprocess.SubprocessError):
                    control.REQUEST.unlink(missing_ok=True)
                    raise
                app.extensions['track_operation'](identifier, 'console_update', data['action'])
            return jsonify(id=identifier, queued=True), 202
        except (OSError, ValueError, TimeoutError, subprocess.SubprocessError):
            return jsonify(error='The update could not be started. Review the system log.'), 409

    def pending():
        """A request the job never picked up gives way after two minutes."""
        try:
            if time.time() - control.REQUEST.lstat().st_mtime <= 120:
                return True
            control.REQUEST.unlink()
        except FileNotFoundError:
            pass
        return False

    app.register_blueprint(routes)
