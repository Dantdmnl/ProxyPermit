"""Subscribed filter lists: read a list, apply exclusions and write rules that Tinyproxy handles well.

Imported text never becomes a regular expression. A list only yields host names,
which are checked, escaped and grouped here. The rules live in one marked part at
the end of the filter file, so the administrator's own rules stay separate while
validation, activation, recovery and the policy shared with node B see one file.
"""
import hashlib
import re

BEGIN = '# >>> ProxyPermit filter lists: generated, changes here are lost >>>'
END = '# <<< ProxyPermit filter lists <<<'
MAX_BYTES = 16 * 1024 * 1024
MAX_LINE = 2048
# Tinyproxy reads lines of at most 510 bytes.
RULE_BYTES = 500
DEFAULT_LIMIT, HIGHEST_LIMIT = 20000, 150000
# Tinyproxy uses about 4 KB per domain. This leaves room for the growth of its regular expressions while it runs.
MEMORY_PER_DOMAIN, MEMORY_SPARE = 5 * 1024, 64 * 1024 * 1024
KINDS = ('allow', 'block')
# How a name applies: the domain with everything below it, only this host, or only what is below it.
TREE, EXACT, BELOW = 'tree', 'exact', 'below'
SHAPES = {TREE: r'(^|\.)', EXACT: '^', BELOW: r'\.'}
SUFFIX = r'(:[0-9]+)?$'
LABEL = r'[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?'
NAME = re.compile(rf'(?:{LABEL}\.)+(?:xn--[a-z0-9-]{{1,59}}|[a-z]{{2,63}})')
HOSTS_ADDRESS = re.compile(r'(?:0\.0\.0\.0|127\.0\.0\.1|::1?|::0)')
# Names in hosts files that describe the computer itself.
LOCAL = {'localhost.localdomain', 'ip6-localhost.localdomain'}
ADBLOCK = re.compile(r'(@@)?\|\|(\*\.)?([^/^$*|]+)\^\|?(?:\$(?:all|important)(?:,(?:all|important))*)?')


def host_name(text):
    """A complete host name in the form that a proxy request uses, or None."""
    text = text.strip().rstrip('.').lower()
    if not text.isascii():
        try:
            text = text.encode('idna').decode('ascii')
        except UnicodeError:
            return None
    return text if len(text) <= 253 and NAME.fullmatch(text) and text not in LOCAL else None


def parse(content, subdomains=True, wildcard=BELOW):
    """Names in a list, the exceptions it makes itself, and the number of lines that were skipped.

    Understands plain names, hosts files and the ||name^ form of Adblock syntax.
    Paths, options, cosmetic rules and expressions cannot be translated safely.
    ``wildcard`` is the meaning of *.name in a plain list, where projects do not agree about it.
    """
    names, exceptions, skipped = {}, set(), 0

    def add(name, shape):
        # The widest meaning wins when a list repeats a name.
        previous = names.get(name)
        names[name] = shape if previous in (None, shape) else TREE
    plain = TREE if subdomains else EXACT
    for raw in re.split(r'\r\n|\r|\n', content.lstrip('\ufeff')):
        line = raw.strip()
        if not line or line[0] in '#!' and not line.startswith(('##', '#@')) or line.startswith('[') and line.endswith(']'):
            continue
        if len(line) > MAX_LINE:
            skipped += 1
            continue
        rule = ADBLOCK.fullmatch(line)
        if rule:
            name = host_name(rule[3])
            if name is None:
                skipped += 1
            elif rule[1]:
                exceptions.add(name)
            else:
                add(name, BELOW if rule[2] else TREE)
            continue
        fields = re.split(r'\s+#', line, maxsplit=1)[0].split()
        if len(fields) > 1 and HOSTS_ADDRESS.fullmatch(fields[0]):
            fields = fields[1:]
        elif len(fields) != 1:
            skipped += 1
            continue
        for field in fields:
            starred = field.startswith('*.')
            name = host_name(field[2:] if starred else field)
            if name is None:
                # A hosts file names the computer itself; that is not worth reporting.
                skipped += field.lower() not in ('localhost', 'local', 'broadcasthost', '0.0.0.0') and not field.startswith('ip6-')
            else:
                add(name, wildcard if starred else plain)
    return names, exceptions, skipped


def parents(name):
    """The domains above a name, nearest first."""
    while '.' in name:
        name = name.split('.', 1)[1]
        yield name


def compact(names):
    """Leave out names that a wider entry already covers."""
    wide = {name for name, shape in names.items() if shape in (TREE, BELOW)}
    return {name: shape for name, shape in names.items() if not any(parent in wide for parent in parents(name))}


