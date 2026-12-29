"""The settings of the tokens with which scripts use /api/v1."""
import secrets
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, session

from ..core import api_tokens as tokens
from ..core.accounts import account_for
from .settings import secure_access


def moment(seconds):
    return None if seconds is None else datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def register_api_tokens(app, requires_auth, *, folder, accounts_path, audit):
    routes = Blueprint('api_tokens', __name__)

    def path():
        return folder() / tokens.FILE

    def fail(text, status):
        return jsonify(error=text), status

    def listed():
        used = tokens.last_used(folder() / tokens.USED)
        return dict(tokens=[{key: item[key] for key in ('id', 'name', 'access', 'created', 'by', 'expires', 'networks')} | dict(used=used.get(item['id']))
                            for item in tokens.read(path())['tokens']], address=request.url_root.rstrip('/') + '/api/v1')

    def restore(value):
        """Accept the tokens from a backup again."""
        tokens.write(path(), value)
        audit('api_tokens_restored', count=len(value['tokens']))

    app.extensions.setdefault('connections', {})['scripts'] = (lambda: (lambda value: value if value['tokens'] else None)(tokens.read(path())), restore)

    @routes.get('/api/settings/tokens')
    @requires_auth
    def tokens_status():
        try:
            return jsonify(listed())
        except (OSError, ValueError):
            app.logger.exception('The access tokens cannot be read.')
            return fail('The access tokens cannot be read. Review the system log.', 500)

    @routes.post('/api/settings/tokens')
    @requires_auth
    def tokens_save():
        request.max_content_length = 16 * 1024
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return fail('The form expired. Reload the page and try again.', 403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('action') not in ('create', 'remove'):
            return fail('Invalid input.', 400)
        if not secure_access():
            return fail('Open this console over HTTPS to change access for scripts.', 403)
        source, actor = accounts_path(), session.get('user')
        if not source or not actor or not account_for(source, actor):
            return fail('Access for scripts requires personal accounts.', 409)
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        created = None
        try:
            if data['action'] == 'create':
                created, item = tokens.create(path(), data.get('name'), data.get('access'), data.get('days'), data.get('networks'), actor)
                audit('api_token_created', name=item['name'], access=item['access'], expires=moment(item['expires']) or 'never', networks=' '.join(item['networks']))
            else:
                item = tokens.remove(path(), data.get('id'))
                if item:
                    audit('api_token_removed', name=item['name'])
            return jsonify(**listed(), **({'token': created} if created else {}))
        except ValueError as problem:
            return fail(str(problem), 400)
        except (OSError, TimeoutError):
            app.logger.exception('The access tokens could not be saved.')
            return fail('The setting could not be saved. Review the system log.', 500)

    app.register_blueprint(routes)
