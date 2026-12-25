"""Sign-in protection and privacy settings that take effect without a restart."""
import secrets

from flask import Blueprint, jsonify, request, session

from ..core import console_settings
from ..core.files import file_lock


def register_server_settings(app, requires_auth, audit, *, settings_path):
    routes = Blueprint('server_settings', __name__)

    def shown():
        return {name: console_settings.live.shown(name) for name in console_settings.LIVE}

    @app.context_processor
    def context():
        return dict(server_settings=shown) if request.endpoint == 'settings.page' else {}

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.post('/api/settings/server')
    @requires_auth
    def save():
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        values = data.get('values') if isinstance(data, dict) else None
        if not isinstance(values, dict) or set(values) != set(console_settings.LIVE) or console_settings.clean(values) != values:
            return jsonify(error='Check the values. At least one is outside the allowed range.'), 400
        if (values['AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED'] == 'true'
                and int(values['AUTH_LOGIN_MAX_LOCKOUT_SECONDS']) < int(values['AUTH_LOGIN_LOCKOUT_SECONDS'])):
            return jsonify(error='The longest lockout cannot be shorter than the first one.'), 400
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            path = settings_path()
            with file_lock(str(path) + '.lock'):
                # A setting that nobody changed keeps following .env.
                before = shown()
                changed = {name: value for name, value in values.items() if value != before[name]}
                if changed:
                    console_settings.write(path, {**console_settings.read(path), **changed})
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The server settings could not be saved.')
            return jsonify(error='The settings could not be saved. Review the system log.'), 500
        if changed:
            shorter = any(int(changed[name]) < int(before[name]) for name in console_settings.RETENTION if name in changed)
            audit('server_settings_changed', 'warning' if shorter or values['AUTH_LOGIN_RATE_LIMIT_ENABLED'] == 'false' else 'info',
                  settings=' '.join(f'{name}={value}' for name, value in changed.items() if not name.startswith('PRIVACY_'))
                  or 'privacy notice')
        return jsonify(success=True)

    app.register_blueprint(routes)
