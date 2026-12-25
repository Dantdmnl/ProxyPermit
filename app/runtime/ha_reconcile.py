"""Run one standby policy reconciliation from a systemd timer."""
import sys

from ..core.files import LockTimeout
from ..core.tinyproxy import PolicyCheckpointError
from ..web.manager import app


def reconcile_policy():
    try:
        with app.app_context():
            app.extensions['ha_policy_reconcile']()
    except PolicyCheckpointError:
        app.logger.warning('HA policy reconciliation is waiting for local policy recovery; the timer will retry.')
        return 1
    except LockTimeout:
        # An upgrade keeps the rules unchanged until the new version runs. That is not a failure.
        app.logger.info('HA policy reconciliation waits for an upgrade or another change on this node; the timer will retry.')
    except (OSError, ValueError, KeyError, EOFError, TimeoutError) as error:
        app.logger.warning('HA policy reconciliation failed (%s); the timer will retry.', type(error).__name__)
        return 1
    return 0


def receive_accounts():
    """After the policy and apart from it: accounts never hold up or fail the filter rules."""
    try:
        with app.app_context():
            app.extensions['receive_accounts']()
    except (OSError, ValueError, KeyError, EOFError, TimeoutError):
        app.logger.warning('The accounts of node A could not be stored; the timer will retry.')


def main():
    result = reconcile_policy()
    receive_accounts()
    return result


if __name__ == '__main__':
    sys.exit(main())
