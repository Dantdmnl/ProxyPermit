"""Lossless Tinyproxy 1.11 configuration editing, independent of Flask.

The ordered native file is the interchange format. Unknown directives and
comments survive migration; unknown directives block activation until reviewed.
Reference: https://tinyproxy.github.io/ (tinyproxy.conf(5), release 1.11.1).
"""
import errno
import hashlib
import ipaddress
import json
import os
import re
import shlex
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .files import file_lock, access_acl, restore_access_acl, sync_directory, DurabilityError


# type, section, repeatable. Complex directives retain their native arguments.
DIRECTIVES = {}
for section, kind, repeatable, names in [
    ('Network', 'port', False, 'Port'),
    ('Network', 'ip', False, 'Listen'),
    ('Network', 'ip', True, 'Bind'),
    ('Network', 'boolean', False, 'BindSame'),
    ('Capacity', 'positive', False, 'Timeout MaxClients'),
    ('Access', 'acl', True, 'Allow Deny'),
    ('Access', 'credentials', True, 'BasicAuth'),
    ('Access', 'connect_port', True, 'ConnectPort'),
    ('Filtering', 'path', False, 'Filter'),
    ('Filtering', 'boolean', False, 'FilterURLs FilterCaseSensitive FilterDefaultDeny FilterExtended'),
    ('Filtering', 'filter_type', False, 'FilterType'),
    ('Upstream', 'upstream', True, 'Upstream'),
    ('Headers', 'pair', True, 'AddHeader'),
    ('Headers', 'text', True, 'Anonymous'),
    ('Headers', 'text', False, 'ViaProxyName'),
    ('Headers', 'boolean', False, 'XTinyproxy DisableViaHeader'),
    ('Reverse proxy', 'reverse_path', True, 'ReversePath'),
    ('Reverse proxy', 'boolean', False, 'ReverseOnly ReverseMagic'),
    ('Reverse proxy', 'url', False, 'ReverseBaseURL'),
    ('Logging', 'path', False, 'LogFile'),
    ('Logging', 'boolean', False, 'Syslog'),
    ('Logging', 'log_level', False, 'LogLevel'),
    ('System', 'text', False, 'User Group StatHost'),
    ('System', 'path', False, 'PidFile DefaultErrorFile StatFile'),
    ('System', 'error_file', True, 'ErrorFile'),
]:
    for name in names.split():
        DIRECTIVES[name.lower()] = dict(name=name, kind=kind, section=section, repeatable=repeatable)


# How Tinyproxy 1.11 wants each value to be written. It does not start with another notation.
BARE, QUOTED, ACCOUNT = r'[^\s"#]+', r'"[^"]+"', r'[a-z0-9._-]+'
NOTATION = dict(path=QUOTED, url=QUOTED, text=QUOTED, pair=QUOTED + r'\s+' + QUOTED, reverse_path=QUOTED + r'\s+' + QUOTED,
                error_file=r'[0-9]+\s+' + QUOTED, upstream=rf'(?:none\s+{QUOTED}|(?!none\s)[a-z0-9]+\s+[^\s"]+(?:\s+{QUOTED})?)')


MASK = 'write the size of the network as a number, such as 10.0.0.0/8.'


class ConfigError(ValueError):
    pass


class PolicyCheckpointError(ConfigError):
    """Policy recovery requires operator review before continuing."""


class RevisionConflict(ConfigError):
    pass


class MemoryShortage(ConfigError):
    """The lists in the new policy need more memory than this server has free."""

    MESSAGE = 'This server does not have enough free memory for this many domains. Turn a list off, choose a smaller one or add memory.'


class PolicyCompletionError(ConfigError):
    """The new policy is active, but its checkpoint could not be durably removed."""

    MESSAGE = ('The new policy is active, but ProxyPermit could not confirm that the publication completed. '
               'Check free disk space and storage, then ask a system administrator to check the policy. '
               'Until then, a restart of Tinyproxy may restore the previous policy.')


