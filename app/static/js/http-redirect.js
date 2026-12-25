'use strict';

// The redirect from http:// to https://. The service on port 80 starts a moment after saving.
(() => {
    const card = document.getElementById('http-redirect');
    if (!card) return;
    const { t } = I18n;
    const message = document.getElementById('redirectMessage');
    let enabled = false;

    const feature = settingsFeature(card);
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
        if (!response.ok || !data) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
        return data;
    }

    function show(data) {
        const state = document.getElementById('redirectState'), name = location.hostname;
        enabled = data.enabled;
        state.dataset.state = enabled && (data.error || data.obstacle) ? 'error' : '';
        if (!enabled) state.textContent = data.obstacle ? t(data.obstacle) : t('Off. The address without https gives no answer.');
        else if (data.error || data.obstacle) state.textContent = t(data.error || data.obstacle);
        else if (!data.listening) state.textContent = t('On, but the service has not started yet. Reload this page in a moment.');
        else state.textContent = I18n.msg`Active: ${`http://${name}`} leads to ${`https://${name}${data.port === 443 ? '' : `:${data.port}`}`}. If the page stays away, allow TCP port 80 in the firewall.`;
        feature.show(enabled, { available: enabled || !data.obstacle, direct: { label: enabled ? 'Turn off' : 'Turn on', run: change } });
    }

    async function change() {
        say();
        try {
            let data = await withPassword(t('From http:// to https://'), proof => request({ enabled: !enabled, ...proof }));
            if (!data) return;
            for (let attempt = 0; data.enabled && !data.listening && !data.error && attempt < 8; attempt += 1) {
                say(t('Bezig...'));
                await wait(1000);
                data = await request();
            }
            show(data);
            say(t(data.enabled ? 'Saved.' : 'The redirect is off.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        }
    }
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
