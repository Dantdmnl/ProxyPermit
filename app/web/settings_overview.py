"""Which recommended steps of a system administrator are done, for the start of the settings page."""
import os
from pathlib import Path

from flask import current_app, request

from ..core import backup_schedule, console_settings, notifications, update_check
from ..core.accounts import account_role, is_company


def recommended_steps(session_state, accounts, actor, *, editable, access_safety):
    """Map every step that applies here to whether it is done. An unreadable file counts as not done."""
    folder = Path(session_state).parent

    def known(check):
        try:
            return bool(check())
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            current_app.logger.warning('The state of a recommended step could not be read.')
            return False

    def alerts():
        saved = notifications.read(folder / 'notifications.json')
        return saved['email'] or saved['webhook']

    own = accounts.get(actor)
    steps = {'https': request.is_secure}
    if editable and own and not is_company(own):
        steps['factor'] = 'totp_secret' in own
    if editable:
        # A company account does not help when its server cannot be reached.
        steps['admins'] = sum(account_role(account) == 'admin' and not is_company(account) for account in accounts.values()) > 1
    steps['lockout'] = bool(access_safety)
    if editable:
        steps['backup'] = known(lambda: backup_schedule.read(folder / 'backup-schedule.json'))
        steps['notifications'] = known(alerts)
    steps['updates'] = known(lambda: update_check.settings(console_settings.effective(
        os.environ, console_settings.location(session_state)))['enabled'])
    return steps
