"""Remove filter rules whose end time has passed. Started every minute by a systemd timer."""
import os
import sys
from pathlib import Path

from ..core import rule_expiry


def main():
    path = Path(os.getenv('WHITELIST_PATH', '/etc/tinyproxy/whitelist.txt'))
    try:
        # Nearly always there is nothing to do; loading the console every minute would be a waste.
        if not rule_expiry.without_ended(path.read_text(encoding='utf-8-sig'))[1]:
            return 0
    except (OSError, UnicodeError):
        return 0  # Without a readable filter file there is no rule to end; the console reports that.
    from ..web.manager import app
    from ..web.rule_expiry import ExpiryError
    try:
        with app.app_context():
            app.extensions['expire_rules']()
    except ExpiryError as error:
        app.logger.warning('Ended filter rules are still active: %s', error)
        return 1
    except TimeoutError:
        app.logger.info('Another change is running; the timer tries again.')
    except (OSError, ValueError, KeyError):
        app.logger.exception('Ended filter rules could not be removed; the timer tries again.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
