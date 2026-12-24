'use strict';

// Recent sign-ins: everyone for system administrators, otherwise your own.
(() => {
    const list = document.getElementById('signInList');
    if (!list) return;
    const message = document.getElementById('signInMessage');
    const note = document.getElementById('signInNote');
    const failedOnly = document.getElementById('signInFailed');
    const more = document.getElementById('signInMore');
    const time = new Intl.DateTimeFormat(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    const reasons = new Map([
        ['login_failed', I18n.t('Sign-in failed')], ['login_rejected', I18n.t('Sign-in failed')],
        ['token_consume_failed', I18n.t('Sign-in failed')], ['login_blocked', I18n.t('Blocked after too many attempts')],
        ['totp_blocked', I18n.t('Blocked after too many attempts')]
    ]);
    let items = [];
    let shown = 10;

    function cell(className, text) {
        const node = document.createElement('span');
        node.className = className;
        node.textContent = text;
        return node;
    }

    function row(item) {
        const node = document.createElement('li');
        node.dataset.result = item.success ? 'success' : 'failed';
        const who = document.createElement('div');
        who.append(cell('sign-in-user', item.user || I18n.t('Unknown username')), cell('sign-in-result', item.success ? I18n.t('Signed in') : reasons.get(item.event)));
        if (item.removed) who.append(cell('settings-badge', I18n.t('Removed account')));
        const where = document.createElement('div');
        const address = document.createElement('code');
        address.textContent = item.address || I18n.t('Address not recorded');
        where.append(address);
        const detail = [item.name, item.client, item.method === 'local+totp' ? '2FA' : item.method === 'RADIUS' ? 'RADIUS' : ''].filter(Boolean).join(' · ');
        if (detail) where.append(cell('sign-in-detail', detail));
        if (item.newAddress) {
            const badge = cell('settings-badge sign-in-new', I18n.t('New address'));
            badge.title = I18n.t('This user did not sign in from this address before within the retained period.');
            where.append(badge);
        }
        const stamp = document.createElement('time');
        stamp.dateTime = item.time;
        stamp.textContent = time.format(new Date(item.time));
        node.append(who, where, stamp);
        return node;
    }

    function render() {
        const visible = items.filter(item => !failedOnly.checked || !item.success);
        list.replaceChildren(...visible.slice(0, shown).map(row));
        more.hidden = visible.length <= shown;
        message.textContent = visible.length ? '' : I18n.t(failedOnly.checked ? 'No failed sign-ins.' : 'No sign-ins recorded.');
    }

    async function load() {
        try {
            const response = await fetch('/api/sign-ins', { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
            const data = response.ok ? await response.json() : null;
            if (!data) throw new Error('Unavailable');
            items = data.items;
            note.textContent = [I18n.msg`Kept for up to ${data.days} days.`,
                data.addressMode === 'masked' ? I18n.t('IP addresses are shortened to their network. A system administrator can record the full address of new sign-ins under Sign-in protection and privacy.')
                    : data.addressMode === 'hash' ? I18n.t('IP addresses are replaced by a code. A system administrator can record the full address of new sign-ins under Sign-in protection and privacy.')
                    : items.some(item => item.address?.includes('/')) ? I18n.t('Full addresses are recorded now. Older sign-ins show only the network, because the rest was never stored.') : '',
                data.partial ? I18n.t('Older sign-ins are in the live logs.') : ''].filter(Boolean).join(' ');
            render();
        } catch {
            message.textContent = I18n.t('Sign-ins could not be read.');
        }
    }

    failedOnly.addEventListener('change', () => { shown = 10; render(); });
    more.addEventListener('click', () => { shown += 20; render(); });
    load();
})();
