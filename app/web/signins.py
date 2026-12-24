"""Recent sign-ins for administrators, and for each user their own."""
import ipaddress
import time

from flask import Blueprint, jsonify, session

from ..core import console_settings
from .logs import audit_records, policy

SUCCESS = frozenset({'login_success', 'token_consume_success'})
FAILED = frozenset({'login_failed', 'login_blocked', 'login_rejected', 'totp_blocked', 'token_consume_failed'})
EVENTS = SUCCESS | FAILED
FIELDS = ('ip', 'client', 'auth_method')
MODES = ('full', 'masked', 'hash')
SCAN, SHOWN = 2000, 200

BROWSERS = (('Edg', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('FxiOS/', 'Firefox'), ('CriOS/', 'Chrome'),
            ('Chrome/', 'Chrome'), ('Safari/', 'Safari'), ('curl/', 'curl'), ('python', 'Python'))
SYSTEMS = (('Windows', 'Windows'), ('Android', 'Android'), ('iPhone', 'iOS'), ('iPad', 'iPadOS'), ('CrOS', 'ChromeOS'),
           ('Mac OS X', 'macOS'), ('Linux', 'Linux'))


def address_mode():
    """How sign-in addresses are recorded; follows LOG_IP_MODE until chosen explicitly."""
    for key in ('SIGNIN_IP_MODE', 'LOG_IP_MODE'):
        value = console_settings.live.get(key).lower().strip()
        if value:
            return value if value in MODES else 'masked'
    return 'masked'


def describe_client(agent):
    """Browser and system family only. Versions are unreliable and would add personal data."""
    found = (next((name for mark, name in names if mark in (agent or '')), '') for names in (BROWSERS, SYSTEMS))
    return ' · '.join(filter(None, found))


def used_before(address, earlier):
    """Also when the earlier sign-ins recorded only the network of this address."""
    try:
        return address in earlier or any(ipaddress.ip_address(address) in ipaddress.ip_network(network)
                                         for network in earlier if '/' in network)
    except ValueError:
        return address in earlier


def summarize(records, accounts, names):
    """Newest first. Marks a successful sign-in from an address that user did not use before."""
    seen, result = {}, []
    # A successful sign-in proves that the name was an account, even when it has been removed since.
    signed_in = {record['audit']['username'] for record in records if record['audit']['event'] in SUCCESS
                 or record['fields'].get('auth_method') == 'company'}
    for record in sorted(records, key=lambda item: item['_time']):
        event, user, fields = record['audit']['event'], record['audit']['username'], record['fields']
        address, success = fields['ip'], event in SUCCESS
        first = False
        if success:
            earlier = seen.setdefault(user, set())
            first = bool(earlier) and not used_before(address, earlier)
            earlier.add(address)
        present = accounts is None or user in accounts
        # An unknown name may be a password typed into the wrong field.
        result.append(dict(time=record['timestamp'], success=success, event=event, user=user if present or user in signed_in else None, removed=not present and user in signed_in,
                           address=address, name=names.get(address, ''), client=fields['client'],
                           method=fields['auth_method'], newAddress=first))
    return result[::-1]


def register_signins(app, requires_auth, *, audit_path, accounts, names):
    routes = Blueprint('signins', __name__)

    @routes.get('/api/sign-ins')
    @requires_auth
    def recent():
        now, days, actor = time.time(), policy()['auditDays'], session.get('user')
        everyone = app.extensions['has_permission']('admin')

        def accept(entry):
            audit = entry.get('audit') or {}
            return audit.get('event') in EVENTS and (everyone or bool(actor) and audit.get('username') == actor)
        try:
            records, partial = audit_records(audit_path(), now - days * 86400, now + 60, SCAN, accept=accept, fields=FIELDS)[:2]
        except (OSError, TimeoutError, ValueError):
            app.logger.warning('The audit log could not be read for the sign-in overview.')
            return jsonify(error='Sign-ins could not be read.'), 503, {'Cache-Control': 'no-store'}
        items = summarize(records, accounts(), names())
        return jsonify(items=items[:SHOWN], everyone=everyone, days=days, addressMode=address_mode(),
                       partial=bool(partial) or len(items) > SHOWN), 200, {'Cache-Control': 'no-store'}

    app.register_blueprint(routes)
