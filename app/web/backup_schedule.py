"""Automatic backups: the settings, making one now and the files on this server."""
import hashlib
import json
import secrets
import time
from pathlib import Path

from flask import Blueprint, Response, jsonify, request, session

from ..core import backup, backup_schedule as schedule
from ..core.accounts import load_accounts
from ..core.files import LockTimeout, file_lock
from ..core.filter_sources import ListError
from ..core.tinyproxy import ConfigError, atomic_write
from .settings import secure_access

SETTINGS, STATE, KEY, KNOWN, FOLDER = 'backup-schedule.json', 'backup-schedule-state.json', 'backup-key', 'backup-known-host', 'automatic-backups'
FAILED = 'The backup could not be made. Review the system log.'
SCAN_INTERVAL = 2


def register_backup_schedule(app, requires_auth, *, folder, accounts_path, audit):
    routes = Blueprint('backup_schedule', __name__)
    scanned = dict(time=0.0)

    def path(name):
        return folder() / name

    def revision(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()

    def make(force=False):
        """Make a backup when one is due, or now, and send it. Returns the state, or None when there was nothing to do."""
        with file_lock(str(path(STATE)) + '.lock', timeout=0):
            settings, state, now = schedule.read(path(SETTINGS)), schedule.read_state(path(STATE)), time.time()
            if settings is None or not (force or schedule.due(settings, state, now)):
                return None
            state['attempted'], error = int(now), None
            try:
                # Send the same file again, until it is time for the next one. An absent server must not stop new backups here.
                again = state.get('unsent') and not force and (state.get('made') or 0) >= schedule.planned(settings, now)[0]
                waiting = path(FOLDER) / state['file'] if again else None
                if waiting is None or not waiting.is_file():
                    waiting = write(settings)
                    state.update(made=int(now), file=waiting.name)
                    audit('automatic_backup_created', file=waiting.name)
                    schedule.prune(path(FOLDER), settings['keep'])
                state['unsent'] = bool(settings['target'])
                if settings['target']:
                    schedule.send(settings['target'], waiting, path(KEY), path(KNOWN))
                    state.update(sent=int(time.time()), unsent=False)
                    audit('automatic_backup_sent', file=waiting.name, server=server(settings))
            except schedule.ScheduleError as problem:
                error = str(problem)
                app.logger.warning('The automatic backup was not sent: %s', error)
            except (OSError, ValueError, TimeoutError, KeyError, ConfigError, ListError):
                error = FAILED
                app.logger.exception('The automatic backup could not be made.')
            state['error'] = error
            atomic_write(path(STATE), json.dumps(state), 0o600)
            return state

    def write(settings):
        """One new encrypted file on this server."""
        document, text = app.extensions['build_backup'](schedule.sealing_key(settings['protection']))
        path(FOLDER).mkdir(mode=0o700, exist_ok=True)
        name, number = backup.file_name(document), 1
        file = path(FOLDER) / f'{name}.json'
        while file.exists():
            number += 1
            file = path(FOLDER) / f'{name}-{number}.json'
        atomic_write(file, text, 0o600)
        return file

    def server(settings):
        target = settings and settings['target']
        return '-' if not target else target['host'] if target['kind'] == 'sftp' else target['url'].split('/')[2]

    app.extensions['scheduled_backup'] = make

    @routes.before_request
    def limits():
        request.max_content_length = 64 * 1024
        if request.method == 'POST':
            token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
            if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
                return jsonify(error='The form expired. Reload the page and try again.'), 403
            if not isinstance(request.get_json(silent=True), dict):
                return jsonify(error='Invalid input.'), 400
            if not accounts_path() or session.get('user') not in load_accounts(accounts_path()):
                return jsonify(error='Backup requires local user accounts.'), 409
            if not secure_access():
                return jsonify(error='Open this console over HTTPS to change automatic backups.'), 403
        return None

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.errorhandler(schedule.ScheduleError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    def shown(**extra):
        settings, state = schedule.read(path(SETTINGS)), schedule.read_state(path(STATE))
        files = [dict(name=file.name, size=file.stat().st_size, made=int(file.stat().st_mtime)) for file in schedule.stored(path(FOLDER))]
        return jsonify(settings=schedule.public(settings), revision=revision(settings), files=files,
                       state={name: state.get(name) for name in ('made', 'sent', 'error')} if settings else {},
                       next=int(schedule.planned(settings, time.time())[1]) if settings else None, **extra)

    @routes.get('/api/settings/backup-schedule')
    @requires_auth
    def status():
        return shown()

    @routes.post('/api/settings/backup-schedule/server')
    @requires_auth
    def check_server():
        """The key of the SSH server, to compare, and the key of this node, to add there."""
        data, now = request.get_json(), time.monotonic()
        if scanned['time'] and now - scanned['time'] < SCAN_INTERVAL:
            return jsonify(error='Wait a few seconds before testing again.'), 429
        scanned['time'] = now
        key = schedule.scan(data.get('host'), data.get('port'))
        return jsonify(hostKey=key, fingerprint=schedule.fingerprint(key))

    @routes.post('/api/settings/backup-schedule/key')
    @requires_auth
    def public_key():
        with file_lock(str(path(KEY)) + '.lock'):
            return jsonify(publicKey=schedule.key_pair(path(KEY)))

    @routes.post('/api/settings/backup-schedule')
    @requires_auth
    def save():
        data = request.get_json()
        previous = schedule.read(path(SETTINGS))
        value = data.get('settings')
        if value is not None:
            if not isinstance(value, dict):
                raise schedule.ScheduleError('Invalid input.')
            value = schedule.clean(dict(value, protection=schedule.protect(data['passphrase']) if data.get('passphrase') else (previous or {}).get('protection'),
                                        target=with_password(value.get('target'), previous)))
        if data.get('revision') != revision(previous):
            return jsonify(error='Someone else changed these settings. Reload the page and try again.'), 409
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        try:
            with file_lock(str(path(STATE)) + '.lock', timeout=5):
                if revision(schedule.read(path(SETTINGS))) != revision(previous):
                    return jsonify(error='Someone else changed these settings. Reload the page and try again.'), 409
                if value is None:
                    path(SETTINGS).unlink(missing_ok=True)
                else:
                    atomic_write(path(SETTINGS), json.dumps(value), 0o600)
                    if value['target'] and value['target']['kind'] == 'sftp':
                        schedule.key_pair(path(KEY))
                state = schedule.read_state(path(STATE))
                # The first backup follows at the next planned moment, not at once.
                atomic_write(path(STATE), json.dumps(dict(since=int(time.time()), made=state.get('made'), sent=state.get('sent'), file=state.get('file'))), 0o600)
        except LockTimeout:
            return jsonify(error='A backup is being made. Try again in a moment.'), 409
        except (OSError, TimeoutError):
            app.logger.exception('The settings of automatic backups could not be saved.')
            return jsonify(error='The setting could not be saved. Review the system log.'), 500
        audit('automatic_backup_changed', enabled=value is not None, server=server(value))
        return shown()

    def with_password(target, previous):
        """Use the saved password only for the address that it was entered for."""
        saved = previous and previous['target']
        if (isinstance(target, dict) and target.get('kind') == 'webdav' and not target.get('password') and saved and saved['kind'] == 'webdav'
                and (saved['url'], saved['username']) == (str(target.get('url')).strip().rstrip('/'), target.get('username'))):
            return dict(target, password=saved['password'])
        return target

    @routes.post('/api/settings/backup-schedule/run')
    @requires_auth
    def run():
        try:
            state = make(force=True)
        except LockTimeout:
            return jsonify(error='A backup is being made. Try again in a moment.'), 409
        if state is None:
            return jsonify(error='Save the settings first.'), 409
        return shown(failed=state['error'])

    @routes.get('/api/settings/backup-schedule/files/<name>')
    @requires_auth
    def download(name):
        file = next((item for item in schedule.stored(path(FOLDER)) if item.name == name), None)
        if file is None:
            return jsonify(error='This backup no longer exists.'), 404
        audit('automatic_backup_downloaded', file=name)
        return Response(Path(file).read_bytes(), mimetype='application/json', headers={'Content-Disposition': f'attachment; filename="{name}"'})

    app.register_blueprint(routes)
