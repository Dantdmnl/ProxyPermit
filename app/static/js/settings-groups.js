'use strict';

// Settings show one group at a time. The address names the group or the card, so links, reloading and Back keep working.
(() => {
    const layout = document.getElementById('settingsSections');
    const groups = [...layout.querySelectorAll('.settings-group')], links = [...layout.querySelectorAll('.settings-menu a')];
    const named = hash => groups.find(group => '#' + group.dataset.group === hash);
    const find = hash => { try { return hash.length > 1 && document.getElementById(decodeURIComponent(hash.slice(1))); } catch { return null; } };
    let followed = false;
    layout.classList.add('is-grouped');

    function show(group) {
        groups.forEach(item => { item.hidden = item !== group; });
        for (const link of links) {
            const current = link.hash === '#' + group.dataset.group;
            if (current) link.setAttribute('aria-current', 'true'); else link.removeAttribute('aria-current');
            // On a phone the menu is one row that scrolls sideways.
            if (current && link.parentElement.scrollWidth > link.parentElement.clientWidth) {
                link.parentElement.scrollLeft = link.offsetLeft - link.parentElement.offsetLeft - 12;
            }
        }
        // Another language opens the same group.
        document.querySelectorAll('.locale-switch a').forEach(link => { link.hash = location.hash; });
    }

    function open(first = false) {
        const target = named(location.hash) || find(location.hash), group = target && target.closest('.settings-group');
        // Other addresses, such as the one of the live logs, leave the page as it is.
        if (!first && !group && location.hash.length > 1) return;
        show(group || groups[0]);
        const card = target && target !== group && (target.closest('.settings-panel') || target);
        if (card) card.scrollIntoView(); else if (!first) window.scrollTo(0, 0);
        // The link that was used is in a group that is hidden now.
        if (followed) {
            followed = false;
            const heading = (card || group || groups[0]).querySelector('h2');
            heading.tabIndex = -1;
            heading.focus({ preventScroll: true });
        }
    }

    window.openSettings = id => {
        if (location.hash === '#' + id) open(); else location.hash = id;
    };
    // A recommended step can open the form of its card at once.
    layout.addEventListener('click', event => {
        const link = event.target.closest('.settings-group a[href^="#"]');
        if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
        followed = link.hash !== location.hash;
        if (!('openForm' in link.dataset)) return;
        const card = find(link.hash), button = card.querySelector('[data-setup]');
        if (button.hidden) card.dataset.openForm = 'true';
        else if (button.getAttribute('aria-expanded') === 'false') button.click();
    });
    window.addEventListener('hashchange', () => open());
    open(true);
    settingsStep();
})();

// The count in the menu and the progress follow the steps that are done.
function settingsStep(name = '', done = false) {
    const list = document.querySelector('.steps-list');
    if (!list) return;
    const item = name && list.querySelector(`[data-step="${name}"]`);
    if (item && (item.dataset.done === 'true') !== done) {
        item.dataset.done = String(done);
        const state = item.querySelector('.step-state'), link = item.querySelector('a');
        state.textContent = done ? state.dataset.done : state.dataset.open;
        // The link to a guide stays as it is.
        if (link.dataset.view) link.textContent = done ? link.dataset.view : link.dataset.label;
    }
    const all = list.children.length, ready = list.querySelectorAll('[data-done="true"]').length;
    const progress = document.getElementById('stepsProgress'), count = document.getElementById('stepsOpen');
    const text = ready === all ? progress.dataset.ready : progress.dataset.text.replace('{0}', ready).replace('{1}', all);
    if (progress.textContent !== text) progress.textContent = text;
    document.getElementById('stepsBar').value = ready;
    count.hidden = ready === all;
    count.textContent = all - ready;
    count.setAttribute('aria-label', I18n.msg`Steps to do: ${all - ready}`);
}

// A card for a function that can be off: its state, and a form that opens when someone wants to change it.
// A function without further choices has no form: its button works at once.
function settingsFeature(card, { begin = () => {}, restore, step = '' } = {}) {
    const button = card.querySelector('[data-setup]'), form = document.getElementById(button.getAttribute('aria-controls'));
    const badge = card.querySelector('.settings-header-actions .settings-badge'), choice = form?.querySelector('[data-setup-switch]');
    let on = false, direct = null, sent = false;
    form?.addEventListener('submit', () => { sent = true; });

    function open(visible) {
        // A button that was disabled while saving has lost the focus.
        const focus = document.activeElement, inside = form.contains(focus) || (sent && focus === document.body);
        sent = false;
        form.hidden = !visible;
        button.setAttribute('aria-expanded', String(visible));
        button.textContent = I18n.t(visible ? 'Annuleren' : on ? 'Change' : 'Set up');
        if (inside && !visible) button.focus({ preventScroll: true });
    }
    button.addEventListener('click', () => {
        if (direct) { direct.run(); return; }
        if (!form.hidden) { restore(); return; }
        if (!on) begin();
        open(true);
    });
    return {
        show(active, { available = true, direct: action = null } = {}) {
            on = active;
            direct = action;
            badge.hidden = false;
            badge.dataset.enabled = String(on);
            badge.textContent = I18n.t(on ? 'Aan' : 'Uit');
            // Without a working function there is nothing to turn off yet.
            if (choice) choice.hidden = !on;
            button.hidden = !available;
            if (form) open(false);
            if (direct) {
                button.removeAttribute('aria-expanded');
                button.textContent = I18n.t(direct.label);
            }
            if (step) settingsStep(step, on);
            if (card.dataset.openForm) {
                delete card.dataset.openForm;
                if (available) button.click();
            }
        },
    };
}
