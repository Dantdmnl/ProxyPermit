#!/usr/bin/env python3
"""Check managed policy publication under crashes, full disks and simultaneous writers.

Every check runs on isolated files in a temporary directory and never touches
/etc/tinyproxy or a running service. The publication follows the console's
order: a filter draft, then the configuration with its checkpoint, the filter
with its checkpoint, the service operation and the checkpoint cleanup.

- crash: stop a publication with os._exit before each file mutation in turn,
  then run the start-up recovery. The configuration and filter must form the
  complete previous pair or the complete new pair, and a later publication
  must succeed.
- disk-full: fail each mutation in turn with ENOSPC. The publication must
  report an error, keep the previous pair live and leave no checkpoint. With
  --tmpfs (root only) a small tmpfs is filled instead of injecting errors.
- concurrent: several processes publish from the same revision and retry on a
  conflict. Every accepted publication must have activated a matching pair, and
  the history must be linear.
- power loss (disposable VM only): --power-loss-start DIR publishes numbered
  policies without end and records each confirmed number with fsync. Cut the
  power, or run `echo b > /proc/sysrq-trigger` as root, which reboots without
  writing the page cache. After the restart, --power-loss-verify DIR runs the
  start-up recovery and requires a complete pair that is no older than the last
  confirmed publication.
"""
import argparse
import errno
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# pylint: disable=wrong-import-position
from app.core.files import file_lock  # noqa: E402
from app.core.native_filter import validate_filter  # noqa: E402
from app.core.tinyproxy import ConfigError, PolicyCompletionError, RevisionConflict, TinyproxyConfigStore  # noqa: E402
from app.runtime.policy_recovery import recover  # noqa: E402

CRASH = 70


def configuration(directory, tag, mode='Yes'):
    return (f'# policy {tag}\nPort 18888\nListen 127.0.0.1\nAllow 127.0.0.1\nTimeout 60\n'
            f'Filter "{directory / "whitelist.txt"}"\nFilterType ere\nFilterDefaultDeny {mode}\n')


def rules(tag):
    return f'(^|\\.)policy-{tag}\\.example\\.org$\n(^|\\.)shared\\.example\\.net$\n'


def stores(directory):
    config = TinyproxyConfigStore(directory / 'tinyproxy.conf')
    filters = TinyproxyConfigStore(directory / 'whitelist.txt',
                                   validator=lambda text: validate_filter(text, 'ere'), mode=0o644)
    return config, filters


def prepare(directory):
    (directory / 'tinyproxy.conf').write_text(configuration(directory, 'old'), encoding='utf-8')
    (directory / 'whitelist.txt').write_text(rules('old'), encoding='utf-8')
    os.chmod(directory / 'tinyproxy.conf', 0o600)
    os.chmod(directory / 'whitelist.txt', 0o644)


def live(directory):
    return ((directory / 'tinyproxy.conf').read_text(encoding='utf-8'),
            (directory / 'whitelist.txt').read_text(encoding='utf-8'))


def pair(directory, tag, mode='Yes'):
    return configuration(directory, tag, mode), rules(tag)


def publish(directory, tag, mode='Yes', service=None):
    """Mirror the console route: save a filter draft, then activate both files."""
    config, filters = stores(directory)
    filters.save(rules(tag), filters.read()['revision'])
    with file_lock(str(filters.path) + '.lock'):
        config, filters = stores(directory)
        attempts = 0

        def activate():
            nonlocal attempts
            attempts += 1
            if attempts > 1:
                filters.restore_pending()
                return None, None
            filters.publish_draft()
            return service(directory) if service else (True, None)

        result = config.save(configuration(directory, tag, mode), config.read()['revision'], activate)
        filters.finish_after_commit()
        return result


class Injector:
    """Count file mutations and fail the chosen one."""

    def __init__(self, target, action):
        self.count, self.target, self.action = 0, target, action

    def wrap(self, function):
        def guarded(*args, **kwargs):
            self.count += 1
            if self.count == self.target:
                if self.action == 'crash':
                    os._exit(CRASH)
                raise OSError(errno.ENOSPC, 'injected: no space left on device')
            return function(*args, **kwargs)
        return guarded

    def install(self):
        for name in ('fsync', 'replace', 'rename', 'unlink'):
            setattr(os, name, self.wrap(getattr(os, name)))
        original = tempfile.mkstemp
        tempfile.mkstemp = self.wrap(original)


