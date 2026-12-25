"""The setting for the redirect from http:// to https://. A separate service listens on port 80."""
import os
import secrets

from flask import Blueprint, jsonify, request, session

from ..core import http_redirect
from ..core.files import file_lock
from ..core.tinyproxy import atomic_write
from ..runtime import http_redirect as service


def register_http_redirect(app, requires_auth, *, folder, audit):
    routes = Blueprint('http_redirect', __name__)

    def shown():
        enabled = (folder() / service.SETTINGS).is_file()
        address, obstacle = http_redirect.listener(os.environ)
        state = http_redirect.read_state(folder() / service.STATE) if enabled else {}
        return jsonify(enabled=enabled, obstacle=obstacle, port=address[1] if address else None,
                       listening=state.get('listening') is True, error=state.get('error')), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/http-redirect')
    @requires_auth
    def status():
        return shown()

    @routes.post('/api/settings/http-redirect')
    @requires_auth
    def save():
        request.max_content_length = 16 * 1024
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or type(data.get('enabled')) is not bool:
            return jsonify(error='Invalid input.'), 400
        obstacle = http_redirect.listener(os.environ)[1]
        if data['enabled'] and obstacle:
            return jsonify(error=obstacle), 409
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        path = folder() / service.SETTINGS
        try:
            with file_lock(str(path) + '.lock'):
                changed = path.is_file() != data['enabled']
                if data['enabled']:
                    atomic_write(path, '{}', 0o600)
                else:
                    path.unlink(missing_ok=True)
        except (OSError, TimeoutError):
            app.logger.exception('The redirect setting could not be saved.')
            return jsonify(error='The setting could not be saved. Review the system log.'), 500
        if changed:
            audit('http_redirect_changed', enabled=data['enabled'])
        return shown()

    app.register_blueprint(routes)