def exclude(names, excluded, drop=()):
    """Remove excluded domains and what is below them.

    Tinyproxy cannot make an exception inside a wider rule. The result therefore
    also reports entries that still cover an excluded name; those in ``drop`` go.
    """
    excluded, drop = set(excluded), set(drop)
    kept = {name: shape for name, shape in names.items()
            if name not in drop and name not in excluded and not any(parent in excluded for parent in parents(name))}
    covered = {}
    for name in sorted(excluded):
        above = [parent for parent in parents(name) if kept.get(parent) in (TREE, BELOW)]
        # The entry *.example.com also covers the excluded example.com's subdomains, which are gone by now.
        if above:
            covered[name] = above
    return kept, covered


def rules(names):
    """Grouped expressions of at most RULE_BYTES each; one rule per domain would slow down every request."""
    lines = []
    for shape, prefix in SHAPES.items():
        group, size = [], 0
        room = RULE_BYTES - len(prefix) - len(SUFFIX) - 2
        for name in sorted(name for name, value in names.items() if value == shape):
            text = name.replace('.', r'\.')
            if group and size + len(text) + 1 > room:
                lines.append(f'{prefix}({"|".join(group)}){SUFFIX}')
                group, size = [], 0
            group.append(text)
            size += len(text) + 1
        if group:
            lines.append(f'{prefix}({"|".join(group)}){SUFFIX}')
    return lines


def file_lines(content):
    """The lines of a filter file with their endings, as Tinyproxy reads them.

    str.splitlines() also ends a line at characters such as U+2028, which text from a word processor can contain.
    The rest of a description would then count as a rule.
    """
    return re.findall(r'[^\n]*\n|[^\n]+', content)


def split(content):
    """The administrator's own part of a filter file and the generated part."""
    start = re.search(rf'^{re.escape(BEGIN)}[ \t]*\r?$', content, re.MULTILINE)
    if start is None:
        return content, ''
    end = re.compile(rf'^{re.escape(END)}[ \t]*\r?$', re.MULTILINE).search(content, start.end())
    if end is None:
        raise ValueError('The part with subscribed lists in the filter file is damaged. Refresh the lists to write it again.')
    after = content[end.end():].lstrip('\r\n')
    return content[:start.start()] + after, content[start.start():end.end()] + '\n'


def own_part(content):
    """Own rules, also when the end of the generated part was removed by hand."""
    try:
        return split(content)[0]
    except ValueError:
        return content[:re.search(rf'^{re.escape(BEGIN)}', content, re.MULTILINE).start()]


def generated_part(content):
    try:
        return split(content)[1]
    except ValueError:
        return ''


def join(own, generated):
    own = own_part(own)
    if not generated:
        return own
    return own + ('' if not own or own.endswith('\n') else '\n') + generated


def block(names):
    """The generated part of the filter file, or nothing without names."""
    return '\n'.join([BEGIN, *rules(names), END]) + '\n' if names else ''


def covering(names, host):
    """The entry of a list that applies to this host, with its shape, or None."""
    shape = names.get(host)
    if shape in (TREE, EXACT):
        return host, shape
    return next(((parent, names[parent]) for parent in parents(host) if names.get(parent) in (TREE, BELOW)), None)


def possible_rules(generated, *hosts):
    """The generated rules that can apply to these hosts. Comparing only those saves seconds with a large list."""
    related = sorted({name for host in map(str.lower, hosts) for name in (host, *parents(host)) if '.' in name})
    names = '|'.join(re.escape(name.replace('.', r'\.')) for name in related)
    named = re.compile(rf'[(|](?:{names})[|)]')
    return '\n'.join(line for line in generated.split('\n') if named.search(line)) if names else ''


def generated_domains(content):
    """How many domains the subscribed lists have in this filter file."""
    return sum(line.count('|') + (not line.startswith(SHAPES[TREE]))  # The start of a rule for a whole domain has a | itself.
               for line in generated_part(content).splitlines() if not line.startswith('#'))


def digest(names):
    return hashlib.sha256('\n'.join(f'{shape} {name}' for name, shape in sorted(names.items())).encode()).hexdigest()


def fits_memory(domains, before=0, source='/proc/meminfo'):
    """Whether this server has memory for these domains next to what it uses now. Unknown counts as yes."""
    if domains <= before:
        return True
    try:
        with open(source, encoding='ascii') as handle:
            available = next(int(line.split()[1]) * 1024 for line in handle if line.startswith('MemAvailable:'))
    except (OSError, ValueError, IndexError, StopIteration):
        return True
    return (domains - before) * MEMORY_PER_DOMAIN + MEMORY_SPARE <= available


def changes(before, after):
    """Names that were added and removed; another meaning counts as both."""
    added = sorted(name for name, shape in after.items() if before.get(name) != shape)
    removed = sorted(name for name, shape in before.items() if after.get(name) != shape)
    return added, removed


def suspicious(before, after, share=0.25, floor=10):
    """Whether a refresh changes so much that a person should look at it first."""
    if not before:
        return False
    added, removed = changes(before, after)
    return not after or max(len(added), len(removed)) > max(floor, len(before) * share)
