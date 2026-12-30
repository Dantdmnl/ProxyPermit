"""Subscribed filter lists: their page, review and safe application to the proxy."""
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlsplit

from flask import Blueprint, jsonify, redirect, render_template, request, session

from .._version import __version__
from ..core import filter_lists as lists
from ..core.filter_sources import FilterSources, ListError, clean_exclusion, clean_source, new_identifier
from ..core.files import LockTimeout, file_lock
from ..core.native_filter import MAX_FILTER, validate_filter
from ..core.tinyproxy import ConfigError, MemoryShortage, PolicyCompletionError, TinyproxyConfigStore, atomic_write, summary
from . import proxy

SAMPLE = 200
REFRESH_WAIT = 10  # Seconds that a saved change waits for a refresh that is running.
KIND = {'allowlist': 'allow', 'blocklist': 'block'}
MODE_CHANGE = 'Subscribed lists are active, and their rules would get the opposite meaning. Turn them off under Filter lists first.'

NODE_A = 'Manage the filter lists on node A. This node uses the same rules.'
FOREIGN = 'Rules from the filter lists of another node are still active. Save the options to remove them, or add your own lists.'
LEGACY = 'Filter lists need a single node or a cluster with managed synchronization.'


def obstacle():
    """Why lists cannot be managed on this node now, or None."""
    if proxy.ha_enabled() and not proxy.managed_ha():
        return LEGACY
    # Node A has the lists. Also while B manages the rules for a while, applying the lists of B would remove those of A.
    return proxy.policy_obstacle() or (NODE_A if proxy.managed_ha() and os.getenv('PROXYPERMIT_HA_NODE') == 'b' else None)


def mode_conflict(manager, config, proposed):
    """Why this configuration cannot be activated while list rules are in the filter file, or None."""
    if not lists.generated_part(manager.current_content()):
        return None
    before, after = summary(config), summary(proposed)
    return MODE_CHANGE if any(before[key] != after[key] for key in ('filterMode', 'filterType', 'filterPath', 'filterURLs')) else None


