"""Installer-owned journal namespaces and independent retention timers."""
from pathlib import Path
import os
import stat

from app.core import console_settings
from app.core.tinyproxy import atomic_write

MARKER = '# Managed by ProxyPermit logging policy\n'
# Optional functions. Retention keeps running after ProxyPermit is removed; these stop with it.
FEATURES = ('proxypermit-notify.timer', 'proxypermit-filter-lists.timer', 'proxypermit-rule-expiry.timer', 'proxypermit-rule-usage.timer', 'proxypermit-audit-forward.timer', 'proxypermit-backup.timer', 'proxypermit-http-redirect.path')
FEATURE_UNITS = tuple(name for feature in FEATURES for name in (feature, feature.rpartition('.')[0] + '.service'))


def write_asset(path, content):
    """Public systemd metadata stays traversable even under the helper's 0077 umask."""
    path = Path(path)
    missing = []
    parent = path.parent
    while not parent.exists():
        if parent.is_symlink():
            raise ValueError('Logging policy directories must not be symlinks.')
        missing.append(parent)
        parent = parent.parent
    if parent.is_symlink():
        raise ValueError('Logging policy directories must not be symlinks.')
    for parent in reversed(missing):
        parent.mkdir(mode=0o755)
        parent.chmod(0o755)
    parent = path.parent
    if parent.is_symlink():
        raise ValueError('Logging policy directories must not be symlinks.')
    info = parent.lstat()
    # Repair only the exact public, exclusively installer-owned directory made
    # by older GUI conversions. Never widen an administrator's private folder.
    if (getattr(os, 'geteuid', lambda: -1)() == 0
            and parent.name == 'keepalived.service.d' and stat.S_IMODE(info.st_mode) == 0o700
            and info.st_uid == 0 and path.name == '20-proxypermit-logging.conf'
            and content == MARKER + '[Service]\nLogNamespace=proxypermit\n'
            and list(parent.iterdir()) == [path] and not path.is_symlink()):
        file_info = path.lstat()
        if (stat.S_ISREG(file_info.st_mode) and file_info.st_uid == 0 and file_info.st_nlink == 1
                and stat.S_IMODE(file_info.st_mode) == 0o644 and path.read_text() == content):
            parent.chmod(0o755)
    atomic_write(path, content, 0o644)


def days(values, key, default):
    try:
        value = int(values.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f'{key} must be an integer between 1 and 3650.') from None
    if not 1 <= value <= 3650:
        raise ValueError(f'{key} must be between 1 and 3650.')
    return value


def choices(values):
    """The settings of the server, with the retention periods that an administrator chose in the console."""
    import pwd  # Only the tests run on Windows.  # pylint: disable=import-error
    try:
        owner = pwd.getpwnam('proxypermit').pw_uid  # pylint: disable=no-member
    except KeyError:
        return values  # A first installation: nobody has chosen anything yet.
    state = values.get('SESSION_STATE_FILE') or '/var/lib/proxypermit/session-state.json'
    try:
        saved = console_settings.read(console_settings.location(state), owner)
    except ValueError:
        raise ValueError(f'The saved console settings are damaged. Review {console_settings.location(state)} first; nothing was removed.') from None
    return {**values, **{name: saved[name] for name in console_settings.RETENTION if name in saved}}


def journals(values):
    """Each private journal with its period in days and its size limit in MB."""
    return (('proxypermit', days(values, 'LOG_RETENTION_DAYS', 30), 100), ('proxypermit-traffic', days(values, 'PROXY_TRAFFIC_RETENTION_DAYS', 7), 32))


def journal_policy(name, age, budget):
    return Path(f'/etc/systemd/journald@{name}.conf.d/20-proxypermit.conf'), MARKER + (
        f'[Journal]\nStorage=persistent\nCompress=yes\nSystemMaxUse={budget}M\nRuntimeMaxUse=16M\n'
        f'SystemMaxFileSize=8M\nMaxFileSec=1h\nMaxRetentionSec={age}day\n'
        'ForwardToSyslog=no\nForwardToKMsg=no\nForwardToConsole=no\nForwardToWall=no\n')


