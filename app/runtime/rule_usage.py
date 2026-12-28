"""Remember which filter rules were used, from what Tinyproxy recorded since the last time. Started by a systemd timer."""
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..core import rule_usage
from ..core.proxy_health import probe_settings
from ..core.tinyproxy import ConfigError, log_level, option_on, summary

logger = logging.getLogger('proxypermit.rule_usage')
READ_SECONDS, MOST_HOSTS = 60, 100000


def folder():
    return Path(os.getenv('SESSION_STATE_FILE', '/var/lib/proxypermit/session.json')).parent


def journal(namespace, since, until, take):
    """Give every message of Tinyproxy in this period to take; False when not everything could be read."""
    command = ['journalctl', '--quiet', '--no-pager', '-o', 'cat', '-u', 'tinyproxy.service', f'--since=@{since}', f'--until=@{until}',
               *([f'--namespace={namespace}'] if namespace else [])]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf-8', errors='replace') as process:
        stop = threading.Timer(READ_SECONDS, process.kill)
        stop.start()
        try:
            for line in process.stdout:
                take(line.rstrip('\n'))
        finally:
            stop.cancel()
    return process.returncode == 0


def destinations(kind, since, until, ignored):
    """The different destinations in this period, and whether that is all of them."""
    hosts, complete = set(), True

    def take(message):
        nonlocal complete
        host = rule_usage.host_in(message, kind)
        if host and host != ignored:
            if len(hosts) < MOST_HOSTS:
                hosts.add(host)
            else:
                complete = False
    for namespace in ('proxypermit-traffic', None) if os.getenv('PROXYPERMIT_MANAGED_LOGGING') == 'true' else (None,):
        complete = journal(namespace, since, until, take) and complete
    from ..web import logs  # Tinyproxy can also write to its own file; reading that safely is part of the log window.
    records, more, _external = logs.proxy_file_records(since, until, MOST_HOSTS, accept=lambda item: bool(rule_usage.host_in(item['_raw'], kind)))
    for item in records:
        take(item['_raw'])
    return hosts, complete and not more


def count(now):
    configuration = Path(os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf'))
    rules = Path(os.getenv('WHITELIST_PATH', '/etc/tinyproxy/whitelist.txt'))
    config = configuration.read_text(encoding='utf-8-sig')
    mode = summary(config)
    if rule_usage.obstacle(mode, log_level(config)) or Path(mode['filterPath']) != rules:
        return
    kind, ignored = mode['filterMode'], probe_settings(str(configuration))[1].lower()
    state = rule_usage.load(folder())
    for since, until in rule_usage.windows(state['read'], now):
        hosts, complete = destinations(kind, since, until, ignored)
        state, finished = rule_usage.update(state, rules.read_text(encoding='utf-8-sig'), mode['filterType'].lower(), hosts, since,
                                            complete=complete, case_sensitive=option_on(config, 'FilterCaseSensitive'))
        if finished:
            state['read'] = until
        # Rules that were found stay found, so an unfinished period needs less work the next time.
        rule_usage.save(folder(), state)
        if not finished:
            break


def main():
    logging.basicConfig(level=logging.WARNING, format='%(message)s')
    try:
        count(time.time())
    except (OSError, ValueError, ConfigError, TimeoutError) as error:
        logger.warning('The use of filter rules could not be read (%s); the timer tries again.', type(error).__name__)
    return 0


if __name__ == '__main__':
    sys.exit(main())
