'use strict';

// The file with which devices set up the proxy themselves. The service on port 80 starts a moment after saving.
(() => {
    const card = document.getElementById('device-setup'), form = document.getElementById('devicesForm');
    if (!form) return;
    const { t } = I18n;
    const find = id => document.getElementById(id);
    const fields = form.elements, message = find('devicesMessage'), area = find('devicesFields'), result = find('devicesAddress');
    const address = result.querySelector('input');
    let last = null, busy = false;

    const feature = settingsFeature(card, { begin() { fields.enabled.checked = true; fill(last.suggestion); update(); }, restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

    async function request(body = null) {
        const response = await fetch('/api/settings/device-setup', {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(20000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) {
            const text = data?.line ? t(data.error).replace('{0}', data.line) : t(data?.error || 'The request failed. Review the system log.');
            throw Object.assign(new Error(text), { status: response.status });
        }
        return data;
    }

    const values = () => ({ address: fields.address.value.trim(), direct: fields.direct.value.split('\n'), fallback: fields.fallback.checked });
    function fill(settings) {
        fields.address.value = settings.address;
        fields.direct.value = settings.direct.join('\n');
        fields.fallback.checked = settings.fallback;
    }
    function update() {
        area.hidden = area.disabled = !fields.enabled.checked;
    }

    function show(data) {
        const { settings } = last = data, on = Boolean(settings), state = find('devicesState');
        form.reset();
        fields.enabled.checked = on;
        fill(settings || data.suggestion);
        find('devicesAddressHelp').textContent = I18n.msg`As your devices reach it. Without a port number, the port of Tinyproxy counts: ${data.port}.`;
        const facts = [];
        if (on && data.error) facts.push(t(data.error));
        else if (on && !data.listening) facts.push(t('On, but the service has not started yet. Reload this page in a moment.'));
        else if (on) facts.push(t('Active. If devices cannot reach the address, allow TCP port 80 in the firewall.'));
        if (data.followed) facts.push(t('Node A manages this setting. Change it there.'));
        state.textContent = facts.join(' ');
        state.dataset.state = on && data.error ? 'error' : '';
        state.hidden = !facts.length;
        result.hidden = !on;
        address.value = data.address || '';
        feature.show(on, { available: !data.followed });
        update();
    }

    fields.enabled.addEventListener('change', update);
    address.addEventListener('focus', () => address.select());
    find('devicesCopy').addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(address.value);
            say(t('Gekopieerd'), 'success');
        } catch {
            address.focus(); // Without permission, the selected text can still be copied with the keyboard.
        }
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        say();
        try {
            let data = await withPassword(t('Automatic device setup'), proof => request({ settings: fields.enabled.checked ? values() : null, ...proof }));
            if (!data) return;
            for (let attempt = 0; data.settings && !data.listening && !data.error && attempt < 8; attempt += 1) {
                say(t('Bezig...'));
                await wait(1000);
                data = await request();
            }
            show(data);
            say(t(data.settings ? 'Saved. Devices use new settings after a few minutes, or after a restart of the browser.' : 'Saved. Devices no longer find the proxy settings here.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = false;
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
