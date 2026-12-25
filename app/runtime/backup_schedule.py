"""Make the automatic backup when it is due. Started by a systemd timer."""
import sys

from ..core.files import LockTimeout
from ..web.manager import app


def main():
    try:
        with app.app_context():
            state = app.extensions['scheduled_backup']()
    except LockTimeout:
        return 0  # Someone is making one now.
    except (OSError, ValueError, KeyError):
        app.logger.exception('The automatic backup could not be made; the timer tries again.')
        return 1
    return 1 if state and state['error'] else 0


if __name__ == '__main__':
    sys.exit(main())
