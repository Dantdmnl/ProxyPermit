"""Earlier versions of the filter file, their differences and safe restoration.

Each stored file holds the rules as they were before one change. Its name records
the moment in UTC and the start of the SHA-256 digest of the rules that replaced
them. Rules that open and close by their hours are no change here. Names of users stay in the audit log, so its retention also applies here.
"""
import hashlib
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import rule_state
from .files import sync_directory
from .filter_lists import file_lines
from .tinyproxy import atomic_write

KEEP = 50
MAX_LINES = 200
# Releases up to 1.4.3 wrote local time without a digest, at most once per minute.
NAME = re.compile(r'whitelist_(?P<id>(?P<time>\d{8}_\d{6})(?:_(?P<micro>\d{6})Z_(?P<after>[0-9a-f]{16}))?)\.txt\.bak')


def digest(content):
    return hashlib.sha256(rule_state.steady(content).encode('utf-8')).hexdigest()


def rule_lines(content):
    return [line.strip() for line in file_lines(rule_state.steady(content.lstrip('\ufeff'))) if line.strip()]


def differences(before, after):
    """Lines that were removed and added, and whether only the order changed."""
    old, new = rule_lines(before), rule_lines(after)
    removed, added = Counter(old) - Counter(new), Counter(new) - Counter(old)

    def take(lines, counts):
        counts, result = Counter(counts), []
        for line in lines:
            if counts[line] > 0:
                counts[line] -= 1
                result.append(line)
        return result
    removed, added = take(old, removed), take(new, added)
    return dict(removed=removed, added=added, reordered=not removed and not added and old != new)


class FilterHistory:
    def __init__(self, directory, keep=KEEP):
        self.directory = Path(directory)
        self.keep = keep

    def versions(self):
        """Stored versions, newest first."""
        found = []
        for path in self.directory.glob('whitelist_*.txt.bak'):
            match = NAME.fullmatch(path.name)
            if not match or path.is_symlink() or not path.is_file():
                continue
            try:
                moment = datetime.strptime(match['time'], '%Y%m%d_%H%M%S')
                moment = moment.replace(tzinfo=timezone.utc, microsecond=int(match['micro'])) if match['after'] else moment.astimezone(timezone.utc)
            except (ValueError, OverflowError, OSError):
                continue
            found.append(dict(id=match['id'], path=path, time=moment, after=match['after']))
        return sorted(found, key=lambda item: (item['time'], item['id']), reverse=True)

    def record(self, before, after, mode=0o640):
        """Store the rules from before a change and return the new version, or None without a change."""
        if rule_state.steady(before) == rule_state.steady(after):
            return None
        moment = datetime.now(timezone.utc)
        identifier = f'{moment:%Y%m%d_%H%M%S_%f}Z_{digest(after)[:16]}'
        path = self.directory / f'whitelist_{identifier}.txt.bak'
        atomic_write(path, before, mode)
        return dict(id=identifier, path=path, time=moment, after=digest(after)[:16])

    def discard(self, version):
        version['path'].unlink(missing_ok=True)

    def prune(self):
        expired = self.versions()[self.keep:]
        for version in expired:
            version['path'].unlink(missing_ok=True)
        if expired:
            sync_directory(self.directory)

    @staticmethod
    def content(version):
        with version['path'].open(encoding='utf-8', newline='') as handle:
            return handle.read()

    def changes(self, current):
        """Describe each stored change by comparing it with the version that followed.

        ``exact`` is false when other changes may be included: the file was also
        changed outside the rule list, or an earlier release combined changes.
        """
        result = []
        following = current
        for version in self.versions():
            try:
                before = self.content(version)
            except (OSError, UnicodeError):
                continue
            if rule_state.steady(before) == rule_state.steady(following):
                continue  # An interrupted change, or one that was undone outside the rule list.
            result.append(dict(version, exact=version['after'] == digest(following)[:16],
                               before=before, **differences(before, following)))
            following = before
        return result
