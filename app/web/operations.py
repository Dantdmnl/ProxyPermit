"""Audit how queued administrative operations end, attributed to their requester."""
import json
import time

from flask import session

from ..core import cluster_setup, console_update, management_https, operations, policy_writer
from ..core.ha import HA_SETUP_RESULT

# Status pages poll the services themselves; other requests settle at most this often.
INTERVAL = 30
HTTPS_TIMEOUT = 210
HA_SETUP_TIMEOUT = 420


def outcome(operation, identifier, age):
    """COMPLETED, RECOVERY, or None while the operation may still be running."""
    if operation == 'management_https':
        job = management_https.result()
        if not job or job['id'] != identifier:
            return None
        if job['phase'] in ('prepared', 'complete'):
            return operations.COMPLETED
        if job['phase'] == 'failed' or age > HTTPS_TIMEOUT:
            return operations.RECOVERY
        return None
    if operation == 'cluster_web_preparation':
        job = cluster_setup.web_result()
        if not job or job['id'] != identifier:
            return None
        return {'complete': operations.COMPLETED, 'failed': operations.RECOVERY}.get(job['phase'])
    if operation == 'console_update':
        job = console_update.job()
        if not job or job['id'] != identifier:
            return None
        return {'prepared': operations.COMPLETED, 'complete': operations.COMPLETED,
                'failed': operations.RECOVERY}.get(job['phase'])
    if operation == 'policy_writer':
        job = policy_writer.result()
        if not job or job['id'] != identifier:
            return None
        if job['phase'] == 'complete':
            return operations.COMPLETED
        return operations.RECOVERY if job['phase'] == 'failed' or age > policy_writer.JOB_TIMEOUT + 60 else None
    if operation == 'ha_setup':
        job = json.loads(HA_SETUP_RESULT.read_text(encoding='utf-8'))
        if not isinstance(job, dict) or job.get('id') != identifier:
            return None
        if job.get('phase') == 'complete':
            return operations.COMPLETED
        if job.get('phase') == 'failed' or age > HA_SETUP_TIMEOUT:
            return operations.RECOVERY
    return None


def register_operations(app, path, audit, role):
    last = [0.0]

    def track(identifier, operation, action):
        # The queueing event is already audited; a lost outcome record must not stop the job.
        try:
            operations.track(path(), identifier, operation, action, session['user'], role())
        except (OSError, ValueError):
            app.logger.warning('Cannot record queued administrative operation %s.', identifier)

    def settle(force=False):
        now = time.monotonic()
        if not force and now - last[0] < INTERVAL:
            return
        last[0] = now
        try:
            operations.settle(path(), outcome, audit)
        except (OSError, ValueError):
            app.logger.warning('Cannot record the outcome of queued administrative operations.')

    app.extensions['track_operation'] = track
    app.extensions['settle_operations'] = settle
    app.before_request(settle)
