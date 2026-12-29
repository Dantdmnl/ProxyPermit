'use strict';

// Own rules that no request needed on the last days with traffic, as a selection to check and remove.
(() => {
    const dialog = document.getElementById('unusedDialog');
    if (!dialog) return;
    const [period, select, note, status, list] = ['unusedPeriod', 'unusedSelect', 'unusedNote', 'unusedStatus', 'unusedList'].map(id => document.getElementById(id));
    const record = document.getElementById('unusedRecord');  // Only for who may change the proxy configuration.
    const { t } = I18n;
    const NOTES = {
        silent: { allowlist: 'This proxy does not record which allowed addresses are visited, so the use of rules cannot be counted. With LogLevel Connect it can, but the log then also contains the addresses of devices and the destinations they visit.',
            blocklist: 'This proxy does not record blocked destinations now, so the use of rules cannot be counted. Set LogLevel to Notice to do so.' },
        disabled: 'The filter is off, so no rule is used.',
        urls: 'This proxy filters complete URLs, so the use of rules cannot be counted.'
    };
    // Days are counted in UTC; showing them in another zone could name the day before.
    const date = day => new Date(day * 86400000).toLocaleDateString(I18n.tag, { dateStyle: 'medium', timeZone: 'UTC' });
    let data = null, request = 0, chosen = [];

    function item(rule, entry) {
        const row = document.createElement('li'), about = document.createElement('div'), name = document.createElement('code'), use = document.createElement('p');
        about.className = 'blocked-about';
        name.textContent = entry.domain_hint || entry.display || entry.content;
        use.className = 'history-meta';
        use.textContent = [entry.description, rule.used === null ? I18n.msg`Not used since ${date(rule.seen)}` : I18n.msg`Last used on ${date(rule.used)}`].filter(Boolean).join(' · ');
        about.append(name, use);
        row.append(about);
        return row;
    }
    function render() {
        const known = new Map(entries.map(entry => [entry.id, entry])), days = Number(period.value);
        const unused = data.rules.filter(rule => rule.days >= days && known.has(rule.id));
        const reason = NOTES[data.obstacle];
        note.hidden = !reason;
        note.textContent = reason ? t(reason[data.mode] || reason) : '';
        if (record) {
            record.hidden = data.obstacle !== 'silent';
            record.firstElementChild.hash = data.mode === 'allowlist' ? 'record-connect' : 'record-notice';
        }
        list.replaceChildren(...unused.map(rule => item(rule, known.get(rule.id))));
        chosen = unused.map(rule => rule.id);
        select.hidden = !chosen.length || !rulesWritable();
        select.textContent = chosen.length === 1 ? t('Select this rule') : I18n.msg`Select these ${chosen.length} rules`;
        status.textContent = unused.length ? ''
            : data.counted < days ? data.obstacle && !data.counted ? '' : I18n.msg`ProxyPermit has counted ${data.counted} days with traffic. Choose a shorter period, or look again later.`
            : t('Every rule was used in this period.');
    }
    async function load() {
        const current = ++request;
        data = null;
        list.replaceChildren();
        select.hidden = note.hidden = true;
        if (record) record.hidden = true;
        status.textContent = t('Laden...');
        try {
            const response = await fetchWithTimeout('/api/filter/usage', {}, 30);
            const answer = await parseJsonSafe(response);
            if (current !== request) return;
            if (!response.ok || !answer) throw new Error(answer?.error || 'The filter rules could not be read.');
            // The numbers of rules only mean something in the list they came from.
            if (answer.rules.length && answer.revision !== entriesRevision) throw new Error('The rules have changed. Close this window and open it again.');
            data = answer;
            render();
        } catch (error) {
            if (current === request) status.textContent = t(error.message);
        }
    }

    document.getElementById('openUnused').addEventListener('click', () => {
        dialog.showModal();
        load();
    });
    period.addEventListener('change', () => { if (data) render(); });
    select.addEventListener('click', () => {
        if (!requireRulesWritable()) return;
        dialog.close();
        window.selectRules(chosen);
    });
    protectDialogDismiss(dialog, dialog.querySelectorAll('[data-close-unused]'), () => false, () => false);
})();
