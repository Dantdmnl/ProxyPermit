"""Download everything that was configured on this node, and restore it after a review."""
import hashlib
import json
import os
import secrets
import socket

from flask import Blueprint, Response, jsonify, request, session

from .. import __version__
from ..core import backup, branding, console_settings, notifications, rule_state
from ..core.access_safety import ensure_access
from ..core.accounts import admin_count, is_company, is_shared, load_accounts
from ..core.files import file_lock
from ..core.filter_history import MAX_LINES, differences
from ..core.filter_lists import file_lines, generated_part, join, own_part
from ..core.filter_sources import ListError
from ..core.ha_policy import POLICY, merge_policy, portable_config
from ..core.tinyproxy import ConfigError, PolicyCompletionError, atomic_write, config_lines, summary
from . import proxy
from .filter_lists import MODE_CHANGE, mode_conflict
from .filter_lists import obstacle as lists_obstacle

STALE = 'Something changed on this node since the review. Review the backup again.'


def register_backup(app, requires_auth, manager, audit, *, accounts_path, branding_path, settings_path, alerts_path, lists, describe):
    routes = Blueprint('backup', __name__)

    @routes.before_request
    def limits():
        request.max_content_length = 2 * backup.MAX_FILE
        token, supplied = session.get('settings_csrf', ''), request.headers.get('X-CSRF-Token', '')
        if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
            return jsonify(error='The form expired. Reload the page and try again.'), 403
        # The account that restores is always kept, so there has to be one.
        if not accounts_path() or session.get('user') not in load_accounts(accounts_path()):
            return jsonify(error='Backup requires local user accounts.'), 409
        return None

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.errorhandler(backup.BackupError)
    def unusable(error):
        return jsonify(error=str(error), passphrase=isinstance(error, backup.PassphraseRequired)), 400

    @routes.errorhandler(ListError)
    def damaged_lists(error):
        return jsonify(error=str(error)), 409

    def body(*texts):
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or any(not isinstance(data.get(key, ''), str) for key in ('passphrase', *texts)):
            raise backup.BackupError('Invalid input.')
        return data

    def saved_settings():
        try:
            return console_settings.read(settings_path())
        except ValueError:
            app.logger.warning('The saved console settings could not be read; using the settings of the server.')
            return {}

    def live():
        config = proxy.config_store().path.read_text(encoding='utf-8-sig')
        return config, manager.current_content(), branding.read(branding_path()), load_accounts(accounts_path()), saved_settings(), \
            notifications.read(alerts_path()), lists().settings(), {name: read() for name, (read, _) in app.extensions['connections'].items()}

    def build(secret, chosen, passphrase=None, key=None):
        """The document and the text of the file."""
        with file_lock(str(manager.whitelist_path) + '.lock'):
            config, rules, style, accounts, saved, alerts, subscribed, connected = live()
            rules = own_part(rules)
        document = backup.create(config=config, rules=rules, lists=subscribed, alerts=alerts, connections=connected, settings={**os.environ, **saved}, style=style,
                                 node=socket.gethostname(), version=__version__, secret=secret, parts=chosen,
                                 accounts={name: backup.account(name, value) for name, value in accounts.items()
                                           if not is_company(value) and not is_shared(value)} if 'accounts' in chosen else {})
        # Prove that the file can be read back before anyone relies on it.
        text = backup.seal(document, passphrase, key=key)
        backup.unseal(text, passphrase, key=key)
        return document, text

    app.extensions['build_backup'] = lambda key: build(True, backup.PARTS, key=key)

    @routes.post('/api/settings/backup')
    @requires_auth
    def create():
        data = body()
        secret, chosen = data.get('encrypted'), data.get('parts')
        if (not isinstance(secret, bool) or not isinstance(chosen, list) or not chosen
                or any(part not in backup.PARTS for part in chosen)):
            raise backup.BackupError('Choose what goes in the backup first.')
        if backup.SECRET_PARTS & set(chosen) and not secret:
            raise backup.BackupError('Accounts, notifications and connections can only be saved in an encrypted backup.')
        if secret:
            if len(data.get('passphrase', '')) < backup.MIN_PASSPHRASE:
                raise backup.BackupError('Use a passphrase of at least 12 characters.')
            error = app.extensions['reauthenticate_admin_change'](data)
            if error is not None:
                return error
        try:
            document, text = build(secret, chosen, data['passphrase'] if secret else None)
        except (ListError, backup.BackupError):
            raise
        except (OSError, TimeoutError, UnicodeError, ConfigError):
            app.logger.exception('The backup could not be made.')
            return jsonify(error='The backup could not be made. Review the system log.'), 500
        except ValueError:
            app.logger.exception('The backup could not be made.')
            return jsonify(error='This node has content that a backup cannot hold. Review the system log.'), 409
        audit('backup_created', encrypted=secret, parts=' '.join(part for part in backup.PARTS if part in chosen))
        missing = set(backup.PARTS) - set(chosen)
        suffix = '' if not missing else '-without-accounts' if missing == backup.SECRET_PARTS else '-partial'
        return Response(text, mimetype='application/json', headers={
            'Content-Disposition': f'attachment; filename="{backup.file_name(document)}{suffix}.json"'})

    def masked(result):
        """Proxy passwords stay hidden in the comparison."""
        def line(text):
            match = backup.SECRET_DIRECTIVE.match(text)
            return dict(kind='rule', text=text.split()[0] + ' ********' if match else text, description='')
        return dict({side: [line(text) for text in result[side][:MAX_LINES]] for side in ('removed', 'added')},
                    reordered=result['reordered'], removedCount=len(result['removed']), addedCount=len(result['added']))

    def differs(result):
        return bool(result['removed'] or result['added'] or result['reordered'])

    def plan_proxy(config, restored, omitted, blocked):
        """The change of the shared proxy settings, and the configuration after it."""
        names = POLICY - omitted
        shared = '\n'.join(line for line in config_lines(restored) if line.strip() and not line.lstrip().startswith('#'))
        merged = config
        if not blocked and any(not portable_config(config, {name}) for name in omitted):
            blocked = 'This backup was made without the proxy passwords. Add them on this node first, or use a complete backup.'
        if not blocked:
            try:
                merged = merge_policy(config, shared, names)
                ensure_access(merged)
            except ConfigError as error:
                merged, blocked = config, str(error)
        change = differences(portable_config(config, names), shared)
        return dict(changed=differs(change), blocked=blocked, change=masked(change), omitted=sorted(omitted)), merged

    def plan(document, state):
        """What restoring each part would do now, and why a part cannot be restored."""
        config, rules, style, accounts, saved, alerts, subscribed, connected = state
        parts, omitted = document['parts'], set(document['omitted'])
        obstacle = proxy.policy_obstacle() or (proxy.PENDING_CHANGES if proxy.has_pending_changes(manager.whitelist_path) else None)
        result, merged, merged_accounts, own = {}, config, None, {}
        if 'proxy' in parts:
            result['proxy'], merged = plan_proxy(config, parts['proxy'], omitted, obstacle)

        now = summary(config)
        if 'rules' in parts:
            # The same rule permits on an allowlist and blocks on a blocklist.
            meaning = (now['filterType'].lower(), now['filterMode']) == (document['filterType'], document['filterMode'])
            change = differences(own_part(rules), parts['rules'])
            blocked = obstacle or (None if now['filterMode'] != 'disabled' else 'Configure Filter in the proxy settings first.')
            if not blocked and not meaning and 'proxy' not in parts:
                blocked = 'These rules were made for another filter mode. Set the same mode under Proxy configuration first.'
            if not blocked and not meaning and generated_part(rules):
                blocked = MODE_CHANGE
            if not blocked:
                checks = proxy.validate_filter(parts['rules'], document['filterType'])
                blocked = None if checks['valid'] else checks['errors'][0]
            result['rules'] = dict(changed=differs(change), blocked=blocked, change=describe(change), needsProxy=not meaning,
                                   total=sum(not rule_state.split(line)[1].startswith('#') for line in file_lines(parts['rules']) if line.strip()))
        if 'lists' in parts:
            before, after = ({source['id']: source for source in value['sources']} for value in (subscribed, parts['lists']))
            result['lists'] = dict(changed=parts['lists'] != subscribed, blocked=lists_obstacle(), exclusions=len(parts['lists']['exclusions']),
                                   added=[after[key]['name'] for key in after if key not in before], removed=[before[key]['name'] for key in before if key not in after],
                                   edited=[after[key]['name'] for key in after if key in before and after[key] != before[key]])
        if 'settings' in parts:
            own, lines = backup.setting_changes({**os.environ, **saved}, parts['settings'])
            result['settings'] = dict(changed=bool(own), manual=not own, own=[f'{key}={value}' for key, value in own.items()], lines=lines)
        if 'branding' in parts:
            result['branding'] = dict(changed=parts['branding'] != style, name=parts['branding']['name'], logo=bool(parts['branding']['logo']))
        if 'notifications' in parts:
            result['notifications'] = dict(changed=parts['notifications'] != alerts,
                                           channels=[channel for channel in notifications.CHANNELS if parts['notifications'][channel]])
        if 'connections' in parts:
            # What the backup does not have stays as it is on this node.
            different = [name for name, value in parts['connections'].items() if value != connected[name]]
            own_account = is_company(accounts[session['user']])
            result['connections'] = dict(changed=bool(different), items=different,
                                         blocked='Use a local administrator account to restore connections.' if own_account else None)
        if 'accounts' in parts:
            merged_accounts = backup.merge_accounts(accounts, parts['accounts'], session['user'])
            listed = backup.account_changes(accounts, merged_accounts)
            # Whoever restores can come from the directory, and is then not a way in when that does not answer.
            blocked = None if admin_count(merged_accounts) else 'Keep at least one system administrator.'
            result['accounts'] = dict(listed, changed=any(listed.values()), blocked=blocked, kept=session['user'])
        targets = dict(proxy=merged, rules=parts.get('rules'), branding=parts.get('branding'), accounts=merged_accounts,
                       settings={**saved, **own})
        return result, targets

    def fingerprint(document, state):
        return hashlib.sha256(json.dumps([document, *state], sort_keys=True).encode('utf-8')).hexdigest()

    @routes.post('/api/settings/backup/inspect')
    @requires_auth
    def inspect():
        data = body('content')
        document = backup.unseal(data.get('content', ''), data.get('passphrase') or None)
        try:
            state = live()
            parts = plan(document, state)[0]
        except (OSError, TimeoutError, UnicodeError, ConfigError):
            app.logger.exception('The backup could not be compared with this node.')
            return jsonify(error='The backup could not be compared with this node. Review the system log.'), 500
        return jsonify(review=fingerprint(document, state), parts=parts,
                       **{key: document[key] for key in ('version', 'node', 'created')})

    @routes.post('/api/settings/backup/restore')
    @requires_auth
    def restore():
        data = body('content', 'review', 'password', 'otp')
        wanted = data.get('parts')
        if (data.get('confirmed') is not True or not isinstance(wanted, list) or not wanted
                or any(part not in backup.PARTS for part in wanted)):
            raise backup.BackupError('Choose what to restore first.')
        document = backup.unseal(data.get('content', ''), data.get('passphrase') or None)
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        undo, version = [], None
        try:
            with file_lock(str(manager.whitelist_path) + '.lock'), file_lock(str(accounts_path()) + '.lock'), \
                    file_lock(str(branding_path()) + '.lock'), file_lock(str(settings_path()) + '.lock'), \
                    file_lock(str(alerts_path()) + '.lock'), lists().lock():
                state = live()
                if not secrets.compare_digest(data.get('review', ''), fingerprint(document, state)):
                    return jsonify(error=STALE), 409
                parts, targets = plan(document, state)
                reason = next((parts[part].get('blocked') for part in wanted if parts.get(part, {}).get('blocked')), None)
                if reason or any(part not in parts for part in wanted):
                    return jsonify(error=reason or STALE), 409
                if 'rules' in wanted and parts['rules']['needsProxy'] and 'proxy' not in wanted:
                    return jsonify(error='These rules were made for another filter mode. Restore the proxy settings as well.'), 409
                if 'settings' in wanted and parts['settings']['manual']:
                    raise backup.BackupError('Choose what to restore first.')
                config, rules, style, accounts, saved, alerts, subscribed, _ = state
                try:
                    if 'settings' in wanted and parts['settings']['changed']:
                        undo.append(lambda: console_settings.write(settings_path(), saved))
                        console_settings.write(settings_path(), targets['settings'])
                    if 'branding' in wanted and parts['branding']['changed']:
                        undo.append(lambda: branding.write(branding_path(), style))
                        branding.write(branding_path(), targets['branding'])
                    if 'notifications' in wanted and parts['notifications']['changed']:
                        undo.append(lambda: notifications.write(alerts_path(), alerts))
                        notifications.write(alerts_path(), document['parts']['notifications'])
                    if 'lists' in wanted and parts['lists']['changed']:
                        undo.append(lambda: lists().write(subscribed))
                        lists().write(document['parts']['lists'])
                    if 'accounts' in wanted and parts['accounts']['changed']:
                        undo.append(lambda: atomic_write(accounts_path(), json.dumps(accounts, indent=2)))
                        atomic_write(accounts_path(), json.dumps(targets['accounts'], indent=2))
                    updated = targets['proxy'] if 'proxy' in wanted else config
                    conflict = mode_conflict(manager, config, updated)
                    if conflict:
                        raise ConfigError(conflict)
                    replaced = join(targets['rules'], generated_part(rules)) if 'rules' in wanted else rules
                    if (updated, replaced) != (config, rules):
                        tools = app.extensions['ha_policy_tools']
                        filters, _ = tools['filter_store'](updated)
                        tools['activate'](proxy.config_store(), filters, config, rules, updated, replaced, event='backup_policy_activated')
                except PolicyCompletionError:
                    raise  # The new policy is active; undoing the other parts would make it worse.
                except Exception:
                    for step in reversed(undo):
                        try:
                            step()
                        except OSError:  # One part that cannot return must not keep the others from returning.
                            app.logger.exception('A part of the previous state could not be put back.')
                    raise
                if (updated, replaced) != (config, rules):
                    version = manager.record_publication(rules)
                    proxy.record_published_policy(manager.whitelist_path, app.logger)
                if 'lists' in wanted:
                    lists().tidy()
        except PolicyCompletionError as failure:
            return jsonify(error=str(failure)), 500
        except ConfigError as failure:
            return jsonify(error=str(failure)), 409
        except (OSError, TimeoutError):
            app.logger.exception('The backup could not be restored.')
            return jsonify(error='The backup could not be restored. The previous state was kept. Review the system log.'), 500
        failed = []
        for name in parts['connections']['items'] if 'connections' in wanted else ():
            try:
                app.extensions['connections'][name][1](document['parts']['connections'][name])
            except (OSError, ValueError, TimeoutError):
                app.logger.exception('The connection %s could not be restored.', name)
                failed.append(name)
        audit('backup_restored', parts=' '.join(wanted), origin=document['node'], made=document['created'],
              **({'filter_version': version} if version else {}))
        if 'lists' in wanted:
            # A restored list keeps the version this node already accepted; a new one waits for a review.
            app.extensions['apply_filter_lists']()
        if failed:
            return jsonify(error='The backup was restored, except for some connections. Review them in the settings and in the system log.'), 500
        return jsonify(success=True, parts=wanted)

    app.register_blueprint(routes)
