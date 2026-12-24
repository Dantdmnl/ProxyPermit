'use strict';

(() => {
    const button = document.querySelector('.shell-toggle');
    const mobile = window.matchMedia('(max-width: 650px)');
    const KEY = 'proxypermit-nav-desktop';

    function apply(expanded) {
        document.documentElement.classList.toggle('shell-collapsed', !expanded);
        button.setAttribute('aria-expanded', String(expanded));
        const label = expanded ? button.dataset.collapse : button.dataset.expand;
        button.setAttribute('aria-label', label);
        button.title = label;
    }

    function restore() {
        let saved = null;
        try { saved = localStorage.getItem(KEY); } catch { /* Storage is optional. */ }
        // On a phone the menu covers half the page, so it is closed until someone opens it.
        apply(!mobile.matches && saved !== 'collapsed');
    }

    button.addEventListener('click', () => {
        const expanded = button.getAttribute('aria-expanded') === 'false';
        apply(expanded);
        if (mobile.matches) return;
        try { localStorage.setItem(KEY, expanded ? 'expanded' : 'collapsed'); } catch { /* Storage is optional. */ }
    });
    mobile.addEventListener('change', restore);
    document.getElementById('shellNavigation').addEventListener('click', event => {
        if (mobile.matches && event.target.closest('a')) apply(false);
    });

    // System administrators see a short notice when a newer release is available.
    const notice = document.getElementById('updateNotice');
    if (notice) {
        fetch('/api/updates', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(response => (response.ok ? response.json() : null))
            .then(data => {
                if (!data || !data.newer || typeof data.latest !== 'string') return;
                const label = notice.dataset.label.replace('{0}', data.latest);
                notice.textContent = label;
                notice.hidden = false;
                // The footer is hidden in a collapsed sidebar and on phones; mark the settings link too.
                const settings = document.querySelector('.shell-nav a[href="/settings"]');
                if (settings) {
                    settings.dataset.update = 'true';
                    settings.setAttribute('aria-label', `${settings.getAttribute('aria-label')}: ${label}`);
                    settings.title = `${settings.title}: ${label}`;
                }
            })
            .catch(() => { /* The notice is optional. */ });
    }
    window.addEventListener('pageshow', event => {
        if (event.persisted) window.location.reload();
    });

    if (window.location.pathname === '/') {
        const overview = document.querySelector('.shell-nav a[href="/"]');
        const rules = document.querySelector('.shell-nav a[href="/#filter-rules"]');
        const markLocation = () => {
            const onRules = window.location.hash === '#filter-rules';
            (onRules ? overview : rules).removeAttribute('aria-current');
            (onRules ? rules : overview).setAttribute('aria-current', onRules ? 'location' : 'page');
        };
        window.addEventListener('hashchange', markLocation);
        markLocation();
    }
    restore();
    button.hidden = false;
})();
