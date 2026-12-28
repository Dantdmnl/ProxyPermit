"""Read-only cluster evidence and the boundary around independent service control."""
import json
import os
from pathlib import Path
import re
import stat
import time

from .cluster_evidence import STANDBY_STATES
from .tinyproxy import ConfigError

PROFILE = Path('/etc/proxypermit/cluster-protection.json')
SERVICE_RESERVATION = Path('/etc/systemd/system/keepalived.service.d/proxypermit-cluster.conf')
SETUP_CHECKPOINT = Path('/etc/proxypermit/cluster-bootstrap.json')
RESERVATIONS = (PROFILE, SERVICE_RESERVATION, SETUP_CHECKPOINT)
MANAGED_HA = Path('/etc/proxypermit/ha-firewall.json')
STATUS = Path('/run/proxypermit-cluster/status.json')
MAX_STATUS_AGE = 20
MIGRATION_PHASES = ('reserving', 'reserved', 'transport', 'running', 'configured', 'activating', 'active')
EVIDENCE_UNAVAILABLE = ('local-resource', 'corosync', 'pacemaker', 'witness', 'status-data')


def migration_reference(operation, plan_hash):
    """Return only the two bounded identifiers used to compare checkpoints."""
    if (isinstance(operation, str) and re.fullmatch(r'[0-9a-f]{32}', operation)
            and isinstance(plan_hash, str) and re.fullmatch(r'[0-9a-f]{64}', plan_hash)):
        return dict(operation=operation, planHash=plan_hash)
    return {}


def reserved(profile=None):
    path = PROFILE if profile is None else Path(profile)
    for candidate in (path, SERVICE_RESERVATION, SETUP_CHECKPOINT):
        try:
            if candidate.exists() or candidate.is_symlink():
                return True
        except OSError:
            # An unreadable reservation is uncertain, never permission to
            # independently control cluster-owned services. Keep the UI usable.
            return True
    return False


def managed_ha():
    try:
        return MANAGED_HA.exists()
    except OSError:
        return True


def require_independent_control(action, profile=None):
    if reserved(profile):
        raise ConfigError('This node is reserved for cluster-managed HA. Arrange OS-level cluster maintenance before ' + action + '.')


def read_status(now=None, *, include_migration=False):
    """Never retain a healthy claim when protected root evidence is unavailable."""
    unknown = dict(state='unknown')
    configured = reserved()
    if not configured and not managed_ha():
        return dict(state='not-configured')  # Nothing refreshes the report here; an old file proves nothing.
    try:
        descriptor = os.open(STATUS, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    except FileNotFoundError:
        return unknown if configured else dict(state='not-configured')
    except OSError:
        return unknown
    try:
        with os.fdopen(descriptor, encoding='utf-8') as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                    or info.st_nlink != 1 or info.st_size > 8192):
                return unknown
            value = json.load(source)
        if not isinstance(value, dict) or type(value.get('version')) is not int or value['version'] != 1:
            return unknown
        checked = value.get('checked')
        now = time.time() if now is None else now
        if type(checked) is not int or not -5 <= now - checked <= MAX_STATUS_AGE:
            return unknown
        state = value.get('state')
        if not configured:
            return dict(state='not-configured') if state == 'not-configured' else unknown
        if state not in ('protected', 'degraded', 'stopped', 'unsafe', 'unknown'):
            return unknown
        fields = ('quorate', 'witnessConnected', 'fencingConfigured', 'fencingReady', 'policySafe')
        if any(type(value.get(key)) is not bool for key in fields):
            return unknown
        owners = value.get('owners')
        credential = value.get('localFencingCredential')
        if credential is not None and (credential not in ('current', 'expiring', 'expired', 'unknown')
                                       or (value['fencingReady'] and credential not in ('current', 'expiring'))):
            return unknown
        if type(owners) is not int or not 0 <= owners <= 2:
            return unknown
        if state == 'protected' and (owners != 1 or not all(value[key] for key in fields)):
            return unknown
        valid_for = min(MAX_STATUS_AGE, max(0, int(checked + MAX_STATUS_AGE - now)))
        result = dict(state=state, checked=checked, validFor=valid_for, owners=owners, **{key: value[key] for key in fields})
        if state == 'unknown' and value.get('evidenceUnavailable') in EVIDENCE_UNAVAILABLE:
            result['evidenceUnavailable'] = value['evidenceUnavailable']
        if not value['quorate'] and value.get('waitingForAll') is True:
            result['waitingForAll'] = True
        if credential is not None:
            result['localFencingCredential'] = credential
        if state == 'degraded' and value.get('ownerLost') is True:
            result['ownerLost'] = True
        if state in ('protected', 'degraded') and value.get('standby') in STANDBY_STATES:
            result['standby'] = value['standby']
        if include_migration and valid_for and value.get('migrationPhase') in MIGRATION_PHASES:
            result['migrationPhase'] = value['migrationPhase']
            result.update(migration_reference(value.get('operation'), value.get('planHash')))
        return result
    except (OSError, ValueError, RecursionError):
        return unknown
