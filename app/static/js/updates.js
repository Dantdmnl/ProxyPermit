'use strict';

// Settings card for the release update notice and the installation of a signed release.
(() => {
    const panel = document.getElementById('updates');
    if (!panel) return;
    const button = document.getElementById('updateCheckButton');
    const message = document.getElementById('updateMessage');
    const notes = document.getElementById('updateNotes');
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
    const field = id => document.getElementById(id);
    const installer = createInstaller();
    const source = createSource();

    function render(data) {
        field('updateLatest').textContent = data.latest || '—';
        field('updateSource').textContent = data.host || '—';
        field('updateChecked').textContent = data.checked
            ? new Date(data.checked * 1000).toLocaleString(document.documentElement.lang || undefined) : '—';
        let text = panel.dataset.current;
        if (data.invalidSource) text = panel.dataset.invalid;
        else if (!data.enabled) text = panel.dataset.disabled;
        else if (data.error === 'unreachable' || data.error === 'unavailable') text = panel.dataset.unreachable;
        else if (data.error === 'invalid-response') text = panel.dataset.invalidResponse;
        else if (data.newer) text = panel.dataset.newer.replace('{0}', data.latest);
        message.textContent = text;
        // Only an HTTPS link from the validated release source is shown.
        const link = data.newer && typeof data.url === 'string' && data.url.startsWith('https://') ? data.url : '';
        notes.hidden = !link;
        if (link) notes.href = link; else notes.removeAttribute('href');
        panel.dataset.enabled = String(Boolean(data.enabled));
        settingsStep('updates', Boolean(data.enabled));
        button.disabled = !data.enabled;
        source.show(data);
        installer?.offer(data);
    }

    function load(request) {
        return request
            .then(response => (response.ok ? response.json() : Promise.reject(response)))
            .then(render)
            .catch(() => { message.textContent = panel.dataset.failed; });
    }

    load(fetch('/api/updates', { credentials: 'same-origin', headers: { Accept: 'application/json' } }));
    button.addEventListener('click', () => {
        button.disabled = true;
        load(fetch('/api/updates/check', {
            method: 'POST', credentials: 'same-origin',
            headers: { Accept: 'application/json', 'X-CSRF-Token': csrf },
        })).finally(() => { button.disabled = panel.dataset.enabled === 'false'; });
    });

    // Where releases come from. The server tests a new address before it saves it.
    function createSource() {
        const open = field('updateSourceButton');
        const dialog = field('updateSourceDialog');
        const form = field('updateSourceForm');
        const error = field('updateSourceError');
        const { enabled, kind, source: address } = form.elements;
        let state = null;
        let busy = false;

        function choose() {
            const other = kind.value === 'other';
            field('updateSourceAddress').hidden = !other;
            address.disabled = !other;
        }
        open.addEventListener('click', () => {
            form.reset();
            error.textContent = '';
            enabled.checked = state.enabled || state.invalidSource;
            kind.value = state.official ? 'official' : 'other';
            address.value = state.official ? '' : state.source || '';
            choose();
            initial = read();
            dialog.showModal();
        });
        form.addEventListener('change', choose);
        const read = () => JSON.stringify([enabled.checked, kind.value, address.value]);
        let initial = read();
        protectDialogDismiss(dialog, [field('updateSourceCancel')], () => read() !== initial, () => busy);
        dialog.addEventListener('close', () => form.reset());
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (busy) return;
            busy = true;
            error.textContent = '';
            const body = { enabled: enabled.checked, source: kind.value === 'other' ? address.value : '' };
            try {
                const result = await withPassword(I18n.t('Update server'), async proof => {
                    const response = await fetch('/api/updates/source', {
                        method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(30000),
                        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
                        body: JSON.stringify({ ...body, ...proof }),
                    }).catch(() => { throw new Error(I18n.t('No answer from the server. Check the connection and try again.')); });
                    const data = await response.json().catch(() => null);
                    if (!response.ok || !data) throw Object.assign(new Error(I18n.t(data?.error || 'The request failed. Review the system log.')), { status: response.status });
                    return data;
                });
                if (!result) return;
                dialog.close();
                render(result);
            } catch (issue) {
                error.textContent = issue.message;
            } finally {
                busy = false;
            }
        });
        return { show(data) { state = data; open.disabled = false; } };
    }

    // Verifying and installing run as a fixed system job; this page only starts it and follows its status.
    function createInstaller() {
        const area = field('updateInstall');
        if (!area) return null;
        const t = I18n.t;
        const format = (key, ...values) => values.reduce((text, value, index) => text.replace(`{${index}}`, value), t(key));
        const status = field('updateInstallMessage');
        const [verify, review, reload] = ['updateVerify', 'updateReview', 'updateReload'].map(field);
        const dialog = field('updateDialog');
        const form = field('updateForm');
        const error = field('updateError');
        const obstacles = {
            'protected-cluster': 'This node belongs to a protected cluster. Update it with the rolling cluster maintenance of the installer.',
            unavailable: 'Updating from the console is not set up on this node. Use the installer.',
            'no-signing-key': 'This version has no key to verify releases. Use the installer.',
            insecure: 'Open the console over HTTPS or a local SSH tunnel to install updates.',
        };
        const failures = {
            verification: 'The download could not be verified. Nothing was installed.',
            download: 'The release could not be downloaded. Check the connection of this node and try again.',
            installer: 'The installer stopped. Review the system log; the installer restores the previous version when it fails.',
            interrupted: 'The update stopped without a result. Review the system log before trying again.',
            refused: 'The update was refused because something changed. Verify the release again.',
        };
        let release = null;
        let job = null;
        let busy = false;

        async function read() {
            const response = await fetch('/api/updates/job', { credentials: 'same-origin', headers: { Accept: 'application/json' },
                signal: AbortSignal.timeout(7000) });
            const data = await response.json();
            if (!response.ok) throw new Error(t(data.error || 'Cannot read the update status. Review the system log.'));
            return data;
        }

        function show(state) {
            job = state.job;
            const running = job?.phase === 'running';
            const ready = job?.phase === 'prepared' && job.version === release?.latest && job.expires * 1000 > Date.now();
            const installed = job?.phase === 'complete' && job.version === state.current;
            area.hidden = !(release?.newer || running || installed);
            verify.hidden = Boolean(state.obstacle) || !release?.newer || !release.signed || running || ready;
            review.hidden = !ready;
            // The page still has the scripts of the version it was loaded from.
            reload.hidden = !(installed && area.dataset.version !== state.current);
            if (state.obstacle) status.textContent = t(obstacles[state.obstacle] || obstacles.unavailable);
            else if (running) {
                status.textContent = t(job.action === 'install'
                    ? 'The update is being installed. This can take a few minutes; do not start it again.'
                    : 'The release is being downloaded and verified…');
            } else if (ready) status.textContent = format('Version {0} is verified and ready to install.', job.version);
            else if (installed && !release?.newer) status.textContent = format('Version {0} is installed.', job.version);
            else if (job?.phase === 'failed' && job.version === release?.latest) status.textContent = t(failures[job.error] || failures.refused);
            else if (!release?.signed) status.textContent = t('This release has not been signed. Use the installer, or check again later.');
            else status.textContent = t('Download the release and verify the signature of the maintainer. Nothing is installed yet.');
        }

        // The console restarts during an installation, so a failed request is expected and only retried.
        async function follow(id) {
            busy = true;
            try {
                for (;;) {
                    await new Promise(resolve => setTimeout(resolve, 2000));
                    try {
                        const state = await read();
                        // Until the service picks up a request, the status still describes the previous job.
                        if (id && state.job?.id !== id) continue;
                        if (state.job?.phase === 'complete' && release) release.newer = false;
                        show(state);
                        if (state.job?.phase !== 'running') return;
                    } catch {
                        status.textContent = t('The console is restarting. This page continues automatically.');
                    }
                }
            } finally {
                busy = false;
            }
        }

        async function start(action, fields = {}) {
            const response = await fetch('/api/updates/job', {
                method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(15000),
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': area.dataset.csrf },
                body: JSON.stringify({ action, version: release.latest, ...fields }),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(t(data.error || 'The update could not be started. Review the system log.'));
            show({ obstacle: null, current: release.current, job: { id: data.id, action, version: release.latest, phase: 'running' } });
            follow(data.id);
        }

        verify.addEventListener('click', async () => {
            if (busy) return;
            verify.disabled = true;
            try { await start('prepare'); } catch (issue) { status.textContent = issue.message; } finally { verify.disabled = false; }
        });
        review.addEventListener('click', () => {
            form.reset();
            error.textContent = '';
            field('updateDialogSummary').textContent = format('Version {0} will replace version {1} on this node.', job.version, job.current);
            field('updateSigner').textContent = job.signer;
            field('updateSteps').replaceChildren(...[...job.steps, ...job.notes].map(text => {
                const item = document.createElement('li');
                item.textContent = text;
                return item;
            }));
            dialog.showModal();
            form.elements.password.focus();
        });
        reload.addEventListener('click', () => window.location.reload());
        protectDialogDismiss(dialog, [field('updateCancel')],
            () => [...form.querySelectorAll('input')].some(input => input.value), () => busy);
        dialog.addEventListener('close', () => form.reset());
        form.addEventListener('submit', async event => {
            event.preventDefault();
            const submit = form.querySelector('[type="submit"]');
            if (busy || submit.disabled || !form.reportValidity()) return;
            submit.disabled = true;
            error.textContent = '';
            try {
                await start('install', { confirmed: true, password: form.elements.password.value, otp: form.elements.otp?.value || '' });
                dialog.close();
            } catch (issue) {
                error.textContent = issue.message;
            } finally {
                submit.disabled = false;
            }
        });

        return {
            async offer(data) {
                release = data;
                if (busy) return;
                try {
                    const state = await read();
                    show(state);
                    if (state.job?.phase === 'running') follow(state.job.id);
                } catch (issue) {
                    area.hidden = !data.newer;
                    status.textContent = issue.message;
                }
            },
        };
    }
})();
