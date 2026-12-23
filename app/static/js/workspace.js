'use strict';

// Command palette, and an explanation for functions that are planned but not built yet.
(() => {
    const palette = document.getElementById('commandPalette');
    const planned = document.getElementById('plannedDialog');
    const input = document.getElementById('commandInput');
    const list = document.getElementById('commandList');
    const status = document.getElementById('commandStatus');
    const options = [...list.querySelectorAll('[role=option]')];
    const search = document.createElement('li');
    let active = -1;

    search.id = 'commandRuleSearch';
    search.className = 'command-option';
    search.setAttribute('role', 'option');
    search.hidden = true;
    search.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#i-search"/></svg><span class="command-label"></span>';
    list.append(search);
    options.forEach((option, index) => { option.id = 'command-' + index; });

    const visible = () => [...options, search].filter(option => !option.hidden);

    function select(index) {
        const items = visible();
        active = items.length ? (index + items.length) % items.length : -1;
        [...options, search].forEach(option => option.setAttribute('aria-selected', String(option === items[active])));
        if (active < 0) input.removeAttribute('aria-activedescendant');
        else {
            input.setAttribute('aria-activedescendant', items[active].id);
            items[active].scrollIntoView({ block: 'nearest' });
        }
    }

    function update() {
        const text = input.value.trim();
        const words = text.toLowerCase().split(/\s+/).filter(Boolean);
        for (const option of options) {
            const haystack = `${option.textContent} ${option.dataset.keywords}`.toLowerCase();
            option.hidden = !words.every(word => haystack.includes(word));
        }
        search.hidden = !text;
        search.querySelector('.command-label').textContent = I18n.msg`Search filter rules for “${text}”`;
        status.textContent = visible().length ? '' : status.dataset.empty;
        select(0);
    }

    function openPalette() {
        // Another modal window may hold unsaved input; leave it alone.
        if (palette.open || document.querySelector('dialog:modal, .modal.show')) return;
        input.value = '';
        update();
        palette.showModal();
        input.focus();
    }

    function visit(href) {
        // A real link keeps the existing offline and unsaved-change protection.
        const link = document.createElement('a');
        link.href = href;
        link.hidden = true;
        document.body.append(link);
        link.click();
        link.remove();
    }

    function showPlanned(key) {
        const feature = document.querySelector(`template[data-planned-feature="${CSS.escape(key)}"]`);
        if (!feature || planned.open) return;
        document.getElementById('plannedTitle').textContent = feature.dataset.title;
        document.getElementById('plannedBody').replaceChildren(feature.content.cloneNode(true));
        document.getElementById('plannedRoadmap').href = feature.dataset.roadmap;
        planned.showModal();
    }

    function searchRules(text) {
        const field = document.getElementById('searchInput');
        if (!field) return visit('/#search=' + encodeURIComponent(text));
        field.value = text;
        field.dispatchEvent(new Event('input', { bubbles: true }));
        document.getElementById('filter-rules').scrollIntoView({ block: 'start' });
        field.focus({ preventScroll: true });
    }

    function run(option) {
        const text = input.value.trim();
        palette.close();
        if (option === search) return searchRules(text);
        if (option.dataset.planned) return showPlanned(option.dataset.planned);
        const target = option.dataset.target && document.querySelector(option.dataset.target);
        if (target) return target.click();
        visit(option.dataset.href || '/#do=' + option.dataset.action);
    }

    input.addEventListener('input', update);
    input.addEventListener('keydown', event => {
        const items = visible();
        if (event.key === 'ArrowDown') select(active + 1);
        else if (event.key === 'ArrowUp') select(active - 1);
        else if (event.key === 'Enter' && !event.isComposing && items[active]) run(items[active]);
        else return;
        event.preventDefault();
    });
    list.addEventListener('click', event => {
        const option = event.target.closest('[role=option]');
        if (option) run(option);
    });
    protectDialogDismiss(palette, [document.getElementById('commandClose')], () => false, () => false);
    protectDialogDismiss(planned, planned.querySelectorAll('[data-close-planned]'), () => false, () => false);

    document.querySelectorAll('[data-open-palette]').forEach(button => button.addEventListener('click', openPalette));
    document.addEventListener('click', event => {
        const trigger = event.target.closest('button[data-planned]');
        if (trigger) showPlanned(trigger.dataset.planned);
    });
    document.addEventListener('keydown', event => {
        if (event.key.toLowerCase() !== 'k' || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
        event.preventDefault();
        openPalette();
    });

    // Requests from another page arrive in the fragment. They only open a window or fill the search field.
    function followFragment() {
        const field = document.getElementById('searchInput');
        const [name, value = ''] = location.hash.slice(1).split('=');
        if (!field || !['do', 'search'].includes(name)) return;
        history.replaceState(null, '', location.pathname + location.search);
        if (name === 'do') {
            const option = options.find(item => item.dataset.action === value);
            if (option) document.querySelector(option.dataset.target)?.click();
            return;
        }
        try { searchRules(decodeURIComponent(value)); } catch { /* Ignore a malformed fragment. */ }
    }
    window.addEventListener('hashchange', followFragment);
    if (document.readyState === 'complete') followFragment();
    else window.addEventListener('load', followFragment);
})();
