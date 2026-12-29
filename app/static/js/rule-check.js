'use strict';

// Ask the server whether the saved rules let an address through.
(() => {
    const dialog = document.getElementById('ruleCheckDialog');
    if (!dialog) return;
    const find = id => document.getElementById(id);
    const { t } = I18n;
    const form = find('ruleCheckForm');
    const address = find('ruleCheckAddress');
    const outcome = find('ruleCheckOutcome');
    const reason = find('ruleCheckReason');
    const rules = find('ruleCheckRules');
    const add = find('ruleCheckAdd');
    const say = spokenBy(find('ruleCheckSpoken'));
    let request = 0;
    let host = '';

    function clear() {
        say();
        request += 1; // An answer that is still on its way belongs to the previous address.
        outcome.textContent = reason.textContent = '';
        delete outcome.dataset.state;
        rules.replaceChildren();
        if (add) add.hidden = true;
    }

    function show(data) {
        host = data.host;
        outcome.dataset.state = data.allowed ? 'allowed' : 'blocked';
        outcome.textContent = data.allowed ? I18n.msg`${host} is allowed.` : I18n.msg`${host} is blocked.`;
        if (data.mode === 'disabled') reason.textContent = t('The filter is off, so every address is allowed.');
        else if (data.listed) {
            // Lists come after the own rules, so both can be the reason.
            const origin = data.lists.length ? I18n.msg`This domain is in the filter lists: ${data.lists.join(', ')}.` : t('This domain is in a subscribed filter list.');
            reason.textContent = data.rules.length ? origin + ' ' + t('Your own matching rules:') : origin;
        } else if (!data.rules.length) reason.textContent = t(data.mode === 'allowlist' ? 'No rule matches, and an allowlist blocks everything else.'
            : 'No rule matches, and a blocklist allows everything else.');
        else reason.textContent = t(data.more ? 'The first matching rules:' : 'Matching rules:');
        // A rule that is off, or outside its hours, is often the answer to "but there is a rule for this".
        const idle = data.idle || [];
        if (idle.length && !data.rules.length) reason.textContent += ' ' + t('A rule for this address does not work now:');
        rules.replaceChildren(...[...data.rules, ...idle].map(rule => {
            const item = document.createElement('li');
            const code = document.createElement('code');
            code.textContent = rule.text;
            item.append(code, ruleNotes(rule));
            return item;
        }));
        if (add) add.hidden = data.mode === 'disabled' || data.rules.length + idle.length > 0 || data.listed || !rulesWritable();
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        clear();
        const current = request;
        reason.textContent = t('Checking…');
        try {
            const response = await fetchWithTimeout('/api/filter/check', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ address: address.value }),
            });
            const data = await parseJsonSafe(response);
            if (current !== request) return;
            reason.textContent = '';
            if (!response.ok || !data) throw new Error(data?.error || 'The address could not be checked. Review the system log.');
            show(data);
            say([outcome, reason, ...rules.children].map(part => part.textContent.trim()).filter(Boolean).join(' '));
        } catch (error) {
            if (current !== request) return;
            outcome.dataset.state = 'error';
            outcome.textContent = t(error.message);
            reason.textContent = '';
            say(outcome.textContent);
        }
    });
    address.addEventListener('input', clear);
    find('openRuleCheck').addEventListener('click', () => {
        form.reset();
        clear();
        // Someone who just searched for a name usually wants to know about that name.
        const searched = document.getElementById('searchInput').value.trim();
        if (/^[^\s*^$\\]+\.[^\s*^$\\]+$/.test(searched)) address.value = searched;
        dialog.showModal();
        address.select();
    });
    let after = null;
    // Explain this address right away; the window that asked for it opens again afterwards.
    window.openRuleCheckFor = (asked, closed) => {
        form.reset();
        clear();
        address.value = asked;
        after = closed;
        dialog.showModal();
        form.requestSubmit();
    };
    dialog.addEventListener('close', () => {
        after?.();
        after = null;
    });
    protectDialogDismiss(dialog, dialog.querySelectorAll('[data-close-check]'), () => false, () => false);
    add?.addEventListener('click', () => {
        const back = after;
        after = null;
        dialog.close();
        window.openRuleFor(host, back);
    });
})();
