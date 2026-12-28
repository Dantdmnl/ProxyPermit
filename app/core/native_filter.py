"""Validation of native Tinyproxy filter files without a web dependency."""
import fnmatch
import hashlib
import os
import re
import time

MAX_FILTER = 3 * 1024 * 1024  # Room for a large list of malware next to the administrator's own rules.
# A pattern ends at white space, or at a # that is not escaped.
END = re.compile(r'[ \t\r\v\f]|(?<!\\)#')
PART = 500  # Lines that grep reads at once. It needs much more time for one very large set.
_valid: list[tuple[str, str]] = []  # The last filters that passed; one activation checks the same text several times.


def native_pattern(line):
    """The part of a line that Tinyproxy uses; empty for a comment."""
    if len(line.encode('utf-8')) > 510:
        raise ValueError('Filter lines must not exceed 510 bytes; Tinyproxy splits longer lines.')
    line = line.lstrip(' \t\r\v\f')
    end = END.search(line)
    return line[:end.start()] if end else line


def native_patterns(content):
    """Mirror Tinyproxy's first-token/comment parsing rather than Python regex parsing."""
    return [pattern for pattern in map(native_pattern, content.split('\n')) if pattern]


def _matching(patterns, pattern_type, hosts, case_sensitive):
    """The hosts that any pattern matches, with the same POSIX family that Tinyproxy uses."""
    if pattern_type == 'fnmatch':
        return {host for host in hosts if any(fnmatch.fnmatchcase(host, pattern) if case_sensitive else fnmatch.fnmatchcase(host.lower(), pattern.lower())
                                              for pattern in patterns)}
    if os.name == 'nt':  # Development only; the proxy runs on Linux.
        return {host for host in hosts if any(re.search(pattern, host, 0 if case_sensitive else re.IGNORECASE) for pattern in patterns)}
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8') as source:
        source.write('\n'.join(patterns))
        source.flush()
        command = ['grep', '-E' if pattern_type == 'ere' else '-G', *([] if case_sensitive else ['-i']), '-f', source.name]
        try:
            result = subprocess.run(command, input='\n'.join(hosts) + '\n', text=True, capture_output=True, timeout=5,
                                    env={**os.environ, 'LC_ALL': 'C'}, check=False)
        except subprocess.TimeoutExpired:
            raise TimeoutError('Comparing the filter rules took too long.') from None
    if result.returncode not in (0, 1):
        raise ValueError('The filter rules contain an invalid POSIX pattern.')
    return set(result.stdout.splitlines())


def _matches(patterns, pattern_type, host, case_sensitive):
    return bool(_matching(patterns, pattern_type, [host], case_sensitive))


def matching_hosts(content, pattern_type, hosts, *, case_sensitive=False, seconds=10):
    """Which of these hosts any line matches."""
    patterns, left, found, deadline = native_patterns(content), set(hosts), set(), time.monotonic() + seconds
    for start in range(0, len(patterns), PART):
        if not left:
            break
        if time.monotonic() > deadline:
            raise TimeoutError('Comparing the filter rules took too long.')
        found |= _matching(patterns[start:start + PART], pattern_type, sorted(left), case_sensitive)
        left -= found
    return found


def used_patterns(patterns, pattern_type, hosts, *, case_sensitive=False, seconds=60):
    """The patterns that match at least one host, and whether there was time to compare them all.

    Halving the list, with only the hosts that the whole part matched, skips most rules that nothing uses.
    """
    waiting = [(patterns[start:start + PART], sorted(hosts)) for start in range(0, len(patterns), PART)] if hosts else []
    used, deadline = set(), time.monotonic() + seconds
    while waiting:
        if time.monotonic() > deadline:
            return used, False
        part, names = waiting.pop()
        matched = sorted(_matching(part, pattern_type, names, case_sensitive))
        if matched and len(part) == 1:
            used.add(part[0])
        elif matched:
            half = len(part) // 2
            waiting += [(part[:half], matched), (part[half:], matched)]
    return used, True


def matching_lines(content, pattern_type, host, *, case_sensitive=False, limit=5, seconds=10):
    """The first lines that match this host, and whether there are more.

    Halving the list finds a rule among thousands with a few comparisons.
    """
    lines = [(pattern, line) for line in content.split('\n') if (pattern := native_pattern(line))]
    waiting = [lines[start:start + PART] for start in range(0, len(lines), PART)][::-1]
    found, deadline = [], time.monotonic() + seconds
    while waiting:
        if time.monotonic() > deadline:
            raise TimeoutError('Comparing the filter rules took too long.')
        part = waiting.pop()
        if not _matches([pattern for pattern, _ in part], pattern_type, host, case_sensitive):
            continue
        if len(part) > 1:
            middle = len(part) // 2
            waiting += [part[middle:], part[:middle]]
        elif len(found) == limit:
            return found, True
        else:
            found.append(part[0][1].strip())
    return found, False


def _posix_errors(rules, pattern_type):
    import subprocess
    import tempfile
    try:
        for start in range(0, max(1, len(rules)), PART):
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8') as patterns:
                patterns.write('\n'.join(rules[start:start + PART]))
                patterns.flush()
                result = subprocess.run(['grep', '-E' if pattern_type == 'ere' else '-G', '-f', patterns.name],
                                        input='', text=True, capture_output=True, timeout=5, env={**os.environ, 'LC_ALL': 'C'}, check=False)
            if result.returncode not in (0, 1):
                return ['One or more filter rules contain an invalid POSIX pattern.']
    except (OSError, subprocess.TimeoutExpired):
        return ['POSIX validation is unavailable on this server.']
    return []


def validate_filter(content, pattern_type):
    """Check native regex on Linux using the same POSIX family; never log rules."""
    if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_FILTER or '\x00' in content:
        return dict(valid=False, errors=['The filter must be text without NUL characters and no larger than 3 MiB.'], warnings=[])
    known = pattern_type, hashlib.sha256(content.encode('utf-8')).hexdigest()
    if known in _valid:
        return dict(valid=True, errors=[], warnings=[])
    try:
        rules = native_patterns(content)
    except ValueError as exc:
        return dict(valid=False, errors=[str(exc)], warnings=[])
    errors, warnings = [], []
    if pattern_type not in ('ere', 'bre', 'fnmatch'):
        errors.append('Unknown filter type.')
    elif pattern_type != 'fnmatch' and os.name != 'nt':
        errors += _posix_errors(rules, pattern_type)
        if not errors:
            _valid[:] = [known, *_valid[:3]]
    elif pattern_type != 'fnmatch':
        warnings.append('POSIX regex validation is only available on Linux; check before activation.')
    return dict(valid=not errors, errors=errors, warnings=warnings)
