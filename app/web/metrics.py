"""Measurements for a monitoring system at /metrics, and their setting. Off until an administrator creates a token."""
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, jsonify, request, session

from .._version import __version__
from ..core import ha_certificates, management_tls, metrics
from ..core.files import file_lock
from ..core.filter_sources import FilterSources
from ..runtime import notify
from .settings import secure_access

KEEP = 10  # Seconds; several monitoring servers do not each start the checks.
TOPICS = ('service', 'certificates', 'security')


def owns_virtual_ip():
    address = os.getenv('VIP_ADDRESS', '')
    if not address:
        return None
    try:
        interfaces = json.loads(subprocess.run(('ip', '-j', 'address', 'show'), check=True, capture_output=True, text=True, timeout=2).stdout)
        return int(any(item.get('local') == address for interface in interfaces for item in interface.get('addr_info', [])))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def certificates(now):
    """Certificates with a known end, as (name, Unix time)."""
    console = (management_tls.status(now=now) or {}).get('expires')
    if console:
        yield 'management', int(datetime.strptime(console, '%Y-%m-%d %H:%M UTC').replace(tzinfo=timezone.utc).timestamp())
    if os.getenv('PROXYPERMIT_HA_NODE') == 'a':
        internal = ha_certificates.file_expires(Path('/etc/proxypermit/ha-tls/cert.pem'))
    else:
        internal = (notify.replication('replication-status') or {}).get('certificateExpires')
    if type(internal) is int:
        yield 'ha', internal


def gather(filters, now):
    """Every measurement on its own: one that fails leaves the others in place."""
    def safely(action):
        try:
            return action()
        except (OSError, ValueError, TypeError, KeyError, TimeoutError, subprocess.SubprocessError):
            return None
    samples = [('build_info', dict(version=__version__, node=os.getenv('PROXYPERMIT_HA_NODE') or 'standalone'), 1)]
    topics = TOPICS + (('ha',) if os.getenv('PROXYPERMIT_HA_NODE') in ('a', 'b') else ())
    # An answer already shows that the console runs.
    samples += [('check_ok', dict(check=name), int(result == '')) for name, result in notify.observe(now, topics).items()
                if result is not None and name != 'console']
    samples += [('certificate_expires_timestamp_seconds', dict(certificate=name), end) for name, end in safely(lambda: list(certificates(now))) or []]
    samples += [(name, {}, value) for name, value in metrics.statistics(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf')).items()]
    folders = {notify.folder(), Path(os.getenv('AUDIT_LOG_PATH', '/var/log/proxypermit/audit.log')).parent}
    folder = notify.folder()
    return samples + [
        ('filter_rules', {}, safely(lambda: sum(entry['type'] != 'comment' and entry['state'] == 'on' for entry in filters.read_whitelist()))),
        ('filter_list_domains', {}, safely(lambda: FilterSources(folder).state()['applied'].get('count'))),
        ('filter_changed_timestamp_seconds', {}, safely(lambda: int(Path(filters.whitelist_path).stat().st_mtime))),
        ('disk_free_ratio', {}, safely(lambda: round(min(usage.free / usage.total for usage in map(shutil.disk_usage, folders)), 4))),
        ('virtual_ip_active', {}, owns_virtual_ip()),
    ]


def register_metrics(app, requires_auth, filters, *, folder, audit):
    routes = Blueprint('metrics', __name__)
    latest, single = dict(text='', time=None), threading.Lock()

    def path():
        return folder() / 'metrics.json'

    @routes.get('/metrics')
    def scrape():
        saved = metrics.read(path())
        if saved is None:
            return 'Not found\n', 404, {'Content-Type': 'text/plain; charset=utf-8'}
        if not secure_access():
            return 'Use HTTPS\n', 403, {'Content-Type': 'text/plain; charset=utf-8'}
        if not metrics.allowed(saved, request.headers.get('Authorization')):
            return 'Unauthorized\n', 401, {'Content-Type': 'text/plain; charset=utf-8', 'WWW-Authenticate': 'Bearer'}
        with single:
            if latest['time'] is None or time.monotonic() - latest['time'] > KEEP:
                latest.update(text=metrics.render(gather(filters, time.time())), time=time.monotonic())
            text = latest['text']
        return text, 200, {'Content-Type': 'text/plain; version=0.0.4; charset=utf-8', 'Cache-Control': 'no-store'}

    def restore(value):
        """Accept the token from a backup again."""
        with file_lock(str(path()) + '.lock'):
            metrics.write(path(), value)
        audit('metrics_changed', username=session.get('user') or '-', enabled=True)

    app.extensions.setdefault('connections', {})['metrics'] = (lambda: metrics.read(path()), restore)

    def shown(token=None):
        saved = metrics.read(path())
        return jsonify(created=saved['created'] if saved else None, address=request.url_root.rstrip('/') + '/metrics',
                       **({'token': token} if token else {})), 200, {'Cache-Control': 'no-store'}

    @routes.get('/api/settings/metrics')
    @requires_auth
    def status():
        return shown()

    @routes.post('/api/settings/metrics')
    @requires_auth
    def save():
        request.max_content_length = 16 * 1024
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('action') not in ('create', 'remove'):
            return jsonify(error='Invalid input.'), 400
        if not secure_access():
            return jsonify(error='Open this console over HTTPS to change monitoring.'), 403
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        created = None
        try:
            with file_lock(str(path()) + '.lock'):
                if data['action'] == 'create':
                    created = metrics.create(path())
                else:
                    metrics.remove(path())
        except (OSError, TimeoutError):
            app.logger.exception('The monitoring setting could not be saved.')
            return jsonify(error='Monitoring could not be saved. Review the system log.'), 500
        audit('metrics_changed', username=session.get('user') or '-', enabled=created is not None)
        return shown(created)

    app.register_blueprint(routes)