def revision(content):
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def config_lines(content, keepends=False):
    """The lines as Tinyproxy reads them.

    str.splitlines() also ends a line at characters such as U+2028, which text from a word processor can contain.
    An Allow rule after one in a comment would then count here, while Tinyproxy admits everyone.
    """
    lines = re.findall(r'[^\n]*\n|[^\n]+', content)
    return lines if keepends else [line.removesuffix('\n').removesuffix('\r') for line in lines]


def parse(content):
    """Parse without rewriting: quotes, comments, ordering and blank lines survive."""
    if not isinstance(content, str) or len(content.encode('utf-8')) > 1024 * 1024:
        raise ConfigError('Configuration must be text, at most 1 MiB.')
    if any(ord(c) < 32 and c not in '\n\r\t' for c in content):
        raise ConfigError('Configuration contains invalid control characters.')
    rows = []
    for number, raw in enumerate(config_lines(content), 1):
        if raw.lstrip().startswith('#'):
            continue
        # As in Tinyproxy itself: only double quotes count, and # is an ordinary character further on in a line.
        lexer = shlex.shlex(raw, posix=True)
        lexer.whitespace_split = True
        lexer.commenters = lexer.escape = ''
        lexer.quotes = '"'
        try:
            tokens = list(lexer)
        except ValueError:
            raise ConfigError(f'Line {number}: unclosed quotes.') from None
        if tokens:
            spec = DIRECTIVES.get(tokens[0].lower())
            rows.append(dict(line=number, name=tokens[0], args=tokens[1:], spec=spec))
    return rows


def notation_error(spec, raw):
    """What is wrong with the way a value is written, or None. The words never repeat the value, which can be secret."""
    kind, written = spec['kind'], raw.strip().split(None, 1)[1:]
    if kind == 'credentials' or not written:
        return None
    pattern = ACCOUNT if spec['name'] in ('User', 'Group') else NOTATION.get(kind, BARE)
    if re.fullmatch(pattern, written[0], re.IGNORECASE):
        return None
    if re.search(r'\s#', written[0]):
        return 'put the comment on a line of its own, above this setting.'
    if kind == 'upstream':
        complete = len(written[0].split()) == (2 if written[0].lower().startswith('none') else 3)
        return 'put only the destination between double quotes, not the address of the proxy.' if complete or '"' in written[0] else None
    if pattern not in (BARE, ACCOUNT):
        return 'put each text or path between double quotes.' if kind != 'error_file' else 'put the path between double quotes, and the number without quotes.'
    if '"' in written[0]:
        return 'write the value without quotes.'
    return 'use only letters, digits, dots, hyphens and underscores.' if pattern is ACCOUNT else None


