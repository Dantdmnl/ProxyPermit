"""Manage Tinyproxy filter files with validation, backups, and atomic writes."""
import os
import stat
import re
import subprocess
import logging
import time
import ipaddress
from typing import List, Dict, Optional, Tuple, Any
from pathlib import Path
from functools import wraps

from .validators import WhitelistValidator
from .tinyproxy import atomic_write
from .files import DurabilityError, file_lock
from . import filter_lists, rule_expiry, rule_state
from .filter_history import FilterHistory
from .native_filter import broken_patterns, native_pattern, validate_filter


logger = logging.getLogger(__name__)
KEEP = object()  # Leave the end time, hours or state of a rule as it is.


def serialized_change(method):
    @wraps(method)
    def locked(self, *args, **kwargs):
        with file_lock(str(self.whitelist_path) + '.lock'):
            return method(self, *args, **kwargs)
    return locked


# A domain rule as domain_to_regex writes it, or as earlier releases wrote it.
GENERATED_PATTERN = re.compile(
    r'(?:(?P<subdomains>\^\(\.\+\\\.\)\??|\(\^\|\\\.\)|\^\(\[A-Za-z0-9-\]\+\\\.\)\*)|\^)'
    r'(?P<name>(?:[A-Za-z0-9]|\\?-)+(?:\\\.(?:[A-Za-z0-9]|\\?-)+)+)'
    r'(?:\(:\[0-9\]\+\)\?)?\$')


