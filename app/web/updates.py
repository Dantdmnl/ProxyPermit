"""Release update notice for system administrators; it never installs anything."""
import os
import secrets

from flask import Blueprint, jsonify, request, session

from .._version import __version__
from ..core import update_check


def register_updates(app, requires_auth, audit):
    routes = Blueprint('updates', __name__)

    def cache():
        return os.getenv('UPDATE_CHECK_CACHE') or update_check.CACHE

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.get('/api/updates')
    @requires_auth
    def status():
        return jsonify(update_check.status(__version__, cache=cache()))

    @routes.post('/api/updates/check')
    @requires_auth
    def check():
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        result = update_check.status(__version__, cache=cache(), refresh=True)
        audit('update_check_requested', 'info' if not result['error'] else 'warning',
              source=result['host'] or '-', newer=result['newer'], outcome=result['error'] or 'checked')
        return jsonify(result)

    app.register_blueprint(routes)
