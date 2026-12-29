"""Remove several filter rules, or switch them off or on, in one change."""
from flask import Blueprint, jsonify, request


def register_rule_selection(app, requires_auth, manager, *, mutation, activate, audit, entry):
    routes = Blueprint('rule_selection', __name__)

    def selection(data):
        """The chosen rules and why they cannot be used. IDs are line numbers, so they only mean something with the list they came from."""
        chosen = data.get('entry_ids')
        if not isinstance(data.get('revision'), str):
            return None, 'Invalid filter revision.'
        if not isinstance(chosen, list) or not chosen or any(type(item) is not int for item in chosen):
            return None, 'Rule IDs must be integers.'
        return chosen, None

    @routes.post('/api/entries/switch')
    @requires_auth
    @mutation
    def switch():
        data = request.get_json()
        chosen, error = selection(data)
        if not error and type(data.get('active')) is not bool:
            error = 'Invalid input.'
        if not error:
            entries = manager.read_whitelist()
            error = manager.switch_entries(chosen, data['active'])[1]
        if error:
            return jsonify(success=False, error=error), 400
        activate('policy')
        lines = [entries[identifier]['original'] for identifier in sorted(set(chosen))]
        audit('whitelist_switch_on' if data['active'] else 'whitelist_switch_off', count=len(lines), entries=' '.join(entry(line) for line in lines[:20]),
              filter_version=manager.last_version or '')
        return jsonify(success=True, changed=len(lines))

    @routes.post('/api/entries/remove')
    @requires_auth
    @mutation
    def remove():
        chosen, error = selection(request.get_json())
        if not error:
            error = manager.delete_entries(chosen)[1]
        if error:
            return jsonify(success=False, error=error), 400
        activate('policy')
        audit('whitelist_delete_many', count=len(set(chosen)), filter_version=manager.last_version or '')
        return jsonify(success=True, removed=len(set(chosen)))

    app.register_blueprint(routes)
