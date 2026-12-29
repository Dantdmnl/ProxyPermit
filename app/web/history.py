"""Changes to the filter rules, with their differences and restoration."""
import hashlib
import re
import time

from flask import Blueprint, jsonify, request

from ..core import rule_expiry, rule_state
from ..core.filter_lists import own_part
from ..core.filter_history import MAX_LINES, NAME, differences
from .logs import audit_records, policy
from .proxy import domain_editor_error, rules_obstacle

GONE = 'This version is no longer available.'


def register_filter_history(app, requires_auth, manager, *, mutation, activate, audit, audit_path):
    routes = Blueprint('filter_history', __name__)

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    def live():
        path = manager.whitelist_path
        raw = path.read_bytes() if path.exists() else b''
        return own_part(raw.decode('utf-8')), hashlib.sha256(raw).hexdigest()

    def describe(line):
        state, line = rule_state.split(line)
        if line.startswith('#'):
            return dict(kind='comment', text=line[1:].strip(), description='')
        parts = re.split(r'\s+#', line, maxsplit=1)
        pattern = parts[0].strip()
        end, description = rule_expiry.split(parts[1].strip() if len(parts) > 1 else '')
        hours, description = rule_state.hours(description)
        facts = dict(state=None if state == 'on' else state, hours=hours, expires=end)
        return dict(kind='rule', text=manager.domain_from_pattern(pattern) or pattern, description=description or '', **{key: value for key, value in facts.items() if value})

    def present(result):
        """Readable lines, limited in number. Rules that differ only in notation stay recognizable."""
        shown = {side: [describe(line) for line in result[side][:MAX_LINES]] for side in ('removed', 'added')}
        for side, other in (('removed', 'added'), ('added', 'removed')):
            same = [dict(item) for item in shown[other]]
            for index, item in enumerate(shown[side]):
                if item in same:
                    shown[side][index] = dict(item, text=re.split(r'\s+#', rule_state.split(result[side][index])[1], maxsplit=1)[0].strip())
        return dict(shown, reordered=result['reordered'],
                    removedCount=len(result['removed']), addedCount=len(result['added']))

    app.extensions['describe_rule'] = describe
    app.extensions['describe_rule_changes'] = present

    def attribution(identifiers):
        """Who made each change, for as long as the audit log is retained."""
        now, wanted = time.time(), set(identifiers)
        try:
            records = audit_records(audit_path(), now - policy()['auditDays'] * 86400, now + 60, len(wanted) * 2,
                                    accept=lambda entry: entry.get('audit', {}).get('filterVersion') in wanted)[0]
        except (OSError, TimeoutError, ValueError):
            app.logger.warning('The audit log could not be read for the change history.')
            return {}
        return {entry['audit']['filterVersion']: entry['audit'] for entry in records}

    def obstacle():
        return rules_obstacle() or domain_editor_error(manager.whitelist_path)

    @routes.get('/api/entries/history')
    @requires_auth
    def changes():
        try:
            found = manager.history.changes(live()[0])
        except (OSError, UnicodeError):
            app.logger.exception('The change history could not be read')
            return jsonify(error='The change history could not be read.'), 500
        users = attribution(item['id'] for item in found)
        return jsonify(obstacle=obstacle(), changes=[dict(
            id=item['id'], time=item['time'].isoformat(), exact=item['exact'], reordered=item['reordered'],
            added=len(item['added']), removed=len(item['removed']),
            sample=next((describe(line)['text'] for line in item['added'] + item['removed']), ''),
            user=users.get(item['id'], {}).get('username'), event=users.get(item['id'], {}).get('event')) for item in found])

    @routes.get('/api/entries/history/<identifier>')
    @requires_auth
    def change(identifier):
        try:
            current, revision = live()
            item = next((item for item in manager.history.changes(current) if item['id'] == identifier), None)
        except (OSError, UnicodeError):
            app.logger.exception('The change history could not be read')
            return jsonify(error='The change history could not be read.'), 500
        if item is None:
            return jsonify(error=GONE), 404
        return jsonify(id=identifier, revision=revision, change=present(item),
                       restore=present(differences(current, item['before'])))

    @routes.post('/api/entries/history/<identifier>/restore')
    @requires_auth
    @mutation
    def restore(identifier):
        if not NAME.fullmatch(f'whitelist_{identifier}.txt.bak'):
            return jsonify(success=False, error=GONE), 404
        if not isinstance(request.get_json().get('revision'), str):
            return jsonify(success=False, error='Invalid filter revision.'), 400
        success, error = manager.restore_version(identifier)
        if not success:
            return jsonify(success=False, error=error), 409
        activate('policy')
        audit('whitelist_restore', restored=identifier, filter_version=manager.last_version or '')
        return jsonify(success=True, version=manager.last_version)

    app.register_blueprint(routes)
