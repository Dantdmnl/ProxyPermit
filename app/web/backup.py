"""Download everything that was configured on this node, and restore it after a review."""
import hashlib
import json
import os
import re
import secrets
import socket

from flask import Blueprint, Response, jsonify, request, session

from .. import __version__
from ..core import backup, branding
from ..core.access_safety import ensure_access
from ..core.accounts import load_accounts
from ..core.files import file_lock
from ..core.filter_history import MAX_LINES, differences
from ..core.ha_policy import POLICY, merge_policy, portable_config
from ..core.tinyproxy import ConfigError, PolicyCompletionError, atomic_write, summary
from . import proxy

STALE = 'Something changed on this node since the review. Review the backup again.'


def register_backup(app, requires_auth, manager, audit, *, accounts_path, branding_path, describe):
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

    def body(*texts):
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or any(not isinstance(data.get(key, ''), str) for key in ('passphrase', *texts)):
            raise backup.BackupError('Invalid input.')
        return data

    def live():
        config = proxy.config_store().path.read_text(encoding='utf-8-sig')
        return config, manager.current_content(), branding.read(branding_path()), load_accounts(accounts_path())

    @routes.post('/api/settings/backup')
    @requires_auth
    def create():
        data = body()
        secret = data.get('complete') is True
        if secret:
            if len(data.get('passphrase', '')) < backup.MIN_PASSPHRASE:
                raise backup.BackupError('Use a passphrase of at least 12 characters.')
            error = app.extensions['reauthenticate_admin_change'](data)
            if error is not None:
                return error
        try:
            with file_lock(str(manager.whitelist_path) + '.lock'):
                config, rules, style, accounts = live()
            document = backup.create(config=config, rules=rules, settings=os.environ, style=style, node=socket.gethostname(),
                                     version=__version__, secret=secret,
                                     accounts={name: backup.account(name, value) for name, value in accounts.items()} if secret else {})
            # Prove that the file can be read back before anyone relies on it.
            text = backup.seal(document, data['passphrase'] if secret else None)
            backup.unseal(text, data['passphrase'] if secret else None)
        except (OSError, TimeoutError, UnicodeError, ConfigError):
            app.logger.exception('The backup could not be made.')
            return jsonify(error='The backup could not be made. Review the system log.'), 500
        except ValueError:
            app.logger.exception('The backup could not be made.')
            return jsonify(error='This node has content that a backup cannot hold. Review the system log.'), 409
        audit('backup_created', encrypted=secret)
        name = re.sub(r'[^A-Za-z0-9-]+', '-', document['node']).strip('-')[:40] or 'node'
        stamp = document['created'][:16].replace(':', '').replace('T', '-')
        return Response(text, mimetype='application/json', headers={
            'Content-Disposition': f'attachment; filename="proxypermit-{name}-{stamp}{"" if secret else "-without-accounts"}.json"'})

    def masked(result):
        """Proxy passwords stay hidden in the comparison."""
        def line(text):
            match = backup.SECRET_DIRECTIVE.match(text)
            return dict(kind='rule', text=text.split()[0] + ' ********' if match else text, description='')
        return dict({side: [line(text) for text in result[side][:MAX_LINES]] for side in ('removed', 'added')},
                    reordered=result['reordered'], removedCount=len(result['removed']), addedCount=len(result['added']))

    def differs(result):
        return bool(result['removed'] or result['added'] or result['reordered'])

    def plan(document, state):
        """What restoring each part would do now, and why a part cannot be restored."""
        config, rules, style, accounts = state
        parts, omitted = document['parts'], set(document['omitted'])
        obstacle = proxy.policy_obstacle() or (proxy.PENDING_CHANGES if proxy.has_pending_changes(manager.whitelist_path) else None)
        result, names = {}, POLICY - omitted
        shared = '\n'.join(line for line in parts['proxy'].splitlines() if line.strip() and not line.lstrip().startswith('#'))
        present = portable_config(config, names)
        merged, blocked = config, obstacle
        if not blocked and any(not portable_config(config, {name}) for name in omitted):
            blocked = 'This backup was made without the proxy passwords. Add them on this node first, or use a complete backup.'
        if not blocked:
            try:
                merged = merge_policy(config, shared, names)
                ensure_access(merged)
            except ConfigError as error:
                merged, blocked = config, str(error)
        change = differences(present, shared)
        result['proxy'] = dict(changed=differs(change), blocked=blocked, change=masked(change), omitted=sorted(omitted))

        now, then = summary(config), summary(merged)
        # The same rule permits on an allowlist and blocks on a blocklist.
        meaning = (now['filterType'].lower(), now['filterMode']) == (document['filterType'], document['filterMode'])
        change = differences(rules, parts['rules'])
        blocked = obstacle or (None if now['filterMode'] != 'disabled' else 'Configure Filter in the proxy settings first.')
        if not blocked:
            checks = proxy.validate_filter(parts['rules'], document['filterType'])
            blocked = None if checks['valid'] else checks['errors'][0]
        result['rules'] = dict(changed=differs(change), blocked=blocked, change=describe(change), needsProxy=not meaning,
                               total=sum(not line.startswith('#') for line in parts['rules'].splitlines() if line.strip()))
        settings = backup.setting_changes(os.environ, parts['settings'])
        result['settings'] = dict(changed=bool(settings), manual=True, lines=settings)
        result['branding'] = dict(changed=parts['branding'] != style, name=parts['branding']['name'], logo=bool(parts['branding']['logo']))
        merged_accounts = None
        if 'accounts' in parts:
            merged_accounts = backup.merge_accounts(accounts, parts['accounts'], session['user'])
            listed = backup.account_changes(accounts, merged_accounts)
            result['accounts'] = dict(listed, changed=any(listed.values()), kept=session['user'])
        targets = dict(proxy=merged, rules=parts['rules'], branding=parts['branding'], accounts=merged_accounts, meaning=then)
        return result, targets

    def fingerprint(document, state):
        config, rules, style, accounts = state
        return hashlib.sha256(json.dumps([document, config, rules, style, accounts], sort_keys=True).encode('utf-8')).hexdigest()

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
                or any(part not in ('rules', 'proxy', 'branding', 'accounts') for part in wanted)):
            raise backup.BackupError('Choose what to restore first.')
        document = backup.unseal(data.get('content', ''), data.get('passphrase') or None)
        error = app.extensions['reauthenticate_admin_change'](data)
        if error is not None:
            return error
        undo, version = [], None
        try:
            with file_lock(str(manager.whitelist_path) + '.lock'), file_lock(str(accounts_path()) + '.lock'), \
                    file_lock(str(branding_path()) + '.lock'):
                state = live()
                if not secrets.compare_digest(data.get('review', ''), fingerprint(document, state)):
                    return jsonify(error=STALE), 409
                parts, targets = plan(document, state)
                reason = next((parts[part].get('blocked') for part in wanted if parts.get(part, {}).get('blocked')), None)
                if reason or any(part not in parts for part in wanted):
                    return jsonify(error=reason or STALE), 409
                if 'rules' in wanted and parts['rules']['needsProxy'] and 'proxy' not in wanted:
                    return jsonify(error='These rules were made for another filter mode. Restore the proxy settings as well.'), 409
                config, rules, style, accounts = state
                try:
                    if 'branding' in wanted and parts['branding']['changed']:
                        undo.append(lambda: branding.write(branding_path(), style))
                        branding.write(branding_path(), targets['branding'])
                    if 'accounts' in wanted and parts['accounts']['changed']:
                        undo.append(lambda: atomic_write(accounts_path(), json.dumps(accounts, indent=2)))
                        atomic_write(accounts_path(), json.dumps(targets['accounts'], indent=2))
                    updated = targets['proxy'] if 'proxy' in wanted else config
                    replaced = targets['rules'] if 'rules' in wanted else rules
                    if (updated, replaced) != (config, rules):
                        tools = app.extensions['ha_policy_tools']
                        filters, _ = tools['filter_store'](updated)
                        tools['activate'](proxy.config_store(), filters, config, rules, updated, replaced, event='backup_policy_activated')
                except PolicyCompletionError:
                    raise  # The new policy is active; undoing the other parts would make it worse.
                except Exception:
                    for step in reversed(undo):
                        step()
                    raise
                if (updated, replaced) != (config, rules):
                    version = manager.record_publication(rules)
                    proxy.record_published_policy(manager.whitelist_path, app.logger)
        except PolicyCompletionError as failure:
            return jsonify(error=str(failure)), 500
        except ConfigError as failure:
            return jsonify(error=str(failure)), 409
        except (OSError, TimeoutError):
            app.logger.exception('The backup could not be restored.')
            return jsonify(error='The backup could not be restored. The previous state was kept. Review the system log.'), 500
        audit('backup_restored', parts=' '.join(wanted), origin=document['node'], made=document['created'],
              **({'filter_version': version} if version else {}))
        return jsonify(success=True, parts=wanted)

    app.register_blueprint(routes)
