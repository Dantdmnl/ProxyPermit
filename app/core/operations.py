"""Administrative background operations: who requested each one and how it ended.

A system administrator queues HTTPS maintenance, local cluster preparation, HA
setup or a console update; a root-owned service performs it. The queueing request is audited at once.
This module remembers each queued operation until its service reports a final
phase, so the audit log also records, exactly once and attributed to the
requester, whether the operation completed or requires recovery.
"""
import json
import subprocess
import time
from pathlib import Path

from .files import LockTimeout, file_lock
from .tinyproxy import atomic_write

COMPLETED = 'completed'
RECOVERY = 'requires-recovery'
OPERATIONS = ('management_https', 'cluster_web_preparation', 'ha_setup', 'console_update', 'policy_writer')
# An operation whose service never reports a final phase is settled after a day.
ABANDONED = 86400
LIMIT = 32


def read(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return {key: item for key, item in value.items() if valid(key, item)} if isinstance(value, dict) else {}


def valid(identifier, item):
    return (isinstance(identifier, str) and len(identifier) == 32 and all(c in '0123456789abcdef' for c in identifier)
            and isinstance(item, dict) and item.get('operation') in OPERATIONS
            and isinstance(item.get('action'), str) and isinstance(item.get('username'), str)
            and isinstance(item.get('role'), str) and type(item.get('queued')) is int)


def track(path, identifier, operation, action, username, role, now=None):
    """Remember a queued operation; the oldest entries give way beyond a fixed limit."""
    item = dict(operation=operation, action=action, username=username, role=role,
                queued=int(time.time() if now is None else now))
    if not valid(identifier, item):
        raise ValueError('Invalid operation.')
    with file_lock(str(path) + '.lock'):
        pending = read(path)
        pending[identifier] = item
        if len(pending) > LIMIT:
            pending = dict(sorted(pending.items(), key=lambda entry: entry[1]['queued'])[-LIMIT:])
        atomic_write(path, json.dumps(pending, sort_keys=True), 0o640)


def settle(path, outcome, audit, now=None):
    """Audit every pending operation that reached a final phase, then forget it.

    ``outcome(operation, identifier, age)`` returns COMPLETED, RECOVERY or None
    while the operation may still be running. Another worker that is already
    settling makes this call return without waiting.
    """
    now = time.time() if now is None else now
    path = Path(path)
    if not path.exists():
        return 0
    try:
        with file_lock(str(path) + '.lock', timeout=0):
            pending = read(path)
            finished = {}
            for identifier, item in pending.items():
                age = now - item['queued']
                try:
                    result = outcome(item['operation'], identifier, age)
                except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                    result = None  # Ask again later: this runs before every page.
                if result is None and age > ABANDONED:
                    result = RECOVERY
                if result in (COMPLETED, RECOVERY):
                    finished[identifier] = (item, result)
            for identifier, (item, result) in sorted(finished.items(), key=lambda entry: entry[1][0]['queued']):
                audit('admin_operation_finished', 'info' if result == COMPLETED else 'warning',
                      actor=item['username'], actor_role=item['role'], operation=item['operation'],
                      action=item['action'], request_id=identifier, outcome=result)
            if finished:
                remaining = {key: item for key, item in pending.items() if key not in finished}
                atomic_write(path, json.dumps(remaining, sort_keys=True), 0o640)
            return len(finished)
    except LockTimeout:
        return 0
