"""Recover an interrupted managed Tinyproxy publication before service start."""
import errno
import os
from pathlib import Path
import re
import stat
import sys

from app.core.files import file_lock, LockTimeout
from app.core.tinyproxy import PolicyCheckpointError, TinyproxyConfigStore


DROP_IN = Path('/etc/systemd/system/tinyproxy.service.d/30-proxypermit-policy-recovery.conf')
MARKER = '# Managed by ProxyPermit policy recovery\n'


def drop_in(base):
    # systemd stops a service for good after five starts in ten seconds. Several rule
    # changes in a row reach that, so allow more.
    # Distributions leave a crashed Tinyproxy stopped. Start it again after a crash, but not
    # after an error in its configuration (exit code): repeating that does not help.
    # Clients have no proxy while ExecStartPre runs. Starting Python takes longer than the
    # restart itself, so the shell first looks whether an interrupted publication left anything.
    recover_now = (f'exec /usr/sbin/runuser -u proxypermit -- /usr/bin/env -C {base}/current '
                   f'{base}/current/.venv/bin/python -B -m app.runtime.policy_recovery')
    backups = '/etc/tinyproxy/.proxypermit-config-backups'
    return MARKER + (
        '[Unit]\nStartLimitIntervalSec=10\nStartLimitBurst=30\n'
        '[Service]\nRestart=on-abnormal\nRestartSec=1\n'
        f"ExecStartPre=+/bin/sh -c 'for f in {backups}/pending-*; do [ ! -e \"$$f\" ] || {recover_now}; done; "
        f"for f in {backups}/.[!.]* /etc/tinyproxy/.[!.]*; do [ ! -f \"$$f\" ] || {recover_now}; done'\n"
    )


def remove_stale_temporaries(*stores):
    """Remove files left by an interrupted atomic write or checkpoint.

    The caller holds both policy locks, so no writer can still own them. Only
    regular files with the exact names tempfile.mkstemp gives these files, and
    a reserved rollback copy without its checkpoint, are removed.
    """
    removed = 0
    for store in stores:
        # A reserved rollback copy only has a purpose next to its checkpoint.
        if not store.pending_path.exists() and store.rollback_path.is_file() and not store.rollback_path.is_symlink():
            store.rollback_path.unlink()
            removed += 1
        places = {store.path.parent: [re.escape(store.path.name)], store.backup_dir: [
            re.escape(name) for name in (store.pending_path.name, store.draft_path.name, store.rollback_path.name)]
            + [r'\d{8}T\d{12}Z\.conf']}
        for directory, names in places.items():
            patterns = [re.compile(r'\.' + name + r'[a-z0-9_]{8}') for name in names]
            try:
                entries = list(os.scandir(directory))
            except FileNotFoundError:
                continue
            for entry in entries:
                if any(pattern.fullmatch(entry.name) for pattern in patterns):
                    try:
                        if stat.S_ISREG(entry.stat(follow_symlinks=False).st_mode):
                            os.unlink(entry.path)
                            removed += 1
                    except FileNotFoundError:
                        pass
    return removed


def recover(config_path, filter_path):
    config = TinyproxyConfigStore(config_path)
    filters = TinyproxyConfigStore(filter_path)
    if not (config.pending_path.exists() or filters.pending_path.exists()):
        # Best effort: never delay or block the service start for cleanup.
        try:
            with file_lock(str(filters.path) + '.lock', timeout=0), file_lock(str(config.path) + '.lock', timeout=0):
                remove_stale_temporaries(config, filters)
        except OSError:
            pass
        return False
    try:
        with file_lock(config.activation_lock, timeout=0):
            pass
    except LockTimeout:
        # The publication worker holds this lock only after writing the entire
        # policy and while waiting for its authorized service operation.
        return False
    with file_lock(str(filters.path) + '.lock', timeout=2), file_lock(str(config.path) + '.lock', timeout=2):
        remove_stale_temporaries(config, filters)
        if config.pending_path.exists():
            config.check_restore()
            filters.restore_pending()
            config.restore_pending()
            return True
        # The durable removal of the configuration checkpoint commits the pair.
        # A remaining filter checkpoint only needs its cleanup.
        if filters.pending_path.exists():
            if filters.read_checkpoint().get('checkpointVersion') != 2:
                raise PolicyCheckpointError('An older filter checkpoint requires operator review.')
        filters.finish_activation()
        return False


def main():
    from dotenv import dotenv_values

    values = dotenv_values('/etc/proxypermit/.env', interpolate=False)
    config = Path(values.get('TINYPROXY_CONFIG_PATH') or '/etc/tinyproxy/tinyproxy.conf')
    filters = Path(values.get('WHITELIST_PATH') or '/etc/tinyproxy/whitelist.txt')
    if config.parent != Path('/etc/tinyproxy') or filters.parent != config.parent or config == filters:
        print('Proxy policy recovery refused unexpected file paths.', file=sys.stderr)
        return 1
    try:
        if recover(config, filters):
            print('Restored the previous Tinyproxy policy after an interrupted publication.')
    except PolicyCheckpointError as error:
        print(f'Proxy policy recovery failed. {error} Preserve the checkpoints for review.', file=sys.stderr)
        return 1
    except OSError as error:
        reason = {
            errno.ENOSPC: 'Check free disk space and inodes.',
            errno.EACCES: 'Check permissions for the ProxyPermit service account.',
            errno.EPERM: 'Check permissions for the ProxyPermit service account.',
        }.get(error.errno, 'Check filesystem access and policy locks.')
        print(f'Proxy policy recovery failed. Preserve the checkpoints. {reason}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
