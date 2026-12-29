"""The interface for scripts at /api/v1.

Every request carries a token. Browser sessions do not count here, so no other website can use them.
"""
import os
import re
import threading
import time
from datetime import datetime

from flask import Blueprint, g, jsonify, request

from .._version import __version__
from ..core import api_tokens as tokens, rule_expiry, rule_state
from ..core.tinyproxy import ConfigError
from .api_tokens import moment
from .filter_check import read_policy
from .settings import secure_access

MAX_RULES = 1000
MAX_BODY = 1024 * 1024
REPORT_EVERY = 60  # Seconds between audit records about refused requests from one address.
REFUSED = dict(missing='Send a token in the header Authorization: Bearer.', invalid='This token is not known.', expired='This token has expired.',
               address='This token cannot be used from this address.')


def register_api(app, manager, *, folder, mutation, activate, activation, audit, entry_value, client_address):
    api = Blueprint('api', __name__, url_prefix='/api/v1')
    reported, single = {}, threading.Lock()

    def path():
        return folder() / tokens.FILE

    def fail(text, status, **extra):
        return jsonify(error=text, **extra), status

    def report(reason, item):
        """One audit record a minute for each address: a script with an old token can ask every second."""
        address, now = client_address(), time.monotonic()
        with single:
            for key in [key for key, seen in reported.items() if now - seen > REPORT_EVERY]:
                del reported[key]
            if (address, reason) in reported or len(reported) > 1000:
                return
            reported[address, reason] = now
        g.api_actor = 'token:' + item['name'] if item else '-'
        audit('api_access_refused', level='warning', reason=reason)

    @api.before_request
    def authorize():
        request.max_content_length = MAX_BODY
        try:
            saved = tokens.read(path())
        except (OSError, ValueError):
            app.logger.exception('The access tokens cannot be read.')
            return fail('The access tokens cannot be read. Review the system log.', 500)
        if not saved['tokens']:
            return fail('Access for scripts is off.', 404)
        if not secure_access():
            return fail('Use https:// for this address.', 403)
        item, reason = tokens.find(saved, request.headers.get('Authorization'), client_address())
        if reason:
            report(reason, item)
            answer = jsonify(error=REFUSED[reason])
            answer.headers['WWW-Authenticate'] = 'Bearer'
            return answer, 401
        g.api_actor, g.api_role = 'token:' + item['name'], 'script'
        if request.method not in ('GET', 'HEAD') and item['access'] != 'rules':
            audit('permission_denied', level='warning', required='rules')
            return fail('This token can only read.', 403)
        try:
            tokens.note_use(folder() / tokens.USED, item['id'], {other['id'] for other in saved['tokens']})
        except (OSError, TimeoutError):
            pass  # The date of last use is a help, not a condition.
        return None

    @api.errorhandler(ConfigError)
    def unusable(error):
        return fail(str(error), 409)

    @api.get('/status')
    def status():
        try:
            mode = read_policy(app)[0]['filterMode']
        except (OSError, ValueError):
            mode = None
        obstacle = app.extensions['rules_obstacle']()
        return jsonify(version=__version__, node=os.getenv('PROXYPERMIT_HA_NODE') or 'standalone', mode=mode,
                       proxyRunning=manager.get_service_status()['running'], canChangeRules=obstacle is None, obstacle=obstacle,
                       lastChange=(activation() or {}).get('state'))

    @api.get('/rules')
    def rules():
        return jsonify(rules=[shown(entry) for entry in manager.read_whitelist() if entry['type'] != 'comment'])

    def shown(entry):
        hours = entry['hours'] and dict(entry['hours'], days=[rule_state.DAYS[day] for day in entry['hours']['days']])
        return dict(address=entry['domain_hint'], pattern=entry['content'], description=entry['description'], expires=moment(entry['expires']),
                    enabled=entry['state'] != rule_state.OFF, hours=hours, active=entry['state'] == rule_state.ON)

    def times(value):
        """The requested hours, with the names of days as in the answer."""
        if isinstance(value, dict) and isinstance(value.get('days'), list):
            unknown = [day for day in value['days'] if day not in rule_state.DAYS]
            if unknown:
                raise ValueError('Write days as ' + ', '.join(rule_state.DAYS) + '.')
            value = dict(value, days=[rule_state.DAYS.index(day) for day in value['days']])
        elif value is not None:
            raise ValueError('Write hours as {"days": ["Mon"], "start": "08:00", "end": "17:00", "zone": "Europe/Amsterdam"}.')
        return rule_state.clean(value)

    def named(item):
        """The pattern that a request means: an address, or a regular expression that is marked as one."""
        given = [key for key in ('address', 'pattern') if item.get(key) is not None]
        if len(given) != 1 or not isinstance(item[given[0]], str) or not item[given[0]].strip() or len(item[given[0]]) > 1024:
            raise ValueError('Give each rule either an address or a pattern.')
        text = item[given[0]].strip()
        if given[0] == 'address' and not re.fullmatch(r'[^\s\\^$()\[\]{}|+?#]+', text):
            raise ValueError(f'Not a usable address: {text[:100]}')
        pattern, error = manager.rule_pattern(text)
        if error:
            raise ValueError(f'{text[:100]}: {error}')
        return pattern

    def end(item):
        """The requested end time as keyword, or nothing when the request does not mention it."""
        if 'expires' in item and item['expires'] is None:
            return dict(expires=None)
        if item.get('expires') is not None:
            if not isinstance(item['expires'], str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)', item['expires']):
                raise ValueError('Write an end time as 2027-01-31T18:00:00Z.')
            item = dict(item, expires_at=int(datetime.fromisoformat(item['expires'].replace('Z', '+00:00')).timestamp()))
        found = rule_expiry.requested({key: item.get(key) for key in ('expires_in', 'expires_at')})
        return {} if found is None else dict(expires=found)

    def requested():
        """The rules in a request: one, or a list under "rules"."""
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('Send JSON with the header Content-Type: application/json.')
        items = data['rules'] if 'rules' in data else [data]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_RULES or any(not isinstance(item, dict) for item in items):
            raise ValueError(f'Send between 1 and {MAX_RULES} rules.')
        allowed = {'address', 'pattern', 'description', 'expires', 'expires_in', 'hours', 'enabled'}
        result, seen = [], set()
        for item in items:
            unknown = sorted(set(item) - allowed)
            if unknown:
                raise ValueError(f'Unknown field: {unknown[0][:40]}')
            if not isinstance(item.get('description', ''), (str, type(None))) or len(item.get('description') or '') > 500:
                raise ValueError('A description is a text of at most 500 characters.')
            if type(item.get('enabled', True)) is not bool:
                raise ValueError('Write enabled as true or false.')
            pattern = named(item)
            meaning = manager.domain_from_pattern(pattern) or pattern
            if meaning in seen:
                raise ValueError(f'The same rule appears twice: {meaning[:100]}')
            seen.add(meaning)
            result.append(dict(pattern=pattern, **({'description': ' '.join((item['description'] or '').split())} if 'description' in item else {}), **end(item),
                               **({'hours': times(item['hours'])} if 'hours' in item else {}), **({'enabled': item['enabled']} if 'enabled' in item else {})))
        return result

    def change(wanted, unwanted):
        error, results = manager.merge_rules(wanted, unwanted)
        if error:
            return fail(error, 400)
        names = [manager.domain_from_pattern(pattern) or pattern for pattern in unwanted or [item['pattern'] for item in wanted]]
        touched = [name for name, result in zip(names, results) if result not in ('unchanged', 'absent')]
        if touched:
            activate('policy')
            audit('whitelist_script_change', count=len(touched), entries=' '.join(entry_value(name) for name in touched[:20]),
                  action='remove' if unwanted else 'add', filter_version=manager.last_version or '')
        return jsonify(rules=[dict(rule=name, result=result) for name, result in zip(names, results)], changed=len(touched))

    @api.post('/rules')
    @mutation
    def add():
        try:
            return change(requested(), [])
        except ValueError as error:
            return fail(str(error), 400)

    @api.delete('/rules')
    @mutation
    def remove():
        """The rule is in the address, because some programs send no content with this method."""
        try:
            pattern = named(dict(address=request.args.get('address'), pattern=request.args.get('pattern')))
        except ValueError as error:
            return fail(str(error), 400)
        return change([], [pattern])

    @api.get('/check')
    def check():
        answer, code = app.extensions['check_address'](request.args.get('address'))
        if code == 200:
            answer = dict(address=answer['host'], allowed=answer['allowed'], mode=answer['mode'],
                          rules=[rule['text'] for rule in answer['rules']], lists=answer.get('lists', []))
        return jsonify(answer), code

    app.register_blueprint(api)
