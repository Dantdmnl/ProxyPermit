"""E-mail and webhook messages when something needs attention, and when it is over."""
import hashlib
import hmac
import json
import re
import secrets
import smtplib
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from urllib.parse import urlsplit

from .connection import FAILURES, explain
from .schedule import planned
from .tinyproxy import atomic_write

CATALOGS = Path(__file__).resolve().parents[1] / 'i18n' / 'catalogs'
TOPICS = ('service', 'ha', 'certificates', 'security', 'updates')
CHANNELS = ('email', 'webhook')
FORMATS = ('json', 'slack', 'teams', 'discord')
SECURITY = ('starttls', 'tls', 'none')
DEFAULT = dict(language='en', topics=list(TOPICS), summary=None, email=None, webhook=None)
SUMMARY_HOUR = 8
MAX_RECIPIENTS = 10
TIMEOUT = 10
DAY = 86400
# Waiting times after a failed delivery. A message older than a day is dropped.
RETRIES = (60, 300, 900, 3600, 4 * 3600)
MAX_OUTBOX = 50
ADDRESS = re.compile(r'[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?')
HOST = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39}')

# key: topic, failed checks in a row before it counts, days between reminders,
#      title when it starts, title when it is over (None: say nothing), what to do.
CONDITIONS = {
    'proxy': ('service', 2, 1, 'Tinyproxy does not respond', 'Tinyproxy responds again',
              'Clients cannot use this proxy. Check the service with: systemctl status tinyproxy'),
    'crash': ('service', 1, 0, 'Tinyproxy stopped unexpectedly and started again', None,
              'Open connections were broken. Look for the cause with: journalctl -u tinyproxy'),
    'console': ('service', 2, 1, 'The management console is not running', 'The management console is running again',
                'The proxy can still be working. Check the service with: systemctl status proxypermit'),
    'disk': ('service', 2, 1, 'The disk is almost full', 'There is enough disk space again',
             'Logs and new settings cannot be saved when the disk is full.'),
    'protection': ('ha', 3, 1, 'Failover protection is not complete', 'Failover protection is complete again',
                   'Check quorum, the witness and fencing in the cluster overview.'),
    'standby': ('ha', 5, 1, 'No standby node is available', 'A standby node is available again',
                'The proxy keeps working, but no other node can take over now.'),
    'sync': ('ha', 5, 1, 'The nodes do not exchange the shared policy', 'The nodes exchange the shared policy again',
             'New filter rules do not reach both nodes. Check the cluster overview.'),
    'certificate': ('certificates', 1, 7, 'A certificate expires soon', 'The certificate has been renewed',
                    'Renew it before that date. Administrators see the steps under Settings.'),
    'token': ('certificates', 1, 7, 'A token for a script expires soon', 'No token for a script expires soon',
              'Create a new token under Access for scripts, use it in that script and remove the old one.'),
    'lists': ('service', 2, 1, 'A filter list needs attention', 'The filter lists are up to date again',
              'The last good version stays active. Open Filter lists in the console.'),
    'rules': ('service', 3, 1, 'A temporary rule did not change on time', 'The temporary rules are up to date again',
              'Open the filter rules in the console. Publish or discard waiting changes, or change the rule yourself.'),
    'backup': ('service', 1, 1, 'The automatic backup failed', 'The automatic backup works again',
               'ProxyPermit tries again every hour. Check the settings under Automatic backup.'),
    'forward': ('security', 15, 1, 'The central log server does not receive the audit log', 'The central log server receives the audit log again',
                'The records are kept on this node and are sent as soon as the server can be reached.'),
    'signins': ('security', 1, 0, 'Sign-in was blocked after repeated failures', None,
                'Check the sign-ins under Settings for the account and the IP address.'),
    'update': ('updates', 1, 0, 'A new version of ProxyPermit is available', None,
               'Read the release notes, then update from Settings or with the installer.'),
}


class NotificationError(ValueError):
    """The message is shown to the administrator."""


class PartlyDelivered(NotificationError):
    """The others have the message. Recipients holds only the addresses for which another attempt makes sense."""
    def __init__(self, recipients):
        super().__init__('The mail server refused some of the recipients.')
        self.recipients = recipients


def _text(value, maximum, message):
    if not isinstance(value, str) or len(value) > maximum or (value and not value.isprintable()):
        raise NotificationError(message)
    return value.strip()


def _address(value):
    value = _text(value, 320, 'Enter a valid e-mail address.')
    if not ADDRESS.fullmatch(value) or '..' in value:
        raise NotificationError('Enter a valid e-mail address.')
    return value


