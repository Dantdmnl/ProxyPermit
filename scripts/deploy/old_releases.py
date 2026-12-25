"""Remove application copies that no recent recovery point needs.

Every upgrade adds a complete copy of ProxyPermit with its Python packages. This
keeps the running version and the versions of the latest recovery points. The
recovery points themselves, with settings, rules and accounts, are never removed.
"""

import json
import os
import re
import shutil
from pathlib import Path

KEEP = 5
STAMP = re.compile(r'[0-9]{8}T[0-9]{12}Z')
REMOVED = '.removed-'


def recorded_release(backup, base):
    """Return the version that this recovery point would bring back, if any."""
    try:
        entries = json.loads((backup / 'manifest.json').read_text(encoding='utf-8'))
        link = next(item.get('symlink') for item in entries if Path(item['path']) == base / 'current')
        target = Path(link)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration):
        return None
    return target.name if target.parent == base / 'releases' and STAMP.fullmatch(target.name) else None


def in_use(base, processes=Path('/proc')):
    """Return versions in which a process still runs, such as an agent that was not restarted."""
    names = set()
    try:
        running = list(processes.iterdir())
    except OSError:
        return names
    for process in running:
        if process.name.isdigit():
            try:
                parts = Path(os.readlink(process / 'cwd')).relative_to(base / 'releases').parts
            except (OSError, ValueError):
                continue
            names.update(parts[:1])
    return names


def removable(base, keep=KEEP, processes=Path('/proc')):
    """List the copies that can go. Without a clear current version, nothing can."""
    base = Path(base)
    releases = base / 'releases'
    if releases.is_symlink() or not releases.is_dir() or not (base / 'current').is_symlink():
        return []
    current = Path(os.readlink(base / 'current'))
    if current.parent != releases or not (releases / current.name).is_dir():
        return []
    kept = [current.name]
    for backup in sorted((base / 'backups').glob('*'), reverse=True):
        name = recorded_release(backup, base) if STAMP.fullmatch(backup.name) else None
        if len(kept) < keep and name and name not in kept and (releases / name).is_dir():
            kept.append(name)
    keep_names = {*kept, *in_use(base, processes)}
    return [path for path in sorted(releases.iterdir())
            if not path.is_symlink() and path.is_dir()
            and (path.name.startswith(REMOVED) or STAMP.fullmatch(path.name) and path.name not in keep_names)]


def remove(base, keep=KEEP, processes=Path('/proc')):
    """Remove old copies and return how many went. A failure never affects the upgrade."""
    count = 0
    try:
        for path in removable(base, keep, processes):
            if not path.name.startswith(REMOVED):
                # An interrupted removal must not leave half a version to return to.
                path = path.rename(path.with_name(REMOVED + path.name))
            shutil.rmtree(path)
            count += 1
    except OSError as error:
        print(f'Some older versions could not be removed: {error.strerror or error}. The next upgrade tries again.')
    return count


def require_available(entries, base):
    """Refuse a recovery point whose version was removed, before anything changes."""
    base = Path(base)
    for item in entries:
        link = item.get('symlink')
        if link and Path(item['path']) == base / 'current' and not (base / 'releases' / Path(link).name).is_dir():
            raise ValueError(f'The version of this backup is no longer on this server; the last {KEEP} versions are kept. '
                             'Install that version again from its release archive. The files in the backup are still there.')
