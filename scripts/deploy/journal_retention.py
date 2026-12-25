"""Apply the retention periods to the private ProxyPermit journals. Runs every hour as root; the default journal is never touched."""
import os
import subprocess
import sys

from scripts.deploy import logging_policy


def main():
    try:
        journals = logging_policy.journals(logging_policy.choices(dict(os.environ)))
    except (OSError, ValueError) as error:
        print(f'Journal retention did not run: {error}', file=sys.stderr)
        return 1
    for name, age, budget in journals:
        path, content = logging_policy.journal_policy(name, age, budget)
        if path.is_file() and not path.is_symlink():
            current = path.read_text(encoding='utf-8')
            # A longer period only works when journald knows it too. A policy that someone else wrote stays as it is.
            if current != content and current.startswith(logging_policy.MARKER):
                logging_policy.write_asset(path, content)
                subprocess.run(['systemctl', 'restart', f'systemd-journald@{name}.service'], check=True)
        subprocess.run(['journalctl', f'--namespace={name}', '--rotate', f'--vacuum-time={age}d', f'--vacuum-size={budget}M'], check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
