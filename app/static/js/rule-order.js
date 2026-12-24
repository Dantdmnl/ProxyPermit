'use strict';

// Change the order of the rules: drag with a mouse, finger or pen, or press the arrow keys on the handle.
(() => {
    const list = document.getElementById('entriesList'), status = document.getElementById('orderStatus');
    if (!list || !status) return;
    const SETTLE = 600;  // Several key presses in a row are saved as one change.
    let state = 'idle';  // idle, moved (not saved yet), saving or reloading
    let dragged = null, pointer = null, over = null, pointerY = 0, scroller = null, saveTimer = null, endedAt = 0;

    const cardOf = target => target?.closest?.('#entriesList .rule-card') || null;
    const handleOf = target => target?.closest?.('#entriesList .entry-drag-handle') || null;
    const idOf = card => Number(card.dataset.entryId);
    const indexOf = id => entries.findIndex(entry => entry.id === id);
    const focusHandle = id => list.querySelector(`.rule-card[data-entry-id="${id}"] .entry-drag-handle`)?.focus();

    function mark(card) {
        if (card === over) return;
        over?.classList.remove('drop-before', 'drop-after');
        over = card && idOf(card) !== dragged ? card : null;
        over?.classList.add(indexOf(dragged) < indexOf(idOf(over)) ? 'drop-after' : 'drop-before');
    }
    // Moving down places the rule after the target, moving up places it before the target.
    function move(id, targetId) {
        const from = indexOf(id), to = indexOf(targetId);
        if (from < 0 || to < 0 || from === to) return false;
        entries.splice(to, 0, ...entries.splice(from, 1));
        filterEntries();
        status.textContent = I18n.msg`Position ${to + 1} of ${entries.length}`;
        return true;
    }
    async function save() {
        saveTimer = null;
        state = 'saving';
        try {
            const response = await fetchWithTimeout('/api/entries/reorder', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ entry_ids: entries.map(entry => entry.id), revision: entriesRevision, auto_restart: false })
            }, 10);
            const data = await response.json();
            if (!data.success) throw new Error(data.error || 'Onbekende fout');
        } catch (error) {
            showToast('error', I18n.t('Volgorde niet opgeslagen'), I18n.t(error.message));
        }
        // The server numbers rules by position, so the next change needs the new list.
        state = 'reloading';
        while (isLoadingEntries) await new Promise(resolve => setTimeout(resolve, 50));
        const focused = handleOf(document.activeElement), index = focused ? indexOf(idOf(cardOf(focused))) : -1;
        await loadEntries();
        if (index >= 0 && document.activeElement === document.body && entries[index]) focusHandle(entries[index].id);
        state = 'idle';
    }

    // Scroll the list, and then the page, while a rule is held near an edge.
    function scroll() {
        const box = list.getBoundingClientRect(), zone = 80;
        const top = Math.max(box.top, 0) + zone - pointerY, bottom = pointerY - Math.min(box.bottom, innerHeight) + zone;
        const distance = Math.max(top, bottom);
        if (distance > 0) {
            const step = Math.min(300, 3 + distance * distance / 90) * (top > bottom ? -1 : 1), before = list.scrollTop;
            list.scrollTop += step;
            if (list.scrollTop === before && (step < 0 ? box.top < 0 : box.bottom > innerHeight)) scrollBy(0, step);
        }
        if (pointer) follow();
    }
    function start(card) {
        dragged = idOf(card);
        card.classList.add('dragging');
        scroller = setInterval(scroll, 16);
    }
    function finish(targetId = null) {
        const id = dragged;
        clearInterval(scroller);
        mark(null);
        if (pointer) {
            pointer.card.classList.remove('lifted');
            pointer.card.style.translate = '';
            pointer.card.draggable = true;
        }
        list.querySelector('.dragging')?.classList.remove('dragging');
        dragged = pointer = null;
        endedAt = Date.now();
        if (targetId !== null && requireRulesWritable() && move(id, targetId)) save();
        else loadEntriesDebounced(0);  // A refresh may have been skipped while the rule was held.
    }

    list.addEventListener('dragstart', event => {
        const card = cardOf(event.target);
        if (!card) return;
        if (pointer || state !== 'idle' || !requireRulesWritable()) { event.preventDefault(); return; }
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', card.querySelector('.rule-title').textContent);
        pointerY = event.clientY;
        start(card);
    });
    list.addEventListener('dragover', event => {
        if (dragged === null) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = 'move';
        pointerY = event.clientY;
        mark(cardOf(event.target));
    });
    list.addEventListener('drop', event => {
        if (dragged === null) return;
        event.preventDefault();
        finish(over ? idOf(over) : null);
    });
    list.addEventListener('dragend', () => { if (dragged !== null) finish(); });

    // Touchscreens and pens: the handle moves the rule at once, the rest of the card still scrolls the page.
    function follow() {
        const moved = pointerY - pointer.startY + list.scrollTop - pointer.listTop + scrollY - pointer.pageTop;
        pointer.card.style.translate = `0 ${moved}px`;
        mark(cardOf(document.elementFromPoint(pointer.x, pointerY)));
    }
    list.addEventListener('pointerdown', event => {
        const handle = handleOf(event.target);
        if (!handle || event.pointerType === 'mouse' || pointer || dragged !== null || state !== 'idle' || !rulesWritable()) return;
        const card = cardOf(handle);
        card.draggable = false;
        pointer = { id: event.pointerId, card, x: event.clientX, startY: event.clientY, listTop: list.scrollTop, pageTop: scrollY };
        pointerY = event.clientY;
        handle.setPointerCapture(event.pointerId);
    });
    list.addEventListener('pointermove', event => {
        if (event.pointerId !== pointer?.id) return;
        pointerY = event.clientY;
        if (dragged === null) {
            if (Math.abs(pointerY - pointer.startY) < 6) return;
            start(pointer.card);
            pointer.card.classList.add('lifted');
        }
        follow();
    });
    function release(event, drop) {
        if (event.pointerId !== pointer?.id) return;
        if (dragged !== null) finish(drop && over ? idOf(over) : null);
        else { pointer.card.draggable = true; pointer = null; }
    }
    list.addEventListener('pointerup', event => release(event, true));
    list.addEventListener('pointercancel', event => release(event, false));

    function explain() {
        if (requireRulesWritable()) showToast('info', I18n.t('Change the order'), I18n.t('Drag the handle, or press the arrow keys on it.'));
    }
    list.addEventListener('click', event => { if (handleOf(event.target) && Date.now() - endedAt > 400) explain(); });
    list.addEventListener('keydown', event => {
        const handle = handleOf(event.target);
        if (!handle || event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); explain(); return; }
        const cards = [...list.querySelectorAll('.rule-card')], at = cards.indexOf(cardOf(handle));
        const target = { ArrowUp: at - 1, ArrowDown: at + 1, Home: 0, End: cards.length - 1 }[event.key];
        if (target === undefined) return;
        event.preventDefault();
        if (dragged !== null || !['idle', 'moved'].includes(state) || !requireRulesWritable() || !cards[target]) return;
        const id = idOf(cards[at]);
        if (!move(id, idOf(cards[target]))) return;
        focusHandle(id);
        state = 'moved';
        clearTimeout(saveTimer);
        saveTimer = setTimeout(save, SETTLE);
    });

    // A refresh in between would undo a change that is not saved yet.
    window.RuleOrder = Object.freeze({ busy: () => dragged !== null || state === 'moved' || state === 'saving' });
})();
