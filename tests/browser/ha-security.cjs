// Isolated HA UI fixture: no system services, network changes or real peer keys.
'use strict';
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { mkdirSync, mkdtempSync, readFileSync, writeFileSync, rmSync } = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { group, openGroup, openForm, press, confirm } = require('./settings-page.cjs');
const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const password = 'isolated HA browser passphrase';
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

async function assertCredentialSpacing(dialog) {
    const password = await dialog.locator('input[type="password"]').boundingBox();
    const footer = await dialog.locator('.workspace-dialog-footer').boundingBox();
    const [cancel, confirm] = await Promise.all(
        (await dialog.locator('.workspace-dialog-footer button').all()).map(button => button.boundingBox())
    );
    assert.ok(footer.y - (password.y + password.height) >= 12, 'Keep breathing room below the password field');
    assert.ok(cancel.height >= 40 && confirm.height >= 40, 'Keep comfortable button targets');
    const gap = Math.abs(confirm.y - cancel.y) < 2
        ? confirm.x - (cancel.x + cancel.width)
        : confirm.y - (cancel.y + cancel.height);
    assert.ok(gap >= 11, 'Separate cancel and confirm when adjacent or wrapped');
    assert.ok(await dialog.evaluate(element => element.scrollWidth <= element.clientWidth));
}

// Rule management on node B, and the choice on node A after a conflict.
async function checkPolicyWriter(page, base, setNode) {
    let writer, reply = { status: 202, json: { queued: true } };
    const sent = [];
    const overview = async route => {
        const response = await route.fetch();
        await route.fulfill({ response, json: { ...await response.json(), writer: { csrf: 'fixture-token', otp: false, ...writer } } });
    };
    const submit = route => {
        sent.push({ path: new URL(route.request().url()).pathname, token: route.request().headers()['x-csrf-token'],
            body: route.request().postDataJSON() });
        return route.fulfill(reply);
    };
    await page.route('**/api/cluster/overview', overview);
    await page.route('**/api/policy-writer/takeover', submit);
    await page.route('**/api/policy-writer/resolve', submit);
    await page.route('**/api/policy-writer/conflict', route => route.fulfill({ json: { token: 'e'.repeat(32), digest: 'f'.repeat(64),
        received: false, difference: { removed: [{ kind: 'rule', text: 'only-a.example' }], added: [{ kind: 'rule', text: 'only-b.example' }], reordered: false, removedCount: 1, addedCount: 1 } } }));
    const strip = page.locator('#policyWriter'), action = page.locator('#policyWriterAction'), dialog = page.locator('#policyWriterDialog');
    const inside = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    const text = {
        en: { available: 'Node A is confirmed off.', take: 'Manage rules here', starting: 'This node is taking over', off: 'the hypervisor has not confirmed',
            compare: 'Compare and choose', returning: 'Node B is returning', refused: 'Node B cannot take over rule management now. This node does not serve the virtual IP.' },
        nl: { available: 'Node A staat bevestigd uit.', take: 'Regels hier beheren', starting: 'Deze node neemt het regelbeheer over', off: 'de hypervisor heeft niet bevestigd',
            compare: 'Vergelijken en kiezen', returning: 'Node B geeft de filterregels terug', refused: 'Node B kan het regelbeheer nu niet overnemen. Deze node heeft het virtuele IP-adres niet.' }
    };
    for (const language of ['en', 'nl']) {
        for (const theme of ['light', 'dark']) {
            for (const width of [360, 1440]) {
                const expected = text[language];
                const open = async (node, value) => {
                    setNode(node);
                    writer = value;
                    await page.setViewportSize({ width, height: 800 });
                    await page.goto(base + '/?lang=' + language);
                    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                };
                await open('b', { state: 'unavailable', reason: 'peer-unconfirmed', canTakeOver: false });
                await strip.filter({ hasText: expected.off }).waitFor();
                assert.equal(await action.isVisible(), false);
                await open('b', { state: 'available', canTakeOver: true });
                await strip.filter({ hasText: expected.available }).waitFor();
                assert.equal(await action.textContent(), expected.take);
                assert.equal(await inside(), true);
                // Keyboard only: open, dismiss, open again and confirm.
                await action.focus();
                await page.keyboard.press('Enter');
                await dialog.waitFor();
                assert.equal(await page.evaluate(() => document.activeElement.name), 'password');
                assert.ok(await dialog.evaluate(element => element.scrollWidth <= element.clientWidth));
                await page.keyboard.press('Escape');
                await dialog.waitFor({ state: 'hidden' });
                await page.keyboard.press('Enter');
                await dialog.waitFor();
                if (process.env.PP_TAKEOVER_SHOTS) await page.screenshot({ path: path.join(process.env.PP_TAKEOVER_SHOTS, `b-${language}-${theme}-${width}.png`) });
                await page.keyboard.type(password);
                reply = { status: 409, json: { error: 'Node B cannot take over rule management now.', reason: 'vip-elsewhere' } };
                await page.keyboard.press('Enter');
                await page.locator('#policyWriterError').filter({ hasText: expected.refused }).waitFor();
                reply = { status: 202, json: { queued: true } };
                await page.keyboard.press('Enter');
                await dialog.waitFor({ state: 'hidden' });
                await strip.filter({ hasText: expected.starting }).waitFor();
                assert.equal(await action.isVisible(), false);
                assert.deepEqual(sent.splice(0)[1], { path: '/api/policy-writer/takeover', token: 'fixture-token',
                    body: { password, otp: '', confirmed: true } });
                await open('a', { state: 'conflict', canResolve: true });
                await action.filter({ hasText: expected.compare }).waitFor();
                assert.equal(await strip.getAttribute('data-state'), 'attention');
                await action.click();
                await dialog.waitFor();
                const difference = await page.locator('#policyWriterDifference').textContent();
                assert.ok(difference.includes('only-a.example') && difference.includes('only-b.example'));
                assert.equal(await dialog.locator('[name="choice"]:checked').count(), 0);
                if (process.env.PP_TAKEOVER_SHOTS) await page.screenshot({ path: path.join(process.env.PP_TAKEOVER_SHOTS, `a-${language}-${theme}-${width}.png`) });
                await dialog.locator('[name="password"]').fill(password);
                await page.locator('#policyWriterSubmit').click();
                assert.equal(sent.length, 0, 'A choice is required');
                await dialog.locator('[name="choice"][value="b"]').check();
                await page.locator('#policyWriterSubmit').click();
                await strip.filter({ hasText: expected.returning }).waitFor();
                assert.deepEqual(sent.splice(0)[0].body, { password, otp: '', token: 'e'.repeat(32), digest: 'f'.repeat(64), choice: 'b' });
            }
        }
    }
    setNode('a');
    writer = { state: 'something-new' };
    await page.goto(base + '/?lang=en');
    await page.locator('#clusterVip').filter({ hasText: /\S/ }).waitFor();
    assert.equal(await strip.isVisible(), false);
    await page.unroute('**/api/cluster/overview', overview);
    for (const name of ['takeover', 'resolve', 'conflict']) await page.unroute('**/api/policy-writer/' + name);
    await page.setViewportSize({ width: 1280, height: 720 });
}

