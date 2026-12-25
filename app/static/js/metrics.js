'use strict';

// Monitoring access. The token comes back once, right after it was made.
(() => {
    const card = document.getElementById('metrics'), form = document.getElementById('metricsForm');
    if (!form) return;
    const { t } = I18n;
    const message = document.getElementById('metricsMessage'), result = document.getElementById('metricsToken');
    const remove = document.getElementById('metricsRemove');
    let last = null;

    const feature = settingsFeature(card, { restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };

    async function request(body = null) {
        const response = await fetch('/api/settings/metrics', {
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
        last = { ...data, token: null };
        const on = data.created !== null, address = new URL(data.address);
        const made = on && new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'long', timeStyle: 'short' }).format(new Date(data.created * 1000));
        document.getElementById('metricsState').textContent = on ? I18n.msg`On since ${made}. Address: ${data.address}` : t('Off. Nobody can read the measurements.');
        result.hidden = !data.token;
        result.querySelector('input').value = data.token || '';
        result.querySelector('code').textContent = data.token ? [
            'scrape_configs:', '  - job_name: proxypermit', `    scheme: ${address.protocol.slice(0, -1)}`, '    authorization:',
            '      credentials_file: /etc/prometheus/proxypermit.token', '    tls_config:', '      ca_file: /etc/prometheus/proxypermit-ca.pem',
            '    static_configs:', `      - targets: ['${address.host}']`].join('\n') : '';
        // The first token needs no form.
        feature.show(on, { direct: on ? null : { label: 'Create token', run: () => change('create') } });
    }

    async function change(action) {
        say();
        try {
            const data = await withPassword(t('Monitoring'), proof => request({ action, ...proof }));
            if (!data) return;
            show(data);
            say(t(action === 'create' ? 'The token is ready. An earlier token no longer works.' : 'Monitoring is off.'), 'success');
            if (action === 'create') result.querySelector('input').select();
        } catch (error) {
            say(error.message, 'error');
        }
    }
    form.addEventListener('submit', event => {
        event.preventDefault();
        change(event.submitter === remove ? 'remove' : 'create');
    });
    result.querySelector('input').addEventListener('focus', event => event.target.select());
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
