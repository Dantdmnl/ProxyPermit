"""The setting for the file with which devices set up the proxy themselves. The service on port 80 offers it."""
import os
import secrets
from urllib.parse import urlsplit

from flask import Blueprint, Response, jsonify, request, session

from ..core import device_setup, http_redirect
from ..core.files import file_lock
from ..runtime import http_redirect as service
from . import ha_replication as replication
from .proxy import managed_ha


def register_device_setup(app, requires_auth, *, folder, audit):
    routes = Blueprint('device_setup', __name__)

    def path():
        return folder() / service.DEVICES

    def followed():
        """Node B of a pair takes the settings of node A, so that the file stays the same when the virtual IP moves."""
        return managed_ha() and os.getenv('PROXYPERMIT_HA_NODE') == 'b' and bool(replication.read_state('peer'))

    def store(value):
        """Save the settings under their lock. True when something changed."""
        with file_lock(str(path()) + '.lock'):
            try:
                same = device_setup.read(path()) == value
            except ValueError:
                same = False  # Replace a damaged file.
            if same:
                return False
            device_setup.write(path(), value)
        audit('device_setup_changed', enabled=value is not None, **({'proxy': value['address']} if value else {}))
        return True

    def follow(value):
        """Take over what node A offers. An older node A offers nothing, and then this node keeps what it has."""
        store(None if value is None else device_setup.clean(value))

    app.extensions['device_setup'] = dict(read=lambda: device_setup.read(path()), follow=follow)
    app.extensions.setdefault('connections', {})['devices'] = (lambda: device_setup.read(path()), store)

    def port():
        return device_setup.proxy_port(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))

    def suggestion():
        """The virtual IP, or the address that this visitor uses for the console."""
        name = os.getenv('VIP_ADDRESS', '') or urlsplit(request.url_root).hostname or ''
        try:
            return device_setup.clean(dict(address=f'[{name}]' if ':' in name else name, direct=[], fallback=False))['address']
        except ValueError:
            return ''

    def shown():
        settings = device_setup.read(path())
        state = http_redirect.read_state(folder() / service.STATE) if settings else {}
        # The file is at the proxy itself, whatever port that uses.
        host = device_setup.address(settings['address'])[0] if settings else None
        return jsonify(settings=settings, address=f'http://{host}{device_setup.PATHS[0]}' if host else None, port=port(), followed=followed(),
                       listening=state.get('devices') is True, error=state.get('devicesError'),
                       suggestion=dict(address=suggestion(), direct=list(device_setup.PRIVATE), fallback=False)), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/device-setup')
    @requires_auth
    def status():
        try:
            return shown()
        except (OSError, ValueError):
            app.logger.exception('The settings of the file for devices cannot be read.')
            return jsonify(error='The setting could not be read. Review the system log.'), 500

    @routes.get('/api/settings/device-setup/file')
    @requires_auth
    def file():
        try:
            settings = device_setup.read(path())
        except (OSError, ValueError):
            settings = None
        if settings is None:
            return jsonify(error='Turn this on first.'), 404
        return Response(device_setup.script(settings, port()), content_type=device_setup.TYPE,
                        headers={'Content-Disposition': 'attachment; filename="proxy.pac"', 'Cache-Control': 'no-store'})

    @routes.post('/api/settings/device-setup')
    @requires_auth
    def save():
        request.max_content_length = 128 * 1024
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or 'settings' not in data:
            return jsonify(error='Invalid input.'), 400
        if followed():
            return jsonify(error='Node A manages this setting. Change it there.'), 409
        try:
            value = None if data['settings'] is None else device_setup.clean(data['settings'])
        except device_setup.ExceptionError as error:
            return jsonify(error=str(error), line=error.line), 400
        except ValueError as error:
            return jsonify(error=str(error)), 400
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            store(value)
        except (OSError, TimeoutError):
            app.logger.exception('The settings of the file for devices could not be saved.')
            return jsonify(error='The setting could not be saved. Review the system log.'), 500
        return shown()

    app.register_blueprint(routes)