def assets(release, values):
    result = dict(journal_policy(*journal) for journal in journals(values))
    units = ('proxypermit', 'proxypermit-ha-policy', 'proxypermit-ha-tls', 'proxypermit-ha-setup',
             'proxypermit-ha-retire', 'proxypermit-ha-cert-recover', 'keepalived', 'tinyproxy')
    for name in units:
        if name == 'keepalived' and values.get('DEPLOYMENT_MODE') != 'ha':
            continue
        namespace = 'proxypermit-traffic' if name == 'tinyproxy' else 'proxypermit'
        # The policy timer runs every 15 seconds; keep its routine starts out of the system journal.
        quiet = 'SyslogLevel=notice\nLogLevelMax=notice\n' if name == 'proxypermit-ha-policy' else ''
        result[Path(f'/etc/systemd/system/{name}.service.d/20-proxypermit-logging.conf')] = (
            MARKER + f'[Service]\nLogNamespace={namespace}\n{quiet}')
    # systemd 257 and later start this unit with every service that uses the journal. While the console is stopped,
    # the short jobs start it so often that the default limit would keep the console from starting again.
    for namespace in ('proxypermit', 'proxypermit-traffic'):
        result[Path(f'/etc/systemd/system/systemd-journald-sync@{namespace}.service.d/20-proxypermit.conf')] = (
            MARKER + '[Unit]\nStartLimitIntervalSec=0\n')
    result[Path('/etc/systemd/system/proxypermit-audit-retention.service')] = MARKER + (
        '[Unit]\nDescription=Expire ProxyPermit audit records\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.log_retention\n'
        'LogNamespace=proxypermit\nUMask=0027\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\n'
        'ReadWritePaths=/var/log/proxypermit /var/lib/proxypermit\nNoNewPrivileges=true\nTimeoutStartSec=120\n')
    result[Path('/etc/systemd/system/proxypermit-journal-retention.service')] = MARKER + (
        '[Unit]\nDescription=Expire only ProxyPermit journal namespaces\n'
        '[Service]\nType=oneshot\nUser=root\nLogNamespace=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m scripts.deploy.journal_retention\n'
        'PrivateTmp=true\nProtectHome=true\nTimeoutStartSec=120\n')
    # Only runs after an administrator has saved notification settings.
    result[Path('/etc/systemd/system/proxypermit-notify.service')] = MARKER + (
        '[Unit]\nDescription=Check this ProxyPermit node and send notifications\n'
        'After=network-online.target\nConditionPathExists=/var/lib/proxypermit/notifications.json\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.notify\n'
        'LogNamespace=proxypermit\nUMask=0027\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\n'
        # The lock of the audit log, for the weekly summary.
        'ReadWritePaths=/var/lib/proxypermit /var/log/proxypermit\nNoNewPrivileges=true\nTimeoutStartSec=300\n')
    result[Path('/etc/systemd/system/proxypermit-notify.timer')] = MARKER + (
        '[Unit]\nDescription=Check this ProxyPermit node every minute\n'
        '[Timer]\nOnBootSec=2min\nOnUnitActiveSec=1min\nAccuracySec=5s\n'
        '[Install]\nWantedBy=timers.target\n')
    # Only runs after an administrator has added a filter list. Each list has its own refresh time.
    result[Path('/etc/systemd/system/proxypermit-filter-lists.service')] = MARKER + (
        '[Unit]\nDescription=Refresh subscribed ProxyPermit filter lists\n'
        'After=network-online.target tinyproxy.service\nConditionPathExists=/var/lib/proxypermit/filter-lists.json\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.filter_lists\n'
        'LogNamespace=proxypermit\nUMask=0027\nPrivateTmp=true\nProtectHome=true\nTimeoutStartSec=900\n')
    result[Path('/etc/systemd/system/proxypermit-filter-lists.timer')] = MARKER + (
        '[Unit]\nDescription=Look for ProxyPermit filter lists to refresh\n'
        '[Timer]\nOnCalendar=*:0/10\nRandomizedDelaySec=2min\n'
        '[Install]\nWantedBy=timers.target\n')
    # Runs every minute and stops at once when no rule has to change; keep its routine starts out of the journal.
    result[Path('/etc/systemd/system/proxypermit-rule-expiry.service')] = MARKER + (
        '[Unit]\nDescription=End, open and close ProxyPermit filter rules on time\n'
        'After=tinyproxy.service\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.rule_expiry\n'
        'LogNamespace=proxypermit\nSyslogLevel=notice\nLogLevelMax=notice\n'
        'UMask=0027\nPrivateTmp=true\nProtectHome=true\nTimeoutStartSec=300\n')
    result[Path('/etc/systemd/system/proxypermit-rule-expiry.timer')] = MARKER + (
        '[Unit]\nDescription=Look for ProxyPermit filter rules that end, open or close\n'
        '[Timer]\nOnCalendar=minutely\nAccuracySec=5s\n'
        '[Install]\nWantedBy=timers.target\n')
    # Only reads something when Tinyproxy records the destinations that can say which rules are used.
    result[Path('/etc/systemd/system/proxypermit-rule-usage.service')] = MARKER + (
        '[Unit]\nDescription=Remember which ProxyPermit filter rules were used\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.rule_usage\n'
        'LogNamespace=proxypermit\nUMask=0027\nNice=10\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\n'
        'ReadWritePaths=/var/lib/proxypermit\nNoNewPrivileges=true\nTimeoutStartSec=900\n')
    result[Path('/etc/systemd/system/proxypermit-rule-usage.timer')] = MARKER + (
        '[Unit]\nDescription=Look every 15 minutes which ProxyPermit filter rules were used\n'
        '[Timer]\nOnCalendar=*:7/15\nRandomizedDelaySec=2min\n'
        '[Install]\nWantedBy=timers.target\n')
    # Only runs after an administrator has entered a central log server.
    result[Path('/etc/systemd/system/proxypermit-audit-forward.service')] = MARKER + (
        '[Unit]\nDescription=Send ProxyPermit audit records to the central log server\n'
        'After=network-online.target\nConditionPathExists=/var/lib/proxypermit/audit-forward.json\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.audit_forward\n'
        'LogNamespace=proxypermit\nUMask=0027\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\n'
        'ReadWritePaths=/var/lib/proxypermit /var/log/proxypermit\nNoNewPrivileges=true\nTimeoutStartSec=120\n')
    result[Path('/etc/systemd/system/proxypermit-audit-forward.timer')] = MARKER + (
        '[Unit]\nDescription=Send new ProxyPermit audit records every minute\n'
        '[Timer]\nOnCalendar=minutely\nAccuracySec=5s\n'
        '[Install]\nWantedBy=timers.target\n')
    # Only runs after an administrator has turned on automatic backups.
    result[Path('/etc/systemd/system/proxypermit-backup.service')] = MARKER + (
        '[Unit]\nDescription=Make and send an automatic ProxyPermit backup\n'
        'After=network-online.target\nConditionPathExists=/var/lib/proxypermit/backup-schedule.json\n'
        '[Service]\nType=oneshot\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.backup_schedule\n'
        'LogNamespace=proxypermit\nUMask=0077\nPrivateTmp=true\nProtectHome=true\nTimeoutStartSec=300\n')
    result[Path('/etc/systemd/system/proxypermit-backup.timer')] = MARKER + (
        '[Unit]\nDescription=Look for a planned ProxyPermit backup\n'
        '[Timer]\nOnCalendar=*:0/5\nRandomizedDelaySec=30\n'
        '[Install]\nWantedBy=timers.target\n')
    # Runs while an administrator has turned the redirect or the file for devices on. It may open port 80 and nothing more.
    result[Path('/etc/systemd/system/proxypermit-http-redirect.service')] = MARKER + (
        '[Unit]\nDescription=Port 80 of ProxyPermit: the redirect to HTTPS and the file for devices\n'
        'After=network-online.target proxypermit.service\nPartOf=proxypermit.service\n'
        'ConditionPathExists=|/var/lib/proxypermit/http-redirect.json\nConditionPathExists=|/var/lib/proxypermit/device-setup.json\n'
        '[Service]\nType=simple\nUser=proxypermit\nGroup=proxypermit\n'
        'EnvironmentFile=/etc/proxypermit/.env\n'
        f'WorkingDirectory={release}\nExecStart={release}/.venv/bin/python -m app.runtime.http_redirect\n'
        'Restart=on-failure\nRestartSec=30\n'
        'AmbientCapabilities=CAP_NET_BIND_SERVICE\nCapabilityBoundingSet=CAP_NET_BIND_SERVICE\n'
        'LogNamespace=proxypermit\nUMask=0027\nPrivateTmp=true\nProtectHome=true\nProtectSystem=strict\n'
        'ReadWritePaths=/var/lib/proxypermit\nNoNewPrivileges=true\nMemoryMax=128M\nTasksMax=20\n')
    result[Path('/etc/systemd/system/proxypermit-http-redirect.path')] = MARKER + (
        '[Unit]\nDescription=Start the service on port 80 when a function needs it\n'
        '[Path]\nPathExists=/var/lib/proxypermit/http-redirect.json\nPathExists=/var/lib/proxypermit/device-setup.json\n'
        '[Install]\nWantedBy=paths.target\n')
    for name in ('audit', 'journal'):
        result[Path(f'/etc/systemd/system/proxypermit-{name}-retention.timer')] = MARKER + (
            f'[Unit]\nDescription=Hourly ProxyPermit {name} retention\n'
            '[Timer]\nOnCalendar=hourly\nPersistent=true\nRandomizedDelaySec=60\n'
            '[Install]\nWantedBy=timers.target\n')
    return result
