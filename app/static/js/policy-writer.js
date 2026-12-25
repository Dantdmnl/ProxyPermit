'use strict';

// Which HA node manages the filter rules. An administrator can take over on B while A is
// proven off, and settle a conflict on A. The server and the root job check every step again.
(() => {
    const strip = document.getElementById('policyWriter');
    if (!strip) return;
    const find = id => document.getElementById(id);
    const role = find('clusterOverview').dataset.localRole;
    const action = find('policyWriterAction');
    const dialog = find('policyWriterDialog');
    const form = find('policyWriterForm');
    const texts = {
        a: {
            waiting: 'Rules are read only until the cluster confirms that this node manages them.',
            peer: 'Node B took over rule management while this node was away. It returns the rules when it is reachable.',
            returning: 'Node B is returning the filter rules. They are read only until that is done.',
            conflict: 'Both nodes have different changes to the filter rules. A system administrator chooses which rules to keep.',
            unknown: 'It is not certain which node manages the filter rules.'
        },
        b: {
            available: 'Node A is confirmed off. A system administrator can manage the filter rules on this node until it returns.',
            unavailable: 'Rules cannot be managed on this node now.',
            starting: 'This node is taking over rule management…',
            writer: 'This node temporarily manages the filter rules. Node A receives them when it returns.',
            paused: 'Editing is paused: there is no current proof that node A is off.',
            returning: 'Node A is back and is receiving the filter rules. They are read only until that is done.',
            conflict: 'Both nodes have different changes to the filter rules. Open node A to choose which rules to keep.',
            unknown: 'It is not certain which node manages the filter rules.'
        }
    }[role];
    const reasons = {
        'writer-recorded': 'Another takeover is still recorded.',
        'cluster-unconfirmed': 'Quorum and cluster protection are not confirmed on this node.',
        'vip-elsewhere': 'This node does not serve the virtual IP.',
        'peer-unconfirmed': 'Node A is unreachable, but the hypervisor has not confirmed that it is off.',
        maintenance: 'Cluster maintenance is in progress.',
        'no-policy': 'This node has not received any rules from node A yet.',
        'peer-version': 'Node A must first run a version that supports this. Update both nodes when A is available.',
        'pending-changes': 'Finish or discard pending changes on this node first.',
        'local-changes': 'The active rules on this node differ from those received from node A.',
        refused: 'The request was refused. Review the system log.',
        unconfirmed: 'The takeover could not be confirmed. Review the system log.'
    };
    let writer = null;
    let shown = null;
    let busy = false;

    const reason = code => (Object.hasOwn(reasons, code) ? I18n.t(reasons[code]) : '');

    function render() {
        const known = writer && Object.hasOwn(texts, writer.state);
        strip.hidden = !known;
        if (!known) return;
        const parts = [I18n.t(texts[writer.state])];
        if (writer.failed) parts.push(I18n.t('The last takeover did not succeed.'), reason(writer.failed));
        else if (writer.reason) parts.push(reason(writer.reason));
        if (writer.blocked) parts.push(I18n.t('Node A has draft changes. Discard them there under Proxy configuration to continue.'));
        const text = parts.filter(Boolean).join(' ');
        if (find('policyWriterText').textContent !== text) find('policyWriterText').textContent = text;
        strip.dataset.state = ['conflict', 'paused', 'unknown'].includes(writer.state) || writer.failed ? 'attention' : writer.state;
        if (!action) return;
        const label = writer.canTakeOver ? 'Manage rules here'
            : writer.canResolve && writer.state === 'conflict' ? 'Compare and choose'
                : writer.canResolve && writer.state === 'peer' ? 'Continue with the rules of this node' : '';
        action.hidden = !label;
        action.textContent = label && I18n.t(label);
    }

    async function send(url, body) {
        const response = await fetch(url, {
            method: body ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(15000),
            headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json', 'X-CSRF-Token': writer.csrf } : {}) },
            ...(body ? { body: JSON.stringify(body) } : {})
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) {
            throw new Error([I18n.t(data?.error || 'The request could not be processed.'), reason(data?.reason)].filter(Boolean).join(' '));
        }
        return data;
    }

    async function open() {
        form.reset();
        find('policyWriterError').textContent = '';
        find('policyWriterOtp').hidden = !writer.otp;
        form.elements.otp.required = Boolean(writer.otp);
        shown = null;
        if (role === 'a') {
            try {
                shown = await send('/api/policy-writer/conflict');
            } catch (error) {
                find('policyWriterText').textContent = error.message;
                return;
            }
            const compare = Boolean(shown.difference);
            find('policyWriterCompare').hidden = !compare;
            find('policyWriterMissing').hidden = compare;
            find('policyWriterDifference').replaceChildren(...(compare ? [window.ruleDifference(shown.difference)] : []));
            if (compare && shown.lists) {
                const note = document.createElement('p');
                note.textContent = I18n.t('The domains from filter lists differ as well. Node A updates them after your choice.');
                find('policyWriterDifference').append(note);
            }
            for (const choice of form.elements.choice) choice.required = compare;
            find('policyWriterTitle').textContent = I18n.t(compare ? 'Choose the filter rules' : 'Continue with the rules of this node');
            find('policyWriterSubmit').textContent = I18n.t(compare ? 'Use chosen rules' : 'Continue');
        } else {
            find('policyWriterTitle').textContent = I18n.t('Manage rules on this node');
            find('policyWriterSubmit').textContent = I18n.t('Manage rules here');
        }
        if (!dialog.open) dialog.showModal();
        (shown?.difference ? form.elements.choice[0] : form.elements.password).focus();
    }

    window.addEventListener('proxypermit:cluster-overview', event => {
        writer = event.detail?.writer || null;
        render();
    });
    if (!action) return;

    action.addEventListener('click', open);
    protectDialogDismiss(dialog, [find('policyWriterCancel')], () => Boolean(form.elements.password.value), () => busy);
    // The close event arrives later; the dialog may already be open again.
    dialog.addEventListener('close', () => { if (!dialog.open) form.reset(); });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy || !form.reportValidity()) return;
        busy = true;
        find('policyWriterSubmit').disabled = true;
        find('policyWriterError').textContent = '';
        const proof = { password: form.elements.password.value, otp: form.elements.otp.value };
        try {
            if (role === 'a') {
                await send('/api/policy-writer/resolve', { ...proof, token: shown.token, digest: shown.digest,
                    choice: shown.difference ? form.elements.choice.value : 'a' });
            } else {
                await send('/api/policy-writer/takeover', { ...proof, confirmed: true });
            }
            writer = { ...writer, state: role === 'a' ? 'returning' : 'starting', reason: null, failed: null, canTakeOver: false, canResolve: false };
            dialog.close();
            render();
        } catch (error) {
            find('policyWriterError').textContent = error.message;
        } finally {
            busy = false;
            find('policyWriterSubmit').disabled = false;
        }
    });
})();
