"""Show whether the filter lets an address through, and which rule decides that."""
import ipaddress

from flask import Blueprint, jsonify, request

from ..core import rule_state
from ..core.filter_lists import file_lines, generated_part, own_part, possible_rules
from ..core.native_filter import matching_lines
from ..core.tinyproxy import ConfigError, option_on, summary
from ..core.validators import WhitelistValidator
from .proxy import config_store


def host_of(text):
    """The name a browser asks the proxy for, from an address, a URL or a name with special characters."""
    host = WhitelistValidator.normalize_domain_input(text.strip().lstrip('.'))
    if not host.isascii():
        try:
            host = host.encode('idna').decode('ascii')
        except UnicodeError:
            return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return host if '*' not in host and WhitelistValidator.validate_domain(host)[0] else None


def read_policy(app):
    """The mode, the filter file that the proxy uses, and how to compare a name with it. Without a filter there is no content."""
    config = config_store().path.read_text(encoding='utf-8-sig')
    mode = summary(config)
    if mode['filterMode'] == 'disabled' or mode['filterURLs']:
        return mode, None, {}
    # Refuses a filter file that is not the one the proxy uses.
    return mode, app.extensions['ha_policy_tools']['filter_store'](config)[0].read()['content'], dict(case_sensitive=option_on(config, 'FilterCaseSensitive'))


def register_filter_check(app, requires_auth):
    routes = Blueprint('filter_check', __name__)

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    def origins(host, mode):
        """Names of the lists behind a rule. Node B has the rules, but not the lists."""
        try:
            return app.extensions['filter_list_origins'](host, mode)
        except (OSError, ValueError):
            return []

    def decide(text):
        """(answer, status) for an address: whether the filter lets it through, and why."""
        host = host_of(text) if isinstance(text, str) and len(text) <= 2048 else None
        if not host:
            return dict(error='Enter a host name or IP address, such as www.example.com.'), 400
        try:
            mode, content, options = read_policy(app)
            if mode['filterMode'] == 'disabled':
                return dict(host=host, allowed=True, mode='disabled', rules=[], more=False), 200
            if mode['filterURLs']:
                return dict(error='This proxy filters complete URLs, so a name alone cannot be checked.'), 409
            found, more = matching_lines(own_part(content), mode['filterType'].lower(), host, **options)
            # Rules that match but do not work now: switched off, or outside their hours.
            idle = [line for line in map(str.strip, file_lines(own_part(content))) if rule_state.MARK.match(line)]
            asleep = {rule_state.split(line)[1]: line for line in idle}
            waiting = matching_lines('\n'.join(asleep), mode['filterType'].lower(), host, **options)[0] if asleep else []
            listed = bool(matching_lines(possible_rules(generated_part(content), host), mode['filterType'].lower(), host, **options, limit=1)[0])
        except ConfigError as error:
            return dict(error=str(error)), 409
        except (OSError, ValueError, TimeoutError):
            app.logger.exception('The address could not be compared with the filter rules.')
            return dict(error='The address could not be checked. Review the system log.'), 500
        return dict(host=host, allowed=bool(found or listed) == (mode['filterMode'] == 'allowlist'), mode=mode['filterMode'],
                    rules=[app.extensions['describe_rule'](line) for line in found], more=more,
                    idle=[app.extensions['describe_rule'](asleep[line]) for line in waiting if line in asleep], listed=listed, lists=origins(host, mode['filterMode']) if listed else []), 200

    app.extensions['check_address'] = decide

    @routes.post('/api/filter/check')
    @requires_auth
    def check():
        data = request.get_json(silent=True)
        answer, status = decide(data.get('address') if isinstance(data, dict) else None)
        return jsonify(answer), status

    app.register_blueprint(routes)