def validate(content):
    errors, warnings = [], []
    try:
        rows = parse(content)
    except ConfigError as exc:
        return dict(valid=False, errors=[str(exc)], warnings=[])
    lines = config_lines(content)
    if '\r' in content:
        errors.append('The configuration has Windows line endings, and Tinyproxy does not accept them. Save the file with Unix line endings (LF).')
    errors.extend(f'Line {number}: start the comment at the beginning of the line.' for number, raw in enumerate(lines, 1)
                  if raw[:1].isspace() and raw.lstrip().startswith('#'))
    grouped = {}
    for row in rows:
        key, args, spec = row['name'].lower(), row['args'], row['spec']
        grouped.setdefault(key, []).append(args)
        prefix = f"Line {row['line']} ({row['name']}): "
        if spec is None:
            errors.append(prefix + 'unknown directive for Tinyproxy 1.11.')
            continue
        kind = spec['kind']
        wrong = notation_error(spec, lines[row['line'] - 1])
        if wrong:
            errors.append(prefix + wrong)
            continue
        expected = 2 if kind in ('credentials', 'pair', 'reverse_path', 'error_file') else 1
        if kind != 'upstream' and len(args) != expected:
            errors.append(prefix + f'expected {expected} argument(s).')
            continue
        if not args or any(not arg for arg in args):
            errors.append(prefix + 'empty values are not allowed.')
            continue
        value = args[0]
        try:
            if kind == 'boolean' and value.lower() not in ('yes', 'no', 'on', 'off'):
                raise ValueError('use Yes/No or On/Off.')
            if kind in ('port', 'connect_port', 'positive'):
                minimum = 0 if kind == 'connect_port' else 1
                maximum = 65535 if kind != 'positive' else 2147483647
                if not re.fullmatch(r'[0-9]+', value) or not minimum <= int(value) <= maximum:
                    raise ValueError(f'expected a number between {minimum} and {maximum}.')
            if kind == 'ip':
                ipaddress.ip_address(value)
            if kind == 'acl':
                if ':' in value or '/' in value or re.fullmatch(r'[0-9.]+', value):
                    ipaddress.ip_network(value, strict=False)
                    if not re.fullmatch('[0-9]*', value.partition('/')[2]):
                        raise ValueError(MASK)
                elif not re.fullmatch(r'\.?[A-Za-z0-9][A-Za-z0-9.-]*', value):
                    raise ValueError('invalid network, IP address, or domain.')
            if kind == 'credentials' and ('@' in args[1] or ':' in value):
                raise ValueError('Tinyproxy does not accept a password with @ or a user name with a colon.')
            if kind == 'path' and not (value.startswith('/') or (os.name == 'nt' and re.match(r'^[A-Za-z]:[/\\]', value))):
                raise ValueError('use an absolute Linux path.')
            if kind == 'filter_type' and value.lower() not in ('bre', 'ere', 'fnmatch'):
                raise ValueError('use bre, ere or fnmatch.')
            if kind == 'log_level' and value.lower() not in ('critical', 'error', 'warning', 'notice', 'connect', 'info'):
                raise ValueError('unknown log level.')
            if kind == 'upstream':
                if value.lower() == 'none':
                    if len(args) != 2:
                        raise ValueError('use Upstream none "domain".')
                elif value.lower() not in ('http', 'socks4', 'socks5') or len(args) not in (2, 3):
                    raise ValueError('use http/socks4/socks5 host:port ["domain"].')
                else:
                    target = args[1].rsplit('@', 1)[-1]
                    host, separator, port = target.rpartition(':')
                    if not separator or not host or not port.isdigit() or not 0 <= int(port) <= 65535:
                        raise ValueError('invalid upstream address or port.')
            if kind in ('url', 'reverse_path'):
                from urllib.parse import urlsplit
                url = args[-1]
                parsed = urlsplit(url)
                if parsed.scheme not in ('http', 'https') or not parsed.hostname:
                    raise ValueError('expected an HTTP or HTTPS URL.')
                if kind == 'reverse_path' and not value.startswith('/'):
                    raise ValueError('the reverse proxy path must begin with /.')
            if kind == 'error_file' and (not value.isdigit() or not 400 <= int(value) <= 599 or not args[1].startswith('/')):
                raise ValueError('expected an HTTP error code and an absolute file path.')
        except ValueError as exc:
            # Never include argument values: BasicAuth/Upstream may hold secrets.
            message = str(exc) if kind not in ('ip', 'acl') or str(exc) == MASK else 'invalid IP address, network or domain.'
            errors.append(prefix + message)
    for key, occurrences in grouped.items():
        spec = DIRECTIVES.get(key)
        if spec and not spec['repeatable'] and len(occurrences) > 1:
            errors.append(f"{spec['name']}: may occur only once.")
    enabled = lambda key: bool(grouped.get(key) and grouped[key][-1] and grouped[key][-1][0].lower() in ('yes', 'on'))
    if 'port' not in grouped:
        errors.append('Port is required.')
    if enabled('syslog') and 'logfile' in grouped:
        errors.append('Syslog and LogFile cannot be used together.')
    if 'allow' not in grouped and 'deny' not in grouped:
        errors.append('Add an Allow/Deny rule to prevent unintended open access.')
    if 'filter' in grouped and 'filtertype' not in grouped and not enabled('filterextended'):
        warnings.append('Without FilterType, Tinyproxy uses BRE; the domain editor expects ERE.')
    if enabled('filterurls'):
        warnings.append('URL filtering works for HTTP; HTTPS paths are not visible inside a CONNECT tunnel.')
    if 'reversepath' in grouped and not enabled('reverseonly'):
        warnings.append('Reverse proxy is enabled while forward proxy remains available.')
    if 'connectport' not in grouped:
        warnings.append('Without ConnectPort, Tinyproxy allows CONNECT to all ports.')
    if 'basicauth' in grouped:
        warnings.append('Tinyproxy stores proxy passwords in readable form; restrict access to configuration and backups.')
    if 'filter' not in grouped:
        warnings.append('Domain filtering is disabled; Allow/Deny controls network access.')
    return dict(valid=not errors, errors=errors, warnings=warnings)


