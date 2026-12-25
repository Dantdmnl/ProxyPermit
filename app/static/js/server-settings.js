'use strict';

// Sign-in protection, privacy and retention. Two cards each open their part of one form.
// The form holds the saved values, so a reset returns to them.
(() => {
    const dialog = document.getElementById('serverSettingsDialog');
    if (!dialog) return;
    const { t } = I18n;
    const [form, error, title] = ['Form', 'Error', 'Title'].map(name => document.getElementById('serverSettings' + name));
    const fields = [...form.elements].filter(field => /^[A-Z_]+$/.test(field.name));
    const SAVED = 'proxypermit-server-settings-saved';
    let busy = false, card = '';

    function read(field) {
        if (field.type === 'checkbox') return String(field.checked);
        return 'minutes' in field.dataset ? String(Math.round(Number(field.value) * 60)) : field.value.trim();
    }
    function depend() {
        const { AUTH_LOGIN_RATE_LIMIT_ENABLED: lockout, AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED: longer, AUTH_LOGIN_MAX_LOCKOUT_SECONDS: longest } = form.elements;
        for (const field of fields.filter(item => item.name.startsWith('AUTH_LOGIN_') && item !== lockout)) field.disabled = !lockout.checked;
        longest.disabled = !lockout.checked || !longer.checked;
    }
    const initial = JSON.stringify(fields.map(read));

    document.querySelectorAll('[data-server-settings]').forEach(button => button.addEventListener('click', () => {
        const panel = button.closest('.settings-panel');
        card = panel.id;
        title.textContent = panel.querySelector('h2').textContent;
        form.reset();
        error.textContent = '';
        form.querySelectorAll('[data-part]').forEach(part => { part.hidden = part.dataset.part !== button.dataset.serverSettings; });
        depend();
        dialog.showModal();
    }));
    form.addEventListener('change', depend);
    protectDialogDismiss(dialog, [document.getElementById('serverSettingsCancel')],
        () => JSON.stringify(fields.map(read)) !== initial, () => busy);
    dialog.addEventListener('close', () => form.reset());
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        error.textContent = '';
        const values = Object.fromEntries(fields.map(field => [field.name, read(field)]));
        try {
            const done = await withPassword(title.textContent, async proof => {
                const response = await fetch('/api/settings/server', {
                    method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(15000),
                    headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': dialog.dataset.csrf },
                    body: JSON.stringify({ values, ...proof }),
                }).catch(() => { throw new Error(t('No answer from the server. Check the connection and try again.')); });
                const data = await response.json().catch(() => null);
                if (!response.ok) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
                return true;
            });
            if (!done) return;
            sessionStorage.setItem(SAVED, card);
            location.reload();
        } catch (issue) {
            error.textContent = issue.message;
        } finally {
            busy = false;
        }
    });
    const saved = document.getElementById(sessionStorage.getItem(SAVED) || '');
    sessionStorage.removeItem(SAVED);
    if (saved) {
        saved.querySelector('[data-server-settings-message]').textContent = t('The settings were saved.');
        openSettings(saved.id);
    }
})();
