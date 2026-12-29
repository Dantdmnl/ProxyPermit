'use strict';

// Notification settings. Saved passwords and webhook addresses never come back from the server.
(() => {
    const card = document.getElementById('notifications');
    if (!card) return;
    const find = id => document.getElementById(id);
    const { t } = I18n;
    const form = find('notifyForm'), message = find('notifyMessage'), badge = find('notifyBadge');
    const fields = form.elements;
    const names = { email: t('E-mail'), webhook: t('Webhook') };
    const ports = { starttls: '587', tls: '465', none: '25' };
    const time = new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    // Monday first, as the server counts.
    for (let day = 0; day < 7; day += 1) fields.summary.add(new Option(new Intl.DateTimeFormat(I18n.tag, { weekday: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2024, 0, 1 + day))), day));
    let revision = '', saved = null, last = null, dirty = false, busy = false;

    const feature = settingsFeature(card, { step: 'notifications', restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };

    async function request(path = '', body = null) {
        const response = await fetch('/api/settings/notifications' + path, {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(60000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
        return data;
    }

    function update() {
        for (const [box, area] of [['useEmail', 'notifyEmail'], ['useWebhook', 'notifyWebhook']]) {
            find(area).hidden = !fields[box].checked;
            find(area).disabled = !fields[box].checked;
        }
        const email = saved?.email, sameServer = email?.hasPassword && email.host === fields.host.value.trim() && String(email.port) === fields.port.value
            && email.security === fields.security.value && email.username === fields.username.value.trim();
        fields.password.placeholder = sameServer ? t('Saved') : '';
        fields.password.required = Boolean(fields.username.value.trim()) && !sameServer;
        fields.url.required = !saved?.webhook;
        fields.url.placeholder = saved?.webhook ? I18n.msg`Saved: ${saved.webhook.host}` : 'https://…';
        find('notifyTest').disabled = busy || dirty || !(saved?.email || saved?.webhook);
        find('notifySummary').disabled = find('notifyTest').disabled || Boolean(last?.summaryRequested);
        find('notifySave').disabled = busy;
        find('notifySilent').hidden = fields.summary.value === '' || last?.refusalsRecorded !== false;
    }

    function show(data) {
        const { settings } = data;
        last = data;
        saved = settings;
        revision = data.revision;
        dirty = false;
        form.reset();
        fields.useEmail.checked = Boolean(settings.email);
        fields.useWebhook.checked = Boolean(settings.webhook);
        if (settings.email) {
            for (const key of ['sender', 'host', 'port', 'security', 'username']) fields[key].value = settings.email[key];
            fields.recipients.value = settings.email.recipients.join(', ');
        }
        if (settings.webhook) fields.format.value = settings.webhook.format;
        for (const box of form.querySelectorAll('[name=topic]')) box.checked = settings.topics.includes(box.value);
        fields.summary.value = settings.summary ?? '';
        fields.language.value = settings.email || settings.webhook ? settings.language : I18n.locale;
        const active = Boolean(settings.email || settings.webhook);
        feature.show(active);
        find('notifyActions').hidden = !active;
        if (active && data.problems.length) {
            badge.dataset.enabled = 'false';
            badge.textContent = I18n.msg`Needs attention: ${data.problems.length}`;
        }
        const lines = [...data.problems.map(problem => t(problem) + '.')];
        if (active && !data.scheduled) lines.push(t('This installation has no automatic check yet. Upgrade it with the installer to receive messages.'));
        else if (active && data.checked) lines.push(I18n.msg`Last check: ${time.format(new Date(data.checked * 1000))}.`);
        if (active && data.nextSummary) lines.push(I18n.msg`Next weekly summary: ${time.format(new Date(data.nextSummary * 1000))}.`);
        for (const [channel, result] of Object.entries(data.delivery)) {
            const when = time.format(new Date(result.time * 1000));
            lines.push(result.error ? I18n.msg`${names[channel]} failed on ${when}: ${t(result.error)}` : I18n.msg`${names[channel]} last sent on ${when}.`);
        }
        if (data.waiting) lines.push(I18n.msg`Messages waiting for another attempt: ${data.waiting}.`);
        find('notifyStatus').textContent = lines.join(' ');
        update();
    }

    async function run(action) {
        if (busy) return;
        busy = true;
        update();
        try {
            await action();
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = false;
            update();
        }
    }

    fields.security.addEventListener('change', () => {
        if (Object.values(ports).includes(fields.port.value)) fields.port.value = ports[fields.security.value];
    });
    form.addEventListener('input', () => { dirty = true; update(); });
    form.addEventListener('change', () => { dirty = true; update(); });
    form.addEventListener('submit', event => {
        event.preventDefault();
        run(async () => {
            say(t('Saving…'));
            const text = name => fields[name].value.trim();
            show(await request('', {
                revision, language: fields.language.value, summary: fields.summary.value === '' ? null : Number(fields.summary.value),
                topics: [...form.querySelectorAll('[name=topic]:checked')].map(box => box.value),
                email: fields.useEmail.checked ? { host: text('host'), port: Number(fields.port.value), security: fields.security.value, username: text('username'),
                    password: fields.password.value, sender: text('sender'), recipients: text('recipients').split(/[\s,;]+/).filter(Boolean) } : null,
                webhook: fields.useWebhook.checked ? { url: text('url'), format: fields.format.value } : null,
            }));
            say(t(saved.email || saved.webhook ? 'Saved. Send a test message to check that it arrives.' : 'Saved. Notifications are off.'), 'success');
        });
    });
    find('notifyTest').addEventListener('click', () => run(async () => {
        say(t('Sending…'));
        const { results } = await request('/test', {});
        const failed = Object.values(results).some(Boolean);
        say(Object.entries(results).map(([channel, error]) => names[channel] + ': ' + (error || t('sent.'))).join(' '), failed ? 'error' : 'success');
    }));
    find('notifySummary').addEventListener('click', () => run(async () => {
        last = await request('/summary', {});  // An open form stays open.
        say(t('The summary is being made. It arrives within a few minutes.'), 'success');
    }));
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