def clean_email(data, previous=None):
    previous = previous or {}
    host = _text(data.get('host'), 253, 'Enter the name of the mail server.')
    if not HOST.fullmatch(host):
        raise NotificationError('Enter the name of the mail server.')
    port, security = data.get('port'), data.get('security')
    if type(port) is not int or not 1 <= port <= 65535:
        raise NotificationError('Enter a port between 1 and 65535.')
    if security not in SECURITY:
        raise NotificationError('Choose how the connection to the mail server is encrypted.')
    username = _text(data.get('username', ''), 256, 'Invalid user name for the mail server.')
    recipients = data.get('recipients')
    if not isinstance(recipients, list) or not 1 <= len(recipients) <= MAX_RECIPIENTS:
        raise NotificationError('Enter one to ten recipients.')
    result = dict(host=host, port=port, security=security, username=username, password='',
                  sender=_address(data.get('sender')), recipients=list(dict.fromkeys(map(_address, recipients))))
    if username:
        if security == 'none':
            raise NotificationError('A password is only sent over an encrypted connection. Choose STARTTLS or TLS.')
        password = data.get('password') or ''
        if not isinstance(password, str) or len(password) > 1024 or '\0' in password:
            raise NotificationError('Invalid password for the mail server.')
        same = all(previous.get(key) == result[key] for key in ('host', 'port', 'security', 'username'))
        # A saved password goes only to the server it was entered for.
        result['password'] = password or (previous.get('password', '') if same else '')
        if not result['password']:
            raise NotificationError('Enter the password for this mail server.')
    return result


def clean_webhook(data, previous=None):
    previous = previous or {}
    url = _text(data.get('url') or '', 2048, 'Enter an HTTPS address for the webhook.') or previous.get('url', '')
    try:
        parts = urlsplit(url)
        valid = (parts.scheme == 'https' and parts.hostname and HOST.fullmatch(parts.hostname) and parts.port != 0
                 and not parts.username and not parts.password and not parts.fragment and url.isascii() and ' ' not in url)
    except ValueError:
        valid = False
    if not valid:
        raise NotificationError('Enter an HTTPS address for the webhook.')
    if data.get('format') not in FORMATS:
        raise NotificationError('Choose the kind of webhook.')
    key = previous.get('key') or secrets.token_urlsafe(32)
    return dict(url=url, format=data['format'], key=key)


def clean(data, previous=None):
    """Validated settings. Empty secret fields keep the saved value."""
    previous = previous or DEFAULT
    if not isinstance(data, dict) or data.get('language') not in ('en', 'nl'):
        raise NotificationError('Invalid notification settings.')
    topics = data.get('topics')
    if not isinstance(topics, list) or any(topic not in TOPICS for topic in topics):
        raise NotificationError('Invalid notification settings.')
    summary = data.get('summary')  # The day of the weekly summary, Monday is 0.
    if summary is not None and (type(summary) is not int or not 0 <= summary <= 6):
        raise NotificationError('Invalid notification settings.')
    result = dict(language=data['language'], topics=[topic for topic in TOPICS if topic in topics], summary=summary, email=None, webhook=None)
    for channel, check in (('email', clean_email), ('webhook', clean_webhook)):
        if data.get(channel) is not None:
            if not isinstance(data[channel], dict):
                raise NotificationError('Invalid notification settings.')
            result[channel] = check(data[channel], previous[channel])
    return result


