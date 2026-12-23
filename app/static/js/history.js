'use strict';

// Changes to the filter rules: what changed, and returning to the rules from before a change.
(() => {
    const dialog = document.getElementById('historyDialog');
    if (!dialog) return;
    const find = id => document.getElementById(id);
    const list = find('historyList');
    const detail = find('historyDetail');
    const message = find('historyMessage');
    const restoreButton = find('historyRestore');
    const time = new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    let changes = [];
    let obstacle = null;
    let selected = null;
    let revision = null;
    let request = 0;
    let busy = false;

    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };
    const say = (text = '', state = '') => {
        message.textContent = text;
        message.dataset.state = state;
    };
    const title = change => window.activityLabels?.get(change.event) || I18n.t('Filter rules changed');
    const counts = change => change.reordered ? I18n.t('Order') : [change.added && '+' + change.added, change.removed && '−' + change.removed].filter(Boolean).join(' ');

    async function read(url, options) {
        const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, ...options });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) {
            const error = new Error(I18n.t(data?.error || 'The change history could not be loaded.'));
            error.status = response.status;
            throw error;
        }
        return data;
    }

    const difference = window.ruleDifference;

    function mark() {
        for (const button of list.querySelectorAll('button')) button.setAttribute('aria-current', String(button.dataset.id === selected));
    }

    async function select(id) {
        const index = changes.findIndex(change => change.id === id);
        if (index < 0) return;
        const current = ++request;
        const change = changes[index];
        selected = id;
        revision = null;
        mark();
        if (restoreButton) restoreButton.disabled = true;
        try {
            const data = await read('/api/entries/history/' + encodeURIComponent(id));
            if (current !== request) return;
            find('historyChangeTitle').textContent = title(change);
            find('historyMeta').textContent = [change.user || I18n.t('User not recorded'), time.format(new Date(change.time))].join(' · ');
            find('historyInexact').hidden = change.exact;
            find('historyChange').replaceChildren(difference(data.change));
            if (restoreButton) {
                const { restore } = data;
                const same = !restore.reordered && !restore.addedCount && !restore.removedCount;
                revision = data.revision;
                find('historyScope').textContent = obstacle ? I18n.t(obstacle)
                    : same ? I18n.t('The current rules are the same as before this change.')
                        : index === 0 ? I18n.t('This undoes only the change above. Tinyproxy applies the rules immediately, which can briefly interrupt connections.')
                            : index === 1 ? I18n.t('This also undoes the newer change. Compared with the current rules, the lines below will change. Tinyproxy applies the rules immediately, which can briefly interrupt connections.')
                                : I18n.msg`This also undoes the ${index} newer changes. Compared with the current rules, the lines below will change. Tinyproxy applies the rules immediately, which can briefly interrupt connections.`;
                find('historyRestorePreview').replaceChildren(...(index > 0 && !same && !obstacle ? [difference(restore)] : []));
                restoreButton.hidden = Boolean(obstacle) || same;
                restoreButton.disabled = false;
            }
            detail.hidden = false;
            detail.scrollTop = 0;
        } catch (error) {
            if (current !== request) return;
            detail.hidden = true;
            say(error.message, 'error');
        }
    }

    function entry(change) {
        const item = element('li');
        const button = element('button');
        button.type = 'button';
        button.dataset.id = change.id;
        button.append(element('strong', '', title(change)), element('span', 'history-count', counts(change)),
            ...(change.sample ? [element('code', 'history-sample', change.sample)] : []),
            element('span', 'history-meta', [change.user, time.format(new Date(change.time))].filter(Boolean).join(' · ')));
        button.addEventListener('click', () => { say(); select(change.id); });
        item.append(button);
        return item;
    }

    async function load(id) {
        try {
            const data = await read('/api/entries/history');
            ({ changes, obstacle } = data);
            list.replaceChildren(...changes.map(entry));
            if (!changes.length) {
                detail.hidden = true;
                say(I18n.t('No changes have been stored yet.'));
                return;
            }
            const wanted = changes.find(change => change.id === id);
            if (id && !wanted) say(I18n.t('This version is no longer available.'), 'error');
            await select((wanted || changes[0]).id);
        } catch (error) {
            detail.hidden = true;
            say(error.message, 'error');
        }
    }

    function open(id) {
        if (dialog.open) return;
        list.replaceChildren();
        detail.hidden = true;
        say(I18n.t('Laden...'));
        dialog.showModal();
        load(id).then(() => { if (message.textContent === I18n.t('Laden...')) say(); });
    }

    restoreButton?.addEventListener('click', async () => {
        if (busy || !revision) return;
        busy = true;
        restoreButton.disabled = true;
        say(I18n.t('Restoring rules…'));
        try {
            await read(`/api/entries/history/${encodeURIComponent(selected)}/restore`, { method: 'POST', body: JSON.stringify({ revision }) });
            window.loadEntries?.();
            await load();
            say(I18n.t('The rules have been restored. This is now the newest change, so you can undo it too.'), 'success');
        } catch (error) {
            // Someone else may have changed the rules: show the current differences again.
            if (error.status === 409) await load(selected);
            restoreButton.disabled = false;
            say(error.message, 'error');
        } finally {
            busy = false;
        }
    });

    protectDialogDismiss(dialog, dialog.querySelectorAll('[data-close-history]'), () => false, () => busy);
    document.getElementById('openHistory').addEventListener('click', () => open());
    document.addEventListener('click', event => {
        const trigger = event.target.closest('[data-filter-version]');
        if (trigger) open(trigger.dataset.filterVersion);
    });
})();