// Accounts of node A on node B, with the real settings of both roles.
async function checkSharedAccounts(page, base, setNode, file) {
    const card = page.locator('#shared-accounts'), state = page.locator('#sharingState'), button = card.locator('[data-setup]');
    const row = page.locator('.settings-accounts li', { hasText: 'from-a' });
    const accounts = () => JSON.parse(readFileSync(file('accounts.json'), 'utf8'));
    const now = Math.floor(Date.now() / 1000);
    for (const [locale, words] of Object.entries({
        en: { off: 'Off. Each node has its own accounts.', on: 'Turn it on at node B as well.', asked: 'Node B last asked', lost: 'Node A gave no list', count: 'Accounts from node A: 1.', from: 'From node A', own: 'keeps its own account: monitor', start: 'Turn on', stop: 'Turn off' },
        nl: { off: 'Uit. Elke node heeft eigen accounts.', on: 'Zet het ook op node B aan.', asked: 'Node B vroeg de accounts', lost: 'Node A gaf geen lijst', count: 'Accounts van node A: 1.', from: 'Van node A', own: 'het eigen account houdt: monitor', start: 'Aanzetten', stop: 'Uitzetten' }
    })) {
        const open = async (node, change) => {
            setNode(node);
            change?.();
            await page.setViewportSize({ width: 1440, height: 900 });
            await openGroup(page, base, locale, 'shared-accounts');
        };
        const submit = async () => { await press(page, 'shared-accounts'); await confirm(page, password); };
        await open('a');
        await state.filter({ hasText: words.off }).waitFor();
        assert.equal(await button.textContent(), words.start);
        await submit();
        await state.filter({ hasText: words.on }).waitFor();
        assert.equal(await page.locator('#sharingKeep').count(), 0);
        await open('a', () => writeFileSync(file('account-sharing-state.json'), JSON.stringify({ state: 'sent', checked: now })));
        await state.filter({ hasText: words.asked }).waitFor();
        await submit();
        await state.filter({ hasText: words.off }).waitFor();
        // This node B cannot reach a node A, and says so.
        await open('b');
        await submit();
        await state.filter({ hasText: words.lost }).waitFor();
        assert.equal(await state.getAttribute('data-state'), 'error');
        const own = accounts();
        await open('b', () => {
            writeFileSync(file('accounts.json'), JSON.stringify({ ...own, 'from-a': { ...own.monitor, shared: true } }));
            writeFileSync(file('account-sharing-state.json'), JSON.stringify({ state: 'received', checked: now, asked: now, count: 1, conflicts: ['monitor'] }));
        });
        await state.filter({ hasText: words.count }).waitFor();
        await page.locator('#sharingConflicts').filter({ hasText: words.own }).waitFor();
        await row.filter({ hasText: words.from }).waitFor();
        assert.equal(await row.locator('button').count(), 0);
        assert.equal(await page.locator('.settings-accounts li', { hasText: 'manager' }).locator('button').count(), 2);
        for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `shared accounts at ${width}`);
            if (process.env.PP_SHARING_SHOTS) await card.screenshot({ path: `${process.env.PP_SHARING_SHOTS}/s-${locale}-${theme}-${width}.png` });
        }
        const keep = locale === 'nl';
        await openForm(page, 'shared-accounts');
        if (keep) await page.locator('#sharingKeep').click();
        await page.locator('#sharingSave').filter({ hasText: words.stop }).click();
        await confirm(page, password);
        await page.waitForURL(url => url.hash === '#shared-accounts');
        await state.filter({ hasText: words.off }).waitFor();
        assert.deepEqual([Boolean(accounts()['from-a']), accounts()['from-a']?.shared], [keep, undefined]);
    }
    setNode('a');
}