def register_filter_lists(app, requires_auth, authenticated, manager, *, folder, audit, entry):
    routes = Blueprint('filter_lists', __name__)

    def store():
        return FilterSources(folder(), __version__)

    def csrf_token():
        if 'lists_csrf' not in session:
            session['lists_csrf'] = secrets.token_urlsafe(32)
        return session['lists_csrf']

    def permitted(name):
        return app.extensions['has_permission'](name)

    def revision(settings):
        return hashlib.sha256(json.dumps(settings, sort_keys=True).encode('utf-8')).hexdigest()

    @routes.before_request
    def protect():
        request.max_content_length = 64 * 1024
        if request.method == 'POST':
            token, supplied = session.get('lists_csrf', ''), request.headers.get('X-CSRF-Token', '')
            if not token or not supplied.isascii() or not secrets.compare_digest(token, supplied):
                return jsonify(error='The form expired. Reload the page and try again.'), 403
            if not isinstance(request.get_json(silent=True), dict):
                return jsonify(error='Invalid input.'), 400
            problem = obstacle()
            if problem:
                return jsonify(error=problem), 409
        return None

    @routes.after_request
    def private(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.errorhandler(ListError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @routes.errorhandler(OSError)
    def unavailable(error):
        if isinstance(error, LockTimeout):
            return jsonify(error='Another change is still running. Try again in a moment.'), 409
        app.logger.exception('The filter lists could not be read or saved.')
        return jsonify(error='The filter lists could not be read or saved. Review the system log.'), 500

    def proxy_mode():
        """The filter mode and the reason why lists cannot be applied to it."""
        mode = summary(proxy.config_store().path.read_text(encoding='utf-8-sig'))
        if mode['filterMode'] == 'disabled':
            return mode['filterMode'], 'Configure Filter in the proxy settings first.'
        if mode['filterType'].lower() != 'ere' or mode['filterURLs']:
            return mode['filterMode'], 'Filter lists need the filter type ERE without URL filtering. Change this in Proxy configuration.'
        return mode['filterMode'], None

    def publish(sources):
        """Bring the filter file in line with the accepted lists. Returns whether it changed.

        The rules go through the same checkpoint, activation and return as other policy
        changes, so a proxy that refuses them continues with the previous rules.
        """
        with file_lock(str(manager.whitelist_path) + '.lock'):
            reason = obstacle()
            if reason:
                raise ListError(reason)
            filters = TinyproxyConfigStore(manager.whitelist_path)
            if proxy.policy_recovery_required(proxy.config_store(), filters):
                raise ListError(proxy.RECOVERY_REQUIRED)
            if proxy.has_pending_changes(manager.whitelist_path):
                raise ListError(proxy.PENDING_CHANGES)
            content = manager.current_content()
            try:
                mode, problem = proxy_mode()
                names, notes = sources.combine(KIND[mode]) if not problem else ({}, {})
            except (ConfigError, KeyError):
                raise ListError('The proxy configuration could not be read.') from None
            updated = lists.join(content, lists.block(names))
            result = dict(changed=updated != content, count=len(names), mode=mode, notes=notes)
            if not result['changed']:
                return dict(result, problem=problem)
            if not problem and not lists.fits_memory(len(names), sources.state()['applied'].get('count') or 0):
                raise ListError(MemoryShortage.MESSAGE)
            checks = validate_filter(updated, 'ere') if not problem else dict(valid=True)
            if not checks['valid']:
                raise ListError('The lists and your own rules together are too large for Tinyproxy. Turn a list off or choose a smaller one.'
                                if len(updated.encode('utf-8')) > MAX_FILTER else checks['errors'][0])
            if proxy.activation_supported():
                store_, tools = proxy.config_store(), app.extensions['ha_policy_tools']
                config = store_.path.read_text(encoding='utf-8-sig')
                try:
                    tools['activate'](store_, tools['filter_store'](config)[0], config, content, config, updated, event='filter_lists_activated')
                except PolicyCompletionError as error:
                    raise ListError(str(error)) from None
                except ConfigError as error:
                    app.logger.exception('The filter lists could not be activated.')
                    raise ListError(str(error)) from None
                proxy.record_published_policy(manager.whitelist_path, app.logger)
            else:
                atomic_write(manager.whitelist_path, updated, 0o644)
            return dict(result, problem=problem)

    def apply(sources):
        """Publish and remember the result, so that the page and notifications can show it."""
        try:
            result, error = publish(sources), ''
        except ListError as problem:
            result, error = {}, str(problem)
        except TimeoutError:
            result, error = {}, 'Another change is still running. Try again in a moment.'
        with sources.lock():
            state = sources.state()
            if error:
                state['applied'] = dict(state['applied'], error=error, checked=int(time.time()))
            else:
                state['applied'] = dict(count=result['count'], mode=result['mode'], checked=int(time.time()), error=result['problem'] or '',
                                        changed=int(time.time()) if result['changed'] else state['applied'].get('changed'), **result['notes'])
            sources.write_state(state)
        if result.get('changed'):
            audit('filter_lists_applied', domains=result['count'])
        return error

    def refresh(sources, source):
        before = (sources.state()['sources'].get(source['id']) or {}).get('changed')
        result = sources.refresh(source)
        if result is None:
            return None
        if result['error']:
            app.logger.warning('Filter list %s was not refreshed: %s', source['id'], result['error'])
        elif result.get('changed') != before:
            audit('filter_list_refreshed', list=source['name'], domains=result.get('count', 0))
        return result

    def scheduled():
        """Refresh what is due and apply it. Runs from a timer, on the node that manages the policy."""
        if obstacle():
            return
        sources = store()
        if not sources.settings_path.exists():
            return
        with sources.refreshing():
            for source in sources.due():
                refresh(sources, source)
        apply(sources)

    app.extensions['refresh_filter_lists'] = scheduled
    app.extensions['apply_filter_lists'] = lambda: apply(store())
    app.extensions['filter_list_origins'] = lambda host, mode: store().origins(KIND[mode], host)

    def shown(sources, **extra):
        settings, state = sources.settings(), sources.state()
        mode, problem = proxy_mode()
        kind, conflicts, limit_error = KIND.get(mode), [], ''
        if kind:
            try:
                conflicts = sources.combine(kind, settings)[1]['conflicts']
            except ListError as error:
                limit_error = str(error)
        foreign = FOREIGN if not sources.settings_path.exists() and lists.generated_part(manager.current_content()) else None
        items = []
        for source in settings['sources']:
            latest = state['sources'].get(source['id'], {})
            versions = sources.versions(source)
            items.append(dict(source, url=source['url'] if permitted('admin') else urlsplit(source['url']).hostname,
                              count=len(versions['accepted'] or {}), previous=versions['previous'] is not None, used=source['kind'] == kind,
                              **{key: latest.get(key) for key in ('checked', 'changed', 'error', 'skipped', 'waiting')}))
        return jsonify(sources=items, exclusions=settings['exclusions'], limit=settings['limit'], night=settings['night'], revision=revision(settings), conflicts=conflicts,
                       mode=mode, problem=obstacle() or problem or limit_error or foreign, applied=state['applied'], locked=bool(obstacle()),
                       admin=permitted('admin'), **extra)

    @routes.get('/lists')
    def page():
        headers = {'Cache-Control': 'no-store'}
        if not authenticated():
            return render_template('signin.html', destination='/lists'), 401, headers
        if not permitted('proxy'):
            return redirect('/')
        return render_template('lists.html', csrf_token=csrf_token(), admin=permitted('admin')), 200, headers

    @routes.get('/api/filter-lists')
    @requires_auth
    def status():
        return shown(store())

    def change(sources, edit):
        """Save an edited copy of the settings, unless someone else was first."""
        with sources.lock():
            settings = sources.settings()
            if request.get_json().get('revision') != revision(settings):
                return jsonify(error='Someone else changed the filter lists. Reload the page and try again.'), 409
            sources.write(edit(settings))
            sources.tidy()
        return None

    @routes.post('/api/filter-lists/sources')
    @requires_auth
    def edit_sources():
        """Add, change or remove a list, or change the options; only for system administrators."""
        data, sources = request.get_json(), store()
        action, identifier = data.get('action'), data.get('id')
        saved = {}

        def edit(settings):
            if action == 'options':
                return dict(settings, limit=data.get('limit'), night=data.get('night'))
            if action == 'add':
                saved.update(clean_source(data.get('source'), new_identifier()))
                return dict(settings, sources=[*settings['sources'], saved])
            present = next((source for source in settings['sources'] if source['id'] == identifier), None)
            if present is None or action not in ('change', 'remove'):
                raise ListError('This list no longer exists.')
            if action == 'remove':
                saved.update(present)
                return dict(settings, sources=[source for source in settings['sources'] if source is not present])
            saved.update(clean_source(data.get('source'), identifier))
            return dict(settings, sources=[saved if source is present else source for source in settings['sources']])
        if action not in ('add', 'change', 'remove', 'options'):
            raise ListError('Invalid input.')
        conflict = change(sources, edit)
        if conflict:
            return conflict
        audit('filter_list_settings_changed', action=action, **({'list': saved['name'], 'host': urlsplit(saved['url']).hostname} if saved else
                                                                {'limit': data['limit'], 'night': data['night']}))
        result = None
        if saved and action != 'remove' and saved['enabled']:
            try:
                with sources.refreshing(REFRESH_WAIT):
                    result = refresh(sources, saved)
            except LockTimeout:
                result = dict(error='The list was saved, but another refresh is still running. Choose Refresh now in a few minutes.')
        apply(sources)
        return shown(sources, saved=saved.get('id'), failed=(result or {}).get('error') or None)

    @routes.post('/api/filter-lists/exclusions')
    @requires_auth
    def edit_exclusions():
        data, sources = request.get_json(), store()
        item = clean_exclusion(dict(name=data.get('name'), parents=data.get('parents')))
        action = data.get('action')
        if action not in ('add', 'remove', 'decide'):
            raise ListError('Invalid input.')

        def edit(settings):
            others = [present for present in settings['exclusions'] if present['name'] != item['name']]
            if (action == 'add') != (len(others) == len(settings['exclusions'])):
                raise ListError('This domain is already excluded.' if action == 'add' else 'This exclusion no longer exists.')
            return dict(settings, exclusions=others if action == 'remove' else [*others, item])
        conflict = change(sources, edit)
        if conflict:
            return conflict
        audit('filter_list_exclusion_changed', action=action, entry=entry(item['name']))
        apply(sources)
        return shown(sources)

    def chosen(sources, identifier):
        source = next((source for source in sources.settings()['sources'] if source['id'] == identifier), None)
        if source is None:
            raise ListError('This list no longer exists.')
        return source

    @routes.post('/api/filter-lists/refresh')
    @requires_auth
    def refresh_now():
        sources = store()
        with sources.refreshing():
            result = refresh(sources, chosen(sources, request.get_json().get('id')))
        apply(sources)
        return shown(sources, failed=(result or {}).get('error') or None)

    @routes.get('/api/filter-lists/<identifier>/changes')
    @requires_auth
    def changes(identifier):
        """What the waiting version adds and removes."""
        sources = store()
        versions = sources.versions(chosen(sources, identifier))
        if versions['candidate'] is None:
            raise ListError('No changes are waiting.')
        added, removed = lists.changes(versions['accepted'] or {}, versions['candidate'])
        return jsonify(added=added[:SAMPLE], removed=removed[:SAMPLE], addedCount=len(added), removedCount=len(removed),
                       digest=lists.digest(versions['candidate']))

    @routes.post('/api/filter-lists/decide')
    @requires_auth
    def decide():
        data, sources = request.get_json(), store()
        action = data.get('action')
        if action not in ('accept', 'reject', 'previous'):
            raise ListError('Invalid input.')
        source = chosen(sources, data.get('id'))
        with sources.refreshing(), sources.lock():
            sources.decide(source, action, data.get('digest'))
        audit('filter_list_reviewed', action=action, list=source['name'])
        apply(sources)
        return shown(sources)

    app.register_blueprint(routes)