def filter_type(values):
    """The pattern type, also from FilterExtended, which FilterType replaced in Tinyproxy 1.11.1."""
    if 'filtertype' in values:
        return values['filtertype'][0]
    return 'ere' if values.get('filterextended', ['no'])[0].lower() in ('yes', 'on') else 'bre'


def log_level(content):
    return next((row['args'][0].lower() for row in parse(content) if row['name'].lower() == 'loglevel' and row['args']), 'info')


def option_on(content, name):
    """Whether a switch such as FilterCaseSensitive is on."""
    return any(row['name'].lower() == name.lower() and row['args'] and row['args'][0].lower() in ('yes', 'on') for row in parse(content))


def summary(content):
    rows = parse(content)
    values = {r['name'].lower(): r['args'] for r in rows if r['args']}
    active = values.get('filterdefaultdeny', ['No'])[0].lower() in ('yes', 'on')
    return dict(filterMode=('allowlist' if active else 'blocklist') if 'filter' in values else 'disabled',
                filterType=filter_type(values),
                filterURLs=values.get('filterurls', ['No'])[0].lower() in ('yes', 'on'),
                filterPath=values.get('filter', [''])[0])


def atomic_write(path, content, mode=0o600, *, metadata_from=None):
    path = Path(path)
    metadata = Path(metadata_from) if metadata_from is not None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve named readers only when the caller retains the original mode.
    # Explicit permission changes must not transiently expose new contents via
    # an old ACL mask that is wider than the requested mode.
    acl = access_acl(metadata) if metadata.exists() and stat.S_IMODE(metadata.stat().st_mode) == mode else None
    descriptor, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='') as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(name, mode)
        if metadata.exists() and os.name != 'nt' and os.geteuid() == 0:  # pylint: disable=no-member
            info = metadata.stat()
            os.chown(name, info.st_uid, info.st_gid)  # pylint: disable=no-member
        restore_access_acl(name, acl)
        os.replace(name, path)
        try:
            sync_directory(path.parent)
        except OSError as error:
            raise DurabilityError('The file was replaced, but durable storage could not be confirmed. Verify the host before continuing.') from error
    finally:
        if os.path.exists(name):
            os.unlink(name)


