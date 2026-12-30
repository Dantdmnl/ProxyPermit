"""Rules with an end time: read, write and remove them.

The end time is part of the description behind a rule, so that history, export, backups
and synchronization between nodes keep it without a second administration:

    ^example\\.com$  # [until 2026-12-29 10:00 UTC] Installation of the new printer
"""
import re
import time
from datetime import datetime, timezone

from . import filter_lists, rule_state

MARK = re.compile(r'\[until (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) UTC\]\s*')
RULE = re.compile(r'\S.*?\s+#(.*)', re.DOTALL)
FORMAT = '%Y-%m-%d %H:%M'
SHORTEST, LONGEST = 60, 366 * 24 * 3600


def split(description):
    """The end time in seconds, or None, and the description without it."""
    match = MARK.search(description or '')
    if match:
        try:
            end = datetime.strptime(match[1], FORMAT).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            return None, description
        return int(end), (description[:match.start()] + description[match.end():]).strip() or None
    return None, description


def join(description, end):
    """The description with this end time; whole minutes, never earlier than asked."""
    description = split(description)[1] or ''
    if end is None:
        return description or None
    moment = datetime.fromtimestamp(-(-int(end) // 60) * 60, timezone.utc).strftime(FORMAT)
    return f'[until {moment} UTC] {description}'.rstrip()


def requested(data, now=None):
    """The end time that a request asks for: seconds from now, a moment, or None for a rule without an end."""
    now = time.time() if now is None else now
    if data.get('expires_in') is not None and data.get('expires_at') is not None:
        raise ValueError('Choose a period or an end time, not both.')
    for key, start in (('expires_in', now), ('expires_at', 0)):
        value = data.get(key)
        if value is None:
            continue
        if type(value) is not int or not SHORTEST <= start + value - now <= LONGEST:
            raise ValueError('The end time must be between one minute and one year from now.')
        return int(start + value)
    return None


def ended(line, now):
    """Whether this line is a rule whose time is over. A separate comment never ends."""
    line = rule_state.split(line)[1]
    match = RULE.fullmatch(line) if not line.startswith('#') else None
    end = split(match[1])[0] if match else None
    return end is not None and end <= now


def due(content, now=None):
    """Whether the timer has something to do: a rule that ended, or one that opens or closes by its hours."""
    now = time.time() if now is None else now
    return bool(without_ended(content, now)[1] or rule_state.settle(content, now)[1])


def without_ended(content, now=None):
    """The filter file without the own rules whose time is over, and those rules."""
    now = time.time() if now is None else now
    own = filter_lists.own_part(content)
    if '[until ' not in own:
        return content, []
    lines = filter_lists.file_lines(own)
    gone = [line for line in lines if ended(line, now)]
    if not gone:
        return content, []
    kept = ''.join(line for line in lines if not ended(line, now))
    return filter_lists.join(kept, filter_lists.generated_part(content)), [line.strip() for line in gone]
