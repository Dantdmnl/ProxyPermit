"""Own filter rules with the last day they were used, for the window that finds unused rules."""
import hashlib
from pathlib import Path

from flask import Blueprint, jsonify

from ..core import rule_usage
from ..core.native_filter import native_pattern
from ..core.tinyproxy import ConfigError, log_level
from .filter_check import read_policy
from .proxy import config_store


def register_rule_usage(app, requires_auth, manager, *, folder):
    routes = Blueprint('rule_usage', __name__)

    @routes.get('/api/filter/usage')
    @requires_auth
    def usage():
        try:
            mode, content, _options = read_policy(app)
            reason = rule_usage.obstacle(mode, log_level(config_store().path.read_text(encoding='utf-8-sig')))
            state = rule_usage.load(folder())
            entries = manager.read_whitelist() if content is not None else []
            revision = hashlib.sha256(Path(manager.whitelist_path).read_bytes()).hexdigest() if entries else None
        except ConfigError as error:
            return jsonify(error=str(error)), 409
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The use of filter rules could not be read.')
            return jsonify(error='The filter rules could not be read.'), 503
        rules = []
        for entry in entries:
            # A comment is not a rule, a temporary rule ends by itself, and the others do not work all the time.
            if entry['type'] not in ('regex', 'domain') or entry.get('expires') or entry['state'] != 'on' or entry['hours']:
                continue
            seen, used, days = rule_usage.unused_days(state, native_pattern(entry['original']))
            rules.append(dict(id=entry['id'], seen=seen, used=used, days=days))
        return jsonify(rules=rules, revision=revision, mode=mode['filterMode'], obstacle=reason, counted=len(state['days'])), 200, {'Cache-Control': 'no-store'}

    app.register_blueprint(routes)