class TinyproxyConfigStore:
    def __init__(self, path, validator=validate, mode=0o600):
        self.path = Path(path)
        self.backup_dir = self.path.parent / '.proxypermit-config-backups'
        self.validate = validator
        self.mode = stat.S_IMODE(self.path.stat().st_mode) if self.path.exists() else mode
        self.pending_path = self.backup_dir / ('pending-' + hashlib.sha256(str(self.path.resolve()).encode()).hexdigest()[:16] + '.json')
        self.draft_path = self.pending_path.with_name(self.pending_path.name.replace('pending-', 'draft-', 1))
        self.rollback_path = self.pending_path.with_suffix('.conf')
        self.activation_lock = Path(str(self.path) + '.activation.lock')

    def finish_activation(self):
        if self.pending_path.exists():
            self.pending_path.unlink()
            sync_directory(self.backup_dir)
        try:
            self.rollback_path.unlink(missing_ok=True)
        except OSError:
            pass  # Without a checkpoint, the reserved copy is unused; the next publication replaces it.

    def restore_pending(self, *, keep_checkpoint=False):
        """Restore the last activated baseline, including saves before activation."""
        if self.pending_path.exists():
            baseline = self.check_restore()
            if baseline.get('existed', True):
                if baseline.get('rollbackReserved') and self.rollback_path.is_file():
                    os.replace(self.rollback_path, self.path)
                    sync_directory(self.path.parent)
                elif self._live_content() != baseline['content']:
                    atomic_write(self.path, baseline['content'], self.mode)
            else:
                self.path.unlink(missing_ok=True)
            if not keep_checkpoint:
                self.finish_activation()

    def read_checkpoint(self):
        try:
            baseline = json.loads(self.pending_path.read_text(encoding='utf-8'))
        except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
            raise PolicyCheckpointError('The proxy policy checkpoint is invalid.') from error
        if (not isinstance(baseline, dict) or not isinstance(baseline.get('content'), str)
                or type(baseline.get('existed', True)) is not bool
                or type(baseline.get('rollbackReserved', False)) is not bool):
            raise PolicyCheckpointError('The proxy policy checkpoint is invalid.')
        return baseline

    def check_restore(self):
        baseline = self.read_checkpoint()
        if not baseline.get('rollbackReserved'):
            return baseline
        digest = baseline.get('rollbackDigest')
        if self.rollback_path.is_symlink() or self.rollback_path.exists() and not self.rollback_path.is_file():
            raise PolicyCheckpointError('The reserved proxy rollback file is invalid.')
        if self.rollback_path.is_file():
            try:
                matches = (hashlib.sha256(self.rollback_path.read_bytes()).hexdigest() == digest if digest is not None
                           else self.rollback_path.read_text(encoding='utf-8-sig') == baseline['content'])
            except UnicodeError as error:
                raise PolicyCheckpointError('The reserved proxy rollback file is invalid.') from error
            if not matches:
                raise PolicyCheckpointError('The reserved proxy rollback file does not match its checkpoint.')
        elif self._live_content() != baseline['content'] or (digest is not None and
                (not self.path.is_file() or hashlib.sha256(self.path.read_bytes()).hexdigest() != digest)):
            raise PolicyCheckpointError('The reserved proxy rollback file is missing.')
        return baseline

    def _live_content(self):
        return self.path.read_text(encoding='utf-8-sig') if self.path.exists() else ''

    def _draft(self):
        try:
            draft = json.loads(self.draft_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        # A publication interrupted after activation can leave its draft
        # behind. A draft identical to the live file holds no unpublished
        # change, so it is not reported and is removed by the next change.
        if draft.get('content') == self._live_content():
            return None
        return draft

    def finish_after_commit(self, *, draft=True):
        """Clean up a filter after the configuration checkpoint committed both files.

        Returns False when a checkpoint or draft remains. That no longer changes
        the outcome: start-up recovery finishes it, and the console asks for
        recovery until then.
        """
        try:
            self.finish_activation()
            if draft:
                self.draft_path.unlink(missing_ok=True)
        except OSError:
            return False
        return True

    def has_draft(self):
        return self._draft() is not None

    def _drop_published_draft(self):
        if self.draft_path.exists() and self._draft() is None:
            self.draft_path.unlink(missing_ok=True)

    def read(self):
        draft = self._draft()
        content = draft['content'] if draft else self._live_content()
        return dict(content=content, revision=revision(content), draft=draft is not None,
                    staged=draft is not None or self.pending_path.exists(),
                    **self.validate(content))

    def _check_baseline(self, draft, live):
        if draft and draft['base'] != revision(live):
            raise RevisionConflict('The proxy file changed outside ProxyPermit. Discard the saved draft before continuing.')

    def _publish(self, content, live):
        try:
            if not self.pending_path.exists():
                existed = self.path.exists()
                checkpoint = dict(content=live, existed=existed, rollbackReserved=existed, checkpointVersion=2)
                # Reserve recovery space before replacing active policy.
                if existed:
                    with self.path.open(encoding='utf-8', newline='') as original:
                        saved = original.read()
                    atomic_write(self.rollback_path, saved, self.mode, metadata_from=self.path)
                    checkpoint['rollbackDigest'] = hashlib.sha256(saved.encode('utf-8')).hexdigest()
                else:
                    self.rollback_path.unlink(missing_ok=True)
                atomic_write(self.pending_path, json.dumps(checkpoint))
            atomic_write(self.path, content, self.mode)
        except OSError:
            if self.pending_path.exists():
                self.restore_pending()
            else:
                self.rollback_path.unlink(missing_ok=True)
            raise

    def publish_draft(self):
        draft = self._draft()
        if draft:
            live = self._live_content()
            self._check_baseline(draft, live)
            self.publish_content(draft['content'], live)

    def publish_content(self, content, live):
        """Stage an active replacement under the caller's file lock."""
        checks = self.validate(content)
        if not checks['valid']:
            raise ConfigError('\n'.join(checks['errors']))
        self._publish(content, live)

    def discard_draft(self, expected_revision):
        with file_lock(str(self.path) + '.lock'):
            draft = self._draft()
            if draft is None or revision(draft['content']) != expected_revision:
                raise RevisionConflict('Configuration has changed. Reload and compare your changes.')
            self.draft_path.unlink(missing_ok=True)

    def save(self, content, expected_revision, activate=None):
        checks = self.validate(content)
        if not checks['valid']:
            raise ConfigError('\n'.join(checks['errors']))
        with file_lock(str(self.path) + '.lock'):
            before = self.read()
            if not expected_revision or before['revision'] != expected_revision:
                raise RevisionConflict('Configuration has changed. Reload and compare your changes.')
            self.backup_dir.mkdir(exist_ok=True, mode=0o700)
            live = self._live_content()
            self._drop_published_draft()
            self._check_baseline(self._draft(), live)
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            backup = self.backup_dir / (stamp + '.conf')
            atomic_write(backup, live)
            if activate is None:
                atomic_write(self.draft_path, json.dumps(dict(content=content, base=revision(live))))
            else:
                self._publish(content, live)
                disk_full = False
                try:
                    ok, _ = activate()
                except OSError as error:
                    disk_full = error.errno == errno.ENOSPC
                    ok = False
                except Exception:
                    ok = False
                if not ok:
                    self.restore_pending(keep_checkpoint=True)
                    try:
                        recovered, _ = activate()
                    except Exception:
                        recovered = False
                    if recovered is not False:
                        self.finish_activation()
                    if recovered is None:
                        if disk_full:
                            raise ConfigError('Disk space ran out during publication. The previous policy was restored and Tinyproxy was not restarted.')
                        recovery = 'The proxy service was left untouched.'
                    else:
                        recovery = 'The service is running again.' if recovered else 'Check the service on the server.'
                    raise ConfigError('Activation failed. The previous configuration was restored. ' + recovery)
                try:
                    self.finish_activation()
                except OSError as error:
                    # Removing the checkpoint commits the publication. Without
                    # it, start-up recovery would restore the previous policy.
                    raise PolicyCompletionError(PolicyCompletionError.MESSAGE) from error
                try:
                    self.draft_path.unlink(missing_ok=True)
                except OSError:
                    pass  # A draft identical to the live file is ignored and removed later.
            return dict(revision=revision(content), backup=backup.name, activated=activate is not None,
                        warnings=checks['warnings'])
