'use strict';

// Sending the audit log to a central log server.
(() => {
    const card = document.getElementById('audit-forward'), form = document.getElementById('forwardForm');
    if (!form) return;
    const { t } = I18n;
    const find = id => document.getElementById(id);
    const fields = form.elements, message = find('forwardMessage'), area = find('forwardFields');
    const ports = { tls: '6514', tcp: '601', udp: '514' };
    const explanations = {
        tls: 'The certificate of the server is checked. This is the best choice.',
        tcp: 'Not encrypted: anyone on the network in between can read the audit log.',
        udp: 'Not encrypted, and nobody notices when a message is lost. Use this only when the server supports nothing else.',
    };
    let revision = '', last = null, busy = false;

    const feature = settingsFeature(card, { begin() { fields.enabled.checked = true; update(); }, restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const moment = seconds => new Date(seconds * 1000).toLocaleString(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });

    async function request(path = '', body = null) {
        const response = await fetch('/api/settings/audit-forward' + path, {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(60000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
        return data;
    }

    const values = () => ({ host: fields.host.value.trim(), port: Number(fields.port.value), protocol: fields.protocol.value,
        ca: fields.protocol.value === 'tls' ? fields.ca.value.trim() : '', newline: fields.newline.checked });

    function update() {
        const protocol = fields.protocol.value;
        area.hidden = area.disabled = !fields.enabled.checked;
        find('forwardProtocolHelp').textContent = t(explanations[protocol]);
        find('forwardCertificate').hidden = protocol !== 'tls';
        find('forwardNewline').hidden = protocol === 'udp';
    }

    function show({ settings, state, ...data }) {
        last = { settings, state, ...data };
        revision = data.revision;
        form.reset();
        fields.enabled.checked = Boolean(settings);
        if (settings) {
            for (const key of ['host', 'port', 'protocol', 'ca']) fields[key].value = settings[key];
            fields.newline.checked = settings.newline;
        }
        const facts = [];
        if (settings) {
            if (state.error) facts.push(t(state.error));
            if (state.waiting) facts.push(I18n.msg`Records waiting: ${state.waiting}.`);
            facts.push(state.sent ? I18n.msg`Last sent: ${moment(state.sent)}.` : t('Nothing has been sent yet. New records follow within a minute.'));
            if (state.lost) facts.push(I18n.msg`Some records expired before they could be sent (${moment(state.lost)}).`);
        }
        find('forwardState').textContent = facts.join(' ');
        find('forwardState').dataset.state = settings && state.error ? 'error' : '';
        find('forwardState').hidden = !settings;
        feature.show(Boolean(settings));
        update();
    }

    async function during(button, text, action) {
        if (busy) return;
        busy = button.disabled = true;
        say(t(text));
        try {
            await action();
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = button.disabled = false;
        }
    }

    form.addEventListener('change', event => {
        // Follow the usual port, unless someone typed another one.
        if (event.target === fields.protocol && Object.values(ports).includes(fields.port.value)) fields.port.value = ports[fields.protocol.value];
        update();
    });
    find('forwardTest').addEventListener('click', () => {
        for (const field of area.elements) if (field.willValidate && !field.checkValidity()) { field.reportValidity(); return; }
        during(find('forwardTest'), 'Sending a test message…', async () => {
            const data = await request('/test', { settings: values() });
            if (data.error) throw new Error(t(data.error));
            say(t(data.protocol === 'udp' ? 'The message was sent. UDP gives no answer, so check whether it arrived on the server.'
                : 'The server accepted the connection. Check whether the message "audit_forward_test" arrived.'), 'success');
        });
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        say();
        try {
            const data = await withPassword(t('Central log server'), proof => request('', { settings: fields.enabled.checked ? values() : null, revision, ...proof }));
            if (!data) return;
            show(data);
            say(t(data.settings ? 'Saved. New audit records are sent every minute.' : 'Saved. The audit log stays on this node.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