def child(arguments):
    directory = Path(arguments.directory)
    injector = Injector(arguments.at, arguments.child)
    injector.install()
    try:
        publish(directory, 'new', 'No')
    except (ConfigError, OSError) as error:
        print(json.dumps(dict(outcome='error', message=str(error), operations=injector.count)))
        return 0
    print(json.dumps(dict(outcome='published', operations=injector.count)))
    return 0


def run_child(directory, action, at):
    process = subprocess.run([sys.executable, '-B', __file__, '--child', action, '--at', str(at),
                              '--directory', str(directory)], capture_output=True, text=True, timeout=60)
    if process.returncode == CRASH:
        return dict(outcome='crashed')
    if process.returncode != 0:
        raise RuntimeError(f'Publication child failed at operation {at}: {process.stderr.strip()[-400:]}')
    return json.loads(process.stdout.strip().splitlines()[-1])


def leftovers(directory):
    """Temporary files and checkpoints that remain after recovery."""
    names = [path.name for path in directory.iterdir() if path.name.startswith('.tinyproxy.conf')
             or path.name.startswith('.whitelist.txt')]
    backups = directory / '.proxypermit-config-backups'
    if backups.is_dir():
        names += [path.name for path in backups.iterdir()
                  if path.name.startswith(('pending-', '.pending-', '.draft-', '.2'))
                  or path.suffix == '.conf' and path.name.startswith('pending-')]
    return sorted(names)


def check_crashes(base):
    old, new = pair(base, 'old'), None
    results = []
    at = 1
    while True:
        directory = base / f'crash-{at:03d}'
        directory.mkdir()
        prepare(directory)
        old, new = pair(directory, 'old'), pair(directory, 'new', 'No')
        outcome = run_child(directory, 'crash', at)
        if outcome['outcome'] == 'published':
            if live(directory) != new:
                raise AssertionError('A completed publication did not leave the new pair live.')
            total = outcome['operations']
            break
        if outcome['outcome'] != 'crashed':
            raise AssertionError(f'Unexpected publication outcome at operation {at}: {outcome}')
        recover(directory / 'tinyproxy.conf', directory / 'whitelist.txt')
        state = live(directory)
        if state not in (old, new):
            raise AssertionError(f'Crash before operation {at} left a mixed or partial policy.')
        config, filters = stores(directory)
        if config.pending_path.exists() or filters.pending_path.exists():
            raise AssertionError(f'Recovery after a crash before operation {at} left a checkpoint.')
        results.append(('new' if state == new else 'old', leftovers(directory)))
        try:
            publish(directory, 'after')
        except (ConfigError, OSError) as error:
            raise AssertionError(f'After a crash before operation {at} ({results[-1][0]} pair live), '
                                 f'the next publication failed: {error}') from error
        if live(directory) != pair(directory, 'after'):
            raise AssertionError(f'A publication after recovery from operation {at} did not complete.')
        at += 1
    stale = sum(1 for _, names in results if names)
    restored = sum(1 for state, _ in results if state == 'old')
    print(f'PASS crash: {total} file operations; {len(results)} crash points recovered to a complete pair '
          f'({restored} previous, {len(results) - restored} new); a later publication succeeded every time.')
    if stale:
        names = sorted({re.sub(r'[a-z0-9_]{8}$|^\\d{8}T\\d+Z', '*', name) for _, found in results for name in found})
        print(f'NOTE crash: {stale} crash points left files that recovery does not remove: {", ".join(names)}')


