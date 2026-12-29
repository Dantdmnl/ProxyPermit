'use strict';

// Recent management activity from the audit log, next to the rules.
(() => {
    const list = document.getElementById('activityList');
    if (!list) return;
    const message = document.getElementById('activityMessage');
    const labels = new Map([
        ['whitelist_add', I18n.t('Filterregel toegevoegd')],
        ['whitelist_update', I18n.t('Filterregel gewijzigd')],
        ['whitelist_delete', I18n.t('Filterregel verwijderd')],
        ['whitelist_delete_many', I18n.t('Several filter rules removed')],
        ['whitelist_reorder', I18n.t('Filterregels opnieuw geordend')],
        ['whitelist_import', I18n.t('Filter rules imported')],
        ['whitelist_script_change', I18n.t('Filter rules changed by a script')],
        ['whitelist_switch_off', I18n.t('Filter rules switched off')],
        ['whitelist_switch_on', I18n.t('Filter rules switched on')],
        ['rule_opened', I18n.t('Rules active by their hours')],
        ['rule_closed', I18n.t('Rules stopped by their hours')],
        ['rule_expired', I18n.t('Temporary rule ended')],
        ['whitelist_restore', I18n.t('Earlier filter rules restored')],
        ['tinyproxy_filter_saved', I18n.t('Filter file saved')],
        ['tinyproxy_config_saved', I18n.t('Proxy configuration saved')],
        ['policy_takeover_queued', I18n.t('Rule management requested on node B')],
        ['policy_takeover_finished', I18n.t('Rule management returned to node A')],
        ['policy_handback_accepted', I18n.t('Filter rules of node B accepted')],
        ['policy_handback_conflict', I18n.t('Filter rules of both nodes conflict')],
        ['policy_handback_resolved', I18n.t('Choice made between the rules of both nodes')],
        ['account_create', I18n.t('Account created')],
        ['account_remove', I18n.t('Account removed')],
        ['account_role', I18n.t('Account role changed')],
        ['branding_changed', I18n.t('House style changed')],
        ['notifications_changed', I18n.t('Notifications changed')],
        ['filter_lists_applied', I18n.t('Filter lists applied')],
        ['filter_list_refreshed', I18n.t('Filter list refreshed')],
        ['filter_list_settings_changed', I18n.t('Filter list settings changed')],
        ['filter_list_exclusion_changed', I18n.t('Exclusion of the filter lists changed')],
        ['filter_list_reviewed', I18n.t('Filter list reviewed')],
        ['http_redirect_changed', I18n.t('Redirect to https changed')],
        ['device_setup_changed', I18n.t('Automatic device setup changed')],
        ['api_token_created', I18n.t('Access token for a script created')],
        ['api_token_removed', I18n.t('Access token for a script removed')],
        ['api_tokens_restored', I18n.t('Access tokens for scripts restored')],
        ['api_access_refused', I18n.t('Script without access refused')],
        ['account_sharing_changed', I18n.t('Synchronizing accounts changed')],
        ['shared_accounts_updated', I18n.t('Accounts received from node A')],
        ['audit_forward_changed', I18n.t('Central log server changed')],
        ['automatic_backup_changed', I18n.t('Automatic backup changed')],
        ['automatic_backup_created', I18n.t('Automatic backup made')],
        ['automatic_backup_sent', I18n.t('Automatic backup sent')],
        ['automatic_backup_downloaded', I18n.t('Automatic backup downloaded')],
        ['backup_created', I18n.t('Backup downloaded')],
        ['backup_restored', I18n.t('Backup restored')],
        ['login_success', I18n.t('Signed in')],
        ['login_failed', I18n.t('Sign-in failed')],
        ['logout', I18n.t('Signed out')]
    ]);
    window.activityLabels = labels;
    const warnings = new Set(['login_failed', 'api_access_refused', 'policy_takeover_queued', 'policy_handback_conflict']);
    const time = new Intl.DateTimeFormat(I18n.tag, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    let pending = false;

    function row(log) {
        const item = document.createElement('li');
        const version = log.audit.filterVersion;
        const title = document.createElement(version ? 'button' : 'strong');
        const detail = document.createElement('span');
        const stamp = document.createElement('time');
        const moment = new Date(log.timestamp);
        item.dataset.tone = warnings.has(log.audit.event) ? 'warning' : 'normal';
        title.textContent = labels.get(log.audit.event);
        if (version) {
            title.type = 'button';
            title.dataset.filterVersion = version;
            title.setAttribute('aria-haspopup', 'dialog');
        }
        detail.textContent = log.audit.username;
        stamp.dateTime = log.timestamp;
        stamp.textContent = Number.isNaN(moment.getTime()) ? '' : time.format(moment);
        item.append(title, detail, stamp);
        return item;
    }

    async function load() {
        if (pending || document.hidden) return;
        pending = true;
        try {
            const response = await fetch('/api/logs?service=audit&limit=60', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
            const data = response.ok || response.status === 503 ? await response.json() : null;
            if (data?.busy) {
                setTimeout(load, 3000);
                return;
            }
            if (!data || !Array.isArray(data.logs)) throw new Error('Unavailable');
            const known = data.logs.filter(log => labels.has(log.audit?.event)).slice(0, 7);
            list.replaceChildren(...known.map(row));
            message.textContent = known.length ? '' : I18n.t('No recent changes.');
        } catch {
            message.textContent = I18n.t('Recent activity could not be loaded.');
        } finally {
            pending = false;
        }
    }

    window.addEventListener('proxypermit:rules-loaded', load);
    document.addEventListener('visibilitychange', load);
    setInterval(load, 60000);
    load();
})();
