"""Remove rules whose end time has passed, and open or close rules by their hours, with the same safe activation as other policy changes."""
import time

from ..core import filter_lists, rule_expiry, rule_state
from ..core.files import file_lock
from ..core.tinyproxy import ConfigError, PolicyCompletionError, TinyproxyConfigStore, summary
from . import proxy


class ExpiryError(Exception):
    """Why a rule could not end, open or close."""


def register_rule_expiry(app, manager, *, audit, entry):
    def activate(config, content, updated):
        tools = app.extensions['ha_policy_tools']
        try:
            tools['activate'](proxy.config_store(), tools['filter_store'](config)[0], config, content, config, updated, event='rule_expiry_activated')
        except PolicyCompletionError as error:
            raise ExpiryError(str(error)) from None
        except ConfigError as error:
            app.logger.exception('The filter with the changed rules could not be activated.')
            raise ExpiryError(str(error)) from None
        proxy.record_published_policy(manager.whitelist_path, app.logger)
        return manager.record_publication(content)

    def expire(now=None):
        """Remove ended rules, and open or close rules by their hours. Runs from a timer; returns the removed rules."""
        now = time.time() if now is None else now
        with file_lock(str(manager.whitelist_path) + '.lock'):
            content = manager.current_content()
            updated, gone = rule_expiry.without_ended(content, now)
            updated, changed = rule_state.settle(updated, now)
            # The other node manages the rules and changes them; this node receives the result.
            if not gone and not changed or proxy.rules_obstacle():
                return []
            store = proxy.config_store()
            if proxy.policy_recovery_required(store, TinyproxyConfigStore(manager.whitelist_path)):
                raise ExpiryError(proxy.RECOVERY_REQUIRED)
            if proxy.has_pending_changes(manager.whitelist_path):
                raise ExpiryError(proxy.PENDING_CHANGES)
            config = store.path.read_text(encoding='utf-8-sig') if store.path.exists() else ''
            if proxy.activation_supported() and config and summary(config)['filterMode'] != 'disabled':
                version = activate(config, content, updated)
            else:
                success, error = manager.write_content(filter_lists.own_part(updated))
                if not success:
                    raise ExpiryError(error)
                version = manager.last_version
        for line in gone:
            audit('rule_expired', entry=entry(line), filter_version=version or '')
        for event, state in (('rule_opened', rule_state.ON), ('rule_closed', rule_state.WAITING)):
            lines = [rule for found, rule in map(rule_state.split, changed) if found == state]
            if lines:
                audit(event, count=len(lines), entries=' '.join(entry(line) for line in lines[:20]))
        return gone

    app.extensions['expire_rules'] = expire