async function main() {
    const state = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-ha-browser-'));
    const file = name => path.join(state, name);
    const setNode = node => writeFileSync(file('fixture-node'), node);
    let child, browser;
    try {
        const listener = net.createServer();
        await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
        const port = listener.address().port;
        await new Promise(resolve => listener.close(resolve));
        const base = `http://127.0.0.1:${port}`;
        const hash = execFileSync(python, ['-c', 'import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.read()))'],
            { input: password, encoding: 'utf8' }).trim();
        writeFileSync(file('accounts.json'), JSON.stringify({
            admin: { password_hash: hash, revision: 'fixture-admin', role: 'admin' },
            manager: { password_hash: hash, revision: 'fixture-manager', role: 'manager' },
            monitor: { password_hash: hash, revision: 'fixture-monitor', role: 'monitor' }
        }));
        writeFileSync(file('filter.txt'), '# isolated browser fixture\n');
        writeFileSync(file('tinyproxy.conf'), 'Port 3128\nAllow 127.0.0.1\n');
        const seed = () => writeFileSync(file('ha-peer.json'), JSON.stringify({ key: 'a'.repeat(64),
            credentialProtocol: 1, credentialChecked: Math.floor(Date.now() / 1000) }));
        seed();
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'not-configured' }));
        writeFileSync(file('tls-status.json'), JSON.stringify({ state: 'valid', expires: '2027-02-14 12:00 UTC', fingerprint: 'c'.repeat(64) }));
        const fixture = [
            'from app.web import manager, proxy, settings, ha_replication',
            'proxy.activation_supported = lambda: True',
            'settings.activation_supported = lambda: True',
            'import json,os; from pathlib import Path; from app.core import cluster',
            'cluster.read_status = lambda **kwargs: json.loads(Path(os.environ["PP_TEST_CLUSTER_STATUS"]).read_text())',
            'cluster.reserved = lambda: bool(cluster.read_status().get("migrationPhase"))',
            'standalone = lambda: Path(os.environ["PP_TEST_CLUSTER_STATUS"]).with_name("standalone").exists()',
            'settings.ha_enabled = settings.managed_ha = lambda: not standalone()',
            'settings.ha_setup_available = standalone',
            'settings.cluster_setup.web_enabled = lambda: Path(os.environ["PP_TEST_CLUSTER_STATUS"]).with_name("cluster-web-enabled").exists()',
            'settings.cluster_setup.read_readiness = lambda **kwargs: dict(planRevision="")',
            'settings.management_tls_status = lambda: json.loads(Path(os.environ["PP_TEST_TLS_STATUS"]).read_text())',
            'from app.core import management_https as https_control',
            'from app.web import https_settings; import subprocess,types,time',
            'https_control.REQUEST = Path(os.environ["PP_TEST_TLS_STATUS"]).with_name("https-request.json")',
            'https_job = https_control.REQUEST.with_name("https-job.json")',
            'https_control.available = settings.https_control_available = lambda: True',
            'https_control.unit_busy = lambda: False',
            'https_control.snapshot = lambda: dict(revision="d"*64,names=["DNS:localhost","IP:127.0.0.1"],managed=True,canEnable=False,canRenew=True,node="fixture-a",role="a")',
            'https_control.result = lambda: json.loads(https_job.read_text()) if https_job.exists() else None',
            'def https_launch(args, **kwargs):\n assert args == https_control.COMMAND\n job=json.loads(https_control.REQUEST.read_text())\n assert "password" not in job and "otp" not in job\n https_job.write_text(json.dumps(dict(id=job["id"],action=job["action"],created=job["created"],phase="complete")))\n https_control.REQUEST.unlink()\n return subprocess.CompletedProcess(args,0)',
            'https_settings.subprocess = types.SimpleNamespace(run=https_launch,TimeoutExpired=subprocess.TimeoutExpired,SubprocessError=subprocess.SubprocessError)',
            'node_file = Path(os.environ["PP_TEST_CLUSTER_STATUS"]).with_name("fixture-node")',
            'manager.app.before_request_funcs.setdefault(None, []).insert(0, lambda: os.environ.__setitem__("PROXYPERMIT_HA_NODE", node_file.read_text() if node_file.exists() else "a"))',
            'ha_replication.snapshot("Port 3128\\nAllow 127.0.0.1\\n", "# isolated browser fixture\\n")',
            `manager.app.run(host="127.0.0.1", port=${port}, use_reloader=False)`
        ].join('\n');
        child = spawn(python, ['-c', fixture], { cwd: root, stdio: 'ignore', env: {
            ...process.env, FLASK_SECRET_KEY: 'isolated-ha-browser-fixture', ENABLE_AUTH: 'true', ENABLE_RADIUS: 'false',
            UPDATE_CHECK: 'false',
            AUTH_ACCOUNTS_FILE: file('accounts.json'), SESSION_COOKIE_SECURE: 'false', MANAGER_SCHEME: 'http',
            DEPLOYMENT_MODE: 'ha', PROXYPERMIT_MANAGED_HA: 'true', PROXYPERMIT_HA_NODE: 'a', DEMO_MODE: 'true',
            PROXYPERMIT_HA_INTERFACE: 'ens18',
            PROXYPERMIT_PUBLIC_NODE_LABEL: 'Lab West',
            NODE0_ADDRESS: '192.0.2.11', NODE1_ADDRESS: '192.0.2.12', VIP_ADDRESS: '192.0.2.10',
            WHITELIST_PATH: file('filter.txt'), TINYPROXY_CONFIG_PATH: file('tinyproxy.conf'),
            SESSION_STATE_FILE: file('session.json'), AUDIT_LOG_PATH: file('audit.log'),
            PP_TEST_CLUSTER_STATUS: file('cluster-status.json'),
            PP_TEST_TLS_STATUS: file('tls-status.json'),
            PROXYPERMIT_ACCESS_SAFETY_FILE: file('access-safety.json'), WHITELIST_ENTRY_LOG_PATH: file('entries.json')
        } });
        for (let i = 0; ; i++) {
            try { if ((await fetch(base)).ok) break; } catch { /* Wait for fixture. */ }
            if (i > 300 || child.exitCode !== null) throw new Error('HA browser fixture did not start');
            await pause(100);
        }
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
        const page = await browser.newPage();
        await page.goto(base + '/?lang=en');
        assert.equal(await page.locator('#signin-node').textContent(), 'Node A · Lab West');
        await page.locator('#loginUsername').fill('admin');
        await page.locator('#loginPassword').fill(password);
        await page.locator('.signin-languages [lang="nl"]').click();
        await page.waitForFunction(() => document.documentElement.lang === 'nl');
        assert.equal(await page.locator('#loginPassword').inputValue(), password);
        await page.route('**/api/auth/login', async route => {
            assert.equal(route.request().headers()['x-proxypermit-login-node'], 'a');
            await route.fulfill({ status: 409, json: { nodeChanged: true } });
        }, { times: 1 });
        await page.locator('#loginButton').click();
        await page.waitForURL(url => url.searchParams.get('lang') === 'nl' && url.searchParams.get('node_changed') === '1');
        await page.locator('#loginFeedback').filter({ hasText: 'De beheernode is gewisseld' }).waitFor();
        assert.equal(await page.locator('#loginPassword').inputValue(), '');
        // PP_BROWSER_PART=takeover or =cluster runs one half, so both can run at the same time.
        if (process.env.PP_BROWSER_PART === 'takeover') {
            assert.equal((await page.request.post(base + '/api/auth/login', { data: { username: 'admin', password } })).status(), 200);
            await checkSharedAccounts(page, base, setNode, file);
            await checkPolicyWriter(page, base, setNode);
            console.log('Rule management takeover checks passed.');
            return;
        }
        let readinessLifetime = 90;
        await page.route('**/api/settings/cluster-readiness', route => route.fulfill({ json: {
            state: 'preparation', validFor: readinessLifetime,
            checks: { managedHa: 'pass', time: 'blocked', packages: 'blocked', plan: 'pending', enrollment: 'pass',
                agent: 'pending', authentication: 'pending', powerTest: 'pending' }
        } }));
        assert.equal((await page.request.post(base + '/api/auth/login', { data: { username: 'admin', password } })).status(), 200);
        for (const language of ['en', 'nl']) {
            for (const theme of ['light', 'dark']) {
                for (const width of [360, 1440]) {
                    seed();
                    await page.setViewportSize({ width, height: 740 });
                    await openGroup(page, base, language, 'availability');
                    assert.equal(await page.locator('#ha-management-node').textContent(), 'Node A · Lab West');
                    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                    await page.locator('#cluster-preparation > summary').click();
                    const platform = page.locator('#cluster-platform');
                    await page.locator('#cluster-proxmox-setup').waitFor({ state: 'hidden' });
                    await platform.selectOption('workstation');
                    await page.locator('#cluster-platform-help').filter({ hasText: /VMware Workstation/ }).waitFor();
                    assert.equal(await page.locator('#cluster-plan-form').isVisible(), false);
                    await platform.selectOption('external');
                    assert.equal(await page.locator('#cluster-plan-form').isVisible(), false);
                    await platform.selectOption('proxmox');
                    await page.locator('#cluster-technical-checks > summary').click();
                    await page.locator('[data-cluster-check="time"]').filter({ hasText: language === 'en' ? 'Action required' : 'Actie nodig' }).waitFor();
                    assert.equal(await page.locator('[data-cluster-check="enrollment"]').textContent(), language === 'en' ? 'Confirmed locally' : 'Lokaal bevestigd');
                    assert.equal(await page.locator('[data-cluster-check="powerTest"]').textContent(), language === 'en' ? 'Still to verify' : 'Nog te controleren');
                    if (width === 360 && theme === 'dark') {
                        const guide = page.locator('#cluster-network-details');
                        await guide.locator('summary').click();
                        for (const port of ['5405', '5403', '8006']) {
                            await guide.getByText(port, { exact: false }).waitFor();
                        }
                        const enrollment = page.locator('#cluster-enrollment-guide');
                        await enrollment.locator('summary').press('Enter');
                        assert.equal(await page.locator('.cluster-step code').filter({ hasText: 'scripts.deploy.cluster_guide' }).count(), 2);
                        assert.equal(await enrollment.locator('li').count(), 3);
                        assert.match(await enrollment.getByRole('link').getAttribute('href'), new RegExp(`/${language}/`));
                        assert.ok(await enrollment.evaluate(element => element.scrollWidth <= element.clientWidth));
                        const form = page.locator('#cluster-plan-form');
                        for (const [name, value] of Object.entries({ nodeAName: 'node-a', nodeBName: 'node-b',
                            nodeATarget: '8101', nodeBTarget: '8102', witness: '192.0.2.13', fenceAddress: '192.0.2.14' })) {
                            await form.locator(`[name="${name}"]`).fill(value);
                        }
                        await form.locator('button[type=submit]').click();
                        const link = page.locator('#cluster-plan-download');
                        await link.waitFor();
                        const fingerprint = await page.locator('#cluster-plan-fingerprint').textContent();
                        assert.match(fingerprint, /^[a-f0-9]{64}$/);
                        const downloadEvent = page.waitForEvent('download');
                        await link.click();
                        const planFile = await downloadEvent;
                        assert.equal(planFile.suggestedFilename(), 'cluster-plan.json');
                        const plan = JSON.parse(readFileSync(await planFile.path(), 'utf8'));
                        assert.deepEqual(plan.nodes.map(node => node.address), ['192.0.2.11', '192.0.2.12']);
                        await form.locator('[name=witness]').fill('192.0.2.10');
                        await link.waitFor({ state: 'hidden' });
                        await form.locator('button[type=submit]').click();
                        await page.locator('#cluster-plan-feedback[data-error]').waitFor();
                        await page.locator('#cluster-plan-file').setInputFiles(await planFile.path());
                        await link.waitFor();
                        assert.equal(await page.locator('#cluster-plan-fingerprint').textContent(), fingerprint);
                        assert.equal(await form.locator('[name=witness]').inputValue(), '192.0.2.13');
                        await page.locator('#cluster-plan-file').setInputFiles({ name: 'foreign.json',
                            mimeType: 'application/json', buffer: Buffer.from(JSON.stringify({
                                ...plan, nodes: [{ ...plan.nodes[0], address: '192.0.2.99' }, plan.nodes[1]]
                            })) });
                        await page.locator('#cluster-plan-feedback[data-error]').waitFor();
                        await link.waitFor({ state: 'hidden' });
                    }
                    assert.equal(await page.locator('#management-tls-title').textContent(), language === 'en' ? 'Management HTTPS' : 'HTTPS voor beheer');
                    assert.equal(await page.locator('.management-tls-fingerprint').first().textContent(), 'c'.repeat(64));
                    const button = page.locator('[data-ha-policy="rotate-key"]');
                    await button.waitFor();
                    assert.equal(await page.locator('#ha-protection-status').textContent(), language === 'en'
                        ? 'Quorum and fencing are not configured' : 'Quorum en fencing zijn niet ingesteld');
                    await button.click();
                    const dialog = page.locator('#ha-key-dialog');
                    const input = dialog.locator('[name="password"]');
                    await input.waitFor();
                    await assertCredentialSpacing(dialog);
                    assert.equal(await input.evaluate(el => document.activeElement === el), true);
                    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
                    const box = await dialog.boundingBox();
                    assert.ok(box.x >= 0 && box.x + box.width <= width + 1);
                    await input.fill('draft');
                    page.once('dialog', event => event.dismiss());
                    await page.keyboard.press('Escape');
                    assert.equal(await dialog.isVisible(), true);
                    assert.equal(await input.inputValue(), 'draft');
                    page.once('dialog', event => event.accept());
                    await page.keyboard.press('Escape');
                    await dialog.waitFor({ state: 'hidden' });
                    await page.waitForFunction(() => document.querySelector('#ha-key-form [name="password"]').value === '');
                    const revoke = page.locator('[data-ha-policy="disconnect"]');
                    const maintenance = revoke.locator('xpath=..');
                    if (!await maintenance.evaluate(el => el.open)) await maintenance.locator(':scope > summary').click();
                    await revoke.click();
                    const revocation = page.locator('#ha-disconnect-dialog');
                    const current = revocation.locator('[name="password"]');
                    await current.waitFor();
                    await assertCredentialSpacing(revocation);
                    assert.equal(await current.evaluate(el => document.activeElement === el), true);
                    const bounds = await revocation.boundingBox();
                    assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= width + 1);
                    await current.fill('unsaved');
                    page.once('dialog', event => event.dismiss());
                    await page.keyboard.press('Escape');
                    assert.equal(await current.inputValue(), 'unsaved');
                    assert.equal(await revocation.isVisible(), true);
                    page.once('dialog', event => event.accept());
                    await page.keyboard.press('Escape');
                    await revocation.waitFor({ state: 'hidden' });
                    await page.waitForFunction(() => document.querySelector('#ha-disconnect-form [name="password"]').value === '');
                    await group(page, 'console');
                    await page.locator('#https-renew').waitFor({ state: 'visible' });
                    await page.locator('#https-renew').click();
                    const httpsDialog = page.locator('#https-dialog');
                    const httpsPassword = httpsDialog.locator('[name="password"]');
                    await httpsPassword.waitFor();
                    await assertCredentialSpacing(httpsDialog);
                    assert.equal(await httpsPassword.evaluate(el => document.activeElement === el), true);
                    await httpsPassword.fill('draft');
                    page.once('dialog', event => event.dismiss());
                    await page.keyboard.press('Escape');
                    assert.equal(await httpsPassword.inputValue(), 'draft');
                    page.once('dialog', event => event.accept());
                    await page.keyboard.press('Escape');
                    await httpsDialog.waitFor({ state: 'hidden' });
                    await page.waitForFunction(() => document.querySelector('#https-form [name="password"]').value === '');
                }
            }
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        readinessLifetime = 1;
        await openGroup(page, base, 'en', 'availability');
        await page.locator('#cluster-preparation > summary').click();
        await page.locator('#cluster-platform').selectOption('proxmox');
        await page.locator('#cluster-readiness-message').filter({ hasText: 'OS prerequisite checks are unavailable or expired.' }).waitFor();
        assert.equal(await page.locator('[data-cluster-check="time"]').textContent(), 'Not confirmed');
        readinessLifetime = 90;
        seed();
        const published = JSON.parse(readFileSync(file('ha-published-policy.json')));
        const syncStatus = file('ha-replication-status.json');
        const checkpoint = execFileSync(python, ['-c', 'import sys; from app.core.tinyproxy import TinyproxyConfigStore; print(TinyproxyConfigStore(sys.argv[1]).pending_path)',
            file('filter.txt')], { cwd: root, encoding: 'utf8' }).trim();
        mkdirSync(path.dirname(checkpoint), { recursive: true });
        writeFileSync(syncStatus, JSON.stringify({ state: 'reported', revision: published.revision, checked: Math.floor(Date.now() / 1000) }));
        writeFileSync(checkpoint, '{}');
        for (const [language, reason, synchronized] of [
            ['en', 'Policy synchronization paused for recovery on this node.', 'Policy synchronized.'],
            ['nl', 'Beleidssynchronisatie wacht op herstel op deze node.', 'Beleid gesynchroniseerd.']
        ]) {
            await openGroup(page, base, language, 'availability');
            const status = page.locator('#ha-policy-status');
            await status.filter({ hasText: reason }).waitFor();
            assert.equal(await status.getAttribute('data-state'), 'pending');
            rmSync(checkpoint);
            await page.reload();
            await status.filter({ hasText: synchronized }).waitFor();
            writeFileSync(checkpoint, '{}');
        }
        rmSync(checkpoint);
        // Validity of the internal HA certificate: a warning ahead of time and a clear reason afterwards.
        const now = Math.floor(Date.now() / 1000);
        let validity = { state: 'expiring', expires: now + 86400 };
        const withValidity = async route => {
            const response = await route.fetch();
            await route.fulfill({ response, json: { ...await response.json(), certificate: validity } });
        };
        await page.route('**/api/proxy/ha-replication/status', withValidity);
        for (const [language, warning, expired] of [
            ['en', 'Expires within 30 days. Renew it on A.', 'The internal HA certificate has expired. Replace it on A to resume synchronization.'],
            ['nl', 'Verloopt binnen 30 dagen. Vernieuw het op A.', 'Het interne HA-certificaat is verlopen. Vervang het op A om de synchronisatie te hervatten.']
        ]) {
            validity = { state: 'expiring', expires: now + 86400 };
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-certificate-note').filter({ hasText: warning }).waitFor();
            assert.equal(await page.locator('#ha-policy-status').getAttribute('data-state'), 'synchronized');
            validity = { state: 'expired', expires: now - 60 };
            await page.reload();
            await page.locator('#ha-policy-status').filter({ hasText: expired }).waitFor();
            assert.equal(await page.locator('#ha-certificate-note').isHidden(), true);
            validity = null;
            await page.reload();
            await page.locator('#ha-policy-status[data-state="synchronized"]').waitFor();
            assert.equal(await page.locator('#ha-certificate-row').isHidden(), true);
        }
        await page.unroute('**/api/proxy/ha-replication/status', withValidity);
        rmSync(syncStatus);
        await openGroup(page, base, 'nl', 'console');
        await page.locator('#https-renew').click();
        const httpsForm = page.locator('#https-form');
        await httpsForm.locator('[name="password"]').fill('incorrect');
        await httpsForm.locator('[type="submit"]').click();
        await page.locator('#https-error').filter({ hasText: 'Wachtwoord of authenticatorcode klopt niet.' }).waitFor();
        await httpsForm.locator('[name="password"]').fill(password);
        await httpsForm.locator('[type="submit"]').click();
        await page.locator('#https-dialog').waitFor({ state: 'hidden' });
        await page.locator('#https-feedback').filter({ hasText: 'Het HTTPS-onderhoud is afgerond.' }).waitFor();
        await group(page, 'availability');
        await page.locator('[data-ha-policy="rotate-key"]').click();
        const form = page.locator('#ha-key-form');
        await form.locator('[name="password"]').fill('incorrect');
        await form.locator('[type="submit"]').click();
        await page.locator('#ha-key-error').filter({ hasText: 'Wachtwoord of authenticatorcode klopt niet.' }).waitFor();
        assert.equal(await page.locator('#ha-key-dialog').isVisible(), true);
        await form.locator('[name="password"]').fill(password);
        await form.locator('[type="submit"]').click();
        await page.locator('#ha-key-dialog').waitFor({ state: 'hidden' });
        await page.locator('#ha-key-state').filter({ hasText: 'Wachten tot B' }).waitFor();
        assert.equal(await page.locator('[data-ha-policy="rotate-key"]').isDisabled(), true);
        const peer = JSON.parse(readFileSync(file('ha-peer.json')));
        assert.equal(peer.rotation.state, 'prepared');
        assert.ok(!(await page.content()).includes(peer.rotation.key));
        assert.ok(!(await page.content()).includes(peer.key));
        const revoke = page.locator('[data-ha-policy="disconnect"]');
        await revoke.locator('xpath=..').locator(':scope > summary').click();
        await revoke.click();
        const revokeForm = page.locator('#ha-disconnect-form');
        await revokeForm.locator('[name="password"]').fill('incorrect');
        await revokeForm.locator('[type="submit"]').click();
        await page.locator('#ha-disconnect-error').filter({ hasText: 'Wachtwoord of authenticatorcode klopt niet.' }).waitFor();
        assert.equal(JSON.parse(readFileSync(file('ha-peer.json'))).key, peer.key);
        await revokeForm.locator('[name="password"]').fill(password);
        await revokeForm.locator('[type="submit"]').click();
        await page.locator('#ha-disconnect-dialog').waitFor({ state: 'hidden' });
        assert.equal(require('node:fs').existsSync(file('ha-peer.json')), false);
        const audit = readFileSync(file('audit.log'), 'utf8');
        assert.ok(audit.includes('ha_replication_disconnected'));
        assert.ok(audit.includes('admin'));
        assert.ok(!audit.includes(password) && !audit.includes(peer.key) && !audit.includes(peer.rotation.key));
        seed();
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'protected', validFor: 20 }));
        await page.reload();
        await page.locator('#ha-protection-status').filter({ hasText: 'Quorum bevestigd; fencing ingesteld' }).waitFor();
        await page.context().setOffline(true);
        await page.locator('#ha-protection-status').filter({ hasText: 'De clusterbescherming kon niet worden bevestigd' }).waitFor();
        await page.context().setOffline(false);
        await page.route('**/api/status', route => route.fulfill({
            json: { tinyproxy_active: true, tinyproxy_check_status: 'active', vip_active: false }
        }));
        const checked = Math.floor(Date.now() / 1000);
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'degraded', checked, validFor: 20, owners: 0, quorate: true, witnessConnected: false,
            fencingConfigured: true, fencingReady: true, policySafe: true
        }));
        for (const [language, reason] of [
            ['en', 'Witness connection not confirmed'],
            ['nl', 'Verbinding met de witness niet bevestigd']
        ]) {
            await openGroup(page, base, language, 'availability');
            const protection = page.locator('#ha-protection-status');
            await protection.filter({ hasText: reason }).waitFor();
            assert.ok((await protection.textContent()).includes(language === 'en'
                ? 'No node currently holds the virtual IP' : 'Geen enkele node voert momenteel het virtuele IP'));
            await page.locator('#ha-policy-proxy').filter({ hasText: language === 'en'
                ? 'Proxy service is running' : 'Proxyservice draait' }).waitFor();
            assert.equal(await page.locator('#ha-protection-checked').getAttribute('datetime'),
                new Date(checked * 1000).toISOString());
            assert.equal(await page.locator('#diagnostics-title').count(), 1);
            assert.ok(!(await protection.textContent()).includes(language === 'en' ? 'No cluster quorum' : 'Geen quorum in het cluster'));
        }
        await page.unroute('**/api/status');
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'stopped', checked, validFor: 20, owners: 0, quorate: false, witnessConnected: true,
            fencingConfigured: true, fencingReady: true, policySafe: true, waitingForAll: true
        }));
        for (const [language, reason] of [
            ['en', 'Waiting for both proxy nodes to see each other before quorum can form'],
            ['nl', 'Quorum kan pas ontstaan zodra beide proxynodes elkaar hebben bereikt']
        ]) {
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor();
        }
        const diagnostics = await (await page.request.get(base + '/api/settings/diagnostics')).json();
        assert.equal(diagnostics.protection.waitingForAll, true);
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'unknown', checked, validFor: 20,
            evidenceUnavailable: 'pacemaker', waitingForAll: true }));
        for (const [language, reason] of [
            ['en', 'Pacemaker controller status is unavailable'],
            ['nl', 'De status van de Pacemaker-controller is niet beschikbaar']
        ]) {
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor();
            await page.locator('#ha-protection-checked').waitFor();
        }
        const partial = await (await page.request.get(base + '/api/settings/diagnostics')).json();
        assert.equal(partial.protection.evidenceUnavailable, 'pacemaker');
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'degraded', validFor: 20, quorate: true, witnessConnected: true,
            fencingConfigured: true, fencingReady: false, policySafe: true, localFencingCredential: 'expired'
        }));
        for (const [language, reason] of [
            ['en', 'Local Proxmox fencing credential expired'],
            ['nl', 'Lokale Proxmox-fencingtoken verlopen']
        ]) {
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor();
        }
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'degraded', validFor: 20, quorate: true, witnessConnected: true,
            fencingConfigured: true, fencingReady: true, policySafe: true, localFencingCredential: 'expiring'
        }));
        for (const [language, reason] of [
            ['en', 'Local Proxmox fencing credential expires within 7 days. Have it renewed.'],
            ['nl', 'Lokale Proxmox-fencingtoken verloopt binnen 7 dagen. Laat hem vernieuwen.']
        ]) {
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor();
        }
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'protected', validFor: 20, owners: 1, quorate: true, witnessConnected: true,
            fencingConfigured: true, fencingReady: true, policySafe: true, standby: 'offline'
        }));
        for (const [language, reason] of [
            ['en', 'No standby available: the other node is offline. Failover is not possible until it rejoins.'],
            ['nl', 'Geen standby beschikbaar: de andere node is offline. Failover is pas weer mogelijk als die terug in het cluster is.']
        ]) {
            await openGroup(page, base, language, 'availability');
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor();
        }
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'protected', validFor: 20, owners: 1, quorate: true, witnessConnected: true,
            fencingConfigured: true, fencingReady: true, policySafe: true, standby: 'available'
        }));
        await openGroup(page, base, 'nl', 'availability');
        await page.locator('#ha-protection-status').filter({ hasText: 'Quorum bevestigd; fencing ingesteld' }).waitFor();
        assert.ok(!(await page.locator('#ha-protection-status').textContent()).includes('Geen standby'));
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'unsafe', validFor: 20 }));
        await page.reload();
        await page.locator('#ha-protection-status').filter({ hasText: 'Mogelijk hebben beide nodes het virtuele IP' }).waitFor();
        // The start page shows both nodes from A's point of view.
        const nodeStatus = { configured_role: 'MASTER', current_state: 'MASTER', hostname: 'fixture-a', tinyproxy_active: true,
            tinyproxy_check_status: 'active', vip_active: true, vip_address: '192.0.2.10', canEditRules: true };
        await page.route('**/api/status', route => route.fulfill({ json: nodeStatus }));
        const publishedRevision = JSON.parse(readFileSync(file('ha-published-policy.json'), 'utf8')).revision;
        const contact = age => writeFileSync(file('ha-replication-status.json'), JSON.stringify({
            state: 'reported', revision: publishedRevision, checked: Math.floor(Date.now() / 1000) - age }));
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'protected', checked: Math.floor(Date.now() / 1000),
            validFor: 20, owners: 1, quorate: true, witnessConnected: true, fencingConfigured: true, fencingReady: true, policySafe: true }));
        for (const language of ['en', 'nl']) {
            for (const theme of ['light', 'dark']) {
                for (const width of [360, 1440]) {
                    seed();
                    contact(5);
                    await page.setViewportSize({ width, height: 800 });
                    await page.goto(base + '/?lang=' + language);
                    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                    const overview = page.locator('#clusterOverview');
                    await overview.locator('#clusterSummary').filter({
                        hasText: language === 'en' ? 'Both nodes are healthy.' : 'Beide nodes zijn in orde.' }).waitFor();
                    assert.equal(await overview.getAttribute('data-state'), 'active');
                    assert.equal(await overview.locator('[data-node="a"]').evaluate(card => card.classList.contains('holds-vip')), true);
                    assert.equal(await overview.locator('[data-node="b"]').evaluate(card => card.classList.contains('holds-vip')), false);
                    assert.equal(await overview.locator('[data-node="b"] [data-field="state"]').textContent(),
                        language === 'en' ? 'Reachable' : 'Bereikbaar');
                    assert.equal(await overview.locator('[data-node="b"] [data-field="address"]').textContent(), '192.0.2.12');
                    assert.match(await overview.locator('#clusterVip').textContent(), /192\.0\.2\.10 (on|op) node A/);
                    assert.match(await overview.locator('#clusterPolicy').textContent(), new RegExp(publishedRevision.slice(0, 12)));
                    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
                    const [a, b] = await Promise.all(['a', 'b'].map(node => overview.locator(`[data-node="${node}"]`).boundingBox()));
                    assert.ok(width < 651 ? b.y >= a.y + a.height : Math.abs(a.y - b.y) < 1, JSON.stringify({ width, a, b }));
                }
            }
        }
        let certificateState = 'expiring';
        const overviewValidity = async route => {
            const response = await route.fetch();
            const value = await response.json();
            await route.fulfill({ response, json: { ...value, policy: { ...value.policy, certificate: certificateState } } });
        };
        await page.route('**/api/cluster/overview', overviewValidity);
        for (const [language, expiring, expired, summary] of [
            ['en', 'Internal HA certificate expires within 30 days. Renew it on A.', 'The internal HA certificate has expired.', 'The cluster needs attention.'],
            ['nl', 'Intern HA-certificaat verloopt binnen 30 dagen. Vernieuw het op A.', 'Het interne HA-certificaat is verlopen.', 'Het cluster vraagt aandacht.']
        ]) {
            for (const [value, text] of [['expiring', expiring], ['expired', expired]]) {
                certificateState = value;
                seed();
                contact(5);
                await page.goto(base + '/?lang=' + language);
                await page.locator('#clusterPolicy').filter({ hasText: text }).waitFor();
                await page.locator('#clusterSummary').filter({ hasText: summary }).waitFor();
            }
        }
        await page.unroute('**/api/cluster/overview', overviewValidity);
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'protected', checked: Math.floor(Date.now() / 1000),
            validFor: 20, owners: 1, quorate: true, witnessConnected: true, fencingConfigured: true, fencingReady: true,
            policySafe: true, standby: 'excluded' }));
        for (const [language, note, summary] of [
            ['en', 'No standby available', 'The cluster needs attention.'],
            ['nl', 'Geen standby beschikbaar', 'Het cluster vraagt aandacht.']
        ]) {
            await page.goto(base + '/?lang=' + language);
            await page.locator('#clusterProtection').filter({ hasText: note }).waitFor();
            assert.equal(await page.locator('#clusterProtection').getAttribute('data-state'), 'fault');
            await page.locator('#clusterSummary').filter({ hasText: summary }).waitFor();
            // The status refreshes every ten seconds; a screen reader must not read the same line every time.
            await page.evaluate(() => {
                window.changes = 0;
                new MutationObserver(records => { window.changes += records.length; }).observe(document.getElementById('clusterSummary'), { childList: true, characterData: true, subtree: true });
            });
            for (let count = 0; count < 2; count += 1) {
                const answer = page.waitForResponse('**/api/cluster/overview');
                await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
                await answer;
                await page.waitForTimeout(150);
            }
            assert.equal(await page.evaluate(() => window.changes), 0, 'An unchanged status is not written again');
        }
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'degraded', checked: Math.floor(Date.now() / 1000),
            validFor: 20, owners: 1, quorate: true, witnessConnected: true, fencingConfigured: true, fencingReady: true,
            policySafe: true, ownerLost: true }));
        for (const [language, note, reason] of [
            ['en', 'Clients may have no proxy', 'fencing has not confirmed that it is off'],
            ['nl', 'Clients hebben mogelijk geen proxy', 'fencing heeft niet bevestigd dat die uit is']
        ]) {
            await page.goto(base + '/?lang=' + language);
            await page.locator('#clusterProtection').filter({ hasText: note }).waitFor();
            assert.equal(await page.locator('#clusterProtection').getAttribute('data-state'), 'fault');
            await page.goto(base + '/settings?lang=' + language);
            await page.locator('#ha-protection-status').filter({ hasText: reason }).waitFor({ state: 'attached' });
        }
        if (process.env.PP_BROWSER_PART !== 'cluster') {
            await checkSharedAccounts(page, base, setNode, file);
            await checkPolicyWriter(page, base, setNode);
        }
        contact(600);
        await page.goto(base + '/?lang=en');
        await page.locator('#clusterSummary').filter({ hasText: 'The cluster needs attention.' }).waitFor();
        assert.equal(await page.locator('[data-node="b"] [data-field="state"]').textContent(), 'No recent contact');
        assert.match(await page.locator('[data-node="b"] [data-field="detail"]').textContent(), /minutes ago/);
        await page.route('**/api/status', route => route.fulfill({ status: 503, json: {} }));
        await page.reload();
        await page.locator('[data-node="a"] [data-field="state"]').filter({ hasText: 'Status unconfirmed' }).waitFor();
        await page.unroute('**/api/status');
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'unsafe', validFor: 20 }));
        const monitor = await browser.newContext();
        assert.equal((await monitor.request.post(base + '/api/auth/login', { data: { username: 'monitor', password } })).status(), 200);
        const readOnly = await monitor.newPage();
        await readOnly.goto(base + '/settings?lang=en');
        assert.equal(await readOnly.locator('[data-ha-policy="rotate-key"]').count(), 0);
        await readOnly.goto(base + '/?lang=en');
        await readOnly.locator('#clusterOverview [data-node="b"] [data-field="state"]').filter({ hasText: /\S/ }).waitFor();
        assert.equal(await readOnly.locator('#clusterOverview [data-field="address"]:visible').count(), 0);
        assert.equal(await readOnly.locator('#clusterOverview a[href^="/settings"]').count(), 0);
        assert.equal((await monitor.request.post(base + '/api/proxy/ha-replication/rotate-key', { data: { password } })).status(), 403);
        assert.equal(await readOnly.locator('#https-control').count(), 0);
        assert.equal(await readOnly.locator('#cluster-preparation').count(), 0);
        assert.equal(await readOnly.locator('#diagnostics-title').count(), 0);
        assert.equal((await monitor.request.get(base + '/api/settings/cluster-readiness')).status(), 403);
        assert.equal((await monitor.request.get(base + '/api/settings/https')).status(), 403);
        await monitor.close();
        const proxyManager = await browser.newContext();
        assert.equal((await proxyManager.request.post(base + '/api/auth/login', { data: { username: 'manager', password } })).status(), 200);
        const managerPage = await proxyManager.newPage();
        await managerPage.goto(base + '/settings?lang=en');
        assert.equal(await managerPage.locator('#https-control').count(), 0);
        assert.equal(await managerPage.locator('#cluster-preparation').count(), 0);
        assert.equal((await proxyManager.request.get(base + '/api/settings/https/ca')).status(), 403);
        assert.equal((await proxyManager.request.post(base + '/api/settings/https/jobs', { data: { action: 'renew', password } })).status(), 403);
        await proxyManager.close();
        // A stale console keeps its open form in place and sends no further writes.
        await openGroup(page, base, 'nl', 'availability');
        await page.locator('.ha-maintenance > summary').click();
        await page.locator('[data-ha-policy="disconnect"]').click();
        const pendingPassword = page.locator('#ha-disconnect-form [name="password"]');
        await pendingPassword.fill('local unsaved fixture');
        await page.route('**/connection', route => route.fulfill({
            status: 204, headers: { 'X-ProxyPermit-Reachable': '1', 'X-ProxyPermit-Node': 'b' }
        }));
        await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
        const notice = page.locator('#connectivityNotice');
        await notice.locator('strong').filter({ hasText: 'De beheernode is gewisseld' }).waitFor();
        assert.equal(await pendingPassword.inputValue(), 'local unsaved fixture');
        let requestsAfterSwitch = 0;
        await page.route('**/api/auth/logout', route => { requestsAfterSwitch++; return route.abort(); });
        assert.equal(await page.evaluate(async () => {
            try { await fetch('/api/auth/logout', { method: 'POST' }); return false; }
            catch { return true; }
        }), true);
        assert.equal(requestsAfterSwitch, 0);
        await page.unroute('**/connection');
        await page.unroute('**/api/auth/logout');
        // A lost activation response must not strand the browser on HTTP or replay the POST.
        let activationPosts = 0;
        await page.route('**/api/settings/https', route => route.fulfill({ json: {
            revision: 'd'.repeat(64), names: ['IP:127.0.0.1'], node: 'fixture-a', role: 'a',
            managed: false, canEnable: true, canRenew: false,
            job: { phase: 'prepared', plan: 'a'.repeat(32), expires: Math.floor(Date.now()/1000) + 600,
                certificate: { caFingerprint: 'c'.repeat(64) } }
        } }));
        await page.route('**/api/settings/https/jobs', route => { activationPosts++; return route.abort(); });
        await openGroup(page, base, 'en', 'console');
        await page.locator('#https-trusted').check();
        await page.locator('#https-activate').click();
        await page.locator('#https-form [name="password"]').fill(password);
        await page.locator('#https-form [type="submit"]').click();
        await page.locator('#https-dialog').waitFor({ state: 'hidden' });
        await page.locator('#https-feedback').filter({ hasText: 'The activation reply was lost.' }).waitFor();
        const secure = new URL(base); secure.protocol = 'https:'; secure.pathname = '/settings';
        assert.equal(await page.locator('#https-feedback a').getAttribute('href'), secure.href);
        assert.equal(await page.locator('[data-https-transition]').getAttribute('href'), secure.href);
        assert.equal(activationPosts, 1);
        await page.unroute('**/api/settings/cluster-readiness');
        writeFileSync(file('cluster-web-enabled'), '');
        let planRevision = '', job, stagedPlan, packagesPrepared = false;
        await page.route('**/api/settings/cluster-readiness', route => route.fulfill({ json: {
            state: 'preparation', validFor: 90, webAvailable: true, planRevision, packagesPrepared,
            planLocked: packagesPrepared, checks: { time: 'pass' }, job, stagedPlan
        } }));
        await page.route('**/api/settings/cluster-plan/jobs', async route => {
            const data = route.request().postDataJSON();
            assert.equal(data.password, password);
            assert.equal(data.confirmed, true);
            assert.match(route.request().headers()['x-csrf-token'], /.+/);
            const id = data.action === 'stage' ? 'a'.repeat(32) : 'b'.repeat(32);
            if (data.action === 'stage') {
                assert.equal(data.plan.nodes[0].name, os.hostname().split('.')[0]);
                planRevision = data.planHash;
                stagedPlan = data.plan;
            } else {
                assert.equal(data.action, 'prepare');
                assert.equal(data.planHash, planRevision);
                assert.equal(data.plan, undefined);
                packagesPrepared = true;
            }
            job = { id, action: data.action, phase: 'complete' };
            await route.fulfill({ status: 202, json: { id } });
        });
        await page.setViewportSize({ width: 360, height: 740 });
        await openGroup(page, base, 'nl', 'availability');
        await page.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
        await page.locator('#cluster-preparation > summary').click();
        await page.locator('#cluster-platform').selectOption('proxmox');
        const nextStep = page.locator('#cluster-readiness-message');
        await nextStep.filter({ hasText: 'Vul de gegevens van Proxmox en de witness in' }).waitFor();
        const clusterForm = page.locator('#cluster-plan-form');
        assert.equal(await clusterForm.locator('[name=nodeAName]').inputValue(), os.hostname().split('.')[0]);
        for (const [name, value] of Object.entries({ nodeBName: 'node-b', nodeATarget: '8101',
            nodeBTarget: '8102', witness: '192.0.2.13', fenceAddress: '192.0.2.14' })) {
            await clusterForm.locator(`[name="${name}"]`).fill(value);
        }
        await clusterForm.locator('[type=submit]').click();
        await nextStep.filter({ hasText: 'Sla het gecontroleerde plan op deze node op.' }).waitFor();
        const firewall = page.locator('#cluster-plan-firewall');
        await firewall.locator('summary').click();
        await firewall.locator('code').filter({ hasText: /port 5405 proto udp/ }).waitFor();
        assert.ok(await firewall.evaluate(element => element.scrollWidth <= element.clientWidth));
        const clusterDialog = page.locator('#cluster-plan-dialog');
        for (const [button, result] of [['#cluster-plan-stage', 'Het plan is op deze node opgeslagen.'],
            ['#cluster-plan-prepare', 'De clusterpakketten zijn voorbereid op deze node.']]) {
            await page.locator(button).click();
            assert.equal(await clusterDialog.locator('[name=password]').evaluate(el => document.activeElement === el), true);
            await assertCredentialSpacing(clusterDialog);
            await clusterDialog.locator('[name=password]').fill(password);
            await clusterDialog.locator('[type=submit]').click();
            await page.locator('#cluster-plan-job-status').filter({ hasText: result }).waitFor();
        }
        await nextStep.filter({ hasText: 'Wissel de certificaten en sleutels uit' }).waitFor();
        assert.equal(await page.locator('#cluster-local-saved code').textContent(), planRevision);
        assert.equal(await page.locator('#cluster-plan-prepare').isDisabled(), true);
        await clusterForm.locator('[name=witness]').fill('192.0.2.55');
        await page.locator('#cluster-plan-load').click();
        assert.equal(await clusterForm.locator('[name=witness]').inputValue(), stagedPlan.witness);
        await page.unroute('**/api/settings/cluster-readiness');
        writeFileSync(file('cluster-status.json'), JSON.stringify({
            state: 'unknown', migrationPhase: 'reserving', validFor: 20,
            operation: 'a'.repeat(32), planHash: 'b'.repeat(64), transportProof: 'private'
        }));
        for (const [language, theme, width] of [['en', 'light', 1440], ['nl', 'dark', 360]]) {
            await page.setViewportSize({ width, height: 740 });
            await openGroup(page, base, language, 'availability');
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const migration = page.locator('#cluster-migration');
            await migration.locator('summary').focus();
            await page.keyboard.press('Enter');
            await migration.getByText(language === 'en' ? 'Reservation interrupted or in progress.' :
                'De reservering loopt nog of is onderbroken.', { exact: false }).waitFor();
            await migration.locator('code').filter({ hasText: 'scripts.deploy.cluster_guide' }).waitFor();
            await migration.locator('#cluster-migration-fingerprint').filter({ hasText: 'b'.repeat(64) }).waitFor();
            assert.equal(await migration.locator('#cluster-migration-operation').textContent(), 'a'.repeat(32));
            assert.ok(await migration.evaluate(element => element.scrollWidth <= element.clientWidth));
            const maintenance = page.locator('.ha-maintenance');
            await maintenance.locator(':scope > summary').press('Enter');
            await maintenance.locator('code').filter({ hasText: 'cluster_maintenance --status' }).waitFor();
            assert.match(await maintenance.getByRole('link').getAttribute('href'), new RegExp(`/${language}/`));
            await maintenance.locator('details > summary').press('Enter');
            await maintenance.locator('code').filter({ hasText: '--retire-ha --detached-ha --plan' }).waitFor();
            assert.equal(await maintenance.locator('#haRetireForm').count(), 0);
        }
        const recovery = await (await page.request.get(base + '/api/settings/cluster-readiness')).json();
        assert.equal(recovery.operation, 'a'.repeat(32));
        assert.equal(recovery.transportProof, undefined);
        await page.route('**/api/settings/cluster-readiness', route => route.fulfill({ json: {
            state: 'migration', phase: 'activating', validFor: 1, operation: 'a'.repeat(32), planHash: 'b'.repeat(64)
        } }));
        await openGroup(page, base, 'en', 'availability');
        await page.locator('#cluster-migration > summary').click();
        const phase = page.locator('#cluster-migration-phase');
        await phase.filter({ hasText: 'Activation requested.' }).waitFor();
        await phase.filter({ hasText: 'The local migration phase could not be confirmed.' }).waitFor();
        assert.equal(await page.locator('#cluster-migration-reference').isHidden(), true);
        assert.equal(await page.locator('#cluster-migration-operation').textContent(), '');
        writeFileSync(file('cluster-status.json'), JSON.stringify({ state: 'not-configured' }));
        writeFileSync(file('standalone'), '');
        await page.route('**/api/settings/ha/network', route => route.fulfill({ json: { networks: [
            { interface: 'ens18', address: '192.0.2.12', prefix: 24, network: '192.0.2.0/24', dynamic: false }
        ] } }));
        for (const [language, theme, width] of [['en', 'light', 1440], ['nl', 'dark', 360]]) {
            await page.setViewportSize({ width, height: 740 });
            await openGroup(page, base, language, 'availability');
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const setup = page.locator('details').filter({ has: page.locator('#haSetupMode') }).first();
            await setup.locator(':scope > summary').press('Enter');
            const mode = setup.locator('#haSetupMode');
            await setup.locator('#haSetupCreateHint').waitFor();
            assert.match(await setup.locator('#haSetupCreateHint').textContent(), /node A/);
            await mode.selectOption('join');
            await setup.locator('#haSetupJoinHint').waitFor();
            assert.match(await setup.locator('#haSetupJoinHint').textContent(), /node B/);
            assert.equal(await mode.getAttribute('aria-describedby'), 'haSetupJoinHint');
            assert.equal(await setup.locator('#haSetupCreateHint').isHidden(), true);
            assert.ok(await setup.evaluate(element => element.scrollWidth <= element.clientWidth));
        }
        console.log('Playwright HA: NL/EN, light/dark, mobile/desktop, focus, discard confirmation, reauthentication and monitor restrictions passed.');
    } finally {
        if (browser) await browser.close();
        if (child && child.exitCode === null) {
            const stopped = new Promise(resolve => child.once('exit', resolve));
            child.kill();
            await stopped;
        }
        if (path.dirname(state) === path.resolve(os.tmpdir()) && path.basename(state).startsWith('proxypermit-ha-browser-')) {
            rmSync(state, { recursive: true, force: true });
        }
    }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
