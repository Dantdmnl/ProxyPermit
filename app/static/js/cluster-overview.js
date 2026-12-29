'use strict';

// Shows both HA nodes from this node's point of view. The peer is never queried
// directly: its state comes from policy synchronization contact and cluster evidence.
(() => {
    const panel = document.getElementById('clusterOverview');
    if (!panel) return;
    const localRole = panel.dataset.localRole;
    const peerRole = localRole === 'a' ? 'b' : 'a';
    const STALE_AFTER = 25000;
    const protectionLabels = {
        'not-configured': 'Quorum and fencing are not configured',
        protected: 'Quorum confirmed; fencing configured',
        degraded: 'Cluster protection needs attention',
        stopped: 'Cluster resource is stopped',
        unsafe: 'Conflicting cluster ownership detected',
        unknown: 'Cluster protection could not be confirmed'
    };
    let node = null;
    let overview = null;
    let overviewAt = 0;
    let sequence = 0;
    let expiry;

    const card = role => panel.querySelector(`[data-node="${role}"]`);
    function field(role, name, text, state = '') {
        const element = card(role).querySelector(`[data-field="${name}"]`);
        element.textContent = I18n.t(text);
        element.dataset.state = state;
    }

    function ago(epoch) {
        const seconds = Math.max(0, Math.round(Date.now() / 1000 - epoch));
        const format = new Intl.RelativeTimeFormat(I18n.tag, { numeric: 'auto' });
        if (seconds < 60) return format.format(-seconds, 'second');
        if (seconds < 3600) return format.format(-Math.floor(seconds / 60), 'minute');
        if (seconds < 86400) return format.format(-Math.floor(seconds / 3600), 'hour');
        return format.format(-Math.floor(seconds / 86400), 'day');
    }

    function protectionState() {
        const evidence = overview?.protection;
        const state = Object.hasOwn(protectionLabels, evidence?.state) ? evidence.state : 'unknown';
        if (state === 'unknown' || state === 'not-configured') return state;
        const age = (Date.now() - overviewAt) / 1000;
        return Number.isInteger(evidence.validFor) && evidence.validFor - age > 0 ? state : 'unknown';
    }

    function render() {
        const fresh = overview && Date.now() - overviewAt < STALE_AFTER;
        const local = node;
        const protection = fresh ? protectionState() : 'unknown';
        const confirmedSingleOwner = protection === 'protected' && overview.protection.owners === 1;

        // This node: role, proxy service and VIP, all observed locally.
        const localState = !local ? ['Status niet bevestigd', 'unknown']
            : local.current_state === 'MASTER' ? ['Actief', 'active']
            : local.current_state === 'BACKUP' ? ['Standby', 'standby']
            : local.current_state === 'FAULT' ? ['Fout', 'fault'] : ['Status niet bevestigd', 'unknown'];
        card(localRole).dataset.state = localState[1];
        field(localRole, 'state', localState[0], localState[1]);
        field(localRole, 'vip', !local ? 'Niet bevestigd' : local.vip_active ? 'Bedient het VIP' : 'Bedient het VIP niet',
            !local ? 'unknown' : local.vip_active ? 'active' : '');
        field(localRole, 'detail', !local ? 'Proxy status could not be confirmed'
            : local.tinyproxy_active !== true ? 'Proxy service is stopped'
            : ['check_failed', 'unresponsive'].includes(local.tinyproxy_check_status) ? 'Proxy service is running but not responding'
            : 'Proxy service is running',
        !local ? 'unknown' : local.tinyproxy_active === true && local.tinyproxy_check_status !== 'unresponsive' ? 'active' : 'fault');

        // The peer: last synchronization contact and, with cluster protection, VIP ownership.
        const peer = fresh ? overview.peer : null;
        const paired = fresh && overview.policy?.paired;
        const peerState = !fresh || !overview.policy ? ['Status niet bevestigd', 'unknown']
            : !paired ? ['Niet gekoppeld', 'unknown']
            : peer.reachable ? ['Bereikbaar', 'active'] : ['Geen recent contact', 'fault'];
        card(peerRole).dataset.state = peerState[1];
        field(peerRole, 'state', peerState[0], peerState[1]);
        const peerVip = !local || !fresh ? ['Niet bevestigd', 'unknown']
            : confirmedSingleOwner ? (local.vip_active ? ['Bedient het VIP niet', ''] : ['Bedient het VIP', 'active'])
            : ['Niet bevestigd vanaf deze node', 'unknown'];
        field(peerRole, 'vip', peerVip[0], peerVip[1]);
        const contact = card(peerRole).querySelector('[data-field="detail"]');
        contact.textContent = peer?.lastContact ? ago(peer.lastContact) : I18n.t(paired ? 'Nog geen contact' : '—');
        contact.dataset.state = peerState[1];
        if (peer?.lastContact) contact.title = new Date(peer.lastContact * 1000).toLocaleString(I18n.tag);
        else contact.removeAttribute('title');

        for (const role of ['a', 'b']) {
            const address = card(role).querySelector('[data-field="address"]');
            const value = fresh ? overview.addresses?.[role] : '';
            address.textContent = value || '';
            address.hidden = !value;
            card(role).classList.toggle('holds-vip',
                Boolean(local) && (role === localRole ? local.vip_active : peerVip[1] === 'active'));
        }

        // Shared facts.
        const vip = document.getElementById('clusterVip');
        const owner = !local ? null : local.vip_active ? localRole : confirmedSingleOwner ? peerRole : null;
        vip.textContent = !local ? I18n.t('VIP-status niet bevestigd')
            : owner ? I18n.msg`${local.vip_address} op node ${owner.toUpperCase()}`
            : I18n.msg`${local.vip_address} niet op deze node`;
        vip.dataset.state = owner ? 'active' : 'unknown';
        const protectionElement = document.getElementById('clusterProtection');
        const noStandby = ['protected', 'degraded'].includes(protection)
            && ['offline', 'standby', 'maintenance', 'excluded'].includes(overview.protection.standby);
        const ownerLost = protection === 'degraded' && overview.protection.ownerLost === true;
        protectionElement.textContent = I18n.t(protectionLabels[protection])
            + (ownerLost ? ` · ${I18n.t('Clients may have no proxy')}` : '')
            + (noStandby ? ` · ${I18n.t('No standby available')}` : '');
        protectionElement.dataset.state = protection === 'protected' && !noStandby ? 'active'
            : noStandby || ['degraded', 'stopped', 'unsafe'].includes(protection) ? 'fault' : 'unknown';
        const policy = fresh ? overview.policy : null;
        const policyElement = document.getElementById('clusterPolicy');
        const policyText = !policy ? 'Synchronisatiestatus kon niet worden geladen.'
            : !policy.paired ? 'Nodes zijn nog niet gekoppeld.'
            : policy.reason === 'local-writer' ? 'Node B manages the filter rules until node A returns.'
            : policy.reason === 'local-recovery' ? 'Policy synchronization paused for recovery on this node.'
            : policy.reason === 'stale-primary' ? 'Policy history does not match. Review recovery on A before synchronizing.'
            : policy.reason === 'memory' ? 'This node does not have enough free memory for the filter lists of the other node. The previous rules stay active. Add memory, or use smaller lists.'
            : policy.certificate === 'expired' || policy.reason === 'certificate-expired'
                ? 'The internal HA certificate has expired. Replace it on A to resume synchronization.'
            : policy.state === 'synchronized' ? 'Beleid gesynchroniseerd.' : 'Synchronisatie wacht op de andere node.';
        const expiring = policy?.paired && policy.certificate === 'expiring';
        policyElement.textContent = I18n.t(policyText) + (policy?.revision ? ` · ${policy.revision}` : '')
            + (expiring ? ` · ${I18n.t('Internal HA certificate expires within 30 days. Renew it on A.')}` : '');
        policyElement.dataset.state = !policy?.paired ? 'unknown'
            : policy.state === 'synchronized' && !expiring && policy.certificate !== 'expired' ? 'active' : 'fault';

        // One-line summary: healthy only when every part is confirmed.
        const problems = [localState[1] === 'fault', peerState[1] === 'fault', protectionElement.dataset.state === 'fault',
            policyElement.dataset.state === 'fault'].some(Boolean);
        const confirmed = local && fresh && paired && owner && localState[1] !== 'unknown'
            && (protection === 'protected' || protection === 'not-configured');
        const summary = document.getElementById('clusterSummary');
        setStatusText(summary, I18n.t(problems ? 'Het cluster vraagt aandacht.'
            : confirmed ? 'Beide nodes zijn in orde.' : 'Clusterstatus is nog niet volledig bevestigd.'));
        panel.dataset.state = problems ? 'fault' : confirmed ? 'active' : 'unknown';
    }

    async function refresh() {
        if (document.hidden) return;
        const current = ++sequence;
        try {
            const response = await fetch('/api/cluster/overview', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
            if (!response.ok) throw new Error();
            const result = await response.json();
            if (current !== sequence) return;
            if (!result.managed) { panel.hidden = true; return; }
            overview = result;
            overviewAt = Date.now();
            window.dispatchEvent(new CustomEvent('proxypermit:cluster-overview', { detail: result }));
            clearTimeout(expiry);
            expiry = setTimeout(render, STALE_AFTER);
        } catch {
            if (current !== sequence) return;
        }
        render();
    }

    window.addEventListener('proxypermit:node-status', event => { node = event.detail; render(); });
    window.addEventListener('proxypermit:connection', event => {
        if (event.detail.state !== 'online') { sequence++; overview = null; render(); } else refresh();
    });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
    render();
    refresh();
    window.setInterval(refresh, 10000);
})();
