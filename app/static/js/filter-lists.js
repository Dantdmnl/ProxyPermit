'use strict';

// Subscribed filter lists: what is active, what waits for a decision, and which domains are left out.
(() => {
    const { t, msg } = I18n;
    const find = id => document.getElementById(id);
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const message = find('listsMessage'), items = find('listItems'), exclusions = find('exclusionItems');
    const listDialog = find('listDialog'), listForm = find('listForm'), limitForm = find('listLimitForm'), review = find('reviewDialog');
    const exclusionForm = find('exclusionForm');
    const number = value => Number(value || 0).toLocaleString(I18n.tag);
    const moment = seconds => new Date(seconds * 1000).toLocaleString(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    const every = { 1: 'Every hour', 6: 'Every 6 hours', 12: 'Every 12 hours', 24: 'Every day', 72: 'Every 3 days', 168: 'Every week' };
    const reasons = {
        first: 'This is the first version of the list. Nothing from it is active yet.',
        large: 'More than 25 percent of the list has changed. That can be a mistake at the source.',
        hold: 'You returned to an earlier version of this list, so new versions wait for you.',
        review: 'This list asks before it uses a new version.',
    };
    let state = null, busy = false, editing = null, original = '', reviewing = null;

    const say = (text = '', kind = '') => { message.textContent = text; message.dataset.state = kind; };

    async function request(path = '', body = null) {
        const response = await fetch('/api/filter-lists' + path, {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(120000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
        return data;
    }

    function element(name, text = '', className = '') {
        const result = document.createElement(name);
        result.textContent = text;
        if (className) result.className = className;
        return result;
    }

    function button(label, name, action, className = 'button-secondary') {
        const result = element('button', t(label), 'button ' + className);
        result.type = 'button';
        // The visible word comes first, so that voice control and screen readers use the same name.
        result.setAttribute('aria-label', `${t(label)}: ${name}`);
        result.addEventListener('click', () => action(result));
        return result;
    }

    // One change at a time. The page keeps its place and the focus goes back to the same action.
    async function during(text, action, failed = error => say(error.message, 'error')) {
        if (busy) return;
        busy = true;
        document.body.setAttribute('aria-busy', 'true');
        say(t(text));
        try {
            await action();
        } catch (error) {
            say();
            failed(error);
        } finally {
            busy = false;
            document.body.removeAttribute('aria-busy');
        }
    }

    function outcome(data, text) {
        show(data);
        const problem = data.failed || data.applied.error;
        if (problem) say(t(problem), 'error');
        else say(text, 'success');
    }

    const change = (path, body, wait, done, failed) => during(wait, async () => outcome(await request(path, body), done), failed);

    function badge(source) {
        if (!source.enabled) return ['Uit', ''];
        if (source.waiting) return ['Waits for you', 'warning'];
        if (source.error) return ['Refresh failed', 'error'];
        if (!source.used) return ['Not used', 'warning'];
        return source.count ? ['Active', 'success'] : ['Nothing active', 'warning'];
    }

    function listRow(source) {
        const row = document.createElement('li'), head = element('div', '', 'list-head'), about = document.createElement('div');
        const [label, kind] = badge(source), mark = element('span', t(label), 'settings-badge');
        row.dataset.id = source.id;
        mark.dataset.state = kind;
        about.append(element('strong', source.name), element('small', source.url));
        head.append(about, mark);
        const facts = [source.count === 1 ? t('1 domain') : msg`${number(source.count)} domains`, t(source.kind === 'allow' ? 'Allow' : 'Block'), t(every[source.hours])];
        if (source.checked) facts.push(msg`checked ${moment(source.checked)}`);
        if (source.changed) facts.push(msg`changed ${moment(source.changed)}`);
        if (source.skipped) facts.push(source.skipped === 1 ? t('1 line skipped') : msg`${number(source.skipped)} lines skipped`);
        row.append(head, element('p', facts.join(' · '), 'list-facts'));
        if (source.error) row.append(element('p', t(source.error), 'list-warning'));
        if (source.enabled && !source.used) {
            row.append(element('p', t(source.kind === 'allow' ? 'An allow list only works while the proxy uses an allowlist.' : 'A block list only works while the proxy uses a blocklist.'), 'list-warning'));
        }
        const actions = element('div', '', 'settings-actions');
        if (!state.locked) {
            if (source.waiting) actions.append(button('Review', source.name, () => openReview(source), 'button-primary'));
            if (source.enabled) actions.append(button('Refresh now', source.name, () => change('/refresh', { id: source.id }, 'Refreshing the list…', msg`${source.name} has been refreshed.`)));
            if (source.previous) {
                actions.append(button('Return to previous version', source.name, () => {
                    if (!window.confirm(msg`Return ${source.name} to its previous version? New versions then wait until you accept one.`)) return;
                    change('/decide', { id: source.id, action: 'previous' }, 'Bezig...', t('The previous version is active again.'));
                }));
            }
            if (state.admin) {
                actions.append(button('Edit', source.name, () => openList(source)));
                actions.append(button('Remove', source.name, () => {
                    if (!window.confirm(msg`Remove ${source.name}? Its domains leave the filter immediately.`)) return;
                    change('/sources', { action: 'remove', id: source.id, revision: state.revision }, 'Bezig...', msg`${source.name} has been removed.`);
                }, 'button-danger'));
            }
        }
        if (actions.childElementCount) row.append(actions);
        return row;
    }

    function exclusionRow(item) {
        const row = document.createElement('li'), head = element('div', '', 'list-head');
        row.dataset.id = item.name;
        head.append(element('strong', item.name));
        if (!state.locked) {
            head.append(button('Remove', item.name, () => change('/exclusions', { action: 'remove', name: item.name, revision: state.revision }, 'Bezig...', msg`${item.name} is no longer excluded.`)));
        }
        row.append(head);
        const conflict = state.conflicts.find(entry => entry.name === item.name);
        if (!conflict) return row;
        // The proxy cannot make an exception inside a wider rule, so someone has to choose.
        const above = conflict.above.join(', '), label = element('label', '', 'exclusion-choice'), choice = document.createElement('select');
        label.append(element('span', msg`A list contains the wider domain ${above}. The proxy cannot make an exception inside it.`));
        choice.append(new Option(msg`Leave out ${above} completely`, 'drop'), new Option(msg`Keep ${above}; this exclusion then does nothing`, 'keep'));
        if (!conflict.decided) choice.prepend(new Option(t('Choose what happens'), ''));
        choice.value = !conflict.decided ? '' : conflict.effective ? 'drop' : 'keep';
        choice.disabled = state.locked;
        choice.addEventListener('change', () => choice.value && change('/exclusions', { action: 'decide', name: item.name, parents: choice.value, revision: state.revision }, 'Bezig...', t('Saved.'),
            error => { show(state); say(error.message, 'error'); }));
        label.append(choice);
        row.append(label);
        // Without a choice, the outcome that gives the least access applies.
        if (!conflict.decided) row.append(element('p', conflict.effective ? msg`For now, ${above} is left out.` : msg`For now, ${above} stays in the lists.`, 'list-warning'));
        return row;
    }

    function show(data) {
        // Rebuilding the rows loses the focus; put it back on the same row and action.
        const focused = document.activeElement, place = focused?.closest?.('.list-items > li');
        const kept = place && { list: place.parentElement, id: place.dataset.id, label: focused.getAttribute('aria-label') };
        state = data;
        find('lists').hidden = find('exclusions').hidden = false;
        const used = data.sources.filter(source => source.enabled && source.used && source.count).length;
        const active = find('listsActive');
        active.textContent = !data.applied.count ? t('Nothing active') : data.applied.count === 1 ? t('1 domain active') : msg`${number(data.applied.count)} domains active`;
        active.dataset.state = data.applied.count && used ? 'success' : '';
        const problem = find('listsProblem'), text = data.problem || data.applied.error;
        problem.hidden = !text;
        problem.textContent = text ? t(text) : '';
        items.replaceChildren(...data.sources.map(listRow));
        find('listsEmpty').hidden = data.sources.length > 0;
        exclusions.replaceChildren(...data.exclusions.map(exclusionRow));
        exclusionForm.hidden = data.locked;
        if (find('listAdd')) find('listAdd').disabled = data.locked;
        if (limitForm) {
            if (!limitForm.contains(document.activeElement)) {
                limitForm.elements.limit.value = data.limit;
                limitForm.elements.night.value = String(data.night);
            }
            for (const field of limitForm.elements) field.disabled = data.locked;
        }
        if (kept) {
            const row = [...kept.list.children].find(item => item.dataset.id === kept.id);
            const target = [...(row?.querySelectorAll('button') || [])].find(item => item.getAttribute('aria-label') === kept.label) || row?.querySelector('button');
            (target || (kept.list === items ? find('listAdd') : exclusionForm.elements.name))?.focus();
        }
    }

    const formValues = () => {
        const fields = listForm.elements;
        return { name: fields.name.value.trim(), url: fields.url.value.trim(), kind: fields.kind.value, hours: Number(fields.hours.value),
            enabled: fields.enabled.checked, subdomains: fields.subdomains.checked, automatic: fields.automatic.checked };
    };

    function explainKind(suggest) {
        const allow = listForm.elements.kind.value === 'allow';
        // New names in an allow list open access, so those ask first unless someone chooses otherwise.
        if (suggest) listForm.elements.automatic.checked = !allow;
        find('listAllowWarning').hidden = !allow;
    }

    function openList(source = null) {
        editing = source;
        listForm.reset();
        const fields = listForm.elements;
        find('listDialogTitle').textContent = t(source ? 'Edit list' : 'Add list');
        find('listError').textContent = '';
        fields.kind.value = source ? source.kind : state.mode === 'allowlist' ? 'allow' : 'block';
        if (source) {
            for (const key of ['name', 'url', 'hours']) fields[key].value = source[key];
            for (const key of ['enabled', 'subdomains', 'automatic']) fields[key].checked = source[key];
        }
        explainKind(!source);
        original = JSON.stringify(formValues());
        listDialog.showModal();
        fields.name.focus();
    }

    async function openReview(source) {
        await during('Laden...', async () => {
            const data = await request(`/${source.id}/changes`);
            say();
            reviewing = { source, digest: data.digest };
            find('reviewTitle').textContent = msg`Review ${source.name}`;
            find('reviewReason').textContent = t(reasons[source.waiting.reason]);
            const allow = source.kind === 'allow';
            find('reviewEffect').textContent = [
                data.addedCount && t(allow ? 'The proxy will allow the added domains.' : 'The proxy will block the added domains.'),
                data.removedCount && t(allow ? 'Removed domains are blocked, unless another rule allows them.' : 'Removed domains can be reached again, unless another rule blocks them.'),
            ].filter(Boolean).join(' ');
            find('reviewError').textContent = '';
            const fill = (id, title, names, count) => {
                find(id + 'Title').textContent = title;
                const more = count > names.length ? [element('li', msg`and ${number(count - names.length)} more`)] : [];
                find(id).replaceChildren(...names.map(name => element('li', name)), ...more);
                find(id).parentElement.hidden = !count;
            };
            fill('reviewAdded', msg`Added: ${number(data.addedCount)}`, data.added, data.addedCount);
            fill('reviewRemoved', msg`Removed: ${number(data.removedCount)}`, data.removed, data.removedCount);
            review.showModal();
        });
    }

    function decide(action, done) {
        const error = find('reviewError');
        error.textContent = '';
        change('/decide', { id: reviewing.source.id, action, digest: reviewing.digest }, 'Bezig...', done, problem => { error.textContent = problem.message; })
            .then(() => { if (!error.textContent) review.close(); });
    }

    protectDialogDismiss(review, review.querySelectorAll('[data-close]'), () => false, () => busy);
    find('reviewAccept').addEventListener('click', () => decide('accept', msg`The new version of ${reviewing.source.name} is active.`));
    find('reviewReject').addEventListener('click', () => decide('reject', msg`${reviewing.source.name} stays as it was. This version is not offered again.`));

    if (listDialog) {
        original = JSON.stringify(formValues());
        protectDialogDismiss(listDialog, listDialog.querySelectorAll('[data-close]'), () => JSON.stringify(formValues()) !== original, () => busy);
        find('listAdd').addEventListener('click', () => openList());
        listForm.addEventListener('change', event => { if (event.target.name === 'kind') explainKind(true); });
        listForm.addEventListener('submit', event => {
            event.preventDefault();
            const source = formValues(), error = find('listError'), save = find('listSave');
            error.textContent = '';
            save.disabled = true;
            save.textContent = t('Downloading and checking…');
            change('/sources', { action: editing ? 'change' : 'add', id: editing?.id, source, revision: state.revision }, 'Bezig...', msg`${source.name} has been saved.`,
                problem => { error.textContent = problem.message; }).then(() => {
                save.disabled = false;
                save.textContent = t('Opslaan');
                if (error.textContent) return;
                listDialog.close();
                // Continue with the version that waits, so that adding a list is one task.
                const added = state.sources.find(item => item.id === state.saved);
                if (added?.waiting) openReview(added);
            });
        });
        limitForm.addEventListener('submit', event => {
            event.preventDefault();
            change('/sources', { action: 'options', limit: Number(limitForm.elements.limit.value), night: limitForm.elements.night.value === 'true', revision: state.revision }, 'Bezig...', t('Saved.'));
        });
    }
    exclusionForm.addEventListener('submit', event => {
        event.preventDefault();
        const field = exclusionForm.elements.name;
        change('/exclusions', { action: 'add', name: field.value, revision: state.revision }, 'Bezig...', msg`${field.value.trim()} is excluded.`)
            .then(() => { if (message.dataset.state !== 'error') field.value = ''; });
    });

    async function load() {
        if (busy) return;
        try {
            const data = await request();
            if (busy) return; // A change that started in the meantime brings a newer answer.
            show(data);
            if (message.dataset.state !== 'success') say();
        } catch (error) {
            say(error.message, 'error');
        }
    }
    // The timer or a colleague may have changed something while this tab was in the background.
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && !document.querySelector('dialog[open]') && !exclusionForm.contains(document.activeElement)) load();
    });
    load();
})();
