'use strict';

// Which destinations the filter refused lately, with a rule or an explanation one step away.
(() => {
    const dialog = document.getElementById('blockedDialog');
    if (!dialog) return;
    const find = id => document.getElementById(id);
    const { t } = I18n;
    const period = find('blockedPeriod'), refresh = find('blockedRefresh'), status = find('blockedStatus'), list = find('blockedList'), silent = find('blockedSilent');
    const time = new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    const number = value => value.toLocaleString(I18n.tag);
    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        node.className = className;
        node.textContent = text;
        return node;
    };
    let request = 0;

    function item(entry, mode) {
        const row = element('li', '', ''), about = element('div', 'blocked-about', '');
        about.append(element('code', '', entry.host), element('p', 'history-meta',
            entry.count === 1 ? I18n.msg`Once, ${time.format(entry.last * 1000)}` : I18n.msg`${number(entry.count)} times, last ${time.format(entry.last * 1000)}`));
        row.append(about);
        if (entry.allowed) row.append(element('span', 'blocked-allowed', t('Allowed now')));
        else if (entry.usable) {
            // On an allowlist a rule solves it. A blocklist needs the rule or list that blocks the address.
            const allow = mode === 'allowlist' && rulesWritable();
            const button = element('button', 'button button-secondary', t(allow ? 'Allow…' : 'Why?'));
            button.type = 'button';
            button.setAttribute('aria-label', allow ? I18n.msg`Allow ${entry.host}` : I18n.msg`Why is ${entry.host} blocked?`);
            button.addEventListener('click', () => {
                dialog.close();
                (allow ? window.openRuleFor : window.openRuleCheckFor)(entry.host, open);
            });
            row.append(button);
        } else if (entry.host.includes('/')) about.lastChild.append(' · ' + t('Masked by the privacy setting for IP addresses'));
        return row;
    }

    async function load() {
        const current = ++request;
        refresh.disabled = true;
        status.textContent = t('Laden...');
        try {
            const response = await fetchWithTimeout('/api/filter/blocked?period=' + period.value, {}, 60);
            const data = await parseJsonSafe(response);
            if (current !== request) return;
            if (!response.ok || !data) throw new Error(data?.error || 'Cannot read logs. Check the service configuration.');
            silent.hidden = !data.silent;
            list.replaceChildren(...data.hosts.map(entry => item(entry, data.mode)));
            const shown = data.total > data.hosts.length ? I18n.msg`The ${number(data.hosts.length)} most requested of ${number(data.total)} destinations.` : '';
            const partial = data.partial ? t('There was too much to read; older requests are missing.') : '';
            status.textContent = data.total ? [shown, partial].filter(Boolean).join(' ') : data.silent ? '' : t('No blocked destinations in this period.');
        } catch (error) {
            if (current !== request) return;
            list.replaceChildren();
            status.textContent = t(error.message);
        } finally {
            if (current === request) refresh.disabled = false;
        }
    }

    function open() {
        dialog.showModal();
        load();
    }
    find('openBlocked').addEventListener('click', () => {
        list.replaceChildren();
        silent.hidden = true;
        open();
    });
    period.addEventListener('change', load);
    refresh.addEventListener('click', load);
    protectDialogDismiss(dialog, dialog.querySelectorAll('[data-close-blocked]'), () => false, () => false);
})();
