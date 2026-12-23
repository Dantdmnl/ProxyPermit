"""House style: shown to everyone, including on the sign-in page; changed by system administrators."""
import base64
import secrets
from pathlib import Path

from flask import Blueprint, Response, jsonify, request, session, url_for

from ..core import branding
from ..core.files import file_lock


def register_branding(app, requires_auth, state_path, audit):
    routes = Blueprint('branding', __name__)
    cached = {}

    def path():
        return Path(state_path()).with_name('branding.json')

    def current():
        """Read the file again only after it changed; every page asks for it."""
        try:
            info = path().stat()
            key = str(path()), info.st_mtime_ns, info.st_size, info.st_ino
        except OSError:
            key = None
        if not cached or cached['key'] != key:
            try:
                value = branding.read(path())
            except (OSError, ValueError, KeyError, TypeError):
                app.logger.warning('The saved house style could not be read; using the default.')
                value = dict(branding.DEFAULT)
            cached.update(key=key, value=value, revision=branding.revision(value))
        return cached['value'], cached['revision']

    def public():
        value, revision = current()
        picture = value['logo']
        square = picture and max(picture['width'], picture['height']) <= min(picture['width'], picture['height']) * 1.3
        return dict({key: value[key] for key in ('name', 'accent', 'plate', 'size', 'showName', 'message')}, revision=revision,
                    logo=url_for('branding.logo', v=revision) if picture else None,
                    wide=branding.wide(picture),
                    # Next to the name there is only room for a small, narrow logo.
                    ownRow=bool(picture) and (value['size'] != 'small' or branding.wide(picture) and value['showName']),
                    logoOnly=bool(picture) and not value['showName'],
                    # Only a roughly square logo is recognizable as a tab icon.
                    icon=picture['type'] if square else None,
                    styles=url_for('branding.styles', v=revision) if value['accent'] else None)

    @app.context_processor
    def brand_context():
        return dict(brand=public())

    def cached_reply(body, mimetype):
        response = Response(body, mimetype=mimetype)
        fresh = request.args.get('v') == current()[1]
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable' if fresh else 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @routes.get('/branding.css')
    def styles():
        return cached_reply(branding.stylesheet(current()[0]), 'text/css')

    @routes.get('/branding/logo')
    def logo():
        picture = current()[0]['logo']
        if not picture:
            return '', 404
        response = cached_reply(base64.b64decode(picture['data']), picture['type'])
        response.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
        return response

    @routes.get('/api/settings/branding/colors')
    @requires_auth
    def colors():
        try:
            accent = branding.clean('', request.args.get('accent', ''), False)['accent']
        except branding.BrandingError as error:
            return jsonify(error=str(error)), 400
        shown = branding.palette(accent) if accent else dict(light='#246b58', dark='#9cdbc3', navigation='#24473f')
        return jsonify(light=shown['light'], dark=shown['dark'], navigation=shown['navigation'], adjusted=bool(accent) and shown['light'] != accent)

    @routes.post('/api/settings/branding')
    @requires_auth
    def save():
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='Invalid house style.'), 400
        try:
            value = branding.clean(data.get('name'), data.get('accent'), data.get('plate'), data.get('size'),
                                   data.get('showName'), data.get('message'))
            with file_lock(str(path()) + '.lock'):
                previous, revision = current()
                if data.get('revision') != revision:
                    return jsonify(error='Someone else changed the house style. Reload the page and try again.'), 409
                # Without a "logo" field the saved logo stays; null removes it.
                value['logo'] = previous['logo'] if 'logo' not in data else branding.logo(data['logo']) if data['logo'] else None
                changed = [key for key in branding.DEFAULT if value[key] != previous[key]]
                if changed:
                    branding.write(path(), value)
                    audit('branding_changed', changed=' '.join(changed))
        except branding.BrandingError as error:
            return jsonify(error=str(error)), 400
        except (OSError, TimeoutError):
            app.logger.exception('The house style could not be saved.')
            return jsonify(error='The house style could not be saved. Review the system log.'), 500
        return jsonify(brand=public())

    app.register_blueprint(routes)
