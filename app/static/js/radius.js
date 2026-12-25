'use strict';

// RADIUS settings. The saved shared secrets never come back from the server.
(() => {
    const card = document.getElementById('radius'), form = document.getElementById('radiusForm');
    if (!form) return;
    const { t } = I18n;
    const fields = form.elements, message = document.getElementById('radiusMessage'), area = document.getElementById('radiusFields');
    const testButton = document.getElementById('radiusTest'), results = document.getElementById('radiusResults');
    const roles = { admin: t('Systeembeheerder'), manager: t('Proxybeheerder'), monitor: t('Monitor') };
    let revision = '', saved = null, last = null, busy = false;

    const feature = settingsFeature(card, { begin() { fields.enabled.checked = true; update(); }, restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const text = name => fields[name].value.trim();
    const lines = name => [...new Set(fields[name].value.split('\n').map(line => line.trim()).filter(Boolean))];

    async function request(path = '', body = null) {
        const seconds = 20 + 2 * (Number(fields.wait.value) || 5);
        const response = await fetch('/api/settings/radius' + path, {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(seconds * 1000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
        return data;
    }

    const values = () => ({
        enabled: fields.enabled.checked, attribute: fields.attribute.value, wait: Number(fields.wait.value),
        servers: [1, 2].filter(number => number === 1 || text('address2')).map(number => ({
            address: text('address' + number), port: Number(fields['port' + number].value), secret: fields['secret' + number].value })),
        roles: { admin: lines('admin'), manager: lines('manager'), monitor: lines('monitor') },
    });

    function update() {
        area.hidden = area.disabled = !fields.enabled.checked;
        for (const number of [1, 2]) {
            const address = text('address' + number).toLowerCase(), port = Number(fields['port' + number].value), secret = fields['secret' + number];
            const known = saved?.servers.some(server => server.address === address && server.port === port);
            secret.required = Boolean(address) && !known;
            secret.placeholder = known ? t('Saved') : '';
        }
    }

    function show(data) {
        last = data;
        saved = data.settings;
        revision = data.revision;
        form.reset();
        fields.enabled.checked = Boolean(saved);
        if (saved) {
            saved.servers.forEach((server, index) => {
                fields['address' + (index + 1)].value = server.address;
                fields['port' + (index + 1)].value = server.port;
            });
            for (const key of ['attribute', 'wait']) fields[key].value = saved[key];
            for (const role of Object.keys(roles)) fields[role].value = saved.roles[role].join('\n');
        }
        results.replaceChildren();
        feature.show(Boolean(saved));
        update();
    }

    async function during(button, action) {
        if (busy) return;
        busy = button.disabled = true;
        try {
            await action();
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = button.disabled = false;
        }
    }

    function result(item) {
        const row = document.createElement('li'), name = document.createElement('strong'), detail = document.createElement('span');
        row.dataset.state = item.error || !item.accepted ? 'error' : item.role ? 'success' : 'warning';
        name.textContent = item.server;
        detail.textContent = item.error ? t(item.error) : !item.accepted ? t('The server refused this name and password.')
            : item.role ? I18n.msg`Accepted. Role: ${roles[item.role]}.`
                : item.values.length ? I18n.msg`Accepted, but none of these values gives a role: ${item.values.join(', ')}`
                    : t('Accepted, but the answer contains no usable value for the role. Check the attribute on the server.');
        row.append(name, detail);
        return row;
    }

    form.addEventListener('input', update);
    testButton.addEventListener('click', () => {
        // Only what the test needs has to be filled in.
        for (const field of area.elements) if (field.willValidate && !field.checkValidity()) { field.reportValidity(); return; }
        const missing = ['testName', 'testPassword'].find(name => !fields[name].value.trim());
        if (missing) { fields[missing].focus(); say(t('Enter the name and password of a test user.'), 'error'); return; }
        during(testButton, async () => {
            results.replaceChildren();
            say(t('Waiting for the RADIUS server…'));
            const data = await request('/test', { ...values(), testName: text('testName'), testPassword: fields.testPassword.value });
            say();
            results.replaceChildren(...data.results.map(result));
        });
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        say();
        try {
            const data = await withPassword('RADIUS', proof => request('', { ...values(), revision, ...proof }));
            if (!data) return;
            show(data);
            say(t(saved ? 'Saved. Sign in with a RADIUS user in a private window before you close this one.' : 'Saved. RADIUS is off.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        }
    });
    // Enter in a test field runs the test instead of saving.
    for (const name of ['testName', 'testPassword']) fields[name].addEventListener('keydown', event => {
        if (event.key === 'Enter') { event.preventDefault(); testButton.click(); }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
