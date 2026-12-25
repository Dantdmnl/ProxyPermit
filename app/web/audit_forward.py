"""Settings for sending the audit log to a central log server. The delivery itself runs from a timer."""
import hashlib
import json
import secrets
import socket
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, session

from ..core import audit_forward
from ..core.files import file_lock
from ..runtime import audit_forward as delivery

TEST_INTERVAL = 2
FAREWELL = 5  # Seconds to wait for a delivery that is running, before the settings change.


def register_audit_forward(app, requires_auth, *, folder, audit):
    routes = Blueprint('audit_forward', __name__)
    tested = dict(time=0.0)

    def path():
        return folder() / delivery.SETTINGS

    def current():
        value = audit_forward.read(path())
        return value and {key: item for key, item in value.items() if key != 'since'}

    def revision(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()

    @routes.before_request
    def limits():
        request.max_content_length = 128 * 1024
        if request.method == 'POST':
            token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
            if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
                return jsonify(error='The form expired. Reload the page and try again.'), 403
            if not isinstance(request.get_json(silent=True), dict):
                return jsonify(error='Invalid input.'), 400
        return None

    @routes.errorhandler(audit_forward.ForwardError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @routes.errorhandler(ValueError)
    def damaged(_error):
        app.logger.exception('The settings of the log server could not be read.')
        return jsonify(error='The settings of the log server could not be read. Review the system log.'), 500

    def shown(value):
        state = audit_forward.read_state(folder() / delivery.STATE) if value else {}
        return jsonify(settings=value, revision=revision(value),
                       state={key: state.get(key) for key in ('sent', 'waiting', 'failed', 'error', 'lost')}), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/audit-forward')
    @requires_auth
    def status():
        return shown(current())

    @routes.post('/api/settings/audit-forward/test')
    @requires_auth
    def test():
        """Send one message with the settings in the form. Nothing is saved."""
        value = audit_forward.clean(request.get_json().get('settings'))
        now = time.monotonic()
        if tested['time'] and now - tested['time'] < TEST_INTERVAL:
            return jsonify(error='Wait a few seconds before testing again.'), 429
        tested['time'] = now
        error = None
        try:
            audit_forward.send(value, [dict(
                timestamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'), level='INFO',
                event='audit_forward_test', node=socket.gethostname(), username=session.get('user') or '-')])
        except audit_forward.ForwardError as problem:
            error = str(problem)
        audit('audit_forward_tested', server=value['host'], accepted=error is None)
        return jsonify(error=error, protocol=value['protocol']), 200, {'Cache-Control': 'no-store'}

    @routes.post('/api/settings/audit-forward')
    @requires_auth
    def save():
        data = request.get_json()
        value = audit_forward.clean(data['settings']) if data.get('settings') is not None else None
        previous = current()
        if data.get('revision') != revision(previous):
            return jsonify(error='Someone else changed these settings. Reload the page and try again.'), 409
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            with file_lock(str(path()) + '.lock'):
                if revision(current()) != revision(previous):
                    return jsonify(error='Someone else changed these settings. Reload the page and try again.'), 409
                if value == previous:
                    return shown(value)
                store(value, previous)
        except (OSError, TimeoutError):
            app.logger.exception('The settings of the log server could not be saved.')
            return jsonify(error='The settings of the log server could not be saved. Review the system log.'), 500
        return shown(value)

    def store(value, previous):
        """Save the settings. The previous server first receives the record of this change."""
        if value:
            # The first record is the one below. Another server also receives what the previous one missed.
            since = audit_forward.read(path())['since'] if previous else time.time() - 0.001
            audit_forward.write(path().with_suffix('.new'), dict(value, since=since))
        audit('audit_forward_changed', enabled=value is not None, server=value['host'] if value else '-',
              previous=previous['host'] if previous else '-')
        if previous:
            farewell()
        if value is None:
            path().unlink(missing_ok=True)
        if value is None or previous is None:
            # Records from a period without forwarding are not sent later.
            with file_lock(str(folder() / delivery.STATE) + '.lock', timeout=FAREWELL):
                (folder() / delivery.STATE).unlink(missing_ok=True)
        if value:
            path().with_suffix('.new').replace(path())

    def restore(value):
        with file_lock(str(path()) + '.lock'):
            store(value, current())

    app.extensions.setdefault('connections', {})['forward'] = (current, restore)

    def farewell():
        """The server that no longer receives the audit log still learns who changed that."""
        try:
            delivery.run(wait=FAREWELL)
        except (OSError, ValueError, TimeoutError):
            app.logger.warning('The previous log server did not receive the last audit records.')

    app.register_blueprint(routes)
