"""Destinations that the filter refused lately, from the retained traffic log of this node."""
import json
import re
import sys
import time

from flask import Blueprint, jsonify, request, session

from ..core.filter_lists import generated_part, own_part, possible_rules
from ..core.native_filter import matching_hosts
from ..core.proxy_health import probe_settings
from ..core.tinyproxy import ConfigError, parse
from . import logs
from .filter_check import host_of, read_policy
from .proxy import config_store

PERIODS = {'hour': 3600, 'day': 86400, 'week': 7 * 86400}
REFUSED = re.compile(r'Proxying refused on filtered domain "([^"\s]{1,255})"')
SHOWN, SCANNED = 100, 40000
# Tinyproxy writes a refusal at the level Notice.
SILENT = ('critical', 'error', 'warning')


def refusals(since, until):
    """Log records of refused requests, newest first, and whether there are more than could be read."""
    if sys.platform == 'win32':
        return [], False
    records, partial = [], False
    for namespace in ('proxypermit-traffic', None) if logs.policy()['managed'] else (None,):
        found, more = logs.journal_records(namespace, since, until, SCANNED, units=('tinyproxy.service',),
                                           pattern='^Proxying refused on filtered domain', case_sensitive=True)
        records, partial = records + found, partial or more
    found, more, _external = logs.proxy_file_records(since, until, SCANNED, accept=lambda item: bool(REFUSED.fullmatch(item['_raw'])))
    return records + found, partial or more


def summarize(records, ignored):
    """Each refused destination with its number of requests and the first and last time."""
    hosts, seen = {}, set()
    for item in records:
        # The message without private addresses; the original only recognizes the health check of this node.
        original, shown = REFUSED.fullmatch(item['_raw']), REFUSED.fullmatch(item['message'])
        if not original or not shown or original[1].lower() == ignored or item['_id'] in seen:
            continue
        seen.add(item['_id'])
        name, moment = shown[1].lower(), int(item['_time'])
        entry = hosts.setdefault(name, dict(host=name, count=0, first=moment, last=moment))
        entry.update(count=entry['count'] + 1, first=min(entry['first'], moment), last=max(entry['last'], moment))
    return sorted(hosts.values(), key=lambda entry: (-entry['count'], -entry['last'], entry['host']))


def register_blocked(app, requires_auth):
    routes = Blueprint('blocked', __name__)

    def now_allowed(names):
        """Names that the saved rules let through by now, and the filter mode."""
        mode, content, options = read_policy(app)
        if mode['filterMode'] == 'disabled':
            return set(names), 'disabled'
        if content is None:
            return set(), 'urls'
        kind = mode['filterType'].lower()
        matched = matching_hosts(own_part(content), kind, names, **options)
        rest = [name for name in names if name not in matched]
        if rest:
            matched |= matching_hosts(possible_rules(generated_part(content), *rest), kind, rest, **options)
        return (matched if mode['filterMode'] == 'allowlist' else set(names) - matched), mode['filterMode']

    @routes.get('/api/filter/blocked')
    @requires_auth
    def destinations():
        period = request.args.get('period', 'day')
        if period not in PERIODS:
            return jsonify(error='Choose an hour, a day or a week.'), 400
        now = time.time()
        since = now - min(PERIODS[period], logs.policy()['trafficDays'] * 86400)
        try:
            with logs.QUERY_GATE.enter(True, (json.dumps(['blocked', session.get('user')]), 'blocked')):
                records, partial = refusals(since, now)
            configuration = config_store().path.read_text(encoding='utf-8-sig')
            level = next((row['args'][0].lower() for row in parse(configuration) if row['name'].lower() == 'loglevel' and row['args']), 'info')
            found = summarize(records, probe_settings(str(config_store().path))[1].lower())
            allowed, mode = now_allowed([entry['host'] for entry in found[:SHOWN]])
        except logs.QueryBusy:
            return jsonify(busy=True, error='Other log searches are still running. Try again in a moment.'), 503, {'Retry-After': '1'}
        except logs.QueryReplaced:
            return jsonify(error='A newer log request replaced this one.'), 409
        except ConfigError as error:
            return jsonify(error=str(error)), 409
        except (OSError, ValueError, EOFError, TimeoutError):
            app.logger.exception('The blocked destinations could not be read.')
            return jsonify(error='Cannot read logs. Check the service configuration.'), 503
        return jsonify(hosts=[dict(entry, allowed=entry['host'] in allowed, usable=host_of(entry['host']) == entry['host']) for entry in found[:SHOWN]],
                       total=len(found), requests=sum(entry['count'] for entry in found), partial=partial, since=int(since), mode=mode,
                       silent=level in SILENT), 200, {'Cache-Control': 'no-store'}

    app.register_blueprint(routes)
