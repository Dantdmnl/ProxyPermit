'use strict';

// Backup and restore under Settings. The server checks the file, compares it with this node and restores the chosen parts.
(() => {
    const card = document.getElementById('backup');
    if (!card) return;
    const find = id => document.getElementById(id);
    const { t } = I18n;
    const LIMIT = 4 * 1024 * 1024;
    const backup = find('backupForm'), restore = find('restoreForm'), file = find('backupFile');
    const parts = find('restoreParts');
    let content = '', passphrase = '', review = null, busy = false;

    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };
    const say = (text = '', state = '') => { find('backupMessage').textContent = text; find('backupMessage').dataset.state = state; };

    async function post(path, body) {
        let response;
        try {
            response = await fetch('/api/settings/backup' + path, {
                method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(90000),
                headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
                body: JSON.stringify(body),
            });
        } catch {
            throw new Error(t('No answer from the server. Check the connection and try again.'));
        }
        if (response.ok) return response;
        const data = await response.json().catch(() => null);
        const error = new Error(t(data?.error || 'The request failed. Review the system log.'));
        error.passphrase = Boolean(data?.passphrase);
        error.stale = response.status === 409;
        error.status = response.status;
        throw error;
    }

    // One request at a time; the button and the fields stay as they were when it fails.
    async function run(form, output, action) {
        if (busy) return;
        busy = true;
        form.setAttribute('aria-busy', 'true');
        output.textContent = '';
        try {
            await action();
        } catch (error) {
            output.textContent = error.message;
        } finally {
            busy = false;
            form.removeAttribute('aria-busy');
        }
    }

    function part(fieldset, visible) {
        fieldset.hidden = !visible;
        fieldset.disabled = !visible;
    }

    const encrypted = () => backup.elements.kind.value === 'encrypted';
    const contents = [...backup.querySelectorAll('[name=part]')];
    const secret = contents.filter(box => ['notifications', 'connections', 'accounts'].includes(box.value));
    const saved = () => contents.filter(box => box.checked).map(box => box.value);
    let left = new Set(); // Choices that return when the file is encrypted again.
    function choose(event) {
        if (secret.includes(event?.target)) left[event.target.checked ? 'delete' : 'add'](event.target.value);
        for (const box of secret) {
            box.disabled = !encrypted();
            box.checked = encrypted() && !left.has(box.value);
        }
        part(find('backupSecret'), encrypted());
        contents[0].setCustomValidity(saved().length ? '' : t('Choose at least one part.'));
        find('backupPartial').hidden = saved().length === contents.length;
    }
    const compare = () => backup.elements.repeat.setCustomValidity(
        backup.elements.repeat.value === backup.elements.passphrase.value ? '' : t('The passphrases are not the same.'));
    backup.addEventListener('change', choose);
    backup.addEventListener('input', compare);
    find('backupOpen').addEventListener('click', () => {
        backup.reset();
        compare();
        left = new Set();
        choose();
        find('backupError').textContent = '';
        say();
        backup.parentElement.showModal();
    });
    backup.addEventListener('submit', event => {
        event.preventDefault();
        run(backup, find('backupError'), async () => {
            const fields = Object.fromEntries(encrypted() ? new FormData(backup) : []);
            const download = (proof = {}) => post('', { encrypted: encrypted(), parts: saved(), passphrase: fields.passphrase || '', password: '', otp: '', ...proof });
            const response = await (encrypted() ? withPassword(t('Download backup'), download) : download());
            if (!response) return;
            const link = element('a');
            link.href = URL.createObjectURL(await response.blob());
            link.download = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') || '')?.[1] || 'proxypermit-backup.json';
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 60000);
            backup.parentElement.close();
            say(I18n.msg`Backup saved as ${link.download}.`, 'success');
        });
    });

    const names = { rules: t('Filterregels'), lists: t('Filter lists'), proxy: t('Proxyconfiguratie'), branding: t('House style'), notifications: t('Notifications'), connections: t('Connections'), accounts: t('Gebruikers en rollen'), settings: t('Server settings') };
    const connections = { company: t('Company account'), radius: 'RADIUS', metrics: t('Monitoring'), forward: t('Central log server'), devices: t('Automatic device setup'), scripts: t('Access for scripts') };
    const boxes = () => [...parts.querySelectorAll('input[type=checkbox]')];
    const chosen = () => boxes().filter(box => box.checked).map(box => box.value);

    function details(name, value) {
        const box = element('div', 'restore-detail');
        if (value.blocked) box.append(element('p', 'restore-blocked', t(value.blocked)));
        else if (!value.changed && !value.lines?.length) box.append(element('p', '', t('The same as on this node.')));
        else if (value.change) {
            const more = element('details');
            const count = [value.change.addedCount && '+' + value.change.addedCount, value.change.removedCount && '−' + value.change.removedCount];
            more.append(element('summary', '', t('Changes') + ' ' + (count.filter(Boolean).join(' ') || t('Order'))), window.ruleDifference(value.change));
            box.append(more);
        } else if (name === 'branding') box.append(element('p', '', [value.name || t('Default'), value.logo && t('with logo')].filter(Boolean).join(', ')));
        else if (name === 'notifications') box.append(element('p', '', value.channels.map(channel => channel === 'email' ? t('E-mail') : t('Webhook')).join(', ') || t('Uit')));
        else if (name === 'connections') box.append(element('p', '', value.items.map(item => connections[item]).join(', ')), element('p', '', t('People who signed in through these connections sign in again.')));
        else if (name === 'accounts') {
            for (const [key, label] of [['added', t('Added')], ['removed', t('Removed')], ['changed', t('Changed')]]) {
                if (value[key].length) box.append(element('p', '', label + ': ' + value[key].join(', ')));
            }
        } else if (name === 'lists') {
            for (const [key, label] of [['added', t('Added')], ['removed', t('Removed')], ['edited', t('Changed')]]) {
                if (value[key].length) box.append(element('p', '', label + ': ' + value[key].join(', ')));
            }
            box.append(element('p', '', I18n.msg`Exclusions in the backup: ${value.exclusions}`), element('p', '', t('New lists wait for your review after the first download.')));
        } else if (name === 'settings') {
            for (const [lines, text] of [[value.own, t('The console restores these settings:')],
                [value.lines, t('The console cannot change these. Set them in the .env file of this server and restart ProxyPermit:')]]) {
                if (lines.length) box.append(element('p', '', text), element('pre', '', lines.join('\n')));
            }
        }
        if (name === 'accounts') box.append(element('p', '', I18n.msg`Your own account ${value.kept} stays as it is.`));
        if (name === 'proxy' && value.omitted.length && !value.blocked) box.append(element('p', '', t('Proxy passwords are not in this backup; those of this node stay.')));
        if (name === 'rules' && value.needsProxy && !value.blocked && review.parts.proxy) {
            box.append(element('p', 'restore-blocked', t('These rules were made for another filter mode. Restore the proxy settings as well.')));
        }
        return box;
    }

    // Rules for another filter mode would allow what they were meant to block, so they never go without the mode.
    function update(event) {
        const [rules, proxy] = ['rules', 'proxy'].map(name => boxes().find(box => box.value === name));
        if (review?.parts.rules?.needsProxy && proxy && rules.checked && !proxy.checked) {
            if (event?.target === rules && !proxy.disabled) proxy.checked = true;
            else rules.checked = false;
        }
        find('restoreSubmit').disabled = busy || !chosen().length;
    }
    parts.addEventListener('change', update);

    function show(data) {
        const kept = review && chosen();
        review = data;
        const made = new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'long', timeStyle: 'short' }).format(new Date(data.created));
        find('restoreOrigin').textContent = I18n.msg`Made on ${made} on ${data.node} with version ${data.version}.`;
        parts.replaceChildren(...['rules', 'lists', 'proxy', 'branding', 'notifications', 'connections', 'accounts', 'settings'].filter(name => data.parts[name]).map(name => {
            const value = data.parts[name];
            const row = element('div', 'restore-part');
            const label = element('label');
            if (!value.manual) {
                const box = element('input');
                box.type = 'checkbox';
                box.value = name;
                box.disabled = !value.changed || Boolean(value.blocked);
                box.checked = !box.disabled && (!kept || kept.includes(name));
                label.append(box);
            }
            label.append(element('strong', '', names[name]));
            row.append(label, details(name, value));
            return row;
        }));
        const absent = Object.keys(names).filter(name => !data.parts[name]).map(name => names[name]);
        if (absent.length) parts.append(element('p', 'help-text', I18n.msg`Not in this backup: ${absent.join(', ')}.`));
        parts.hidden = false;
        part(find('restoreUnlock'), false);
        const possible = boxes().some(box => !box.disabled);
        part(find('restoreConfirm'), possible);
        find('restoreSubmit').textContent = t('Restore');
        update();
        if (!possible) find('restoreError').textContent = t('There is nothing to restore from this file.');
    }

    async function inspect() {
        show(await (await post('/inspect', { content, passphrase })).json());
    }

    find('backupChoose').addEventListener('click', () => file.click());
    file.addEventListener('change', async () => {
        const [selected] = file.files;
        if (!selected) return;
        say();
        const text = selected.size <= LIMIT ? await selected.text().catch(() => null) : null;
        file.value = '';
        if (text === null) return say(t(selected.size > LIMIT ? 'This backup file is too large.' : 'This file could not be read.'), 'error');
        [content, passphrase, review] = [text, '', null];
        restore.reset();
        find('restoreError').textContent = '';
        find('restoreOrigin').textContent = selected.name;
        find('restoreSubmit').textContent = t('Continue');
        parts.hidden = true;
        part(find('restoreUnlock'), true);
        part(find('restoreConfirm'), false);
        try {
            await inspect();
        } catch (error) {
            if (!error.passphrase) return say(error.message, 'error');
        }
        restore.parentElement.showModal();
    });
    restore.addEventListener('submit', event => {
        event.preventDefault();
        run(restore, find('restoreError'), async () => {
            if (!review) {
                passphrase = restore.elements.passphrase.value;
                return inspect();
            }
            try {
                const done = await withPassword(t('Restore backup'), proof => post('/restore', { content, passphrase, review: review.review, parts: chosen(), confirmed: true, ...proof }));
                if (!done) return;
            } catch (error) {
                if (error.stale) await inspect(); // Show what a restore would do now, with the same choices.
                throw error;
            }
            sessionStorage.setItem('proxypermit-backup-restored', '1');
            location.reload();
        }).then(() => review && update());
    });

    // Passwords and the file itself do not stay behind in a closed dialog.
    for (const form of [backup, restore]) {
        protectDialogDismiss(form.parentElement, form.querySelectorAll('[data-backup-close]'),
            () => [...form.querySelectorAll('input[type=password]')].some(input => input.value), () => busy);
        form.parentElement.addEventListener('close', () => {
            form.reset();
            if (form === restore) [content, passphrase, review] = ['', '', null];
        });
    }
    if (sessionStorage.getItem('proxypermit-backup-restored')) {
        sessionStorage.removeItem('proxypermit-backup-restored');
        say(t('The backup was restored.'), 'success');
        openSettings('backup');
    }
})();
