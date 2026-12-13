'use strict';

// Settings card for the release update notice; ProxyPermit never installs updates itself.
(() => {
    const panel = document.getElementById('updates');
    if (!panel) return;
    const button = document.getElementById('updateCheckButton');
    const message = document.getElementById('updateMessage');
    const notes = document.getElementById('updateNotes');
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
    const field = id => document.getElementById(id);

    function render(data) {
        field('updateLatest').textContent = data.latest || '—';
        field('updateSource').textContent = data.host || '—';
        field('updateChecked').textContent = data.checked
            ? new Date(data.checked * 1000).toLocaleString(document.documentElement.lang || undefined) : '—';
        let text = panel.dataset.current;
        if (data.invalidSource) text = panel.dataset.invalid;
        else if (!data.enabled) text = panel.dataset.disabled;
        else if (data.error === 'unreachable' || data.error === 'unavailable') text = panel.dataset.unreachable;
        else if (data.error === 'invalid-response') text = panel.dataset.invalidResponse;
        else if (data.newer) text = panel.dataset.newer.replace('{0}', data.latest);
        message.textContent = text;
        // Only an HTTPS link from the validated release source is shown.
        const link = data.newer && typeof data.url === 'string' && data.url.startsWith('https://') ? data.url : '';
        notes.hidden = !link;
        if (link) notes.href = link; else notes.removeAttribute('href');
        panel.dataset.enabled = String(Boolean(data.enabled));
        button.disabled = !data.enabled;
    }

    function load(request) {
        return request
            .then(response => (response.ok ? response.json() : Promise.reject(response)))
            .then(render)
            .catch(() => { message.textContent = panel.dataset.failed; });
    }

    load(fetch('/api/updates', { credentials: 'same-origin', headers: { Accept: 'application/json' } }));
    button.addEventListener('click', () => {
        button.disabled = true;
        load(fetch('/api/updates/check', {
            method: 'POST', credentials: 'same-origin',
            headers: { Accept: 'application/json', 'X-CSRF-Token': csrf },
        })).finally(() => { button.disabled = panel.dataset.enabled === 'false'; });
    });
})();
