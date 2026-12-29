"""Run one standby policy reconciliation from a systemd timer."""
import sys
import time

from ..core.files import LockTimeout
from ..core.tinyproxy import PolicyCheckpointError
from ..web import ha_replication as replication
from ..web.manager import app

REPEAT = 3600  # Seconds before the log repeats a problem that did not change.


def report(job, problem=None):
    """Log a problem when it starts or changes and then every hour, and once when it is over.

    The timer runs every 15 seconds, also while node A is off for days. The console, the notifications and the
    measurements keep showing the state in the meantime.
    """
    name, now = 'problem-' + job, int(time.time())
    try:
        known = replication.read_state(name)
        since, reported = (known['since'], known['reported']) if known else (now, 0)
        if type(since) is not int or type(reported) is not int:
            raise ValueError
    except (OSError, ValueError, KeyError):
        known, since, reported = {}, now, 0
    try:
        if problem is None:
            if known is not None:
                replication.delete_state(name)
                app.logger.info('%s works again after %d minutes.', job.capitalize() + ' synchronization with node A', (now - since) // 60)
            return
        # A clock that was set back must not silence the log.
        if known and known.get('problem') == problem and 0 <= now - reported < REPEAT:
            return
        replication.write_state(name, dict(problem=problem, since=since, reported=now))
    except OSError:
        pass  # Without this state every run logs its problem, as when the disk is full.
    if problem:
        app.logger.warning('%s The timer keeps trying; this message repeats every hour.', problem)


def reconcile_policy():
    try:
        with app.app_context():
            app.extensions['ha_policy_reconcile']()
    except PolicyCheckpointError:
        report('policy', 'HA policy reconciliation is waiting for local policy recovery.')
    except LockTimeout:
        # An upgrade keeps the rules unchanged until the new version runs. That is not a failure.
        app.logger.info('HA policy reconciliation waits for an upgrade or another change on this node; the timer will retry.')
    except (OSError, ValueError, KeyError, EOFError, TimeoutError) as error:
        report('policy', f'HA policy reconciliation failed ({type(error).__name__}).')
    else:
        report('policy')


def receive_accounts():
    """After the policy and apart from it: accounts never hold up or fail the filter rules."""
    try:
        with app.app_context():
            app.extensions['receive_accounts']()
    except (OSError, ValueError, KeyError, EOFError, TimeoutError):
        report('account', 'The accounts of node A could not be stored.')
    else:
        report('account')


def main():
    """A handled problem is no failure of this job: systemd would add its own messages to every run."""
    reconcile_policy()
    receive_accounts()
    return 0


if __name__ == '__main__':
    sys.exit(main())
