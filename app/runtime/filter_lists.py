"""Refresh the subscribed filter lists that are due. Started by a systemd timer."""
import sys

from ..core.files import LockTimeout
from ..core.filter_sources import ListError
from ..web.manager import app


def main():
    try:
        with app.app_context():
            app.extensions['refresh_filter_lists']()
    except LockTimeout:
        app.logger.info('Someone is refreshing the filter lists already; the timer tries again.')
    except ListError as error:
        app.logger.warning('The filter lists were not refreshed: %s', error)
        return 1
    except (OSError, ValueError, KeyError):
        app.logger.exception('The filter lists could not be refreshed; the timer tries again.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