def read(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return {**DEFAULT, **{key: value[key] for key in DEFAULT if key in value}}
    except FileNotFoundError:
        return dict(DEFAULT)


def public(value):
    """What the console may show: never a password, key or the secret part of a webhook address."""
    email, webhook = value['email'], value['webhook']
    return dict(language=value['language'], topics=value['topics'], summary=value['summary'],
                email=email and {**{key: email[key] for key in email if key != 'password'}, 'hasPassword': bool(email['password'])},
                webhook=webhook and dict(host=urlsplit(webhook['url']).hostname, format=webhook['format']))


def write(path, value):
    atomic_write(path, json.dumps(value, indent=2))


def translations(language):
    if language == 'en':
        return {}
    return json.loads((CATALOGS / 'nl.json').read_text(encoding='utf-8'))


def render(words, detail):
    """A detail is a text, or a template followed by the values to fill in."""
    if isinstance(detail, str):
        return words.get(detail, detail)
    template, *values = detail
    return words.get(template, template).format(*values)


def message(key, state, *, language, node, version, detail='', now=None):
    """One notification in the chosen language."""
    words = translations(language)
    if key == 'test':
        topic, title, advice = 'test', 'Test message from ProxyPermit', 'Notifications from this node arrive here.'
    else:
        topic, _after, _days, start, over, advice = CONDITIONS[key]
        title = over if state == 'resolved' else start
        advice = '' if state == 'resolved' else advice
    lines = [render(words, detail), words.get(advice, advice)]
    return dict(event=key, state=state, topic=topic, title=words.get(title, title), text=' '.join(filter(None, lines)),
                node=node, version=version, time=_moment(now))


def _moment(now):
    return datetime.fromtimestamp(time.time() if now is None else now, timezone.utc).isoformat(timespec='seconds')


def summary_message(details, *, language, node, version, now=None):
    """The weekly summary, with one line for each detail."""
    words, title = translations(language), 'Weekly summary'
    return dict(event='summary', state='info', topic='summary', title=words.get(title, title),
                text='\n'.join(render(words, detail) for detail in details), node=node, version=version, time=_moment(now))


def summary_times(day, now):
    """The last planned moment of the weekly summary on or before now, and the next one."""
    return planned(dict(every='week', weekday=day, hour=SUMMARY_HOUR), now)


def summary_due(state, day, now):
    """Whether the weekly summary has to be sent now. A new choice starts with the next planned moment."""
    if day is None:
        state.pop('summary', None)
        return False
    known = state.get('summary')
    if not isinstance(known, dict) or known.get('day') != day:
        state['summary'] = dict(day=day, after=int(now))
        return False
    last = summary_times(day, now)[0]
    # After a long time off, a summary of the wrong week helps nobody.
    return last > known['after'] and now - last < 2 * DAY


def plain(item):
    return f"[{item['node']}] {item['title']}" + (f"\n{item['text']}" if item['text'] else '')


def payload(kind, item):
    text = plain(item)
    if kind == 'slack':
        return dict(text=text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
    if kind == 'discord':
        return dict(content=text[:2000], allowed_mentions=dict(parse=[]))
    if kind == 'teams':
        body = [dict(type='TextBlock', text=f"[{item['node']}] {item['title']}", weight='Bolder', wrap=True)]
        if item['text']:
            body += [dict(type='TextBlock', text=line, wrap=True, **(dict(spacing='Small') if number else {})) for number, line in enumerate(item['text'].split('\n'))]
        return dict(type='message', attachments=[dict(contentType='application/vnd.microsoft.card.adaptive', content={
            '$schema': 'http://adaptivecards.io/schemas/adaptive-card.json', 'type': 'AdaptiveCard', 'version': '1.4', 'body': body})])
    return item


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_arguments, **_named):
        return None


def send_webhook(settings, item):
    body = json.dumps(payload(settings['format'], item), ensure_ascii=False).encode('utf-8')
    headers = {'Content-Type': 'application/json', 'User-Agent': 'ProxyPermit'}
    if settings['format'] == 'json':
        stamp = str(int(time.time()))
        signature = hmac.new(settings['key'].encode('ascii'), stamp.encode('ascii') + b'.' + body, hashlib.sha256).hexdigest()
        headers.update({'X-ProxyPermit-Timestamp': stamp, 'X-ProxyPermit-Signature': 'sha256=' + signature})
    request = urllib.request.Request(settings['url'], data=body, headers=headers, method='POST')
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as response:
            response.read1(1024)
    except urllib.error.HTTPError as error:
        raise NotificationError(f'The webhook answered with status {error.code}.') from None
    except FAILURES as error:
        reason = getattr(error, 'reason', error)
        raise NotificationError('The certificate of the webhook could not be verified.' if isinstance(reason, ssl.SSLCertVerificationError)
                                else explain(error, 'The webhook could not be reached.')) from None


def send_email(settings, item):
    mail = EmailMessage()
    mail['Subject'] = f"[ProxyPermit {item['node']}] {item['title']}"
    mail['From'], mail['To'] = settings['sender'], ', '.join(settings['recipients'])
    mail['Date'], mail['Message-ID'] = formatdate(), make_msgid(domain=settings['sender'].rsplit('@', 1)[1])
    mail['Auto-Submitted'] = 'auto-generated'
    mail.set_content(f"{item['title']}\n\n{item['text']}\n\n{item['node']} · {item['time']} · ProxyPermit {item['version']}\n")
    context = ssl.create_default_context()
    try:
        if settings['security'] == 'tls':
            server = smtplib.SMTP_SSL(settings['host'], settings['port'], timeout=TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(settings['host'], settings['port'], timeout=TIMEOUT)
        with server:
            if settings['security'] == 'starttls':
                server.starttls(context=context)
            if settings['username']:
                server.login(settings['username'], settings['password'])
            refused = server.send_message(mail)
    except smtplib.SMTPAuthenticationError:
        raise NotificationError('The mail server refused the user name or password.') from None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
        raise NotificationError('The mail server refused the sender or the recipients.') from None
    except smtplib.SMTPNotSupportedError:
        raise NotificationError('The mail server does not support this encryption or sign-in.') from None
    except ssl.SSLCertVerificationError:
        raise NotificationError('The certificate of the mail server could not be verified.') from None
    except smtplib.SMTPException:
        raise NotificationError('The mail server refused the message.') from None
    except (OSError, ValueError) as error:
        raise NotificationError(explain(error, 'The mail server could not be reached.')) from None
    if refused:
        raise PartlyDelivered([address for address, (code, _reason) in refused.items() if code < 500])


SENDERS = dict(email=send_email, webhook=send_webhook)


def evaluate(state, observed, topics, now):
    """Update the known conditions and return (key, state, detail) for each message to send.

    An observation is None when it could not be determined, '' when all is well,
    and otherwise the detail of the problem. Unknown observations change nothing.
    """
    known, result = state.setdefault('conditions', {}), []
    for key, (topic, after, days, _start, over, _advice) in CONDITIONS.items():
        if topic not in topics or key not in observed:
            known.pop(key, None)
            continue
        detail = observed[key]
        if detail is None:
            continue
        entry = known.setdefault(key, dict(failed=0, healthy=0, since=None, told=None, detail=''))
        if detail:
            entry.update(failed=entry['failed'] + 1, healthy=0)
            if entry['since'] is None and entry['failed'] >= after:
                entry.update(since=now, told=now, detail=detail)
                result.append((key, 'problem', detail))
            elif entry['since'] is not None and days and now - entry['told'] >= days * DAY:
                entry.update(told=now, detail=detail)
                result.append((key, 'reminder', detail))
            elif entry['since'] is not None and not days and detail != entry['detail'] and now - entry['told'] >= 3600:
                # For example an even newer version, or attempts from another address.
                entry.update(told=now, detail=detail)
                result.append((key, 'problem', detail))
        else:
            entry.update(failed=0, healthy=entry['healthy'] + 1)
            # One good check between failures is not a recovery.
            if entry['since'] is None or entry['healthy'] >= min(after, 2):
                if entry['since'] is not None and over:
                    result.append((key, 'resolved', ''))
                known.pop(key)
    return result


def queue(state, items, channels, now):
    outbox = state.setdefault('outbox', [])
    for item in items:
        outbox.extend(dict(channel=channel, created=now, attempts=0, next=now, item=item) for channel in channels)
    del outbox[:-MAX_OUTBOX]


def deliver(state, settings, now, senders=None, save=lambda: None):
    """Try the waiting messages that are due; keep the ones that failed for later.

    The state is saved after every message, so that an interruption does not send the earlier ones again.
    """
    senders, kept, failed = senders or SENDERS, [], set()
    results = state.setdefault('delivery', {})
    waiting = state.get('outbox', [])
    for position, entry in enumerate(waiting, 1):
        channel, partly = entry['channel'], entry.get('recipients')
        if not settings[channel] or now - entry['created'] > DAY:
            continue
        # After one failure the other messages of this channel wait as well, so their order stays the same.
        if entry['next'] > now or channel in failed:
            if not partly:  # One refused address does not hold up the messages for the others.
                failed.add(channel)
            kept.append(entry)
            continue
        try:
            senders[channel](dict(settings[channel], recipients=partly) if partly else settings[channel], entry['item'])
            results[channel] = dict(time=int(now), error=None)
        except NotificationError as error:
            results[channel] = dict(time=int(now), error=str(error))
            if isinstance(error, PartlyDelivered):
                partly = entry['recipients'] = error.recipients
            elif not partly:
                failed.add(channel)
            if partly != []:
                entry.update(attempts=entry['attempts'] + 1, next=now + RETRIES[min(entry['attempts'], len(RETRIES) - 1)])
                kept.append(entry)
        state['outbox'] = kept + waiting[position:]
        save()
    state['outbox'] = kept
