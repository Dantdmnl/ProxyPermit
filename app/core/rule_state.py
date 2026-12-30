"""Rules that are switched off, and rules that are active only on certain days and hours.

Tinyproxy reads every line that starts with # as a comment. A rule that must not work now is such a line
with a mark, so history, export, backups and synchronization between nodes keep it without a second
administration, and an earlier release shows it as a comment:

    #[off] ^example\\.com$  # Switched off by a person
    #[waiting] ^example\\.com$  # [Mon,Tue 08:00-17:00 Europe/Amsterdam] Outside its hours; the timer brings it back
"""
import re
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from . import filter_lists
from .native_filter import MAX_LINE

ON, OFF, WAITING = 'on', 'off', 'waiting'
DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
MARK = re.compile(r'#\[(off|waiting)\] (?=[^\s#])')
HOURS = re.compile(r'\[((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:,(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun))*) '
                   r'([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d) ([A-Za-z0-9_+/-]{1,64})\]\s*')
DAY = 24 * 60


@lru_cache(maxsize=64)
def zone(name):
    """The time zone, or None when this system does not know it."""
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        return None


def split(line):
    """The mark of a line, and the rule without that mark."""
    line = line.strip()
    match = MARK.match(line)
    return (match[1], line[match.end():]) if match else (ON, line)


def mark(state, rule):
    return rule if state == ON else f'#[{state}] {rule}'


def too_long(line):
    """Whether Tinyproxy would read the end of this line as another rule, now or while the rule waits for its hours."""
    rule = split(line)[1]
    return len((line if rule.startswith('#') else mark(WAITING, rule)).encode('utf-8')) > MAX_LINE


def hours(description):
    """The active hours in a description, or None, and the description without them."""
    match = HOURS.search(description or '')
    if not match:
        return None, description
    days = match[1].split(',')
    value = dict(days=[number for number, day in enumerate(DAYS) if day in days], start=f'{match[2]}:{match[3]}', end=f'{match[4]}:{match[5]}', zone=match[6])
    return value, (description[:match.start()] + description[match.end():]).strip() or None


def join(description, value):
    """The description with these active hours."""
    description = hours(description)[1] or ''
    if value is None:
        return description or None
    return f"[{','.join(DAYS[day] for day in value['days'])} {value['start']}-{value['end']} {value['zone']}] {description}".rstrip()


def clean(value):
    """Requested active hours, checked. None is a rule that is always active."""
    if value is None:
        return None
    moment = r'([01]\d|2[0-3]):[0-5]\d'
    if not isinstance(value, dict) or set(value) != {'days', 'start', 'end', 'zone'} or not isinstance(value['days'], list) \
            or any(type(day) is not int or not 0 <= day <= 6 for day in value['days']):
        raise ValueError('Invalid input.')
    if not value['days']:
        raise ValueError('Choose at least one day.')
    if any(not isinstance(value[key], str) or not re.fullmatch(moment, value[key]) for key in ('start', 'end')):
        raise ValueError('Enter both times, for example 08:00 and 17:00.')
    if not isinstance(value['zone'], str) or not re.fullmatch(r'[A-Za-z0-9_+/-]{1,64}', value['zone']) or zone(value['zone']) is None:
        raise ValueError('This server does not know the time zone. Install the package tzdata.')
    return dict(days=sorted(set(value['days'])), start=value['start'], end=value['end'], zone=value['zone'])


def is_open(value, now):
    """Whether a rule with these hours works now, or None for an unknown time zone.

    An end that is not later than the start is on the next day, so 22:00-06:00 and 00:00-00:00 work too.
    """
    place = zone(value['zone'])
    if place is None:
        return None
    local = datetime.fromtimestamp(now, place)
    start, end = (int(value[key][:2]) * 60 + int(value[key][3:]) for key in ('start', 'end'))
    if end <= start:
        end += DAY
    minute, today = local.hour * 60 + local.minute, local.weekday()
    return today in value['days'] and start <= minute < end or (today - 1) % 7 in value['days'] and minute + DAY < end


def wanted(line, now):
    """The line as it must be now: a rule with hours is active or waits. Other lines stay as they are."""
    state, rule = split(line)
    if state == OFF or rule.startswith('#') or '[' not in rule:
        return line
    parts = re.split(r'\s+#', rule, maxsplit=1)
    value = hours(parts[1])[0] if len(parts) == 2 else None
    active = is_open(value, now) if value else None
    return line if active is None or active == (state == ON) else mark(ON if active else WAITING, rule)


def settle(content, now):
    """The filter file with every rule in the state that its hours ask for, and the rules that changed."""
    own = filter_lists.own_part(content)
    if not HOURS.search(own):
        return content, []
    result, changed = [], []
    for line in filter_lists.file_lines(own):
        text = line.rstrip('\r\n')
        new = wanted(text, now)
        if new != text:
            changed.append(new)
        result.append(new + line[len(text):])
    return (filter_lists.join(''.join(result), filter_lists.generated_part(content)), changed) if changed else (content, [])


def late(content, now, grace=120):
    """How many rules are not in the state that their hours already asked for a while ago."""
    own = filter_lists.own_part(content)
    if not HOURS.search(own):
        return 0
    return sum(wanted(line, now) != line and wanted(line, now - grace) == wanted(line, now) for line in map(str.strip, filter_lists.file_lines(own)))


def steady(content):
    """The rules without the mark of the timer: opening and closing is not a change of the rules."""
    return re.sub(r'(?m)^(\s*)#\[waiting\] (?=[^\s#])', r'\1', content)
