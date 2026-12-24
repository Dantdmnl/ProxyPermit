"""Validation of native Tinyproxy filter files without a web dependency."""
import fnmatch
import os
import re
import time


def native_pattern(line):
    """The part of a line that Tinyproxy uses; empty for a comment."""
    if len(line.encode('utf-8')) > 510:
        raise ValueError('Filter lines must not exceed 510 bytes; Tinyproxy splits longer lines.')
    line = line.lstrip(' \t\r\v\f')
    for index, character in enumerate(line):
        if character in ' \t\r\v\f' or (character == '#' and (index == 0 or line[index - 1] != '\\')):
            return line[:index]
    return line


def native_patterns(content):
    """Mirror Tinyproxy's first-token/comment parsing rather than Python regex parsing."""
    return [pattern for pattern in map(native_pattern, content.split('\n')) if pattern]


def _matches(patterns, pattern_type, host, case_sensitive):
    """Whether any pattern matches, with the same POSIX family that Tinyproxy uses."""
    if pattern_type == 'fnmatch':
        return any(fnmatch.fnmatchcase(host, pattern) if case_sensitive else fnmatch.fnmatchcase(host.lower(), pattern.lower())
                   for pattern in patterns)
    if os.name == 'nt':  # Development only; the proxy runs on Linux.
        return any(re.search(pattern, host, 0 if case_sensitive else re.IGNORECASE) for pattern in patterns)
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8') as source:
        source.write('\n'.join(patterns))
        source.flush()
        command = ['grep', '-q', '-E' if pattern_type == 'ere' else '-G', *([] if case_sensitive else ['-i']), '-f', source.name]
        try:
            result = subprocess.run(command, input=host + '\n', text=True, capture_output=True, timeout=5,
                                    env={**os.environ, 'LC_ALL': 'C'}, check=False)
        except subprocess.TimeoutExpired:
            raise TimeoutError('Comparing the filter rules took too long.') from None
    if result.returncode not in (0, 1):
        raise ValueError('The filter rules contain an invalid POSIX pattern.')
    return result.returncode == 0


def matching_lines(content, pattern_type, host, *, case_sensitive=False, limit=5, seconds=10):
    """The first lines that match this host, and whether there are more.

    Halving the list finds a rule among thousands with a few comparisons.
    """
    lines = [(pattern, line) for line in content.split('\n') if (pattern := native_pattern(line))]
    found, waiting, deadline = [], [lines] if lines else [], time.monotonic() + seconds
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


def validate_filter(content, pattern_type):
    """Check native regex on Linux using the same POSIX family; never log rules."""
    import subprocess
    import tempfile
    if not isinstance(content, str) or len(content.encode('utf-8')) > 1024 * 1024 or '\x00' in content:
        return dict(valid=False, errors=['The filter must be text without NUL characters and no larger than 1 MiB.'], warnings=[])
    try:
        rules = native_patterns(content)
    except ValueError as exc:
        return dict(valid=False, errors=[str(exc)], warnings=[])
    errors, warnings = [], []
    if pattern_type not in ('ere', 'bre', 'fnmatch'):
        errors.append('Unknown filter type.')
    elif pattern_type != 'fnmatch' and os.name != 'nt':
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8') as patterns:
                patterns.write('\n'.join(rules))
                patterns.flush()
                result = subprocess.run(['grep', '-E' if pattern_type == 'ere' else '-G', '-f', patterns.name],
                                        input='', text=True, capture_output=True, timeout=5, env={**os.environ, 'LC_ALL': 'C'})
            if result.returncode not in (0, 1):
                errors.append('One or more filter rules contain an invalid POSIX pattern.')
        except (OSError, subprocess.TimeoutExpired):
            errors.append('POSIX validation is unavailable on this server.')
    elif pattern_type != 'fnmatch':
        warnings.append('POSIX regex validation is only available on Linux; check before activation.')
    return dict(valid=not errors, errors=errors, warnings=warnings)
