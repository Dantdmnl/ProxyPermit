"""Read filter rules from text, also in the notations of other programs.

One line becomes one or more rules with the same meaning. A line that cannot be translated without
changing what it matches is reported with its number, and never becomes a narrower or wider rule.
Hosts files and ad blockers list what to block. On an allowlist such a line would open that address,
so it is refused there.
"""
import re

from . import rule_state
from .filter_lists import ADBLOCK, HOSTS_ADDRESS

# Squid: dstdomain has names, with a leading dot for a domain and everything below it.
SQUID = re.compile(r'acl\s+\S+\s+dstdomain\s+((?:-[in]\s+)*)(\S.*)', re.IGNORECASE)
DNSMASQ = re.compile(r'address=/([^/\s]+)/\S*')
# What a hosts file says about the computer itself.
OWN_NAMES = ('localhost', 'localhost.localdomain', 'local', 'broadcasthost', '0.0.0.0')


class Opposite(ValueError):
    """The line says the opposite of what a rule in this filter does."""


def translate(line, allowlist=False):
    """The rules in one line, in the notation of ProxyPermit. A line in that notation comes back unchanged."""
    def blocks(rules):
        if allowlist and rules:
            raise Opposite('This line blocks an address, but this filter is an allowlist.')
        return rules
    if line[0] in '!;':
        return ['# ' + line[1:].strip()] if line[1:].strip() else []
    if re.fullmatch(r'\[Adblock[^\]]*\]', line, re.IGNORECASE):
        return []
    mark = re.search(r'\s#', line)  # A hosts file often has a tab before the comment.
    text, description = (line[:mark.start()], ' #' + line[mark.end():]) if mark else (line, '')
    match = ADBLOCK.fullmatch(text.strip())
    if match:
        if not match[1]:
            return blocks(['*.' + match[3] + description])
        if not allowlist:
            raise Opposite('This line allows an address, but this filter is a blocklist.')
        return ['*.' + match[3] + description]
    match = SQUID.fullmatch(text.strip())
    if match:
        return [name + description for name in match[2].split()]
    match = DNSMASQ.fullmatch(text.strip())
    if match:
        return blocks(['*.' + match[1] + description])
    names = text.split()
    if len(names) > 1 and HOSTS_ADDRESS.fullmatch(names[0]):
        return blocks([name + description for name in names[1:] if name.lower() not in OWN_NAMES and not name.lower().startswith('ip6-')])
    return [line]


def split(line):
    """The mark, the pattern and the description of one rule."""
    state, rule = rule_state.split(line)
    parts = re.split(r'\s+#', rule, maxsplit=1)
    return state, parts[0].strip(), parts[1].strip() if len(parts) == 2 else ''


def key(manager, pattern):
    """Rules with the same meaning have the same key; another pattern around the same name does not."""
    return manager.domain_from_pattern(pattern) or pattern


def read(manager, content, mode, allowlist=False):
    """What an import of this text does: the lines to write, the lines that go, and what was skipped and why.

    ``entries`` is the complete new list for the mode replace, and only the new lines for the mode append.
    """
    current = [entry['original'].strip() for entry in manager.read_whitelist()]
    known = {key(manager, split(line)[1]) for line in current if not rule_state.split(line)[1].startswith('#')}
    entries, seen, errors, total, expressions = [], set(), [], 0, {}
    for number, raw in enumerate(re.split(r'\r\n|\r|\n', content.lstrip('\ufeff')), 1):
        if not raw.strip():
            continue
        total += 1
        try:
            lines = translate(raw.strip(), allowlist)
        except Opposite as error:
            errors.append((number, str(error)))
            continue
        for line in lines:
            state, text, description = split(line)
            if rule_state.split(line)[1].startswith('#'):
                if rule_state.too_long(line):
                    errors.append((number, 'A rule and its description can be at most 510 bytes long together.'))
                else:
                    entries.append(line)
                continue
            pattern, error = manager.rule_pattern(text)
            if error is None:
                # A rule in an earlier notation gets the current one.
                name = manager.domain_from_pattern(pattern)
                pattern = manager.validator.domain_to_regex(name.lower()) if name else pattern
                same = key(manager, pattern)
                if same in seen:
                    error = 'This rule occurs more than once in the import.'
                elif mode == 'append' and same in known:
                    error = 'This rule is already in the filter list.'
            written = rule_state.mark(state, f'{pattern}  # {description}' if description else pattern)
            if error is None and rule_state.too_long(written):
                error = 'A rule and its description can be at most 510 bytes long together.'
            if error:
                errors.append((number, error))
                continue
            seen.add(same)
            entries.append(written)
            expressions[pattern] = number, entries[-1]
    for pattern in manager.broken_expressions(list(expressions)):
        number, line = expressions[pattern]
        errors.append((number, 'Tinyproxy cannot read this regular expression.'))
        entries.remove(line)
        seen.discard(key(manager, pattern))
    errors = [f'Line {number}: {error}' for number, error in sorted(errors)]
    written = set(entries)
    removed = [line for line in current if (line not in written if rule_state.split(line)[1].startswith('#') else
                                            key(manager, split(line)[1]) not in seen)] if mode == 'replace' else []
    before = set(current)
    added = [line for line in entries if (line not in before if rule_state.split(line)[1].startswith('#') else
                                          key(manager, split(line)[1]) not in known)]
    return dict(entries=entries, added=added, removed=removed, errors=errors, total=total)


def readable(manager, line):
    """One line for people: a domain by its name, and every other pattern as it is."""
    if rule_state.split(line)[1].startswith('#'):
        return line
    state, pattern, description = split(line)
    return rule_state.mark(state, manager.regex_to_export_entry(pattern) + (f'  # {description}' if description else ''))