class WhitelistManager:
    """Read and update Tinyproxy filter files."""
    
    def __init__(self, whitelist_path: str, service_name: str = 'tinyproxy'):
        """Set the filter path and the Tinyproxy systemd service name."""
        self.whitelist_path = Path(whitelist_path)
        self.service_name = service_name
        self.validator = WhitelistValidator()
        self.entry_log_path = Path(
            os.getenv('WHITELIST_ENTRY_LOG_PATH', str(self.whitelist_path.parent / 'whitelist_entry_log.json'))
        )
        
        # Earlier versions of the filter file
        self.backup_dir = self.whitelist_path.parent / '.backups'
        self.history = FilterHistory(self.backup_dir)
        self.last_version: Optional[str] = None
        # Create the backup directory with restricted permissions on Unix.
        import sys
        if sys.platform == 'win32':
            self.backup_dir.mkdir(exist_ok=True)
        else:
            self.backup_dir.mkdir(exist_ok=True, mode=0o750)
        
        logger.debug(f"WhitelistManager initialized: {self.whitelist_path}")
    
    def record_version(self, before: str, after: str) -> Optional[Dict[str, Any]]:
        """Keep the rules from before a change; the caller holds the filter lock.

        Only the administrator's own rules have a history here. Subscribed lists keep
        their earlier versions themselves, so a refresh does not push these out.
        """
        before, after = filter_lists.own_part(before), filter_lists.own_part(after)
        mode = stat.S_IMODE(self.whitelist_path.stat().st_mode) if self.whitelist_path.exists() else 0o640
        version = self.history.record(before, after, mode)
        self.last_version = version['id'] if version else None
        return version

    def prune_versions(self) -> None:
        try:
            self.history.prune()
        except OSError as error:
            logger.warning('Could not remove expired filter versions: %s', error)

    def record_publication(self, before: str) -> Optional[str]:
        """Keep the version that a published draft replaced; the publication itself already succeeded."""
        self.last_version = None
        try:
            self.record_version(before, self.current_content())
        except (OSError, UnicodeError) as error:
            logger.warning('Could not keep the previous filter version: %s', error)
        self.prune_versions()
        return self.last_version

    def current_content(self) -> str:
        """The live filter file, exactly as stored."""
        if not self.whitelist_path.exists():
            return ''
        with self.whitelist_path.open(encoding='utf-8', newline='') as handle:
            return handle.read()

    def own_content(self) -> str:
        """The administrator's own rules, without those of subscribed lists."""
        return filter_lists.own_part(self.current_content())

    @serialized_change
    def write_content(self, content: str) -> Tuple[bool, Optional[str]]:
        """Replace the own rules atomically and keep the previous version; subscribed lists stay as they are."""
        exists = self.whitelist_path.exists()
        try:
            current = self.current_content()
            content = filter_lists.join(content, filter_lists.generated_part(current))
            version = self.record_version(current, content) if exists else None
        except (OSError, UnicodeError) as error:
            logger.error('Could not keep the previous filter version: %s', error)
            return False, 'Could not keep the previous version. Check free disk space and file permissions.'
        try:
            mode = stat.S_IMODE(self.whitelist_path.stat().st_mode) if exists else 0o644
            atomic_write(self.whitelist_path, content, mode)
        except OSError as error:
            # Never acknowledge activation after a failed or uncertain write.
            # A durability error can leave the replacement visible; the previous
            # version then remains available for explicit operator recovery.
            logger.error('Could not write filter file: %s', error)
            if version and not isinstance(error, DurabilityError):
                self.history.discard(version)
                self.last_version = None
            return False, 'Could not write the filter file.'
        self.prune_versions()
        return True, None

    @serialized_change
    def restore_version(self, identifier: str) -> Tuple[bool, Optional[str]]:
        """Return to the rules from before one stored change."""
        version = next((item for item in self.history.versions() if item['id'] == identifier), None)
        if version is None:
            return False, 'This version is no longer available.'
        try:
            content = self.history.content(version)
        except (OSError, UnicodeError):
            return False, 'This version could not be read.'
        checks = validate_filter(content, 'ere')
        if not checks['valid']:
            return False, checks['errors'][0]
        return self.write_content(rule_state.settle(content, time.time())[0])

    def read_whitelist(self) -> List[Dict[str, Any]]:
        """Read and parse the filter file."""
        entries = []
        
        if not self.whitelist_path.exists():
            logger.warning(f'Filter file not found: {self.whitelist_path}')
            return entries
        
        try:
            with open(self.whitelist_path, 'r', encoding='utf-8-sig') as f:
                lines = filter_lists.own_part(f.read()).split('\n')
            
            # Log counts without recording user data.
            logger.info(f'Read {len(lines)} lines from the filter file')
            
            for idx, line in enumerate(lines):
                line = line.rstrip('\n\r')

                # Hide blank lines in the interface.
                if not line.strip():
                    continue

                state, pattern_line = rule_state.split(line)
                # Standalone comment entry (organisatorische comment)
                if pattern_line.startswith('#'):
                    comment_text = line.strip()[1:].strip()
                    entries.append({
                        'id': len(entries),
                        'type': 'comment',
                        'content': comment_text,
                        'display': f"# {comment_text}",
                        'description': None,
                        'domain_hint': None,
                        'original': line
                    })
                    continue

                # Look for an inline description after a domain or pattern.
                description = None
                # Split on inline description marker: space+#, tab+#, or double-space+#
                parts = re.split(r'\s+#', pattern_line, maxsplit=1)
                if len(parts) == 2:
                    pattern_line, description = parts[0].strip(), parts[1].strip()
                # Determine type: regex or domain
                is_valid, _, entry_type = self.validator.validate_whitelist_entry(pattern_line)
                if not is_valid or entry_type not in ('regex', 'domain'):
                    entry_type = 'regex'  # fallback
                # For UI: always extract the domain or IP for the edit field
                domain_for_edit = None
                if entry_type == 'domain':
                    domain_for_edit = pattern_line
                elif entry_type == 'regex':
                    # None unless the pattern means exactly this domain or IP address.
                    domain_for_edit = self.domain_from_pattern(pattern_line)
                # An earlier release, or a person who edits the file, can leave a rule of which Tinyproxy uses only the beginning.
                try:
                    used = native_pattern(pattern_line)
                except ValueError:
                    used = pattern_line
                hours, plain = rule_state.hours(rule_expiry.split(description)[1])
                entries.append({
                    'id': len(entries),
                    'type': entry_type,
                    # Without hours nothing brings a waiting rule back.
                    'state': rule_state.OFF if state == rule_state.WAITING and hours is None else state,
                    'hours': hours,
                    'content': pattern_line,
                    'display': pattern_line,
                    'description': plain,
                    'expires': rule_expiry.split(description)[0],
                    'domain_hint': domain_for_edit,
                    'matches_everything': entry_type == 'regex' and self.validator.matches_everything(used),
                    'used_part': used if used != pattern_line else None,
                    'original': line
                })
            
            return entries
            
        except Exception as e:
            logger.error(f'Could not read filter file: {e}')
            raise
    
    def domain_from_pattern(self, pattern: str) -> Optional[str]:
        """Return the domain or IPv4 address that a pattern stands for, or None.

        Only patterns with the same meaning as a domain rule have a name: the
        generated form and the forms of earlier releases. Any other expression
        must stay visible as it is, because a name such as example.net for
        ^mirror[0-9]+\\.example\\.net$ hides what the rule matches, and
        converting that name back would change the policy.
        """
        match = GENERATED_PATTERN.fullmatch(pattern.strip())
        if match is None:
            return None
        name = match['name'].replace('\\', '')
        try:
            ipaddress.IPv4Address(name)
            return None if match['subdomains'] else name
        except ValueError:
            pass
        if re.fullmatch(r'[0-9.]+', name):
            return None
        if match['subdomains']:
            name = '*.' + name
        return name if self.validator.validate_domain(name)[0] else None

    def regex_to_export_entry(self, pattern: str) -> str:
        """Render a domain rule by name and leave every other pattern unchanged."""
        pattern = pattern.strip()
        name = self.domain_from_pattern(pattern)
        if name is None or re.fullmatch(r'[0-9.]+', name):
            return pattern
        return name

    def render_export_content(self, prefer_readable: bool = False) -> str:
        """Export readable domain rules or the raw filter file."""
        if not self.whitelist_path.exists():
            return ''

        export_lines = []
        with open(self.whitelist_path, 'r', encoding='utf-8') as handle:
            for raw_line in filter_lists.file_lines(filter_lists.own_part(handle.read())):
                line = raw_line.rstrip('\n\r')
                stripped = line.strip()

                if not stripped:
                    export_lines.append('')
                    continue

                state, pattern = rule_state.split(stripped)
                if pattern.startswith('#'):
                    export_lines.append(stripped)
                    continue

                description = None
                parts = re.split(r'\s+#', pattern, maxsplit=1)
                if len(parts) == 2:
                    pattern, description = parts[0].strip(), parts[1].strip()

                if prefer_readable:
                    export_entry = self.regex_to_export_entry(pattern)
                else:
                    # Return the raw stored pattern (preserve original regex)
                    export_entry = pattern

                export_lines.append(rule_state.mark(state, f'{export_entry} # {description}' if description else export_entry))

        return '\n'.join(export_lines) + '\n'
    
    @serialized_change
    def write_whitelist(self, entries: List[str]) -> Tuple[bool, Optional[str]]:
        """Validate filter rules, keep the previous version and write them atomically."""
        # A rule that is already in the file stays as it is. Otherwise one rule that
        # an administrator wrote by hand would block every other change, even its removal.
        existing = {entry['original'].strip() for entry in self.read_whitelist()}
        validated_entries, expressions = [], {}
        for idx, entry in enumerate(entries):
            if '\n' not in entry and entry.strip() in existing:
                validated_entries.append(entry)
                continue
            # Sanitize input
            entry = self.validator.sanitize_input(entry)
            if '\n' in entry.strip():
                return False, 'A rule and its description must be on one line.'

            if entry.strip() in existing:
                validated_entries.append(entry)
                continue
            if rule_state.too_long(entry.strip()):
                return False, 'A rule and its description can be at most 510 bytes long together.'

            # Validate the sanitized rule; its description is free text and not part of the pattern.
            rule = rule_state.split(entry)[1]
            rule = rule if rule.startswith('#') else re.split(r'\s+#', rule, maxsplit=1)[0]
            is_valid, error, entry_type = self.validator.validate_whitelist_entry(rule)
            if not is_valid:
                return False, f'Invalid rule on line {idx + 1}: {error}'
            if entry_type == 'regex':
                expressions.setdefault(rule.strip(), idx)
            validated_entries.append(entry)

        broken = self.broken_expressions(list(expressions))
        if broken:
            return False, f'Invalid rule on line {min(expressions[pattern] for pattern in broken) + 1}: Tinyproxy cannot read this regular expression.'
        success, error = self.write_content(''.join(entry + '\n' for entry in validated_entries))
        if success:
            logger.info('Wrote %d rules to the filter file', len(validated_entries))
        return success, error

    def broken_expressions(self, patterns: List[str]) -> set:
        """The expressions with which Tinyproxy does not start, although Python can read them."""
        try:
            return broken_patterns([pattern for pattern in patterns if self.domain_from_pattern(pattern) is None])
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            logger.warning('The regular expressions could not be compared with Tinyproxy: %s', type(error).__name__)
            return set()

    def _description(self, text: Optional[str]) -> Optional[str]:
        text = self.validator.sanitize_input(text or '').strip()
        return (text[1:].strip() if text.startswith('#') else text) or None

    def rule_pattern(self, text: str) -> Tuple[str, Optional[str]]:
        """The pattern for a domain or regular expression, and why it cannot be a rule."""
        entry = self.validator.sanitize_input(text).strip()
        is_valid, error, entry_type = self.validator.validate_whitelist_entry(entry)
        if is_valid and entry_type == 'domain':
            entry = self.validator.normalize_domain_input(entry) or entry
            is_valid, error = self.validator.validate_domain(entry)
            if is_valid:
                entry = self.validator.domain_to_regex(entry)
                is_valid, error = self.validator.validate_regex_pattern(entry)
        if is_valid and entry_type not in ('domain', 'regex'):
            is_valid, error = False, 'Content cannot be empty.'
        return entry, None if is_valid else error or 'This is not a usable rule.'

    @staticmethod
    def _line(pattern: str, description: Optional[str], expires: Optional[int] = None, hours: Optional[Dict[str, Any]] = None,
              state: str = rule_state.ON) -> str:
        """The line of a rule, active or not as its state and hours ask for."""
        text = rule_expiry.join(rule_state.join(description, hours), expires)
        line = pattern + (f'  # {text}' if text else '')
        return rule_state.mark(rule_state.OFF, line) if state == rule_state.OFF else rule_state.wanted(line, time.time())

    @serialized_change
    def switch_entries(self, entry_ids: List[int], active: bool) -> Tuple[bool, Optional[str]]:
        """Switch rules off or on without losing them. A rule with hours waits when it is not its time."""
        entries = self.read_whitelist()
        chosen = set(entry_ids)
        if not chosen or not all(0 <= entry_id < len(entries) and entries[entry_id]['type'] != 'comment' for entry_id in chosen):
            return False, 'Invalid rule ID.'
        lines = [entry['original'] for entry in entries]
        for entry_id in chosen:
            if active != (entries[entry_id]['state'] != rule_state.OFF):
                rule = rule_state.split(lines[entry_id])[1]
                lines[entry_id] = rule_state.wanted(rule, time.time()) if active else rule_state.mark(rule_state.OFF, rule)
        return self.write_whitelist(lines)

    @serialized_change
    def merge_rules(self, wanted: List[Dict[str, Any]], unwanted: List[str]) -> Tuple[Optional[str], List[str]]:
        """Make sure that rules exist or are gone, in one change. Returns an error, or what happened to each rule.

        A description, end time, hours or state that is not given stays as it is. Rules with the same meaning count as one,
        whatever notation an earlier release used. The caller passes each rule once.
        """
        meaning = lambda pattern: self.domain_from_pattern(pattern) or pattern
        entries = self.read_whitelist()
        lines, places = [entry['original'] for entry in entries], {}
        for index, entry in enumerate(entries):
            if entry['type'] != 'comment':
                places.setdefault(meaning(entry['content']), []).append(index)
        gone, results = set(), []
        for pattern in unwanted:
            found = places.pop(meaning(pattern), [])
            gone.update(found)
            results.append('removed' if found else 'absent')
        for item in wanted:
            pattern = item['pattern']
            found = places.get(meaning(pattern))
            old = entries[found[0]] if found else {}
            description = self._description(item['description']) if 'description' in item else old.get('description')
            end = item['expires'] if 'expires' in item else old.get('expires')
            end = end and -(-int(end) // 60) * 60  # Whole minutes, as in the file.
            hours = item['hours'] if 'hours' in item else old.get('hours')
            state = (rule_state.ON if item['enabled'] else rule_state.OFF) if 'enabled' in item else old.get('state', rule_state.ON)
            # Another copy of this rule may not go on doing what this request ends.
            asked = {key: value for key, value in (('expires', end), ('hours', hours)) if key in item}
            copies = [entries[index] for index in found or [] if any(entries[index][key] != value for key, value in asked.items())
                      or 'enabled' in item and (entries[index]['state'] == rule_state.OFF) == item['enabled']]
            if old and not copies and (description, end, hours, state == rule_state.OFF) == (old['description'], old['expires'], old['hours'], old['state'] == rule_state.OFF):
                results.append('unchanged')
                continue
            line = self._line(old.get('content', pattern), description, end, hours, state)
            if old:
                lines[found[0]] = line
                gone.update(found[1:])
            else:
                lines.append(line)
            results.append('changed' if old else 'added')
        if gone or lines != [entry['original'] for entry in entries]:
            success, error = self.write_whitelist([line for index, line in enumerate(lines) if index not in gone])
            if not success:
                return error, []
        return None, results

    @serialized_change
    def add_entry(self, domain_or_pattern: str, is_comment: bool = False, description: Optional[str] = None,
                  expires: Optional[int] = None, hours: Optional[Dict[str, Any]] = None) -> Tuple[bool, Optional[str]]:
        """Add a domain, regular expression, or comment to the filter file."""
        entry = self.validator.sanitize_input(domain_or_pattern).strip()
        description = self._description(description)
        if is_comment:
            entry = f"# {entry}"
            is_valid, error, _ = self.validator.validate_whitelist_entry(entry)
        else:
            entry, *note = re.split(r'\s+#', entry, maxsplit=1)  # As in the file: rule, space, # and description.
            description = description or (self._description(note[0]) if note else None)
            entry, error = self.rule_pattern(entry)
            is_valid = error is None

        if not is_valid:
            return False, error
        
        # Lees huidige entries
        current_entries = self.read_whitelist()
        
        # Check non-comment rules for duplicates.
        if not is_comment:
            meaning = self.domain_from_pattern(entry) or entry
            for existing in current_entries:
                # An earlier release wrote the same rule in another notation.
                if existing['type'] in ['regex', 'domain'] and meaning in (existing['content'], existing['domain_hint']):
                    return False, ('This rule is already in the filter list, but it is switched off.' if existing['state'] == rule_state.OFF
                                   else 'This rule is already in the filter list.')
            entry = self._line(entry, description, expires, hours)
        
        # Add the rule.
        new_entries = [e['original'] for e in current_entries]
        new_entries.append(entry)

        return self.write_whitelist(new_entries)
    
    @serialized_change
    def delete_entry(self, entry_id: int) -> Tuple[bool, Optional[str]]:
        """Remove a rule by its line ID."""
        return self.delete_entries([entry_id])

    @serialized_change
    def delete_entries(self, entry_ids: List[int]) -> Tuple[bool, Optional[str]]:
        """Remove rules by their line IDs in one change."""
        current_entries = self.read_whitelist()
        chosen = set(entry_ids)
        if not chosen or not all(0 <= entry_id < len(current_entries) for entry_id in chosen):
            return False, 'Invalid rule ID.'
        return self.write_whitelist([entry['original'] for index, entry in enumerate(current_entries) if index not in chosen])
    
    @serialized_change
    def update_entry(self, entry_id: int, new_content: str, description: Optional[str] = None, is_comment: bool = False, domain_field: Optional[str] = None,
                     expires: Any = KEEP, hours: Any = KEEP) -> Tuple[bool, Optional[str]]:
        """Validate and update an existing filter rule."""
        # Sanitize input
        new_content = self.validator.sanitize_input(new_content).strip()
        if description:
            description = self.validator.sanitize_input(description).strip()
            if description.startswith('#'):
                description = description[1:].strip()
        if domain_field:
            domain_field = self.validator.sanitize_input(domain_field).strip()

        # Read the current rule for comparison.
        current_entries = self.read_whitelist()
        if entry_id < 0 or entry_id >= len(current_entries):
            return False, 'Invalid rule ID.'
        old = current_entries[entry_id]
        expires = old.get('expires') if expires is KEEP else expires
        hours = old.get('hours') if hours is KEEP else hours
        state = old.get('state', rule_state.ON)

        # Skip the write when the rule has not changed.
        if (new_content if is_comment else self._line(new_content, description, expires, hours, state)) == old['original'].strip():
            return True, None

        if is_comment:
            comment = new_content.lstrip('#').strip()
            is_valid, error = self.validator.validate_comment(comment)
            if not is_valid:
                return False, error
            new_line = f"# {comment}"
        else:
            # Determine whether the input is a domain or a regular expression.
            is_valid, error, entry_type = self.validator.validate_whitelist_entry(new_content)
            if not is_valid:
                return False, error
            if entry_type == 'domain':
                normalized = self.validator.normalize_domain_input(new_content)
                if normalized:
                    new_content = normalized
                is_valid, error = self.validator.validate_domain(new_content)
                if not is_valid:
                    return False, error
                regex = self.validator.domain_to_regex(new_content)
                is_valid, error = self.validator.validate_regex_pattern(regex)
                if not is_valid:
                    return False, error
                # Accept patterns that match the domain in the same way as the UI.
                if domain_field:
                    expected_regex = self.validator.domain_to_regex(domain_field)
                    def regex_to_domain_backend(regex):
                        import re
                        if not regex:
                            return ''
                        # IPv4: ^1\.2\.3\.4$
                        m = re.match(r'^\^([0-9]{1,3}(?:\\.[0-9]{1,3}){3})\$$', regex)
                        if m:
                            return m.group(1).replace('\\.', '.')
                        # IPv6: ^\[....\]$
                        m = re.match(r'^\^\\\[([0-9a-fA-F:]+)\\\]\$$', regex)
                        if m:
                            return m.group(1)
                        # Domain style produced by domainToRegex: '(^|\\.)' + escapedDomain + '(:[0-9]+)?$'
                        if regex.startswith('(^|\\.)') or regex.startswith('(^|.)'):
                            inner = re.sub(r'^\(\^\|\\\.\)', '', regex)
                            suffix = '(:[0-9]+)?$'
                            if inner.endswith(suffix):
                                inner = inner[:-len(suffix)]
                            inner = inner.replace('\\.', '.').replace('.*', '*')
                            return inner
                        # Patterns like '^(.+\.)example\.com(:[0-9]+)?$'
                        if regex.startswith('^(.+\\.)') or regex.startswith('^(.+.)'):
                            inner = re.sub(r'^\^\(\.\+\\\.\)', '', regex)
                            inner = re.sub(r'^\^\(\.\+\.\)', '', inner)
                            suffix = '(:[0-9]+)?$'
                            if inner.endswith(suffix):
                                inner = inner[:-len(suffix)]
                            inner = inner.replace('\\.', '.').replace('.*', '*')
                            return re.sub(r'^\*\.', '', inner)
                        return ''
                    domain_norm = self.validator.normalize_domain_input(domain_field)
                    regex_domain = regex_to_domain_backend(regex)
                    if regex_domain and regex_domain == domain_norm:
                        pass  # Semantisch akkoord
                    else:
                        def norm(s):
                            return s.replace(' ', '').replace('\r', '').replace('\n', '')
                        if norm(regex) != norm(expected_regex):
                            return False, f'Regex does not match the domain: expected {expected_regex}, got {regex}'
                new_line = regex
            elif entry_type == 'regex':
                is_valid, error = self.validator.validate_regex_pattern(new_content)
                if not is_valid:
                    return False, error
                # Accept patterns that match the domain in the same way as the UI.
                if domain_field:
                    expected_regex = self.validator.domain_to_regex(domain_field)
                    def regex_to_domain_backend(regex):
                        import re
                        if not regex:
                            return ''
                        m = re.match(r'^\^([0-9]{1,3}(?:\\.[0-9]{1,3}){3})\$$', regex)
                        if m:
                            return m.group(1).replace('\\.', '.')
                        m = re.match(r'^\^\\\[([0-9a-fA-F:]+)\\\]\$$', regex)
                        if m:
                            return m.group(1)
                        if regex.startswith('(^|\\.)') or regex.startswith('(^|.)'):
                            inner = re.sub(r'^\(\^\|\\\.\)', '', regex)
                            suffix = '(:[0-9]+)?$'
                            if inner.endswith(suffix):
                                inner = inner[:-len(suffix)]
                            inner = inner.replace('\\.', '.').replace('.*', '*')
                            return inner
                        if regex.startswith('^(.+\\.)') or regex.startswith('^(.+.)'):
                            inner = re.sub(r'^\^\(\.\+\\\.\)', '', regex)
                            inner = re.sub(r'^\^\(\.\+\.\)', '', inner)
                            suffix = '(:[0-9]+)?$'
                            if inner.endswith(suffix):
                                inner = inner[:-len(suffix)]
                            inner = inner.replace('\\.', '.').replace('.*', '*')
                            return re.sub(r'^\*\.', '', inner)
                        return ''
                    domain_norm = self.validator.normalize_domain_input(domain_field)
                    regex_domain = regex_to_domain_backend(new_content)
                    if regex_domain and regex_domain == domain_norm:
                        pass  # Semantisch akkoord
                    else:
                        def norm(s):
                            return s.replace(' ', '').replace('\r', '').replace('\n', '')
                        if norm(new_content) != norm(expected_regex):
                            return False, f'Regex does not match the domain: expected {expected_regex}, got {new_content}'
                new_line = new_content
            else:
                return False, 'Invalid rule type.'
            meaning = self.domain_from_pattern(new_line) or new_line
            if meaning not in (old['content'], old['domain_hint']) and any(
                    entry['type'] != 'comment' and meaning in (entry['content'], entry['domain_hint']) for entry in current_entries):
                return False, 'This rule is already in the filter list.'
            new_line = self._line(new_line, description, expires, hours, state)

        # Update entry in whitelist
        new_entries = []
        for idx, e in enumerate(current_entries):
            if idx == entry_id:
                new_entries.append(new_line)
            else:
                new_entries.append(e['original'])
        return self.write_whitelist(new_entries)
    
    @serialized_change
    def reorder_entries(self, entry_ids: List[int]) -> Tuple[bool, Optional[str]]:
        """Reorder filter rules."""
        current_entries = self.read_whitelist()
        
        if any(type(identifier) is not int for identifier in entry_ids):
            return False, 'Rule IDs must be integers.'

        # Require every ID to be valid and unique.
        if len(entry_ids) != len(current_entries):
            return False, 'The number of IDs must match the number of rules.'
        
        if len(set(entry_ids)) != len(entry_ids):
            return False, 'Duplicate rule IDs found.'
        
        for entry_id in entry_ids:
            if entry_id < 0 or entry_id >= len(current_entries):
                return False, f'Invalid rule ID: {entry_id}'
        
        # Herorden entries
        new_entries = [current_entries[entry_id]['original'] for entry_id in entry_ids]
        
        return self.write_whitelist(new_entries)
    
    def restart_tinyproxy(self) -> Tuple[bool, Optional[str]]:
        """Restart the Tinyproxy service."""
        # Mock the Tinyproxy service on Windows.
        import sys
        if sys.platform == 'win32':
            logger.info("[MOCK] Service restart geskipped op Windows")
            return True, "Service restart mocked (Windows)"
        
        try:
            # Restart the service.
            prefix = ['sudo', '-n'] if os.getenv('SERVICE_CONTROL_SUDO', 'false').lower() == 'true' else []
            result = subprocess.run(
                prefix + ['/usr/bin/systemctl', 'restart', self.service_name],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                logger.error(f"Tinyproxy restart gefaald: {result.stderr}")
                return False, f"Service restart gefaald: {result.stderr}"
            
            # Check status
            result = subprocess.run(
                ['systemctl', 'is-active', self.service_name],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.stdout.strip() != 'active':
                logger.error('Tinyproxy is inactive after restart')
                return False, 'The service is inactive after restart.'
            
            logger.info('Tinyproxy restarted successfully')
            return True, None
            
        except subprocess.TimeoutExpired:
            return False, 'The command timed out.'
        except FileNotFoundError:
            return False, 'systemctl or Tinyproxy was not found.'
        except Exception as e:
            logger.error(f'Could not restart Tinyproxy: {e}')
            return False, f'Unexpected error: {str(e)}'
    
    def reload_tinyproxy(self):
        """Reload supported filter policy without silently restarting the service."""
        from .activation import acknowledged_reload
        configuration = os.getenv('TINYPROXY_CONFIG_PATH', '/etc/tinyproxy/tinyproxy.conf')
        return acknowledged_reload(configuration, self.service_name)

    def get_service_status(self) -> Dict[str, Any]:
        """Get the Tinyproxy service status."""
        # Windows mock
        import sys
        if sys.platform == 'win32':
            return {
                'running': True,
                'status': 'mocked (Windows)',
                'uptime': 'N/A',
                'error': None
            }
        
        status = {
            'running': False,
            'status': 'unknown',
            'uptime': None,
            'error': None
        }
        
        try:
            # Check whether the service is active.
            result = subprocess.run(
                ['systemctl', 'is-active', self.service_name],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            status['status'] = result.stdout.strip()
            status['running'] = (status['status'] == 'active')
            
            # Fetch additional details for a running service.
            if status['running']:
                result = subprocess.run(
                    ['systemctl', 'show', self.service_name, '--property=ActiveEnterTimestamp'],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    status['uptime'] = result.stdout.strip()
            
        except Exception as e:
            status['error'] = str(e)
            logger.warning(f'Could not read service status: {e}')
        
        return status
    
    @serialized_change
    def replace_all_entries(self, entries: List[str]) -> Tuple[bool, Optional[str]]:
        """Replace all filter rules."""
        return self.write_whitelist(entries)
    
    @serialized_change
    def append_entries(self, entries: List[str]) -> Tuple[bool, Optional[str]]:
        """Append filter rules."""
        current_entries = [entry['original'] for entry in self.read_whitelist()]
        return self.write_whitelist(current_entries + entries)
