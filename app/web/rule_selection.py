"""Remove several filter rules in one change."""
from flask import Blueprint, jsonify, request


def register_rule_selection(app, requires_auth, manager, *, mutation, activate, audit):
    routes = Blueprint('rule_selection', __name__)

    @routes.post('/api/entries/remove')
    @requires_auth
    @mutation
    def remove():
        data = request.get_json()
        chosen = data.get('entry_ids')
        # IDs are line numbers, so they only mean something together with the list they came from.
        if not isinstance(data.get('revision'), str):
            return jsonify(success=False, error='Invalid filter revision.'), 400
        if not isinstance(chosen, list) or not chosen or any(type(item) is not int for item in chosen):
            return jsonify(success=False, error='Rule IDs must be integers.'), 400
        success, error = manager.delete_entries(chosen)
        if not success:
            return jsonify(success=False, error=error), 400
        activate('policy')
        audit('whitelist_delete_many', count=len(set(chosen)), filter_version=manager.last_version or '')
        return jsonify(success=True, removed=len(set(chosen)))

    app.register_blueprint(routes)
