'use strict';

// Access for scripts. A new token comes back once, right after it was made.
(() => {
    const card = document.getElementById('script-access'), form = document.getElementById('tokensForm');
    if (!form) return;
    const { t } = I18n;
    const find = id => document.getElementById(id);
    const list = find('tokensList'), message = find('tokensMessage'), fresh = find('tokensNew'), secret = fresh.querySelector('input');
    let last = null;

    const feature = settingsFeature(card, { begin: () => say(), restore() { say(); show(last); } });
    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const day = seconds => new Date(seconds * 1000).toLocaleDateString(I18n.tag, { dateStyle: 'medium' });

    async function request(body = null) {
        const response = await fetch('/api/settings/tokens', {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(20000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Object.assign(new Error(t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
        return data;
    }

    function row(token) {
        const item = document.createElement('li'), text = document.createElement('div'), name = document.createElement('strong'), facts = document.createElement('small');
        const ended = token.expires !== null && token.expires * 1000 <= Date.now(), remove = document.createElement('button');
        name.textContent = token.name;
        facts.textContent = [
            t(token.access === 'rules' ? 'Read and change filter rules' : 'Only read'),
            token.expires === null ? t('no end date') : ended ? I18n.msg`expired on ${day(token.expires)}` : I18n.msg`valid until ${day(token.expires)}`,
            token.used ? I18n.msg`last used on ${day(token.used)}` : t('never used'),
            I18n.msg`made by ${token.by}`,
            ...(token.networks.length ? [I18n.msg`only from ${token.networks.join(', ')}`] : []),
        ].join(' · ');
        item.dataset.state = ended ? 'expired' : '';
        remove.type = 'button';
        remove.className = 'button button-danger';
        remove.textContent = t('Verwijderen');
        remove.setAttribute('aria-label', `${t('Verwijderen')} ${token.name}`);
        remove.addEventListener('click', () => change({ action: 'remove', id: token.id }, I18n.msg`Remove token ${token.name}`, 'The token is gone. Scripts that use it no longer have access.'));
        text.append(name, facts);
        item.append(text, remove);
        return item;
    }

    function show(data) {
        last = { ...data, token: null };
        list.replaceChildren(...data.tokens.map(row));
        list.hidden = !data.tokens.length;
        fresh.hidden = !data.token;
        secret.value = data.token || '';
        fresh.querySelector('code').textContent = data.token ? `curl -H 'Authorization: Bearer ${data.token}' ${data.address}/rules` : '';
        form.reset();
        feature.show(data.tokens.length > 0);
        if (data.tokens.length) card.querySelector('[data-setup]').textContent = t('New token');
    }

    async function change(body, title, done) {
        say();
        try {
            const data = await withPassword(title, proof => request({ ...body, ...proof }));
            if (!data) return;
            show(data);
            say(t(done), 'success');
            if (data.token) { secret.focus(); secret.select(); }
        } catch (error) {
            say(error.message, 'error');
        }
    }
    form.addEventListener('submit', event => {
        event.preventDefault();
        const { name, access, days, networks } = form.elements;
        change({ action: 'create', name: name.value.trim(), access: access.value, days: days.value ? Number(days.value) : null, networks: networks.value.split('\n') },
            t('Create token'), 'The token is ready.');
    });
    secret.addEventListener('focus', () => secret.select());
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
