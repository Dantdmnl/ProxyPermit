'use strict';

// Company sign-in settings. The saved client secret never comes back from the server.
(() => {
    const card = document.getElementById('company'), form = document.getElementById('companyForm');
    if (!form) return;
    const { t } = I18n;
    const fields = form.elements, message = document.getElementById('companyMessage'), area = document.getElementById('companyFields');
    const save = document.getElementById('companySave');
    let revision = '', saved = null;

    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const lines = name => [...new Set(fields[name].value.split('\n').map(line => line.trim()).filter(Boolean))];

    async function request(body = null) {
        const response = await fetch('/api/settings/company', {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(30000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
        return data;
    }

    function update() {
        const on = fields.enabled.checked, same = saved && fields.issuer.value.trim() === saved.issuer && fields.clientId.value.trim() === saved.clientId;
        area.hidden = area.disabled = !on;
        fields.clientSecret.required = on && !same;
        fields.clientSecret.placeholder = same ? t('Saved') : '';
    }

    function show(data) {
        saved = data.settings;
        revision = data.revision;
        form.reset();
        fields.enabled.checked = Boolean(saved);
        fields.redirect.value = data.redirect;
        if (saved) {
            for (const key of ['issuer', 'clientId', 'label', 'claim']) fields[key].value = saved[key];
            for (const role of ['admin', 'manager', 'monitor']) fields[role].value = saved.roles[role].join('\n');
        }
        document.getElementById('companyBadge').hidden = !saved;
        form.hidden = false;
        update();
    }

    form.addEventListener('input', update);
    fields.redirect.addEventListener('focus', () => fields.redirect.select());
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (save.disabled) return;
        save.disabled = true;
        say(t('Checking the identity provider…'));
        const text = name => fields[name].value.trim();
        try {
            show(await request({
                revision, enabled: fields.enabled.checked, issuer: text('issuer'), clientId: text('clientId'), clientSecret: text('clientSecret'),
                label: text('label'), claim: text('claim'), roles: { admin: lines('admin'), manager: lines('manager'), monitor: lines('monitor') },
                password: fields.password.value, otp: fields.otp?.value || '',
            }));
            say(t(saved ? 'Saved. Test it in a private window before you close this one.' : 'Saved. Company sign-in is off.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        } finally {
            save.disabled = false;
            fields.password.value = '';
            if (fields.otp) fields.otp.value = '';
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