def check_disk_full(base):
    at = 1
    committed_late = 0
    while True:
        directory = base / f'full-{at:03d}'
        directory.mkdir()
        prepare(directory)
        old, new = pair(directory, 'old'), pair(directory, 'new', 'No')
        outcome = run_child(directory, 'enospc', at)
        if outcome['outcome'] == 'published':
            # The failed operation was cleanup after activation; the new pair is complete.
            if live(directory) != new:
                raise AssertionError('A publication reported success without the new pair.')
            if at > outcome['operations']:
                break
        else:
            state = live(directory)
            if state not in (old, new):
                raise AssertionError(f'ENOSPC at operation {at} left a mixed or partial policy.')
            config, filters = stores(directory)
            if state == new:
                # Only the commit step may fail after activation, and it must say so.
                if outcome['message'] != PolicyCompletionError.MESSAGE:
                    raise AssertionError(f'ENOSPC at operation {at} reported "{outcome["message"]}" '
                                         'while the new policy was active.')
                committed_late += 1
            if config.pending_path.exists() or filters.pending_path.exists():
                # The configuration checkpoint decides: present restores the
                # previous pair, absent means the publication had committed.
                expected = old if config.pending_path.exists() else new
                recover(directory / 'tinyproxy.conf', directory / 'whitelist.txt')
                if live(directory) != expected:
                    raise AssertionError(f'Recovery after ENOSPC at operation {at} did not leave the committed pair.')
        publish(directory, 'after')
        if live(directory) != pair(directory, 'after'):
            raise AssertionError(f'A publication after ENOSPC at operation {at} did not complete.')
        at += 1
    print(f'PASS disk-full: ENOSPC at each of {at - 1} file operations kept a complete pair live; '
          f'{committed_late} failures at the commit step reported an active but unconfirmed policy; '
          'a publication succeeded once space was available.')


def check_tmpfs(base):
    if os.geteuid() != 0:  # pylint: disable=no-member
        raise SystemExit('--tmpfs requires root in a disposable environment.')
    mount = base / 'tmpfs'
    mount.mkdir()
    subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=256k,nr_inodes=256', 'tmpfs', str(mount)], check=True)
    try:
        failures = 0
        free = 0
        while True:
            directory = mount / 'policy'
            subprocess.run(['rm', '-rf', '--', str(directory), str(mount / 'filler')], check=True)
            directory.mkdir()
            prepare(directory)
            stores(directory)[0].backup_dir.mkdir(mode=0o700)
            space = os.statvfs(mount)  # pylint: disable=no-member
            available = space.f_bavail * space.f_frsize
            filler = max(available - free, 0)
            with open(mount / 'filler', 'wb') as handle:
                try:
                    handle.write(b'\0' * filler)
                except OSError:
                    pass
            old, new = pair(directory, 'old'), pair(directory, 'new', 'No')
            try:
                publish(directory, 'new', 'No')
            except (ConfigError, OSError):
                failures += 1
                if live(directory) not in (old, new):
                    raise AssertionError(f'A full tmpfs with {free} bytes free left a mixed policy.')
                recover(directory / 'tinyproxy.conf', directory / 'whitelist.txt')
                if live(directory) != old:
                    raise AssertionError(f'A full tmpfs with {free} bytes free did not keep the previous pair.')
                free += 1024
                continue
            if live(directory) != new:
                raise AssertionError('A publication on tmpfs reported success without the new pair.')
            break
        print(f'PASS tmpfs: {failures} publications failed on a full filesystem and kept the previous pair; '
              f'publication succeeded with about {free // 1024} KiB free.')
    finally:
        subprocess.run(['umount', str(mount)], check=False)


def writer(arguments):
    directory, tag = Path(arguments.directory), arguments.tag
    log = directory / 'activations.log'

    def service(path):
        # Record the pair the service would load, under the activation lock.
        config_text, filter_text = live(path)
        with open(log, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(dict(tag=tag, config=config_text, filters=filter_text)) + '\n')
        return True, None

    for _ in range(200):
        try:
            publish(directory, tag, service=service)
            return 0
        except (RevisionConflict, TimeoutError):
            continue
    return 1


