'use strict';

// Select several rules and remove or switch them in one change. The selection survives a search, but not a changed list.
(() => {
    const [toggle, bar, count, all, none, remove, off, on, list] = ['openSelection', 'selectionBar', 'selectionCount', 'selectionAll', 'selectionNone',
        'selectionRemove', 'selectionOff', 'selectionOn', 'entriesList'].map(id => document.getElementById(id));
    if (!toggle || toggle.hidden) return;
    const chosen = new Set();
    let active = false, busy = false, revision = null, last = null;
    const boxes = () => [...list.querySelectorAll('.rule-select')];

    function update() {
        count.textContent = I18n.msg`${chosen.size} selected`;
        const states = entries.filter(entry => chosen.has(entry.id) && entry.state).map(entry => entry.state === 'off');
        remove.disabled = busy || !chosen.size;
        off.disabled = busy || !states.includes(false);
        on.disabled = busy || !states.includes(true);
        none.disabled = busy || !chosen.size;
        all.disabled = busy || boxes().every(box => box.checked);
    }
    function decorate() {
        if (revision !== entriesRevision) {
            chosen.clear();
            revision = entriesRevision;
        }
        last = null;
        list.classList.toggle('selecting', active);
        if (!active) return;
        for (const card of list.querySelectorAll('.rule-card')) {
            const box = document.createElement('input');
            box.type = 'checkbox';
            box.className = 'rule-select';
            box.value = card.dataset.entryId;
            box.checked = chosen.has(Number(box.value));
            box.setAttribute('aria-label', I18n.msg`Select ${card.querySelector('.rule-title').textContent}`);
            card.draggable = false;
            card.classList.toggle('selected', box.checked);
            card.querySelector('.entry-drag-handle').replaceWith(box);
        }
        update();
    }
    function mark(box, checked) {
        box.checked = checked;
        chosen[checked ? 'add' : 'delete'](Number(box.value));
        box.closest('.rule-card').classList.toggle('selected', checked);
    }
    function show(state, ids = []) {
        active = state;
        chosen.clear();
        ids.forEach(id => chosen.add(id));
        bar.hidden = !state;
        toggle.setAttribute('aria-pressed', String(state));
        toggle.textContent = I18n.t(state ? 'Klaar' : 'Select');
        renderEntries();
    }

    // Rules that another window found, ready to check and remove.
    window.selectRules = ids => { if (!busy) show(true, ids); };
    toggle.addEventListener('click', () => { if (!busy && (active || requireRulesWritable())) show(!active); });
    all.addEventListener('click', () => { boxes().forEach(box => mark(box, true)); update(); });
    none.addEventListener('click', () => { chosen.clear(); boxes().forEach(box => mark(box, false)); update(); });
    list.addEventListener('click', event => {
        const box = event.target.closest('.rule-select');
        if (!box || busy) return;
        const items = boxes(), index = items.indexOf(box), from = items.indexOf(last);
        // Shift selects everything between this rule and the previous choice.
        const range = event.shiftKey && from >= 0 ? items.slice(Math.min(from, index), Math.max(from, index) + 1) : [box];
        const { checked } = box;
        range.forEach(item => mark(item, checked));
        last = box;
        update();
    });
    remove.addEventListener('click', async () => {
        if (busy || !chosen.size || !requireRulesWritable()) return;
        const ids = [...chosen], known = revision;
        const shown = new Set(boxes().map(box => Number(box.value)));
        const hidden = ids.filter(id => !shown.has(id)).length;
        const left = entries.some(entry => !['comment', 'empty'].includes(entry.type) && !chosen.has(entry.id));
        const question = [I18n.msg`Remove the selected rules (${ids.length})?`,
            hidden ? I18n.msg`Not shown in the current search: ${hidden}.` : '',
            left ? '' : I18n.t('No filter rules remain. The default action of the filter then applies to every destination.'),
            I18n.t('You can undo this under History.')].filter(Boolean);
        if (!await showConfirmModal(question.map(line => `<p>${escapeHtml(line)}</p>`).join(''))) return;
        busy = true;
        update();
        const result = await apiRequest('/api/entries/remove', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ entry_ids: ids, revision: known })
        }, { timeoutSeconds: 30 });
        busy = false;
        if (result.ok && result.data?.success) {
            show(false);
            showToast('success', I18n.t('Verwijderd'), I18n.msg`Rules removed: ${ids.length}.`);
            pollTinyproxyStatus(10, I18n.t('Config herladen'), I18n.t('Tinyproxy config is herladen'));
        } else {
            showToast('error', I18n.t('Fout bij verwijderen'), I18n.t(result.error || 'Onbekende fout'));
            update();
        }
        loadEntriesDebounced(500);
    });
    for (const [button, active] of [[off, false], [on, true]]) {
        button.addEventListener('click', async () => {
            // Comments and rules that already have this state stay as they are.
            const ids = entries.filter(entry => chosen.has(entry.id) && entry.state && (entry.state === 'off') === active).map(entry => entry.id);
            if (busy || !ids.length || !requireRulesWritable()) return;
            const known = revision;  // The list can change while the question is open, and then these numbers mean other rules.
            const left = active || entries.some(entry => entry.state && entry.state !== 'off' && !ids.includes(entry.id));
            if (!left && !await showConfirmModal(`<p>${escapeHtml(I18n.msg`Switch off the selected rules (${ids.length})?`)}</p>`
                + `<p>${escapeHtml(I18n.t('No filter rules remain. The default action of the filter then applies to every destination.'))}</p>`)) return;
            busy = true;
            update();
            const done = await switchRules(ids, active, known);
            busy = false;
            if (done) show(false);
            else update();
        });
    }
    window.addEventListener('proxypermit:rules-shown', decorate);
})();
