"""Notification settings for system administrators. The messages themselves come from app.runtime.notify."""
import hashlib
import json
import secrets
import socket
import time
from pathlib import Path

from flask import Blueprint, jsonify, request, session

from .._version import __version__
from ..core import notifications
from ..core.files import file_lock
from ..i18n import translate

TIMER = Path('/etc/systemd/system/proxypermit-notify.timer')
TEST_INTERVAL = 10


def register_notifications(app, requires_auth, folder, audit):
    routes = Blueprint('notifications', __name__)
    tested = dict(time=0.0)

    def path():
        return folder() / 'notifications.json'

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

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.errorhandler(notifications.NotificationError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @routes.errorhandler(OSError)
    def unavailable(_error):
        app.logger.exception('The notification settings could not be read or saved.')
        return jsonify(error='The notification settings could not be read or saved. Review the system log.'), 500

    def shown(value):
        state = {}
        try:
            saved = json.loads((folder() / 'notification-state.json').read_text(encoding='utf-8'))
            state = saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            pass
        problems = [notifications.CONDITIONS[key][3] for key, entry in state.get('conditions', {}).items()
                    if key in notifications.CONDITIONS and entry.get('since') is not None]
        delivery = {channel: result for channel, result in state.get('delivery', {}).items() if value.get(channel)}
        return dict(settings=notifications.public(value), revision=revision(value), problems=problems, delivery=delivery,
                    waiting=len(state.get('outbox', [])), checked=state.get('checked'), scheduled=TIMER.is_file())

    @routes.get('/api/settings/notifications')
    @requires_auth
    def status():
        return jsonify(shown(notifications.read(path())))

    @routes.post('/api/settings/notifications')
    @requires_auth
    def save():
        data = request.get_json(silent=True)
        with file_lock(str(path()) + '.lock'):
            previous = notifications.read(path())
            value = notifications.clean(data, previous)
            if data.get('revision') != revision(previous):
                return jsonify(error='Someone else changed the notifications. Reload the page and try again.'), 409
            if value != previous:
                notifications.write(path(), value)
                audit('notifications_changed', channels=' '.join(channel for channel in notifications.CHANNELS if value[channel]) or '-',
                      topics=' '.join(value['topics']) or '-')
        return jsonify(shown(value))

    @routes.post('/api/settings/notifications/test')
    @requires_auth
    def test():
        now = time.monotonic()
        if now - tested['time'] < TEST_INTERVAL and tested['time']:
            return jsonify(error='Wait a few seconds before sending another test message.'), 429
        tested['time'] = now
        value = notifications.read(path())
        channels = [channel for channel in notifications.CHANNELS if value[channel]]
        if not channels:
            return jsonify(error='Save an e-mail address or webhook first.'), 409
        item = notifications.message('test', 'test', language=value['language'], node=socket.gethostname(), version=__version__)
        results = {}
        for channel in channels:
            try:
                notifications.SENDERS[channel](value[channel], item)
                results[channel] = None
            except notifications.NotificationError as error:
                results[channel] = translate(str(error))
        audit('notification_test', 'warning' if any(results.values()) else 'info',
              delivered=' '.join(channel for channel in channels if not results[channel]) or '-')
        return jsonify(results=results)

    app.register_blueprint(routes)
