'use strict';

// The redirect from http:// to https://. The service on port 80 starts a moment after saving.
(() => {
    const card = document.getElementById('http-redirect'), form = document.getElementById('redirectForm');
    if (!form) return;
    const { t } = I18n;
    const fields = form.elements, message = document.getElementById('redirectMessage'), button = document.getElementById('redirectSave');
    let enabled = false, busy = false;

    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

    async function request(body = null) {
        const response = await fetch('/api/settings/http-redirect', {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(20000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
        return data;
    }

    function show(data) {
        const state = document.getElementById('redirectState'), name = location.hostname;
        enabled = data.enabled;
        document.getElementById('redirectBadge').hidden = !enabled;
        state.dataset.state = enabled && (data.error || data.obstacle) ? 'error' : '';
        if (!enabled) state.textContent = data.obstacle ? t(data.obstacle) : t('Off. The address without https gives no answer.');
        else if (data.error || data.obstacle) state.textContent = t(data.error || data.obstacle);
        else if (!data.listening) state.textContent = t('On, but the service has not started yet. Reload this page in a moment.');
        else state.textContent = I18n.msg`Active: ${`http://${name}`} leads to ${`https://${name}${data.port === 443 ? '' : `:${data.port}`}`}. If the page stays away, allow TCP port 80 in the firewall.`;
        button.textContent = t(enabled ? 'Turn off' : 'Turn on');
        button.className = `button ${enabled ? 'button-secondary' : 'button-primary'}`;
        for (const field of form.querySelectorAll('.company-proof, .settings-actions')) field.hidden = !enabled && Boolean(data.obstacle);
        form.hidden = false;
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        busy = button.disabled = true;
        say(t('Bezig...'));
        try {
            let data = await request({ enabled: !enabled, password: fields.password.value, otp: fields.otp?.value || '' });
            for (let attempt = 0; data.enabled && !data.listening && !data.error && attempt < 8; attempt += 1) {
                await wait(1000);
                data = await request();
            }
            show(data);
            say(t(data.enabled ? 'Saved.' : 'The redirect is off.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = button.disabled = false;
            fields.password.value = '';
            if (fields.otp) fields.otp.value = '';
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
