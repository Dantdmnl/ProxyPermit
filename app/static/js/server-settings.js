'use strict';

// Sign-in protection and privacy settings. The form holds the saved values, so a reset returns to them.
(() => {
    const card = document.getElementById('server-settings');
    if (!card) return;
    const { t } = I18n;
    const [dialog, form, error, message] = ['Dialog', 'Form', 'Error', 'Message'].map(name => document.getElementById('serverSettings' + name));
    const fields = [...form.elements].filter(field => /^[A-Z_]+$/.test(field.name));
    const SAVED = 'proxypermit-server-settings-saved';
    let busy = false;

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

    document.getElementById('serverSettingsOpen').addEventListener('click', () => {
        form.reset();
        error.textContent = '';
        depend();
        dialog.showModal();
    });
    form.addEventListener('change', depend);
    protectDialogDismiss(dialog, [document.getElementById('serverSettingsCancel')],
        () => Boolean(form.elements.password.value) || JSON.stringify(fields.map(read)) !== initial, () => busy);
    dialog.addEventListener('close', () => form.reset());
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        const submit = form.querySelector('[type=submit]');
        busy = submit.disabled = true;
        error.textContent = '';
        try {
            const response = await fetch('/api/settings/server', {
                method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(15000),
                headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
                body: JSON.stringify({ values: Object.fromEntries(fields.map(field => [field.name, read(field)])),
                    password: form.elements.password.value, otp: form.elements.otp?.value || '' }),
            }).catch(() => { throw new Error(t('No answer from the server. Check the connection and try again.')); });
            const data = await response.json().catch(() => null);
            if (!response.ok) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
            sessionStorage.setItem(SAVED, '1');
            location.reload();
        } catch (issue) {
            error.textContent = issue.message;
        } finally {
            busy = submit.disabled = false;
        }
    });
    if (sessionStorage.getItem(SAVED)) {
        sessionStorage.removeItem(SAVED);
        message.textContent = t('The settings were saved.');
        card.scrollIntoView();
    }
})();
