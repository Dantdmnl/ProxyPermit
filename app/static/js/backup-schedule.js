'use strict';

// Automatic backups. The server makes and sends them; this page holds the settings and shows the result.
(() => {
    const card = document.getElementById('backup-schedule'), form = document.getElementById('scheduleForm');
    if (!form) return;
    const { t } = I18n;
    const find = id => document.getElementById(id);
    const fields = form.elements, message = find('scheduleMessage'), area = find('scheduleFields');
    let revision = '', saved = null, last = null, hostKey = '', checked = '', busy = false;

    // Monday first, as the server counts.
    for (let day = 0; day < 7; day += 1) fields.weekday.add(new Option(new Intl.DateTimeFormat(I18n.tag, { weekday: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2024, 0, 1 + day))), day));
    for (let hour = 0; hour < 24; hour += 1) fields.hour.add(new Option(String(hour).padStart(2, '0') + ':00', hour));

    const feature = settingsFeature(card, { step: 'backup', begin() { fields.enabled.checked = true; update(); }, restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const moment = seconds => new Date(seconds * 1000).toLocaleString(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });

    async function request(path = '', body = null) {
        const response = await fetch('/api/settings/backup-schedule' + path, {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(120000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
        return data;
    }

    const address = () => `${fields.host.value.trim()}:${fields.port.value}`;

    function target() {
        const kind = fields.kind.value;
        if (kind === 'sftp') return { kind, host: fields.host.value.trim(), port: Number(fields.port.value), username: fields.sftpUser.value.trim(), folder: fields.folder.value.trim(), hostKey: checked === address() ? hostKey : '' };
        if (kind === 'webdav') return { kind, url: fields.url.value.trim(), username: fields.davUser.value.trim(), password: fields.davPassword.value };
        return null;
    }

    async function publicKey() {
        if (find('schedulePublicKey').value) return;
        try { find('schedulePublicKey').value = (await request('/key', {})).publicKey; } catch (error) { say(error.message, 'error'); }
    }

    function part(node, visible) {
        node.hidden = !visible;
        for (const field of node.querySelectorAll('input, select, textarea, button')) field.disabled = !visible;
    }

    function update() {
        const enabled = fields.enabled.checked, kind = fields.kind.value;
        area.hidden = area.disabled = !enabled;
        part(find('scheduleWeekday'), fields.every.value === 'week');
        part(find('scheduleSftp'), kind === 'sftp');
        part(find('scheduleWebdav'), kind === 'webdav');
        find('scheduleLocal').hidden = kind !== '';
        const same = saved?.target?.kind === 'webdav' && fields.url.value.trim().replace(/\/+$/, '') === saved.target.url && fields.davUser.value.trim() === saved.target.username;
        fields.davPassword.required = !same;
        fields.davPassword.placeholder = same ? t('Saved') : '';
        fields.passphrase.required = !saved;
        fields.passphrase.placeholder = saved ? t('Saved') : '';
        fields.repeat.required = Boolean(fields.passphrase.value);
        fields.repeat.setCustomValidity(fields.repeat.value === fields.passphrase.value ? '' : t('The passphrases are not the same.'));
        fields.host.setCustomValidity(kind === 'sftp' && enabled && checked !== address() ? t('Check the server first, and compare its fingerprint.') : '');
        if (checked !== address()) find('scheduleFingerprint').textContent = '';
        if (enabled && kind === 'sftp') publicKey();
    }

    function show(data) {
        const { settings, state, files } = data;
        revision = data.revision;
        last = data;
        saved = settings;
        form.reset();
        [hostKey, checked] = ['', ''];
        fields.enabled.checked = Boolean(settings);
        fields.hour.value = 2;
        if (settings) {
            for (const name of ['every', 'weekday', 'hour', 'keep']) fields[name].value = settings[name];
            const place = settings.target;
            fields.kind.value = place?.kind || '';
            if (place?.kind === 'sftp') {
                [fields.host.value, fields.port.value, fields.sftpUser.value, fields.folder.value] = [place.host, place.port, place.username, place.folder];
                [hostKey, checked] = [place.hostKey, address()];
                find('scheduleFingerprint').textContent = I18n.msg`Fingerprint of the server: ${place.fingerprint}`;
            } else if (place) [fields.url.value, fields.davUser.value] = [place.url, place.username];
        }
        const facts = [];
        if (settings) {
            if (state.error) facts.push(t(state.error));
            facts.push(state.made ? I18n.msg`Last backup: ${moment(state.made)}.` : t('No backup has been made yet.'));
            if (settings.target && state.sent) facts.push(I18n.msg`Last copy sent: ${moment(state.sent)}.`);
            facts.push(I18n.msg`Next: ${moment(data.next)}.`);
        }
        find('scheduleState').textContent = facts.join(' ');
        find('scheduleState').dataset.state = state.error ? 'error' : '';
        find('scheduleState').hidden = !settings;
        find('scheduleActions').hidden = !settings;
        const list = find('scheduleFiles');
        list.hidden = !files.length;
        list.querySelector('summary').textContent = I18n.msg`Backups on this server: ${files.length}`;
        list.querySelector('ul').replaceChildren(...files.map(file => {
            const item = document.createElement('li'), link = document.createElement('a');
            link.href = '/api/settings/backup-schedule/files/' + encodeURIComponent(file.name);
            link.download = file.name;
            link.textContent = moment(file.made);
            item.append(link, ` (${Math.max(1, Math.round(file.size / 1024))} KB)`);
            return item;
        }));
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

    form.addEventListener('input', update);
    form.addEventListener('change', update);
    find('schedulePublicKey').addEventListener('focus', event => event.target.select());
    find('scheduleScan').addEventListener('click', () => {
        fields.host.setCustomValidity('');
        if (!fields.host.reportValidity() || !fields.port.reportValidity()) return;
        const place = address();
        during(find('scheduleScan'), 'Bezig...', async () => {
            const data = await request('/server', { host: fields.host.value.trim(), port: Number(fields.port.value) });
            [hostKey, checked] = [data.hostKey, place];
            find('scheduleFingerprint').textContent = I18n.msg`Fingerprint of the server: ${data.fingerprint}` + '\n' + t('Compare it with the one that the backup server shows, for example with: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub');
            update();
            say();
        });
    });
    find('scheduleRun').addEventListener('click', () => during(find('scheduleRun'), 'Making a backup…', async () => {
        const data = await request('/run', {});
        show(data);
        if (data.failed) throw new Error(t(data.failed));
        say(t(data.settings.target ? 'The backup was made and sent.' : 'The backup was made.'), 'success');
    }));
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        say();
        const settings = fields.enabled.checked ? { every: fields.every.value, weekday: Number(fields.weekday.value), hour: Number(fields.hour.value), keep: Number(fields.keep.value), target: target() } : null;
        try {
            const data = await withPassword(t('Automatic backup'), proof => request('', { settings, revision, passphrase: settings ? fields.passphrase.value : '', ...proof }));
            if (!data) return;
            show(data);
            say(t(settings ? 'Saved. Choose "Back up now" to test it.' : 'Automatic backup is off. Existing backups stay on this server.'), 'success');
        } catch (error) {
            say(error.message, 'error');
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
