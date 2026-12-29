"""Explicit permissions for browser endpoints; machine sync keeps its own auth."""
from flask import request
from ..core.ha_policy import POLICY as POLICY_DIRECTIVES
from ..core.tinyproxy import ConfigError, parse



class PolicyPermissionError(ConfigError):
    pass


def ensure_policy_only(previous, proposed):
    """Proxy managers cannot change service identity, bindings or filesystem paths."""
    def host_settings(content):
        return [(row['name'].lower(), row['args']) for row in parse(content)
                if row['name'].lower() not in POLICY_DIRECTIVES]
    if host_settings(previous) != host_settings(proposed):
        raise PolicyPermissionError('Only a system administrator can change service identity, listener settings or file paths.')

READ = frozenset({'api_config', 'get_logs', 'get_entries', 'get_status', 'service_status',
                  'sync_peer_status', 'run_sync_status', 'settings.ha_setup_status', 'health_check',
                  'proxy.cluster_overview', 'filter_history.changes', 'filter_history.change',
                  'signins.recent', 'filter_check.check', 'blocked.destinations'})
PROXY = frozenset({'merge_remote_preview', 'sync_merge_data', 'sync_merge_apply', 'run_sync_now',
                   'add_entry', 'update_entry', 'delete_entry', 'reorder_entries', 'validate_entry',
                   'restart_service', 'domain_to_regex', 'import_whitelist', 'check_import', 'export_whitelist',
                   'proxy.read_config', 'proxy.validate_config', 'proxy.save_config',
                   'proxy.discard_draft', 'proxy.native_filter', 'filter_history.restore', 'rule_selection.remove', 'rule_selection.switch', 'rule_usage.usage',
                   'filter_lists.status', 'filter_lists.changes', 'filter_lists.refresh_now', 'filter_lists.decide', 'filter_lists.edit_exclusions'})
ADMIN = frozenset({'auth_force_logout', 'settings.ha_network', 'settings.preview_ha',
                   'settings.apply_ha_setup', 'settings.retire_ha', 'proxy.ha_policy',
                   'https_settings.state', 'https_settings.ca', 'https_settings.queue', 'settings.cluster_readiness',
                   'settings.preview_cluster_plan', 'settings.queue_cluster_plan', 'settings.diagnostics',
                   'updates.status', 'updates.check', 'updates.job', 'updates.queue', 'updates.configure', 'server_settings.save', 'branding.colors', 'branding.save',
                   'filter_lists.edit_sources', 'backup.create', 'backup.inspect', 'backup.restore',
                   'backup_schedule.status', 'backup_schedule.check_server', 'backup_schedule.public_key', 'backup_schedule.save', 'backup_schedule.run', 'backup_schedule.download',
                   'company.status', 'company.save', 'radius.status', 'radius.save', 'radius.test', 'metrics.status', 'metrics.save', 'http_redirect.status', 'http_redirect.save', 'device_setup.status', 'device_setup.file', 'device_setup.save', 'api_tokens.tokens_status', 'api_tokens.tokens_save', 'shared_accounts.status', 'shared_accounts.save', 'audit_forward.status', 'audit_forward.test', 'audit_forward.save', 'notifications.status', 'notifications.save', 'notifications.test', 'notifications.summary',
                   'policy_writer.take_over', 'policy_writer.conflict', 'policy_writer.resolve'})
SELF = frozenset({'auth_logout', 'auth_transfer', 'settings.change'})


def required_permission():
    endpoint = request.endpoint
    if endpoint == 'proxy.manage_replication':
        return 'read' if (request.view_args or {}).get('action') == 'status' else 'admin'
    for permission, endpoints in (('read', READ), ('proxy', PROXY), ('admin', ADMIN), ('self', SELF)):
        if endpoint in endpoints:
            return permission
    return 'unclassified'
