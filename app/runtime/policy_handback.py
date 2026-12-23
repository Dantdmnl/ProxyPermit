"""Check and publish filter rules that node B returned; started by systemd when an offer arrives."""
import sys

from ..web.manager import app


def main():
    try:
        with app.app_context():
            app.extensions['ha_policy_handback']()
    except (OSError, ValueError, KeyError, TimeoutError):
        app.logger.warning('The rules returned by node B could not be processed; node B offers them again.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