def check_concurrent(base, writers):
    directory = base / 'concurrent'
    directory.mkdir()
    prepare(directory)
    processes = [subprocess.Popen([sys.executable, '-B', __file__, '--writer', f'w{index}', '--directory', str(directory)])
                 for index in range(writers)]
    codes = [process.wait(timeout=300) for process in processes]
    if any(codes):
        raise AssertionError(f'Some writers never published: exit codes {codes}.')
    records = [json.loads(line) for line in (directory / 'activations.log').read_text(encoding='utf-8').splitlines()]
    for record in records:
        if (record['config'], record['filters']) != pair(directory, record['tag']):
            raise AssertionError(f'Writer {record["tag"]} activated a mixed pair.')
    tags = [record['tag'] for record in records]
    if sorted(tags) != sorted(f'w{index}' for index in range(writers)):
        raise AssertionError(f'Expected one activation per writer, saw {tags}.')
    if live(directory) != pair(directory, tags[-1]):
        raise AssertionError('The live pair does not match the last activation.')
    config, filters = stores(directory)
    if config.pending_path.exists() or filters.pending_path.exists() or filters.draft_path.exists():
        raise AssertionError('Concurrent publication left a checkpoint or draft.')
    print(f'PASS concurrent: {writers} writers published one complete pair each, in a linear order.')


def power_loss_start(directory):
    directory.mkdir(parents=True, exist_ok=False)
    prepare(directory)
    confirmed = directory / 'confirmed.log'
    number = 0
    while True:
        number += 1
        publish(directory, str(number))
        with open(confirmed, 'a', encoding='utf-8') as handle:
            handle.write(f'{number}\n')
            handle.flush()
            os.fsync(handle.fileno())
        if number == 1:
            descriptor = os.open(directory, os.O_RDONLY)
            os.fsync(descriptor)
            os.close(descriptor)


def power_loss_verify(directory):
    lines = (directory / 'confirmed.log').read_text(encoding='utf-8').split('\n')
    confirmed = int([line for line in lines if line.strip().isdigit()][-1])
    restored = recover(directory / 'tinyproxy.conf', directory / 'whitelist.txt')
    config_text, filter_text = live(directory)
    first = config_text.splitlines()[0] if config_text else ''
    number = first.removeprefix('# policy ')
    if not number.isdigit() or (config_text, filter_text) != pair(directory, number):
        raise AssertionError('After power loss the configuration and filter do not form one complete policy.')
    if int(number) < confirmed:
        raise AssertionError(f'Confirmed publication {confirmed} was lost; policy {number} is live.')
    if int(number) > confirmed + 1:
        raise AssertionError(f'Policy {number} is newer than any publication in progress ({confirmed} confirmed).')
    config, filters = stores(directory)
    if config.pending_path.exists() or filters.pending_path.exists() or leftovers(directory):
        raise AssertionError('Recovery after power loss left a checkpoint or temporary file.')
    publish(directory, 'after')
    print(f'PASS power-loss: {confirmed} publications confirmed before the cut; policy {number} complete after restart '
          f'({"restored by recovery" if restored else "no recovery needed"}); a later publication succeeded.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--only', nargs='+', choices=['crash', 'disk-full', 'concurrent'],
                        default=['crash', 'disk-full', 'concurrent'])
    parser.add_argument('--tmpfs', action='store_true', help='also fill a real tmpfs (root only)')
    parser.add_argument('--writers', type=int, default=6)
    parser.add_argument('--power-loss-start', metavar='DIR', type=Path)
    parser.add_argument('--power-loss-verify', metavar='DIR', type=Path)
    parser.add_argument('--child', choices=['crash', 'enospc'], help=argparse.SUPPRESS)
    parser.add_argument('--writer', dest='tag', help=argparse.SUPPRESS)
    parser.add_argument('--at', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--directory', help=argparse.SUPPRESS)
    arguments = parser.parse_args()
    if os.name == 'nt':
        parser.error('Run inside Linux or WSL: the checks depend on POSIX rename, fsync and flock semantics.')
    if arguments.child:
        return child(arguments)
    if arguments.tag:
        return writer(arguments)
    if arguments.power_loss_start:
        return power_loss_start(arguments.power_loss_start)
    if arguments.power_loss_verify:
        return power_loss_verify(arguments.power_loss_verify)
    with tempfile.TemporaryDirectory(prefix='proxypermit-faults-') as temporary:
        base = Path(temporary)
        if 'crash' in arguments.only:
            check_crashes(base)
        if 'disk-full' in arguments.only:
            check_disk_full(base)
            if arguments.tmpfs:
                check_tmpfs(base)
        if 'concurrent' in arguments.only:
            check_concurrent(base, arguments.writers)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
