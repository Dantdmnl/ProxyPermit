'use strict';

// Node B can use the accounts of node A. An administrator turns this on at both nodes.
(() => {
    const card = document.getElementById('shared-accounts'), form = document.getElementById('sharingForm');
    if (!form) return;
    const { t } = I18n;
    const fields = form.elements, message = document.getElementById('sharingMessage'), button = document.getElementById('sharingSave');
    const keep = document.getElementById('sharingKeep'), conflicts = document.getElementById('sharingConflicts');
    let enabled = false, busy = false;

    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const moment = seconds => new Date(seconds * 1000).toLocaleString(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });

    async function request(body = null) {
        const response = await fetch('/api/settings/shared-accounts', {
            credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(45000),
            headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': card.dataset.csrf },
            ...(body && { method: 'POST', body: JSON.stringify(body) }),
        }).catch(() => null);
        if (!response) throw new Error(t('No answer from the server. Check the connection and try again.'));
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(t(data?.error || 'The request failed. Review the system log.'));
        return data;
    }

    function description(data) {
        if (!data.paired) return t('Pair the two nodes first.');
        if (!data.enabled) return t('Off. Each node has its own accounts.');
        if (data.role === 'a') {
            return data.checked ? I18n.msg`Node B last asked for the accounts on ${moment(data.checked)}.`
                : t('On. Turn it on at node B as well.');
        }
        if (data.state === 'not-shared') return t('Node A does not share its accounts. Turn it on there as well.');
        if (data.state === 'unreachable') {
            return `${t('Node A gave no list of accounts. Check that it is on and has the same version of ProxyPermit.')} ${
                data.checked ? t('Accounts received earlier keep working.') : ''}`.trim();
        }
        return data.checked ? I18n.msg`Accounts from node A: ${data.count}. Last checked on ${moment(data.checked)}.` : t('Waiting for node A.');
    }

    function show(data) {
        const state = document.getElementById('sharingState');
        enabled = data.enabled;
        document.getElementById('sharingBadge').hidden = !enabled;
        state.textContent = description(data);
        state.dataset.state = enabled && ['not-shared', 'unreachable'].includes(data.state) ? 'error' : '';
        conflicts.hidden = !(enabled && data.conflicts?.length);
        conflicts.textContent = conflicts.hidden ? '' : I18n.msg`These names also exist on this node, which keeps its own account: ${data.conflicts.join(', ')}`;
        if (keep) keep.hidden = !enabled || !data.count;
        button.textContent = t(enabled ? 'Turn off' : 'Turn on');
        button.className = `button ${enabled ? 'button-secondary' : 'button-primary'}`;
        for (const field of form.querySelectorAll('.company-proof, .settings-actions')) field.hidden = !enabled && !data.paired;
        form.hidden = false;
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        busy = button.disabled = true;
        say(t('Bezig...'));
        try {
            const data = await request({ enabled: !enabled, keep: Boolean(fields.keep?.checked), password: fields.password.value, otp: fields.otp?.value || '' });
            show(data);
            say(t('Saved.'), 'success');
            // The list of accounts above changes on node B.
            if (data.role === 'b') setTimeout(() => { location.hash = 'shared-accounts'; location.reload(); }, 1500);
        } catch (error) {
            say(error.message, 'error');
        } finally {
            busy = button.disabled = false;
            fields.password.value = '';
            if (fields.otp) fields.otp.value = '';
        }
    });
    request().then(data => { say(); show(data); }, error => say(error.message, 'error'));
})();
