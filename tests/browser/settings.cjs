// Run with Playwright installed on NODE_PATH and the project's Python virtualenv.
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { group, openGroup, openForm, press, confirm, showRelease } = require('./settings-page.cjs');

const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const password = 'browser test passphrase';
const secondPassword = 'another browser passphrase';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function fixturePort() {
    const listener = net.createServer();
    await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
    const { port } = listener.address();
    await new Promise(resolve => listener.close(resolve));
    return port;
}

async function checkConnectivity(page, base, signedIn) {
    const context = page.context();
    const routes = signedIn ? ['/', '/lists', '/proxy', '/settings', '/privacy'] : ['/', '/missing'];
    for (const language of ['en', 'nl']) {
        for (const route of routes) {
            await page.goto(`${base}${route}?lang=${language}`);
            await page.locator('#connectivityNotice').waitFor({ state: 'attached' });
            for (const theme of ['light', 'dark']) {
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                await page.setViewportSize({ width: 320, height: 568 });
                const input = page.locator('input:not([type=hidden]):not([type=checkbox])').first();
                const editable = await input.count() && await input.isVisible() && await input.isEditable();
                const previous = editable ? await input.inputValue() : null;
                if (editable) await input.fill('offline draft');
                await context.setOffline(true);
                const notice = page.locator('#connectivityNotice');
                await notice.locator('strong').filter({ hasText: language === 'en' ? 'No network connection' : 'Geen netwerkverbinding' }).waitFor();
                assert.equal(await notice.isVisible(), true);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
                if (editable) assert.equal(await input.inputValue(), 'offline draft');
                const url = page.url();
                await page.evaluate(() => [...document.querySelectorAll('a[href]')].find(link => {
                    const url = new URL(link.href);
                    return url.origin === location.origin && (url.pathname !== location.pathname || url.search !== location.search);
                })?.click());
                assert.equal(page.url(), url);
                await context.setOffline(false);
                await notice.locator('[data-connection-dismiss]').waitFor();
                assert.equal(page.url(), url);
                if (editable) {
                    assert.equal(await input.inputValue(), 'offline draft');
                    await input.fill(previous);
                }
                await notice.locator('[data-connection-dismiss]').focus();
                await page.keyboard.press('Enter');
                assert.equal(await notice.isVisible(), false);
            }
        }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${base}/?lang=en`);
    // A server outage with the browser still online needs a different message.
    await page.route('**/connection', route => route.abort('failed'));
    await page.evaluate(() => fetch('/connection').catch(() => {}));
    const notice = page.locator('#connectivityNotice');
    await notice.locator('strong').filter({ hasText: 'Management console unavailable' }).waitFor();
    assert.equal(await page.evaluate(() => navigator.onLine), true);
    await page.unroute('**/connection');
    await notice.locator('[data-connection-retry]').evaluate(button => button.click());
    await notice.locator('[data-connection-dismiss]').click();
    for (const status of [401, 403, 429, 500]) {
        await page.route('**/api/connectivity-read', route => route.fulfill({ status, body: '{}' }));
        await page.evaluate(() => fetch('/api/connectivity-read'));
        await wait(100);
        assert.equal(await notice.isVisible(), false, `An isolated HTTP ${status} is not a connectivity outage`);
        await page.unroute('**/api/connectivity-read');
    }
    await page.route('**/api/validate', route => route.abort('failed'));
    await page.evaluate(() => fetch('/api/validate', { method: 'POST' }).catch(() => {}));
    await wait(200);
    assert.equal(await notice.isVisible(), false, 'A failed validation has not saved any changes');
    await page.unroute('**/api/validate');
    // A lost write response must never lead to an automatic resubmission.
    let mutations = 0;
    await page.route('**/api/connectivity-test', route => { mutations++; return route.abort('failed'); });
    await page.evaluate(() => fetch('/api/connectivity-test', { method: 'POST' }).catch(() => {}));
    await notice.locator('[data-connection-uncertain]').waitFor();
    await wait(200);
    assert.equal(mutations, 1);
    await notice.locator('[data-connection-dismiss]').click();
    await page.unroute('**/api/connectivity-test');
    if (signedIn) {
        await page.getByRole('button', { name: 'New rule' }).click();
        const draft = page.locator('#ruleDialog input[type=text]').first();
        await draft.fill('offline.example');
        await draft.focus();
        await context.setOffline(true);
        await notice.locator('strong').filter({ hasText: 'No network connection' }).waitFor();
        assert.equal(await page.locator('#ruleDialog').evaluate(dialog => dialog.open), true);
        assert.equal(await draft.inputValue(), 'offline.example');
        assert.equal(await draft.evaluate(input => document.activeElement === input), true);
        assert.equal(await notice.evaluate(element => element.matches(':popover-open')), true);
        await context.setOffline(false);
        await notice.locator('[data-connection-dismiss]').click();
        // Leave the fixture draft without publishing it.
        await page.goto(`${base}/?lang=en`);
    }
}

async function checkBackupAndStatus(page, base) {
    for (const endpoint of ['entries', 'status']) await page.route('**/api/' + endpoint, async route => {
        const response = await route.fetch();
        await route.fulfill({ response, json: { ...await response.json(), canEditRules: false,
            ...(endpoint === 'status' ? { current_state: 'MASTER', configured_role: 'BACKUP', vip_active: true, vip_address: '192.0.2.10' } : {}) } });
    });
    let writes = 0;
    const observe = request => { if (/\/api\/entries/.test(request.url()) && request.method() !== 'GET') writes++; };
    page.on('request', observe);
    for (const locale of ['en', 'nl']) {
        await page.goto(base + '/?lang=' + locale);
        await page.locator('#rulesAccessNotice:not([hidden])').waitFor();
        const card = page.locator('.entry-item').first();
        assert.equal(await card.getAttribute('draggable'), 'false');
        await card.locator('.button-danger').click({ force: true });
        await wait(1200);
        assert.equal(await page.locator('#rulesAccessNotice').isVisible(), true);
        assert.match(await page.locator('#rulesAccessNotice').textContent(), /node A/);
        assert.equal(await page.locator('#confirmModal').isVisible().catch(() => false), false);
    }
    assert.equal(writes, 0);
    page.off('request', observe);
    for (const endpoint of ['entries', 'status']) await page.unroute('**/api/' + endpoint);
    await page.goto(base + '/?lang=en');
}

// Pictures of history, search, docked logs and sign-ins, with example data in place of the fixture's records.
async function captureFeatures(page, base, locale) {
    const nl = locale === 'nl';
    const shot = (target, name) => target.screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, name) });
    const at = (day, hour, minute) => new Date(Date.UTC(2026, 11, day, hour, minute)).toISOString();
    const answers = new Map();
    const answer = async (pathname, json) => {
        const match = url => url.pathname === pathname;
        answers.set(pathname, match);
        await page.route(match, route => route.fulfill({ json }));
    };
    const open = async url => {
        await page.goto(base + url);
        await page.addStyleTag({ content: '#demoBanner { display: none !important; } .status-dot { animation: none !important; }' });
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
    };
    await page.setViewportSize({ width: 1360, height: 900 });

    const line = (text, description) => ({ kind: 'rule', text, description });
    await answer('/api/filter/check', { host: 'www.office.com', allowed: true, mode: 'allowlist', more: false, rules: [line('*.office.com', 'Microsoft 365')] });
    await open('/?lang=' + locale);
    await page.locator('.entry-item').first().waitFor();
    await page.locator('#openRuleCheck').click();
    await page.locator('#ruleCheckDialog input').first().fill('https://www.office.com/login');
    await page.keyboard.press('Enter');
    await page.locator('#ruleCheckRules li').waitFor();
    await page.evaluate(() => document.activeElement.blur());
    await shot(page.locator('#ruleCheckDialog'), 'check-address.png');
    await page.keyboard.press('Escape');
    const refused = (host, count, hour, minute, allowed = false) => ({ host, count, first: Date.parse(at(14, 7, 30)) / 1000, last: Date.parse(at(14, hour, minute)) / 1000, allowed, usable: true });
    await answer('/api/filter/blocked', { total: 5, requests: 118, partial: false, since: 0, mode: 'allowlist', silent: false, hosts: [refused('ads.example.org', 64, 9, 29),
        refused('cdn.example.net', 31, 9, 28, true), refused('fonts.example.org', 17, 9, 28), refused('login.example.com', 5, 9, 12), refused('updates.example.org', 1, 8, 2)] });
    await page.locator('#openBlocked').click();
    await page.locator('#blockedList li').nth(4).waitFor();
    await page.evaluate(() => document.activeElement.blur());
    await shot(page.locator('#blockedDialog'), 'blocked.png');
    await page.keyboard.press('Escape');
    await page.locator('#openSelection').click();
    await page.locator('.rule-select').nth(0).check();
    await page.locator('.rule-select').nth(1).check();
    await page.evaluate(() => { document.activeElement.blur(); scrollTo(0, 0); });
    await page.waitForTimeout(400);
    await shot(page.locator('#filter-rules'), 'select-rules.png');
    const shownRules = await (await page.request.get(base + '/api/entries')).json(), today = Date.UTC(2026, 11, 14) / 86400000;
    const unused = shownRules.entries.filter(entry => !['comment', 'empty'].includes(entry.type)).slice(0, 3)
        .map((entry, index) => ({ id: entry.id, seen: today - 60, used: index ? today - 48 + index : null, days: 41 - index }));
    await answer('/api/filter/usage', { rules: unused, revision: shownRules.revision, mode: 'allowlist', obstacle: null, counted: 60 });
    await page.locator('#openUnused').click();
    await page.locator('#unusedList li').first().waitFor();
    await page.evaluate(() => document.activeElement.blur());
    await shot(page.locator('#unusedDialog'), 'unused-rules.png');
    await page.keyboard.press('Escape');
    await page.locator('#openSelection').click();
    const difference = (added, removed) => ({ added, removed, reordered: false, addedCount: added.length, removedCount: removed.length });
    const portal = line('*.example.net', nl ? 'Leveranciersportaal' : 'Supplier portal');
    const old = line('files.example.org', nl ? 'Tijdelijk voor de migratie' : 'Temporary, for the migration');
    const change = (id, time, user, event, added, removed, sample) => ({ id, time, exact: true, reordered: false, added, removed, sample, user, event });
    await answer('/api/entries/history', { obstacle: null, changes: [
        change('c4', at(14, 9, 18), 'j.visser', 'whitelist_add', 1, 0, '*.example.net'),
        change('c3', at(14, 9, 0), 'j.visser', 'whitelist_delete', 0, 1, 'files.example.org'),
        change('c2', at(11, 13, 42), 's.bakker', 'whitelist_import', 4, 0, '*.office.com'),
        change('c1', at(10, 8, 5), 's.bakker', 'whitelist_add', 1, 0, 'github.com')] });
    await answer('/api/entries/history/c4', { id: 'c4', revision: 'example', change: difference([portal], []), restore: difference([], [portal]) });
    await answer('/api/entries/history/c3', { id: 'c3', revision: 'example', change: difference([], [old]), restore: difference([old], [portal]) });
    await open('/?lang=' + locale);
    await page.locator('.entry-item').first().waitFor();
    await page.locator('#openHistory').click();
    await page.locator('#historyList button').nth(1).click();
    await page.locator('#historyRestorePreview li').nth(1).waitFor();
    await shot(page.locator('#historyDialog'), 'history.png');
    await page.keyboard.press('Escape');

    await page.keyboard.press('Control+k');
    await page.locator('#commandInput').fill('updates');
    await page.locator('#commandPalette [aria-selected=true]').waitFor();
    await shot(page.locator('#commandPalette'), 'search.png');
    await page.locator('#commandPalette').evaluate(dialog => dialog.close());

    const denied = name => ({ timestamp: at(14, 9, 29), service: 'tinyproxy', level: 'NOTICE', message: `Proxying refused on filtered domain "${name}"`, meta: {} });
    const log = (minute, second, service, level, message) => ({ timestamp: new Date(Date.UTC(2026, 11, 14, 9, minute, second)).toISOString(), service, level, message, meta: {} });
    const logs = [log(30, 4, 'tinyproxy', 'INFO', 'CONNECT github.com:443 HTTP/1.1'), denied('cdn.example.org'), denied('fonts.example.org'),
        log(27, 41, 'tinyproxy', 'INFO', 'CONNECT outlook.office.com:443 HTTP/1.1'), log(18, 2, 'manager', 'INFO', 'Tinyproxy configuration reloaded')];
    const isLogs = url => url.pathname === '/api/logs' && url.searchParams.get('limit') !== '60';
    answers.set('logs', isLogs);
    await page.route(isLogs, route => route.fulfill({ json: { logs, pagination: { total: logs.length, offset: 0, hasMore: false } } }));
    await page.locator('#shellNavigation a[href*="logs"]').click();
    await page.locator('#loggingModal .log-row').first().waitFor();
    if (await page.locator('#logDockToggle').getAttribute('aria-pressed') !== 'true') await page.locator('#logDockToggle').click();
    await page.locator('#nodeHostname').evaluate(value => { value.textContent = 'proxy-01'; });
    await page.setViewportSize({ width: 1360, height: 1160 });
    await page.locator('#loggingModal').getByText(/^(Last fetched at|Laatst opgehaald om)/).last().evaluate((label, dutch) => {
        label.textContent = dutch ? 'Laatst opgehaald om 10:30:10' : 'Last fetched at 10:30:10';
    }, nl);
    await page.evaluate(() => window.scrollTo(0, document.querySelector('.entries-list').getBoundingClientRect().top + scrollY - 170));
    await shot(page, 'logs-docked.png');
    await page.setViewportSize({ width: 1360, height: 900 });
    await page.locator('#logDockToggle').click();
    await page.keyboard.press('Escape');

    const signIn = (time, user, success, address, client, newAddress = false) => ({ time, success, event: success ? 'login_success' : 'login_failed',
        user, address, name: '', client, method: 'local', newAddress });
    await answer('/api/sign-ins', { everyone: true, days: 30, addressMode: 'full', partial: false, items: [
        signIn(at(14, 8, 54), 'j.visser', true, '192.0.2.24', 'Firefox · Windows'), signIn(at(14, 8, 53), 'j.visser', false, '192.0.2.24', 'Firefox · Windows'),
        signIn(at(13, 13, 30), 's.bakker', true, '198.51.100.7', 'Edge · Windows', true), signIn(at(12, 7, 48), 's.bakker', true, '192.0.2.31', 'Edge · Windows')] });
    await open('/settings?lang=' + locale);
    await page.setViewportSize({ width: 1360, height: 1300 });
    await group(page, 'start');
    // A node that is almost ready.
    await page.evaluate(() => { for (const name of ['https', 'factor', 'lockout', 'notifications', 'updates']) settingsStep(name, true); });
    await shot(page.locator('#settingsSections'), 'settings-start.png');
    await page.setViewportSize({ width: 1360, height: 900 });
    await group(page, 'users');
    await page.locator('#signInList li').first().waitFor();
    await shot(page.locator('#sign-ins'), 'sign-ins.png');
    await answer('/api/settings/notifications', { revision: 'example', problems: [], waiting: 0, scheduled: true, checked: Date.UTC(2026, 11, 14, 9, 30) / 1000,
        delivery: { email: { time: Date.UTC(2026, 11, 14, 9, 2) / 1000, error: null } }, nextSummary: Date.UTC(2026, 11, 21, 8, 0) / 1000, summaryRequested: false, settings: { language: locale, summary: 0, topics: ['service', 'ha', 'certificates', 'security'],
            email: { host: 'smtp.example.com', port: 587, security: 'starttls', username: 'proxypermit', hasPassword: true, sender: 'proxypermit@example.com', recipients: [nl ? 'beheer@example.com' : 'admin@example.com'] },
            webhook: { host: 'example.webhook.office.com', format: 'teams' } } });
    await page.reload();
    await page.addStyleTag({ content: '#demoBanner { display: none !important; }' });
    await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
    await group(page, 'messages');
    await openForm(page, 'notifications');
    await page.locator('#notifyForm [name=useEmail]:checked').waitFor();
    await shot(page.locator('#notifications'), 'notifications.png');
    await answer('/api/settings/backup/inspect', { review: 'example', version: '1.4.4', node: 'proxy-01', created: at(12, 7, 0), parts: {
        rules: { changed: true, blocked: null, needsProxy: false, change: difference([old], [portal]) },
        proxy: { changed: false, blocked: null, omitted: [], change: difference([], []) },
        branding: { changed: true, name: nl ? 'Gemeente Voorbeeldstad' : 'Example City Council', logo: true },
        accounts: { changed: true, added: ['m.jansen'], removed: [], changed: ['j.visser'], kept: 's.bakker' },
        notifications: { changed: true, channels: ['email'] },
        settings: { changed: false, manual: true, lines: [] } } });
    await page.setViewportSize({ width: 1360, height: 1100 });
    for (const [name, card, file] of [['users', 'server-settings', 'server-settings.png'], ['messages', 'privacy-retention', 'privacy-settings.png']]) {
        await group(page, name);
        await page.locator(`#${card} [data-server-settings]`).click();
        await page.evaluate(() => document.activeElement.blur());
        await shot(page.locator('#serverSettingsDialog'), file);
        await page.keyboard.press('Escape');
    }
    await group(page, 'maintenance');
    await page.locator('#updateSourceButton').click();
    await page.locator('#updateSourceForm [name=enabled]').check();
    await page.locator('#updateSourceForm [value=other]').check();
    await page.locator('#updateSourceForm [name=source]').fill('https://git.example.com/it/proxypermit');
    await page.evaluate(() => document.activeElement.blur());
    await shot(page.locator('#updateSourceDialog'), 'update-server.png');
    await page.keyboard.press('Escape');
    await page.locator('#backupFile').setInputFiles({ name: 'proxypermit-proxy-01.json', mimeType: 'application/json', buffer: Buffer.from('{}') });
    await page.locator('#restoreParts summary').click();
    await page.evaluate(() => document.activeElement.blur());
    await shot(page.locator('#restoreDialog'), 'backup.png');
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 1360, height: 900 });
    for (const match of answers.values()) await page.unroute(match);
    await page.goto(base + '/?lang=' + locale);
}

async function checkModeAndCapture(page, base, filterPath) {
    for (const locale of ['en', 'nl']) {
        await page.goto(base + '/proxy?lang=' + locale);
        await page.locator('#filter-policy-mode:not([disabled])').waitFor();
        const original = await page.locator('#config').inputValue();
        await page.locator('#filter-policy-mode').selectOption('allowlist');
        await page.locator('#filter-policy-review').click();
        const dialog = page.locator('#filter-policy-dialog');
        await dialog.waitFor();
        if (process.env.PP_DOC_SCREENSHOTS) {
            const directory = path.join(root, 'docs/assets', locale);
            mkdirSync(directory, { recursive: true });
            await page.setViewportSize({ width: 1360, height: 900 });
            await page.evaluate(() => document.documentElement.dataset.theme = 'light');
            await dialog.screenshot({ animations: 'disabled', path: path.join(directory, 'filter-mode.png') });
        }
        await dialog.locator('button[value=apply]').click();
        assert.equal(await dialog.evaluate(value => value.open), true);
        await page.locator('#filter-policy-confirm').check();
        await dialog.locator('button[value=apply]').click();
        await page.locator('#draft-panel[data-state=dirty]').waitFor();
        assert.match(await page.locator('#config').inputValue(), /FilterDefaultDeny Yes/);
        assert.equal(await page.locator('#draft-panel').getAttribute('data-state'), 'dirty');
        assert.match(await page.locator('#draft-diff').textContent(), /\+ FilterDefaultDeny Yes/);
        if (process.env.PP_DOC_SCREENSHOTS) await page.locator('#draft-panel').screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'draft.png') });
        const saved = await (await page.request.get(base + '/api/proxy/config')).json();
        assert.equal(saved.content, original, 'Mode selection must not save or activate automatically');
        await page.locator('#draft-save').click();
        await page.locator('#draft-panel[data-state=staged]').waitFor();
        assert.match(await page.locator('#draft-diff').textContent(), /\+ FilterDefaultDeny Yes/);
        const persisted = await (await page.request.get(base + '/api/proxy/config')).json();
        assert.equal(persisted.activeContent, original);
        assert.equal(persisted.staged, true);
        const endpoint = '**/api/proxy/config';
        await page.route(endpoint, async route => {
            const response = await route.fetch();
            const json = await response.json();
            await route.fulfill({ response, json: {...json, recoveryRequired: true, canEdit: false, canActivate: false} });
        });
        await page.reload();
        await page.locator('#draft-state').filter({hasText: locale === 'nl' ? 'Beleidsherstel nodig' : 'Policy recovery required'}).waitFor();
        assert.equal(await page.locator('#draft-publish').isDisabled(), true);
        assert.equal(await page.locator('#draft-discard').isDisabled(), true);
        assert.equal(await page.locator('#draft-diff-details').isVisible(), false);
        await page.unroute(endpoint);
        await page.reload();
        await page.locator('#draft-discard:not([disabled])').waitFor();
        page.once('dialog', dialog => dialog.accept());
        await page.locator('#draft-discard').click();
        await page.locator('#draft-panel[data-state=idle]').waitFor();
        await page.locator('#config').evaluate((input, value) => { input.value = value; input.dispatchEvent(new Event('input', { bubbles: true })); }, original);
        if (process.env.PP_DOC_SCREENSHOTS) {
            const originalRules = readFileSync(filterPath, 'utf8');
            const nl = locale === 'nl';
            const hour = 3600000;
            const activity = [['whitelist_add', 'j.visser', 0.2], ['whitelist_update', 'j.visser', 0.5], ['login_success', 'j.visser', 0.6],
                ['tinyproxy_config_saved', 's.bakker', 20], ['account_role', 's.bakker', 21], ['whitelist_reorder', 'j.visser', 27]];
            const isActivity = url => url.pathname === '/api/logs' && url.searchParams.get('service') === 'audit' && url.searchParams.get('limit') === '60';
            await page.route(isActivity, route => route.fulfill({ json: { logs: activity.map(([event, username, age]) => ({
                timestamp: new Date(Date.UTC(2026, 11, 14, 9, 30) - age * hour).toISOString(), service: 'audit', level: 'INFO', message: event, audit: { event, username, ...(event.startsWith('whitelist_') ? { filterVersion: 'example' } : {}) } })) } }));
            const heading = locale === 'nl' ? 'Bedrijfstoepassingen' : 'Business applications';
            const source = locale === 'nl' ? 'Broncode en samenwerking' : 'Source control and collaboration';
            const packages = locale === 'nl' ? 'Pakketupdates' : 'Package updates';
            writeFileSync(filterPath, `# ${heading}\n^github\\.com(:[0-9]+)?$  # ${source}\n^packages\\.example\\.com(:[0-9]+)?$  # ${packages}\n` +
                `^(.+\\.)?ubuntu\\.com(:[0-9]+)?$  # ${nl ? 'Beveiligingsupdates' : 'Security updates'}\n^(.+\\.)?docker\\.io(:[0-9]+)?$  # ${nl ? 'Containerimages' : 'Container images'}\n` +
                `# ${nl ? 'Kantoor' : 'Office'}\n^(.+\\.)?office\\.com(:[0-9]+)?$  # ${nl ? 'E-mail en documenten' : 'Email and documents'}\n` +
                `^(.+\\.)?example\\.net(:[0-9]+)?$  # ${nl ? 'Leveranciersportaal' : 'Supplier portal'}\n`);
            await page.goto(base + '/?lang=' + locale);
            await page.locator('.entry-item').first().waitFor();
            await page.locator('#nodeHostname').evaluate(value => value.textContent = 'proxy-01');
            await page.locator('#activityList li').first().waitFor();
            // The pictures show example data; the fixture's demo banner is not part of a normal console.
            await page.addStyleTag({ content: '#demoBanner { display: none !important; } .status-dot { animation: none !important; }' });
            const overviewHeight = await page.evaluate(() => Math.max(900, document.documentElement.scrollHeight));
            await page.setViewportSize({ width: 1360, height: overviewHeight });
            // A fixed time keeps the picture the same on every run.
            await page.locator('#statusChecked').evaluate((label, dutch) => { label.textContent = dutch ? 'Bijgewerkt om 10:30:00' : 'Updated at 10:30:00'; }, nl);
            const sidebar = await page.locator('.sidebar').boundingBox();
            assert.ok(sidebar.height >= overviewHeight - 1, 'Overview capture must include the full sidebar');
            await page.screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'overview.png') });
            await page.setViewportSize({ width: 1360, height: 900 });
            await page.locator('#openRuleDialog').click();
            await page.locator('#domainInput').fill('updates.example.com');
            await page.locator('#regexPreview[data-state=valid]').waitFor();
            await page.locator('#ruleExpiry').selectOption('604800');
            await page.locator('#ruleDialog').screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'new-rule.png') });
            page.once('dialog', prompt => prompt.accept());
            await page.keyboard.press('Escape');
            const directory = path.join(root, 'docs/assets', locale);
            const signIn = await page.context().browser().newPage({ viewport: { width: 1100, height: 760 } });
            try {
                await signIn.goto(base + '/?lang=' + locale);
                await signIn.locator('#loginForm').waitFor();
                await signIn.evaluate(() => document.documentElement.dataset.theme = 'light');
                await signIn.locator('.signin-card').screenshot({ animations: 'disabled', path: path.join(directory, 'sign-in.png') });
            } finally { await signIn.close(); }
            await page.locator('button[onclick="openImportModal()"]').click();
            await page.locator('#importContent').fill('# Package repository\nupdates.example.com');
            await page.locator('#importPreview').getByText('updates.example.com').waitFor();
            await page.locator('#importModal .modal-content').screenshot({ animations: 'disabled', path: path.join(directory, 'import.png') });
            page.once('dialog', prompt => prompt.accept());
            await page.keyboard.press('Escape');
            // Use synthetic, stable log data: never publish local audit records.
            await page.route('**/api/logs?*', route => route.fulfill({ json: {
                logs: [
                    { timestamp: '2026-11-13T09:30:00Z', service: 'manager', level: 'INFO', message: 'Tinyproxy configuration reloaded' },
                    { timestamp: '2026-11-13T09:28:00Z', service: 'audit', level: 'INFO', message: 'AUDIT event=whitelist_add, username=demo-admin', audit: { event: 'whitelist_add', username: 'demo-admin' } },
                    { timestamp: '2026-11-13T09:25:00Z', service: 'tinyproxy', level: 'WARNING', message: 'Connection to upstream proxy timed out' }
                ], pagination: { total: 3, offset: 0, hasMore: false }
            } }));
            await page.setViewportSize({ width: 1360, height: 650 });
            await page.locator('#shellNavigation a[href*="logs"]').click();
            await page.locator('#loggingModal .log-row').first().waitFor();
            await page.evaluate(() => document.documentElement.dataset.theme = 'dark');
            await page.locator('#loggingModal .modal-content').screenshot({ animations: 'disabled', path: path.join(directory, 'logs-dark.png') });
            await page.keyboard.press('Escape');
            await page.unroute('**/api/logs?*');
            await page.setViewportSize({ width: 390, height: 844 });
            await page.screenshot({ animations: 'disabled', path: path.join(directory, 'overview-mobile.png') });
            await page.setViewportSize({ width: 1360, height: 900 });
            await page.evaluate(() => document.documentElement.dataset.theme = 'light');
            await captureFeatures(page, base, locale);
            writeFileSync(filterPath, originalRules);
            await page.unroute(isActivity);
        }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base + '/?lang=en');
}

async function checkWorkspaceTools(page, base) {
    for (const [locale, text] of Object.entries({
        en: { palette: 'Search and actions', planned: 'Not available yet', topic: 'Protected HA on VMware and physical servers', empty: 'No recent changes.' },
        nl: { palette: 'Zoeken en acties', planned: 'Nog niet beschikbaar', topic: 'Beveiligde HA op VMware en fysieke servers', empty: 'Geen recente wijzigingen.' }
    })) for (const theme of ['light', 'dark']) for (const width of [1440, 320]) {
        await page.setViewportSize({ width, height: 700 });
        await page.goto(`${base}/?lang=${locale}`);
        await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
        await page.locator('.entry-item').first().waitFor();
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `Overview fits ${width}px`);
        const palette = page.locator('#commandPalette');
        await page.keyboard.press('Control+k');
        await palette.waitFor();
        assert.equal(await page.evaluate(() => document.activeElement.id), 'commandInput');
        assert.equal(await palette.getAttribute('aria-label'), text.palette);
        const selected = () => palette.locator('[aria-selected=true]').getAttribute('id');
        const first = await selected();
        await page.keyboard.press('ArrowDown');
        assert.notEqual(await selected(), first);
        assert.equal(await page.locator('#commandInput').getAttribute('aria-activedescendant'), await selected());
        await page.keyboard.press('ArrowUp');
        assert.equal(await selected(), first);
        const box = await palette.boundingBox();
        assert.ok(box.x >= 0 && box.x + box.width <= width && box.y >= 0 && box.y + box.height <= 700, JSON.stringify(box));
        // A planned function explains itself instead of failing.
        await page.locator('#commandInput').fill('witness');
        await page.keyboard.press('Enter');
        const planned = page.locator('#plannedDialog');
        await planned.waitFor();
        assert.equal(await palette.isVisible(), false);
        assert.equal(await planned.locator('h3').textContent(), text.topic);
        assert.equal(await planned.locator('.planned-badge').textContent(), text.planned);
        assert.match(await page.locator('#plannedRoadmap').getAttribute('href'), locale === 'nl' ? /nl\/vervolgwerk\/#beveiligde-ha$/ : /en\/planned-work\/#protected-ha$/);
        const contrast = await page.evaluate(() => {
            const luminance = color => color.match(/[\d.]+/g).slice(0, 3).map(Number)
                .map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; })
                .reduce((sum, v, index) => sum + v * [0.2126, 0.7152, 0.0722][index], 0);
            const surface = luminance(getComputedStyle(document.querySelector('#plannedDialog .workspace-panel')).backgroundColor);
            return ['#plannedDialog .planned-badge', '#plannedBody p', '#plannedTitle', '.activity-card .help-text'].map(selector => {
                const value = luminance(getComputedStyle(document.querySelector(selector)).color);
                return [selector, (Math.max(value, surface) + 0.05) / (Math.min(value, surface) + 0.05)];
            }).filter(([, ratio]) => ratio < 4.5);
        });
        assert.deepEqual(contrast, [], `${theme} contrast`);
        await page.keyboard.press('Escape');
        assert.equal(await planned.isVisible(), false);
        if (width === 1440) await page.locator('[data-open-palette]').click();
        else await page.keyboard.press('Meta+k');
        await page.locator('#commandInput').fill('zzz-no-match');
        await page.keyboard.press('Enter');
        assert.equal(await page.locator('#searchInput').inputValue(), 'zzz-no-match');
        assert.equal(await page.locator('.entry-item').count(), 0);
        await page.locator('#clearSearch').click();
        await page.locator('.entry-item').first().waitFor();
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    // The counters filter the list by kind; the audit log feeds the activity panel.
    await page.goto(base + '/?lang=en');
    await page.locator('.entry-item').first().waitFor();
    const comments = page.locator('[data-rule-kind=comment]');
    await page.locator('[data-rule-kind=rule]').click();
    assert.equal(await page.locator('.rule-card.comment').count(), 0);
    await comments.click();
    assert.equal(await comments.getAttribute('aria-pressed'), 'true');
    assert.equal(await page.locator('[data-rule-kind=rule]').getAttribute('aria-pressed'), 'false');
    assert.ok(await page.locator('.rule-card.comment').count() > 0);
    await comments.click();
    assert.equal(await comments.getAttribute('aria-pressed'), 'false');
    await page.locator('#activityList li').first().waitFor();
    assert.match(await page.locator('#activityList').textContent(), /Signed in/);
    // An open window keeps its input: the palette does not open on top of it.
    await page.getByRole('button', { name: 'New rule' }).click();
    await page.keyboard.press('Control+k');
    assert.equal(await page.locator('#commandPalette').isVisible(), false);
    await page.keyboard.press('Escape');
    // Actions and rule searches also work from another page.
    await page.goto(base + '/settings?lang=en');
    await page.keyboard.press('Control+k');
    await page.locator('#commandInput').fill('new rule');
    await page.keyboard.press('Enter');
    await page.locator('#ruleDialog').waitFor();
    assert.equal(new URL(page.url()).hash, '');
    await page.keyboard.press('Escape');
    await page.goto(base + '/settings?lang=en');
    await page.keyboard.press('Control+k');
    await page.locator('#commandInput').fill('witness');
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('#plannedTitle').textContent(), 'Protected HA on VMware and physical servers');
    await page.keyboard.press('Escape');
    await page.keyboard.press('Control+k');
    await page.locator('#commandInput').fill('browser fixture');
    await page.keyboard.press('Enter');
    await page.locator('#searchInput').waitFor();
    await page.waitForFunction(() => document.getElementById('searchInput').value === 'browser fixture');
    await page.goto(base + '/?lang=en');
}

// Verify, review and install a signed release against a mocked service, including the console restart.
async function checkFilterHistory(page, base) {
    const entries = async () => (await (await page.request.get(base + '/api/entries')).json());
    const original = (await entries()).entries.map(entry => entry.original);
    for (const content of ['history-one.example', '*.history-two.example']) {
        const response = await page.request.post(base + '/api/entries', { data: { content, description: 'Long description <b>of a rule</b>', auto_restart: false } });
        assert.equal(response.status(), 200);
    }
    const settled = () => page.waitForFunction(() => !document.getElementById('historyDetail').hidden && !document.getElementById('historyMessage').textContent);
    for (const language of ['nl', 'en']) {
        await page.goto(base + '/?lang=' + language);
        // A rule change in the activity panel opens directly in the history.
        await page.locator('#activityList [data-filter-version]').first().click();
        await settled();
        assert.equal(await page.locator('#historyList [aria-current=true]').count(), 1);
        assert.match(await page.locator('#historyChange').textContent(), /\*\.history-two\.example.*<b>of a rule<\/b>/);
        assert.match(await page.locator('#historyMeta').textContent(), /^admin · /);
        assert.equal(await page.locator('#historyRestorePreview li').count(), 0);
        await page.locator('#historyList button').nth(1).click();
        await page.waitForFunction(() => document.querySelectorAll('#historyRestorePreview li').length === 2);
        for (const theme of ['light', 'dark']) {
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            for (const [width, height] of [[320, 568], [844, 390], [1440, 900]]) {
                await page.setViewportSize({ width, height });
                const box = await page.locator('#historyDialog').boundingBox();
                assert.ok(box.x >= 0 && box.y >= 0 && box.x + box.width <= width && box.y + box.height <= height, JSON.stringify(box));
                assert.equal(await page.locator('#historyDetail').evaluate(node => node.scrollWidth <= node.clientWidth), true);
                if (process.env.PP_HISTORY_SHOT) await page.screenshot({ path: `${process.env.PP_HISTORY_SHOT}-${language}-${theme}-${width}.png` });
            }
        }
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#historyDialog').isVisible(), false);
    }
    await page.keyboard.press('Control+k');
    await page.locator('#commandInput').fill('change history');
    await page.keyboard.press('Enter');
    await settled();
    await page.locator('#historyList button').nth(1).click();
    await page.waitForFunction(() => document.querySelectorAll('#historyRestorePreview li').length === 2);
    // Someone else changes the rules meanwhile: nothing is restored and the comparison is refreshed.
    await page.request.post(base + '/api/entries', { data: { content: 'history-three.example', auto_restart: false } });
    await page.getByRole('button', { name: 'Restore these rules' }).click();
    await page.waitForFunction(() => document.getElementById('historyMessage').textContent.startsWith('The rules changed.'));
    assert.equal(await page.locator('#historyRestorePreview li').count(), 3);
    assert.equal((await entries()).count, original.length + 3);
    await page.getByRole('button', { name: 'Restore these rules' }).click();
    await page.waitForFunction(() => document.getElementById('historyMessage').dataset.state === 'success');
    assert.deepEqual((await entries()).entries.map(entry => entry.original), original);
    assert.match(await page.locator('#historyList li').first().textContent(), /Earlier filter rules restored/);
    await page.keyboard.press('Escape');
    await page.goto(base + '/?lang=en');
}

// A link from another page prepares the change; only the user publishes it.
async function checkRecording(page, base) {
    const endpoint = '**/api/proxy/config', level = () => page.locator('#config').inputValue().then(text => text.match(/^LogLevel.*$/gm));
    let written = 'LogLevel Warning', more = {}, sent = 0;
    await page.route(endpoint, async route => {
        if (route.request().method() !== 'GET') { sent += 1; return route.abort(); }
        const response = await route.fetch(), json = await response.json();
        const content = json.content.split('\n').filter(line => line && !/^LogLevel/.test(line)).concat(written, '').join('\n');
        return route.fulfill({ response, json: { ...json, content, activeContent: content, canActivate: true, ...more } });
    });
    const open = async hash => {
        await page.goto('about:blank');
        await page.goto(base + '/proxy' + hash);
        await page.locator('#filter-policy-mode').waitFor();
        await page.waitForFunction(() => document.querySelector('#config').value && !document.querySelector('#validate').disabled);
    };
    for (const [language, words] of [['en', { notice: /Recording blocked destinations is ready/, connect: /which device visits what/, already: /already records/, node: /primary HA node/, label: /names of blocked/ }],
        ['nl', { notice: /vastleggen van geblokkeerde bestemmingen staat klaar/, connect: /welk apparaat wat bezoekt/, already: /legt dit al vast/, node: /HA-node/, label: /namen van geblokkeerde/ }]]) {
        const message = page.locator('#message');
        [written, more] = ['LogLevel Warning', {}];
        await open(`?lang=${language}#record-notice`);
        await message.filter({ hasText: words.notice }).waitFor();
        assert.deepEqual(await level(), ['LogLevel Notice']);
        assert.equal(await page.locator('#draft-panel').getAttribute('data-state'), 'dirty');
        assert.equal(await page.locator('#draft-diff').textContent(), '+ LogLevel Notice\n- LogLevel Warning\n');
        assert.equal(await page.locator('#draft-publish').evaluate(button => button === document.activeElement && !button.disabled), true);
        assert.equal(new URL(page.url()).hash, '');
        // The task shows the level of the draft in words, and changes it like any other setting.
        await page.locator('[data-directive=LogLevel]').click();
        assert.equal(await page.locator('#choice').inputValue(), 'Notice');
        assert.match(await page.locator('#choice option:checked').textContent(), words.label);
        await page.locator('#choice').selectOption('Connect');
        await page.locator('#insert').click();
        assert.deepEqual(await level(), ['LogLevel Connect']);
        // Tinyproxy wants quotes around a text and none around a network. The form takes care of that.
        for (const [section, name, typed, stored] of [['Headers', 'ViaProxyName', 'proxy', 'ViaProxyName "proxy"'], ['Headers', 'AddHeader', '"X-A" "b"', 'AddHeader "X-A" "b"'], ['Access', 'Allow', '"192.0.2.0/24"', 'Allow 192.0.2.0/24']]) {
            await page.locator('#section').selectOption(section);
            await page.locator('#directive').selectOption(name);
            await page.locator('#value').fill(typed);
            await page.locator('#insert').click();
            assert.ok((await page.locator('#config').inputValue()).split('\n').includes(stored), stored);
        }
        for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 320]]) {
            await page.setViewportSize({ width, height: 800 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `proxy page at ${width}`);
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        page.once('dialog', dialog => dialog.accept());
        await open('#record-connect');
        await message.filter({ hasText: words.connect }).waitFor();
        assert.deepEqual(await level(), ['LogLevel Connect']);
        page.once('dialog', dialog => dialog.accept());
        // Never lower what is recorded, and leave a node alone that follows another one.
        for (const [current, extra, expected] of [['LogLevel Info', {}, words.already], ['LogLevel Warning', { canEdit: false, canActivate: false }, words.node]]) {
            [written, more] = [current, extra];
            await open('#record-notice');
            await message.filter({ hasText: expected }).waitFor();
            assert.deepEqual(await level(), [current]);
            assert.equal(await page.locator('#draft-panel').getAttribute('data-state'), 'idle');
        }
    }
    assert.equal(sent, 0, 'Nothing is saved before the user publishes');
    await page.unroute(endpoint);
    await page.goto(base + '/?lang=en');
}

// The downloaded page of the logs is in the language of the reader, and shows harmful text as text.
async function checkLogFile(page, base) {
    for (const [language, words] of [['en', [/Page 1 of 3, with 1 of about 300 lines/, /one page only/, /personal data/]], ['nl', [/Pagina 1 van 3, met 1 van ongeveer 300 regels/, /maar één pagina/, /persoonsgegevens/]]]) {
        await page.goto(`${base}/?lang=${language}`);
        await page.locator('.rule-card').first().waitFor();
        const [file] = await Promise.all([page.waitForEvent('download'),
            page.evaluate("allLogs = [{ timestamp: '2026-12-29T12:00:00Z', level: 'INFO', service: 'audit', message: 'fixture <b>line</b>' }]; logTotalCount = 300; downloadLogs()")]);
        const text = readFileSync(await file.path(), 'utf8');
        for (const expected of [...words, /\[INFO\] \(audit\) fixture <b>line<\/b>$/]) assert.match(text, expected);
        assert.doesNotMatch(text, /\{\d\}|undefined|null/);
    }
    await page.goto(base + '/?lang=en');
}

// WCAG 2.2 AA on every page and in the windows, in both themes and also on a phone.
async function checkAccessibility(page, base) {
    const source = readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8'), found = new Map();
    const inspect = async (where, page) => {
        // Colours fade in; measure what stays.
        await page.evaluate(() => Promise.all(document.getAnimations().filter(item => item.effect?.getComputedTiming().iterations !== Infinity).map(item => item.finished.catch(() => {}))));
        if (!await page.evaluate(() => Boolean(window.axe))) await page.evaluate(source);
        const { violations } = await page.evaluate(() => axe.run(document, {
            runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'],
            // It counts the key combination and the tagline, which are not part of the name on purpose.
            rules: { 'label-content-name-mismatch': { enabled: false } },
        }));
        for (const { id, nodes } of violations) for (const { target, html } of nodes) {
            const key = `${id}: ${target.join(' ')}`;
            if (!found.has(key)) found.set(key, `${where}: ${html.slice(0, 160)}`);
        }
    };
    const start = async (address, theme) => {
        await page.goto('about:blank');
        await page.goto(`${base}${address}?lang=en`);
        await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
        if (address === '/') await page.locator('.rule-card').first().waitFor();
    };
    for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 390], ['dark', 1440]]) {
        await page.setViewportSize({ width, height: 900 });
        for (const address of ['/', '/proxy', '/lists', '/settings']) {
            await start(address, theme);
            if (address === '/settings') {
                // Every group and every form, also those that are closed at first.
                await page.evaluate(() => document.querySelectorAll('.settings-group').forEach(group => { group.hidden = false; }));
            }
            await page.evaluate(() => document.querySelectorAll('main details:not([open]) > summary').forEach(summary => summary.click()));
            await inspect(`${address} ${theme} ${width}`, page);
        }
        for (const button of ['#openImport', '#openExport', '#openRuleCheck', '#openBlocked', '#openHistory', '.rule-card button[onclick^=editEntry]', '.rule-card button[onclick^=deleteEntry]']) {
            await start('/', theme);
            await page.locator(button).first().click();
            await page.locator('dialog[open], .modal.show').first().waitFor();
            await inspect(`${button} ${theme} ${width}`, page);
        }
    }
    const visitor = await page.context().browser().newContext({ viewport: { width: 390, height: 800 } });
    const outside = await visitor.newPage();
    for (const theme of ['light', 'dark']) for (const [address, field] of [['/', '#loginUsername'], ['/missing', 'h1']]) {
        await outside.goto(`${base}${address}?lang=nl`);
        await outside.locator(field).waitFor();
        await outside.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
        await inspect(`visitor ${address} ${theme}`, outside);
    }
    await visitor.close();
    assert.deepEqual([...found].map(item => item.join(' in ')), []);

    // The older windows keep the keyboard inside, and give it back.
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const [opener, id, title] of [['.rule-card button[onclick^=editEntry]', 'editModal', 'Edit rule'], ['#openExport', 'exportModal', 'Export filter rules'], ['.rule-card button[onclick^=deleteEntry]', 'confirmModal', 'Confirmation']]) {
        await start('/', 'light');
        const button = page.locator(opener).first();
        await button.focus();
        await page.keyboard.press('Enter');
        await page.locator(`#${id}.show`).waitFor();
        const inside = () => page.evaluate(name => document.getElementById(name).contains(document.activeElement), id);
        assert.equal(await inside(), true, `${title} takes the focus`);
        for (let count = 0; count < 25; count += 1) {
            await page.keyboard.press('Tab');
            assert.equal(await page.evaluate(name => document.activeElement === document.body || document.getElementById(name).contains(document.activeElement), id), true, `${title} keeps the focus`);
        }
        await page.keyboard.press('Escape');
        await page.locator(`#${id}.show`).waitFor({ state: 'detached' });
        assert.equal(await button.evaluate(element => element === document.activeElement), true, `${title} gives the focus back`);
        assert.equal(await page.evaluate(() => [...document.body.children].some(element => element.inert)), false);
    }
    await page.goto(base + '/?lang=en');
}

// What a screen reader says: every result once, and with the name of what it is about.
async function checkSpoken(page, base) {
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const [language, words] of [['en', { short: /at least one dot/, valid: 'Rule is valid.', empty: 'Domain name cannot be empty', saved: /Added\s+Rule saved/, close: 'Close', edit: 'Edit: ', blocked: /^spoken\.example (?:is|wordt) / }],
        ['nl', { short: /minimaal één punt/, valid: 'Regel is geldig.', empty: 'Domeinnaam mag niet leeg zijn', saved: /Toegevoegd\s+Regel opgeslagen/, close: 'Sluiten', edit: 'Bewerk: ', blocked: /^spoken\.example (?:is|wordt) / }]]) {
        await page.goto(`${base}/?lang=${language}`);
        await page.locator('.rule-card').first().waitFor();
        await page.evaluate(() => {
            window.said = [];
            for (const region of document.querySelectorAll('[role=status], [role=alert], [aria-live]')) {
                new MutationObserver(() => { const text = region.textContent.trim().replace(/\s+/g, ' '); if (text) window.said.push(`${region.id}: ${text}`); }).observe(region, { childList: true, characterData: true, subtree: true });
            }
        });
        const said = id => page.evaluate(name => window.said.filter(item => item.startsWith(name + ': ')).map(item => item.slice(name.length + 2)), id);
        const heard = async (id, count) => { await page.waitForFunction(([name, wanted]) => window.said.filter(item => item.startsWith(name + ': ')).length >= wanted, [id, count]); await wait(300); return said(id); };

        await page.locator('#openRuleDialog').click();
        const input = page.locator('#domainInput'), help = () => input.getAttribute('aria-describedby');
        await input.press('Enter');
        assert.deepEqual(await heard('ruleSpoken', 1), [words.empty]);
        await input.pressSequentially('spoken', { delay: 60 });
        let list = await heard('ruleSpoken', 2);
        assert.equal(list.length, 2, 'The error is read once, after typing');
        assert.match(list[1], words.short);
        assert.equal(await help(), 'domainHelp', 'The help is not repeated while typing');
        await input.press('Enter');
        assert.equal((await heard('ruleSpoken', 3))[2], list[1], 'Enter says why nothing happens');
        await page.locator('#descriptionInput').focus();
        assert.equal(await help(), 'domainHelp regexPreview', 'Someone who comes back hears the error');
        await input.focus();
        await input.press('End');
        await input.pressSequentially('.example', { delay: 60 });
        list = await heard('ruleSpoken', 4);
        assert.equal(list.length, 4);
        assert.equal(list[3], words.valid);
        await input.press('Enter');

        // The message is read, and the keyboard can close it.
        const toast = page.locator('.toast').first();
        await toast.waitFor();
        await toast.locator('.toast-title').waitFor();
        assert.match(await toast.locator('[aria-live=polite]').textContent(), words.saved);
        assert.equal(await toast.locator('[aria-live=polite] button').count(), 0, 'The buttons are not part of the message');
        await page.locator('#openRuleDialog').focus();
        await toast.getByRole('button', { name: words.close }).focus();
        if (language === 'en') {
            await wait(5600);
            assert.equal(await toast.isVisible(), true, 'A message stays while the keyboard is in it');
        }
        await page.keyboard.press('Enter');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'openRuleDialog', 'Closing gives the focus back');
        // The mouse is still where the button was clicked, under the messages. That does not keep them there.
        await page.waitForFunction(() => !document.querySelector('.toast'));

        const card = page.locator('.rule-card').filter({ hasText: 'spoken.example' });
        await card.getByRole('button', { name: words.edit + 'spoken.example', exact: true }).waitFor();
        // The list is drawn again after a change; the keyboard stays where it was.
        const focus = () => page.evaluate(() => document.activeElement.getAttribute('aria-label'));
        const power = card.locator('[onclick^=switchRules]'), before = await power.getAttribute('aria-label');
        await power.focus();
        await page.keyboard.press('Enter');
        await page.waitForFunction(label => document.activeElement.getAttribute('aria-label') !== label, before);
        assert.match(await focus(), /: spoken\.example$/);
        assert.equal(await card.locator('.idle').count(), 1);

        const names = await page.locator('.entry-actions button').evaluateAll(buttons => buttons.map(button => button.getAttribute('aria-label')));
        assert.equal(names.every(name => /: ./.test(name)), true);

        await page.locator('#openRuleCheck').click();
        await page.locator('#ruleCheckAddress').fill('spoken.example');
        await page.keyboard.press('Enter');
        list = await heard('ruleCheckSpoken', 1);
        assert.equal(list.length, 1, 'The result is read once');
        assert.match(list[0], words.blocked);
        await page.keyboard.press('Escape');

        await card.locator('[onclick^=deleteEntry]').focus();
        await page.keyboard.press('Enter');
        await page.locator('#confirmModal.show').waitFor();
        await page.locator('#confirmOk').click();
        await card.waitFor({ state: 'detached' });
        await page.waitForFunction(() => document.activeElement !== document.body);
        assert.match(await focus(), new RegExp('^' + words.edit), 'After removing a rule, the keyboard is at the next one');
    }
    await page.goto(base + '/?lang=en');
}

// What is in the draft in plain words, and how to change or remove it without the text of the file.
async function checkOverview(page, base) {
    const endpoint = '**/api/proxy/config', lines = ['Port 3128', '# ProxyPermit anti-lockout BEGIN', 'Allow 192.0.2.10', '# ProxyPermit anti-lockout END', '# Offices', 'Allow 10.0.0.0/8', 'Deny 10.9.0.0/16',
        'BasicAuth anna geheim-1', 'ConnectPort 443', 'ConnectPort 8443', 'FilterDefaultDeny Yes', 'LogLevel Notice', 'Upstream http bob:geheim-2@proxy.example:8080', 'Upstream none ".intern.example"', 'StatHost "stats"', 'Syslog On', ''];
    let more = {}, sent = 0;
    await page.route(endpoint, async route => {
        if (route.request().method() !== 'GET') { sent += 1; return route.abort(); }
        const response = await route.fetch(), json = await response.json();
        return route.fulfill({ response, json: { ...json, content: lines.join('\n'), activeContent: lines.join('\n'), staged: false, canActivate: true, ...(typeof more === 'function' ? more(json) : more) } });
    });
    const area = page.locator('#draft-settings'), status = page.locator('#draft-settings-status'), draft = async () => (await page.locator('#config').inputValue()).split('\n');
    const row = text => area.locator('li').filter({ has: page.locator('code', { hasText: new RegExp('^' + text.replace(/[.]/g, '\\.') + '$') }) });
    const open = async language => {
        await page.goto('about:blank');
        await page.goto(`${base}/proxy?lang=${language}`);
        await page.waitForFunction(() => document.querySelector('#draft-settings-list li') && !document.querySelector('#validate').disabled);
    };
    for (const [language, words] of [['en', { remove: 'Remove: ', up: 'Move up: ', change: 'Change: ', fixed: /management keeps access/, every: /every port/, all: 'Everything through proxy.example:8080', none: '.intern.example: directly, without another proxy', mode: 'Filter mode', admin: /system administrator/ }],
        ['nl', { remove: 'Verwijderen: ', up: 'Omhoog: ', change: 'Wijzigen: ', fixed: /beheer toegang houdt/, every: /elke poort/, all: 'Alles via proxy.example:8080', none: '.intern.example: rechtstreeks, zonder andere proxy', mode: 'Filtermodus', admin: /systeembeheerder/ }]]) {
        more = {};
        if (process.env.PP_DOC_SCREENSHOTS) {
            const saved = lines.splice(0, lines.length, 'Port 3128', '# ProxyPermit anti-lockout BEGIN', 'Allow 192.0.2.10', '# ProxyPermit anti-lockout END', 'Allow 10.20.0.0/16', 'Allow 10.30.0.0/16',
                'ConnectPort 443', 'ConnectPort 8443', 'FilterDefaultDeny Yes', 'LogLevel Notice', 'Upstream http proxy.example.com:8080', 'Upstream none ".intern.example"', '');
            await page.setViewportSize({ width: 1000, height: 1000 });
            await open(language);
            await area.screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', language, 'current-settings.png') });
            lines.splice(0, lines.length, ...saved);
            await page.setViewportSize({ width: 1440, height: 900 });
        }
        await open(language);
        assert.doesNotMatch(await area.innerText(), /geheim/);
        assert.doesNotMatch(await area.innerHTML(), /geheim/);
        assert.deepEqual(await area.locator('details[data-section=Access] code').allTextContents(), ['192.0.2.10', '10.0.0.0/8', '10.9.0.0/16', 'anna', '443', '8443']);
        // The rule that keeps management reachable cannot be touched here.
        assert.match(await row('192.0.2.10').textContent(), words.fixed);
        assert.equal(await row('192.0.2.10').locator('button').count(), 0);
        for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 320]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            await area.locator('details:not([open]) summary').evaluateAll(items => items.forEach(item => item.click()));
            assert.deepEqual(await area.evaluate(section => {
                const { left, right } = section.getBoundingClientRect();
                return [...section.querySelectorAll('button, code, span, small')].filter(item => item.getBoundingClientRect().left < left || item.getBoundingClientRect().right > right).map(item => item.textContent);
            }), [], `current settings at ${width}`);
            // A value gets a readable width, also next to two buttons on a phone.
            assert.deepEqual(await area.locator('code').evaluateAll(items => items.filter(item => item.offsetWidth < 90 && item.offsetHeight > 24).map(item => item.textContent)), [], `values at ${width}`);
            if (process.env.PP_OV_SHOTS) await area.screenshot({ path: `${process.env.PP_OV_SHOTS}/${language}-${theme}-${width}.png` });
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        assert.equal(await row(words.all).count(), 1);
        // For clients the first match counts, and for routes the last one: the order can be changed.
        await row('10.9.0.0/16').getByRole('button', { name: words.up + '10.9.0.0/16' }).focus();
        await page.keyboard.press('Enter');
        assert.deepEqual((await draft()).filter(line => /^(Allow|Deny)/.test(line)), ['Allow 192.0.2.10', 'Deny 10.9.0.0/16', 'Allow 10.0.0.0/8']);
        assert.equal(await row('10.9.0.0/16').getByRole('button', { name: words.up }).count(), 0);
        await row(words.none).getByRole('button', { name: words.up }).click();
        assert.match((await draft()).filter(line => /^Upstream/.test(line))[0], /none/);
        // Removing keeps the keyboard in the same part of the list, and warns when that opens something.
        await row('443').getByRole('button').click();
        assert.match(await status.textContent(), /443/);
        assert.equal(await page.evaluate(() => document.activeElement.closest('details')?.dataset.section), 'Access');
        await row('8443').getByRole('button').click();
        assert.match(await status.textContent(), words.every);
        assert.equal((await draft()).some(line => /^ConnectPort/.test(line)), false);
        await row('anna').getByRole('button').click();
        assert.doesNotMatch(await page.locator('body').innerText(), /geheim-1/);
        // A single setting opens in the form with its value.
        await area.getByRole('button', { name: words.change + words.mode, exact: true }).click();
        assert.deepEqual([await page.locator('#directive').inputValue(), await page.locator('#choice').inputValue()], ['FilterDefaultDeny', 'Yes']);
        await area.locator('details[data-section=Network] button').first().click();
        assert.deepEqual([await page.locator('#directive').inputValue(), await page.locator('#value').inputValue()], ['Port', '3128']);
        await page.locator('#value').fill('8080');
        await page.locator('#insert').click();
        assert.equal(await row('8080').count(), 1);
        // The overview follows the text of the file.
        await page.locator('#config').evaluate(input => { input.value += 'ConnectPort 9443\n'; input.dispatchEvent(new Event('input', { bubbles: true })); });
        assert.equal(await row('9443').count(), 1);
        assert.equal((await draft())[4], '# Offices');
        page.once('dialog', dialog => dialog.accept());
        // Without the right to change it, it is a list only. Settings of the system name who manages them.
        more = json => ({ canEdit: false, canActivate: false, schema: json.schema.filter(spec => spec.section !== 'System') });
        await open(language);
        assert.equal(await area.locator('button').count(), 0);
        await area.locator('details[data-section=System] summary').click();
        assert.match(await area.locator('details[data-section=System]').innerText(), words.admin);
    }
    assert.equal(sent, 0, 'The overview changes the draft only');
    await page.unroute(endpoint);
    await page.goto(base + '/?lang=en');
}

// Refused destinations: from the list to a rule or an explanation, and back to the list.
async function checkBlocked(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8'), last = Math.floor(Date.now() / 1000) - 60, periods = [];
    let answer;
    await page.route('**/api/filter/blocked?*', route => {
        periods.push(new URL(route.request().url()).searchParams.get('period'));
        return route.fulfill(answer);
    });
    const host = (name, count, more = {}) => ({ host: name, count, first: last, last, allowed: false, usable: true, ...more });
    const reply = more => ({ json: { hosts: [], total: 0, requests: 0, partial: false, since: last, mode: 'allowlist', silent: false, ...more } });
    const dialog = page.locator('#blockedDialog'), rows = page.locator('#blockedList li');
    for (const [language, texts] of [['en', { times: /1,200 times, last /, once: /Once, /, now: 'Allowed now', allow: 'Allow cdn.example', why: 'Why is cdn.example blocked?', none: /No blocked/, quiet: /Set LogLevel to Notice/, more: /The 3 most requested of 140/ }],
        ['nl', { times: /1\.200 keer, laatst /, once: /Eén keer, /, now: 'Nu toegestaan', allow: 'cdn.example toestaan', why: 'Waarom is cdn.example geblokkeerd?', none: /Geen geblokkeerde/, quiet: /Zet LogLevel op Notice/, more: /De 3 meest gevraagde van 140/ }]]) {
        writeFileSync(filterPath, '^portal\\.example$\n');
        await page.goto(base + '/?lang=' + language);
        answer = reply({ hosts: [host('cdn.example', 1200), host('portal.example', 1, { allowed: true }), host('192.0.2.0/24', 1, { usable: false })], total: 140, requests: 1400 });
        await page.locator('#openBlocked').click();
        await rows.nth(2).waitFor();
        assert.match(await rows.nth(0).textContent(), texts.times);
        assert.match(await rows.nth(1).textContent(), texts.once);
        assert.equal(await rows.nth(1).locator('.blocked-allowed').textContent(), texts.now);
        assert.equal(await rows.nth(2).locator('button').count(), 0);
        assert.match(await rows.nth(2).textContent(), /Masked by|Gemaskeerd door/);
        assert.match(await page.locator('#blockedStatus').textContent(), texts.more);
        // A temporary rule for the address; the list then opens again and is read again.
        await page.getByRole('button', { name: texts.allow }).focus();
        await page.keyboard.press('Enter');
        assert.equal(await page.locator('#domainInput').inputValue(), 'cdn.example');
        await page.locator('#submitButton:enabled').waitFor();
        await page.locator('#ruleExpiry').selectOption('3600');
        await page.locator('#autoRestart').uncheck();
        const read = periods.length;
        answer = reply({ hosts: [host('cdn.example', 1200, { allowed: true })], total: 1 });
        await page.locator('#submitButton').click();
        await page.waitForFunction(() => document.getElementById('blockedDialog').open && document.querySelectorAll('#blockedList li').length === 1);
        assert.equal(periods.length, read + 1);
        assert.match(readFileSync(filterPath, 'utf8'), /cdn.*# \[until /);
        // On a blocklist the reason matters: the check opens with its answer.
        answer = reply({ hosts: [host('cdn.example', 2)], total: 1, mode: 'blocklist' });
        await page.locator('#blockedPeriod').selectOption('week');
        await page.getByRole('button', { name: texts.why }).click();
        await page.waitForFunction(() => document.getElementById('ruleCheckOutcome').textContent.startsWith('cdn.example '));
        answer = reply({ silent: true });
        await page.locator('[data-close-check]').first().click();
        await page.locator('#blockedSilent').waitFor();
        assert.equal(periods.at(-1), 'week');
        assert.match(await page.locator('#blockedSilent').textContent(), texts.quiet);
        assert.equal(await page.locator('#blockedSilent a').getAttribute('href'), '/proxy#record-notice');
        answer = reply();
        await page.locator('#blockedPeriod').selectOption('hour');
        await page.waitForFunction(() => document.getElementById('blockedSilent').hidden);
        assert.match(await page.locator('#blockedStatus').textContent(), texts.none);
        answer = { status: 503, json: { error: 'Other log searches are still running. Try again in a moment.' } };
        await page.locator('#blockedRefresh').click();
        await page.locator('#blockedStatus', { hasText: /Other log|andere/i }).waitFor();
        await page.keyboard.press('Escape');
        assert.equal(await dialog.evaluate(element => element.open), false);
        // Going back without a change asks nothing.
        answer = reply({ hosts: [host('cdn2.example', 1)], total: 1 });
        await page.locator('#openBlocked').click();
        await rows.locator('button').click();
        await page.locator('#ruleDialog[open]').waitFor();
        await page.keyboard.press('Escape');
        await page.waitForFunction(() => document.getElementById('blockedDialog').open && !document.getElementById('ruleDialog').open);
        await page.keyboard.press('Escape');
        // An ordinary new rule does not open the list.
        await page.locator('#openRuleDialog').click();
        assert.equal(await page.locator('#domainInput').inputValue(), '');
        await page.keyboard.press('Escape');
        assert.equal(await dialog.evaluate(element => element.open), false);
    }
    await page.unroute('**/api/filter/blocked?*');
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

// Rules that nothing used: found per number of days with traffic, and removed through the ordinary selection.
async function checkUnused(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8'), rule = name => `^${name}\\.example\\.org$`, day = Date.UTC(2026, 10, 3) / 86400000;
    let answer, status = 200;
    await page.route('**/api/filter/usage', async route => {
        const { revision } = await (await page.request.get(base + '/api/entries')).json();
        return route.fulfill({ status, json: { rules: [], revision, mode: 'allowlist', obstacle: null, counted: 40, ...answer } });
    });
    const use = (id, days, used = null) => ({ id, days, seen: day, used });
    const rows = page.locator('#unusedList li'), text = page.locator('#unusedStatus'), note = page.locator('#unusedNote'), select = page.locator('#unusedSelect');
    for (const [language, words] of [['en', { never: 'Old supplier · Not used since 3 Nov 2026', last: 'Last used on 5 Nov 2026', two: 'Select these 2 rules', one: 'Select this rule', chosen: '2 selected', short: /has counted 40 days/, all: 'Every rule was used in this period.', connect: /With LogLevel Connect/, notice: /Set LogLevel to Notice/, changed: /The rules have changed/ }],
        ['nl', { never: 'Old supplier · Niet gebruikt sinds 3 nov 2026', last: 'Laatst gebruikt op 5 nov 2026', two: 'Deze 2 regels selecteren', one: 'Deze regel selecteren', chosen: '2 geselecteerd', short: /verkeer: 40\./, all: 'Alle regels zijn in deze periode gebruikt.', connect: /Met LogLevel Connect/, notice: /Zet LogLevel op Notice/, changed: /De regels zijn gewijzigd/ }]]) {
        writeFileSync(filterPath, [rule('old') + '  # Old supplier', rule('mail'), rule('files'), rule('fair')].join('\n') + '\n');
        await page.goto(base + '/?lang=' + language);
        await page.locator('.rule-card').nth(3).waitFor();
        answer = { rules: [use(0, 35), use(1, 0, day + 39), use(2, 31, day + 2), use(3, 8, day + 30)] };
        await page.locator('#openSelection').click();
        await page.locator('#openUnused').click();
        await rows.nth(1).waitFor();
        assert.deepEqual(await rows.locator('code').allTextContents(), ['old.example.org', 'files.example.org']);
        assert.deepEqual(await rows.locator('.history-meta').allTextContents(), [words.never, words.last]);
        assert.equal(await select.textContent(), words.two);
        await page.locator('#unusedPeriod').selectOption('90');
        assert.match(await text.textContent(), words.short);
        assert.equal(await select.isVisible(), false);
        await page.locator('#unusedPeriod').selectOption('7');
        assert.equal(await rows.count(), 3);
        for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 320]]) {
            await page.setViewportSize({ width, height: 800 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const outside = await page.locator('#unusedDialog').evaluate(dialog => {
                const { left, right } = dialog.getBoundingClientRect();
                return [...dialog.querySelectorAll('button, select, code, p')].filter(item => item.offsetParent)
                    .filter(item => item.getBoundingClientRect().left < left || item.getBoundingClientRect().right > right).map(item => item.id || item.className);
            });
            assert.deepEqual(outside, [], `unused rules at ${width}`);
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.locator('#unusedPeriod').selectOption('30');
        // The found rules become an ordinary selection; nothing is removed without its confirmation.
        await select.focus();
        await page.keyboard.press('Enter');
        await page.locator('#unusedDialog').waitFor({ state: 'hidden' });
        assert.deepEqual(await page.locator('.rule-select').evaluateAll(items => items.map(item => item.checked)), [true, false, true, false]);
        assert.equal(await page.locator('#selectionCount').textContent(), words.chosen);
        await page.locator('#selectionRemove').click();
        const sent = page.waitForResponse('**/api/entries/remove');
        await page.locator('#confirmOk').click();
        assert.equal((await sent).status(), 200);
        assert.deepEqual(readFileSync(filterPath, 'utf8').trim().split(/\r?\n/), ['mail', 'fair'].map(rule));
        await page.waitForFunction(() => document.querySelectorAll('.rule-card').length === 2 && !document.querySelector('.rule-select'));

        await page.locator('#openSelection').click();
        for (const [reply, element, expected] of [[{ rules: [use(0, 0, day), use(1, 0, day)] }, text, words.all], [{ obstacle: 'silent', counted: 0 }, note, words.connect],
            [{ obstacle: 'silent', mode: 'blocklist', counted: 0 }, note, words.notice], [{ rules: [use(0, 99)], revision: 'other' }, text, words.changed]]) {
            answer = reply;
            await page.locator('#openUnused').click();
            await page.waitForFunction(([id, source]) => new RegExp(source).test(document.getElementById(id).textContent),
                [await element.getAttribute('id'), expected.source || expected.replace('.', '\\.')]);
            assert.equal(await select.isVisible(), false);
            assert.equal(await note.isVisible(), element === note);
            assert.equal(await page.locator('#unusedRecord').isVisible(), element === note);
            if (element === note) assert.ok((await page.locator('#unusedRecord a').getAttribute('href')).endsWith('/proxy#record-' + (expected === words.connect ? 'connect' : 'notice')));
            await page.keyboard.press('Escape');
        }
        answer = { rules: [use(0, 50)] };
        await page.locator('#openUnused').click();
        await rows.first().waitFor();
        assert.equal(await select.textContent(), words.one);
        [answer, status] = [{ error: 'The filter rules could not be read.' }, 503];
        await page.keyboard.press('Escape');
        await page.locator('#openUnused').click();
        await page.locator('#unusedStatus', { hasText: /could not be read|konden niet worden gelezen/ }).waitFor();
        status = 200;
        await page.keyboard.press('Escape');
    }
    await page.unroute('**/api/filter/usage');
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

// A rule with an end time: chosen when it is added, kept while it is edited, and marked in the list.
async function checkTemporaryRule(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8'), stored = () => readFileSync(filterPath, 'utf8');
    const save = async (method, action) => {
        const answer = page.waitForResponse(response => response.request().method() === method && response.url().includes('/api/entries'));
        await action();
        assert.equal((await answer).status(), 200);
    };
    for (const [language, until, over] of [['en', /^Until /, /has ended, but/], ['nl', /^Tot /, /is afgelopen, maar/]]) {
        writeFileSync(filterPath, '^old\\.example$  # [until 2020-01-01 10:00 UTC] Past\n');
        await page.goto(base + '/?lang=' + language);
        const card = name => page.locator('.rule-card').filter({ hasText: name });
        assert.match(await card('old.example').locator('.rule-until.over').textContent(), over);
        assert.equal(await card('old.example').locator('.rule-description').textContent(), 'Past');
        await page.locator('#openRuleDialog').click();
        await page.locator('#entryType').selectOption('comment');
        assert.equal(await page.locator('#ruleExpiry').isVisible(), false);
        await page.locator('#entryType').selectOption('domain');
        await page.locator('#domainInput').fill('printer.example');
        await page.locator('#descriptionInput').fill('Printer (second floor');
        await page.locator('#autoRestart').uncheck();
        assert.equal(await page.locator('#ruleExpiryHelp').isVisible(), false);
        await page.locator('#submitButton:enabled').waitFor();
        // A chosen moment without a date cannot be saved.
        await page.locator('#ruleExpiry').selectOption('moment');
        await page.locator('#ruleExpiryMoment').fill('');
        assert.equal(await page.locator('#submitButton').isDisabled(), true);
        await page.locator('#ruleExpiry').selectOption('28800');
        assert.equal(await page.locator('#ruleExpiryMoment').isVisible(), false);
        await save('POST', () => page.locator('#submitButton').click());
        await card('printer.example').locator('.rule-until').waitFor();
        assert.match(await card('printer.example').locator('.rule-until').textContent(), until);
        const first = stored();
        assert.match(first, /\n\^printer.*\$ {2}# \[until \d{4}-\d\d-\d\d \d\d:\d\d UTC\] Printer \(second floor\n$/);
        // Another description leaves the end time alone; a date replaces it.
        const edit = () => page.locator('button[onclick="editEntry(1)"]').click();
        await edit();
        assert.match(await page.locator('#editExpiry option:checked').textContent(), until);
        await page.locator('#editDescription').fill('Printer');
        await page.locator('#editAutoRestart').uncheck();
        await save('PUT', () => page.locator('#saveEditButton').click());
        assert.equal(stored(), first.replace('Printer (second floor', 'Printer'));
        await page.waitForFunction(() => !document.getElementById('editModal').classList.contains('show')
            && [...document.querySelectorAll('.rule-description')].some(item => item.textContent === 'Printer'));
        await edit();
        await page.locator('#editExpiry').selectOption('moment');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'editExpiryMoment');
        const moment = await page.evaluate(() => {
            const date = new Date(Date.now() + 5 * 86400000), local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
            return { local: local.toISOString().slice(0, 10) + 'T09:30' };
        });
        await page.locator('#editExpiryMoment').fill('');
        assert.equal(await page.locator('#saveEditButton').isDisabled(), true);
        await page.locator('#editExpiryMoment').fill(moment.local);
        const expected = await page.evaluate(local => new Date(local).toISOString().slice(0, 16).replace('T', ' '), moment.local);
        await page.locator('#editAutoRestart').uncheck();
        await save('PUT', () => page.locator('#saveEditButton').click());
        assert.ok(stored().includes(`[until ${expected} UTC] Printer`), stored());
        await page.waitForFunction(() => !document.getElementById('editModal').classList.contains('show'));
        await page.locator('.rule-until', { hasText: '9:30' }).or(page.locator('.rule-until', { hasText: '09:30' })).first().waitFor();
        await edit();
        await page.locator('#editExpiry').selectOption('none');
        await page.locator('#editAutoRestart').uncheck();
        await save('PUT', () => page.locator('#saveEditButton').click());
        assert.match(stored(), /\$ {2}# Printer\n$/);
        await page.waitForFunction(() => !document.getElementById('editModal').classList.contains('show'));
    }
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

async function checkRegexRule(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8');
    writeFileSync(filterPath, '^mirror[0-9]+\\.example\\.net$  # Old\n||ads.example.com^\n');
    for (const [language, warning, description] of [['en', /matches every destination/, 'Mirrors'], ['nl', /past op elke bestemming/, 'Spiegels']]) {
        await page.goto(base + '/?lang=' + language);
        await page.locator('.rule-warning').filter({ hasText: warning }).waitFor();
        assert.equal(await page.locator('.rule-warning').count(), 1);
        // A real expression has no domain name, but its description must stay editable.
        await page.locator('button[onclick="editEntry(0)"]').click();
        assert.equal(await page.locator('#editDomain').inputValue(), '');
        await page.locator('#editDescription').fill(description);
        await page.locator('#editAutoRestart').uncheck();
        const update = page.waitForResponse(response => response.request().method() === 'PUT');
        await page.locator('#saveEditButton').click();
        assert.equal((await update).status(), 200);
        assert.deepEqual(readFileSync(filterPath, 'utf8').split(/\r?\n/),
            [`^mirror[0-9]+\\.example\\.net$  # ${description}`, '||ads.example.com^', '']);
        await page.waitForFunction(() => !document.getElementById('editModal').classList.contains('show'));
    }
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

// A docked log window continues on the next page as the user left it.
async function checkDockedNavigation(page) {
    const lines = Array.from({ length: 80 }, (_, index) => ({ timestamp: new Date(Date.now() - index * 1000).toISOString(),
        level: 'WARNING', service: 'manager', message: `Navigation line ${index}`, meta: {} }));
    let hold = null;
    const requests = [];
    const answer = async route => {
        requests.push(new URL(route.request().url()).searchParams);
        if (hold) await hold;
        await route.fulfill({ json: { logs: lines, pagination: { total: 80, offset: 0, hasMore: false, anchor: null, source: 'x' } } })
            .catch(() => {});
    };
    await page.route('**/api/logs?*', answer);
    await page.locator('#logService').selectOption('manager');
    await page.locator('#logLevel').selectOption('WARNING');
    await page.locator('#logContainer').getByText('Navigation line 79').waitFor({ state: 'attached' });
    await page.locator('#logFilter').fill('line');
    await page.locator('#logContainer mark').first().waitFor();
    await page.locator('#logContainer').evaluate(list => { list.scrollTop = 500; });
    let release;
    hold = new Promise(resolve => { release = resolve; });
    requests.length = 0;
    await page.locator('.shell-nav a[href="/proxy"]').click();
    await page.waitForURL(/\/proxy/);
    await page.locator('#logContainer mark').first().waitFor({ state: 'attached' });
    const state = () => page.evaluate(() => ({ service: document.getElementById('logService').value,
        level: document.getElementById('logLevel').value, filter: document.getElementById('logFilter').value,
        paused: document.getElementById('autoRefreshBtn').hasAttribute('data-paused'),
        scroll: Math.round(document.getElementById('logContainer').scrollTop),
        focused: document.getElementById('loggingModal').contains(document.activeElement),
        kept: sessionStorage.getItem('proxypermit-log-view') }));
    assert.deepEqual(await state(), { service: 'manager', level: 'WARNING', filter: 'line', paused: false,
        scroll: 500, focused: false, kept: null });
    assert.equal(requests.length, 0, 'reading further down does not reload the lines');
    // Back at the top the window follows new lines again, with the same filters.
    await page.locator('#logContainer').evaluate(list => { list.scrollTop = 0; });
    await page.waitForFunction(() => document.getElementById('logContainer').scrollTop === 0);
    release();
    hold = null;
    await expectRequest(requests);
    assert.equal(requests[0].get('service') + requests[0].get('level'), 'managerWARNING');
    // A pause stays a pause. A reload fetches the lines again instead of reading stored ones.
    await page.locator('#autoRefreshBtn').click();
    await page.locator('.shell-nav a[href="/settings"]').click();
    await page.waitForURL(/\/settings/);
    await page.locator('#logContainer mark').first().waitFor();
    assert.equal((await state()).paused, true);
    await page.evaluate(() => window.addEventListener('pagehide', () => {
        const view = JSON.parse(sessionStorage.getItem('proxypermit-log-view'));
        sessionStorage.setItem('test-rows', String(Boolean(view.rows)));
    }));
    await page.waitForFunction(() => document.readyState === 'complete');
    await page.reload();
    await page.locator('#logContainer mark').first().waitFor();
    assert.equal((await state()).paused, true);
    assert.equal((await state()).filter, 'line');
    assert.equal(await page.evaluate(() => sessionStorage.getItem('test-rows')), 'false');
    await page.locator('#autoRefreshBtn').click();
    await page.locator('#logFilter').fill('');
    await page.locator('#logService').selectOption('all');
    await page.locator('#logLevel').selectOption('');
    await page.unroute('**/api/logs?*', answer);
}

async function expectRequest(requests) {
    for (let step = 0; step < 100 && !requests.length; step += 1) await new Promise(resolve => setTimeout(resolve, 50));
    assert.ok(requests.length, 'the log window requested new lines');
}

// A name, colour and logo reach every page; the default comes back completely.
async function checkHouseStyle(page, base) {
    const shots = process.env.PP_STYLE_SHOTS;
    const drawn = (width, height) => page.evaluate(([w, h]) => {
        const canvas = document.createElement('canvas');
        Object.assign(canvas, { width: w, height: h });
        const context = canvas.getContext('2d');
        context.fillStyle = '#f5c211'; context.fillRect(0, 0, w, h);
        context.fillStyle = '#1a5fb4'; context.fillRect(h / 4, h / 4, w - h / 2, h / 2);
        return canvas.toDataURL('image/png').split(',')[1];
    }, [width, height]);
    const upload = async (width, height) => page.locator('#brandingFile').setInputFiles({
        name: 'logo.png', mimeType: 'image/png', buffer: Buffer.from(await drawn(width, height), 'base64') });
    const saved = async action => {
        await Promise.all([page.waitForEvent('load'), action()]);
        await page.locator('#brandingForm').waitFor();
    };
    const accent = () => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim());
    for (const [locale, title, invalid] of [['en', 'House style', 'This image could not be read.'], ['nl', 'Huisstijl', 'Deze afbeelding kon niet worden gelezen.']]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'console');
        await page.locator('#brandingTitle').filter({ hasText: title }).waitFor();
        const original = await accent();
        // The browser decodes the file, whatever its name says; the server checks the result again.
        await page.locator('#brandingFile').setInputFiles({ name: 'logo.png', mimeType: 'image/png', buffer: Buffer.from('<svg/>') });
        await page.locator('#brandingMessage').filter({ hasText: invalid }).waitFor();
        await page.locator('#brandingText').fill('Vragen? Bel 1234');
        await page.locator('#brandingName').fill('Gemeente Voorbeeldstad');
        await page.locator('#brandingAccent').fill('#f5c211');
        await page.locator('#brandingAdjusted').waitFor();
        await upload(64, 64);
        await page.locator('#brandingRemove').waitFor();
        await saved(() => page.locator('#brandingName').press('Enter'));
        assert.notEqual(await accent(), original);
        assert.equal(await page.locator('.shell-brand-name').textContent(), 'Gemeente Voorbeeldstad');
        for (const theme of ['light', 'dark']) {
            for (const width of [360, 900, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
                await page.evaluate(() => Promise.allSettled(document.getAnimations().map(animation => animation.finished)));
                const [name, toggle] = await Promise.all(['.shell-brand', '.shell-toggle'].map(item => page.locator(item).boundingBox()));
                assert.ok(name.x + name.width <= toggle.x + 1, `The name reaches the button at ${width}`);
                const ratio = await page.locator('#brandingSave').evaluate(button => {
                    const luminance = value => value.match(/[\d.]+/g).slice(0, 3).map(part => part / 255)
                        .map(part => part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4)
                        .reduce((sum, part, index) => sum + part * [0.2126, 0.7152, 0.0722][index], 0);
                    const style = getComputedStyle(button);
                    const [high, low] = [luminance(style.color), luminance(style.backgroundColor)].sort((a, b) => b - a);
                    return (high + 0.05) / (low + 0.05);
                });
                assert.ok(ratio >= 4.5, `Button contrast ${ratio} in ${theme}`);
                if (shots) {
                    await page.locator('#brandingForm').scrollIntoViewIfNeeded();
                    await page.screenshot({ path: path.join(shots, `settings-${locale}-${theme}-${width}.png`) });
                }
            }
        }
        // The sign-in page of a visitor without a session shows it too.
        const visitor = await page.context().browser().newContext({ viewport: { width: 420, height: 700 } });
        const signIn = await visitor.newPage();
        await signIn.goto(base + '/?lang=' + locale);
        await signIn.locator('.signin-brand strong').filter({ hasText: 'Gemeente Voorbeeldstad' }).waitFor();
        assert.ok(await signIn.locator('.signin-brand img').evaluate(image => image.complete && image.naturalWidth === 64));
        if (shots) await signIn.screenshot({ path: path.join(shots, `signin-${locale}.png`) });
        await visitor.close();
        await page.setViewportSize({ width: 1440, height: 900 });
        assert.equal(await page.locator('.mock-signin [data-mock="message"]').first().textContent(), 'Vragen? Bel 1234');
        await upload(240, 60);
        await page.locator('.mock-brand.logo-only').first().waitFor();
        await page.locator('[name="plate"]').check();
        await saved(() => page.locator('#brandingSave').click());
        assert.equal(await page.locator('.shell-brand-name').isVisible(), false);
        // A vector logo with empty edges is drawn, trimmed and sent as PNG; its script never runs.
        await page.locator('#brandingFile').setInputFiles({ name: 'logo.svg', mimeType: 'image/svg+xml', buffer: Buffer.from(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><script>window.top.hacked = 1</script><rect x="100" y="150" width="200" height="100" fill="#f5c211"/></svg>') });
        await page.waitForFunction(() => {
            const image = document.querySelector('.mock-brand img');
            return image.src.startsWith('data:image/png') && Math.abs(image.naturalWidth / image.naturalHeight - 2) < 0.05;
        });
        assert.equal(await page.evaluate(() => window.hacked), undefined);
        await page.locator('[name="size"][value="small"]').focus();
        await page.keyboard.press('ArrowRight');
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.locator('#brandingMocks').getAttribute('data-size'), 'large');
        await page.locator('[name="showName"]').check();
        await saved(() => page.locator('#brandingSave').click());
        for (const theme of ['light', 'dark']) for (const width of [360, 900, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            await page.evaluate(() => Promise.allSettled(document.getAnimations().map(animation => animation.finished)));
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
            const [logoBox, nameBox, toggleBox, barBox] = await Promise.all(['.shell-brand img', '.shell-brand-name', '.shell-toggle', '.sidebar'].map(item => page.locator(item).boundingBox()));
            assert.ok(logoBox.height >= (width > 650 ? 60 : 40), `Large logo is ${logoBox.height} high at ${width}`);
            assert.ok(Math.abs((logoBox.width - 6) / (logoBox.height - 6) - 2) < 0.1, `Logo is distorted at ${width}`);
            assert.ok(logoBox.x + logoBox.width <= barBox.x + barBox.width, `Logo leaves the sidebar at ${width}`);
            assert.ok(!toggleBox || nameBox.x + nameBox.width <= toggleBox.x + 1, `The name reaches the button at ${width}`);
            assert.ok(!toggleBox || logoBox.y + logoBox.height <= toggleBox.y + 1 || logoBox.x + logoBox.width <= toggleBox.x + 1, `The logo reaches the button at ${width}`);
            if (shots) {
                await page.locator('#brandingForm').scrollIntoViewIfNeeded();
                await page.screenshot({ path: path.join(shots, `large-${locale}-${theme}-${width}.png`) });
            }
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.locator('.shell-toggle').click();
        const small = await page.locator('.shell-brand img').boundingBox();
        assert.ok(small.width <= 40 && small.height <= 40);
        await page.locator('.shell-toggle').click();
        const guest = await page.context().browser().newContext({ viewport: { width: 360, height: 760 } });
        const large = await guest.newPage();
        await large.goto(base + '/?lang=' + locale);
        await large.locator('.signin-message').filter({ hasText: 'Vragen? Bel 1234' }).waitFor();
        assert.ok((await large.locator('.signin-brand img').boundingBox()).height >= 100);
        assert.equal(await large.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        if (shots) await large.screenshot({ path: path.join(shots, `large-signin-${locale}.png`) });
        await guest.close();
        if (shots) await page.screenshot({ path: path.join(shots, `wide-${locale}.png`), clip: { x: 0, y: 0, width: 420, height: 300 } });
        await page.locator('#brandingName').fill('');
        await page.locator('#brandingDefaultColor').click();
        await page.locator('#brandingText').fill('');
        await page.locator('#brandingRemove').click();
        await page.locator('[name="plate"]').evaluate(box => { box.checked = false; });
        await page.locator('[name="size"][value="small"]').evaluate(box => { box.checked = true; });
        await saved(() => page.locator('#brandingSave').click());
        assert.equal(await accent(), original);
        assert.equal(await page.locator('.shell-brand-name').textContent(), 'ProxyPermit');
        assert.match(await page.locator('.brand-symbol').getAttribute('src'), /logo\.svg/);
    }
}

// A real encrypted file: download it, change this node, review the differences and restore a chosen part.
async function checkNodeBackup(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8');
    const passphrase = 'browser backup passphrase';
    writeFileSync(filterPath, '^one\\.example$  # Portal\n^two\\.example$\n');
    for (const [locale, words] of [['en', { wrong: /incorrect/, same: /same as on this node/, done: /was restored/, plain: /Not in this backup: Filter rules, Notifications, Connections, Users and roles\./ }],
        ['nl', { wrong: /onjuist/, same: /Gelijk aan deze node/, done: /is teruggezet/, plain: /Niet in deze back-up: Filterregels, Meldingen, Koppelingen, Gebruikers en rollen\./ }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'maintenance');
        await page.locator('#backupOpen').click();
        const form = page.locator('#backupForm');
        await form.locator('[name=passphrase]').fill(passphrase);
        await form.locator('[name=repeat]').fill('something else');
        await page.keyboard.press('Enter');
        assert.equal(await form.locator('[name=repeat]').evaluate(input => input.validity.customError), true);
        await form.locator('[name=repeat]').fill(passphrase);
        await page.keyboard.press('Enter');
        const [download] = await Promise.all([page.waitForEvent('download'), confirm(page, password)]);
        assert.match(download.suggestedFilename(), /^proxypermit-.+\.json$/);
        const encrypted = readFileSync(await download.path(), 'utf8');
        assert.equal(/\.example|"admin"|scrypt:/.test(encrypted), false);
        await form.waitFor({ state: 'hidden' });
        await page.locator('#backupOpen').click();
        const part = name => form.locator(`[name=part][value=${name}]`);
        assert.equal(await form.locator('#backupPartial').isVisible(), false);
        for (const [theme, width] of [['light', 1440], ['dark', 360]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            assert.equal(await form.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `backup dialog at ${width}`);
            if (process.env.PP_BACKUP_SHOTS) await page.waitForTimeout(400), await page.screenshot({ path: `${process.env.PP_BACKUP_SHOTS}/create-${locale}-${theme}-${width}.png` });
        }
        await form.locator('[value=plain]').check();
        assert.equal(await form.locator('[name=passphrase]').isVisible(), false);
        assert.deepEqual([await part('accounts').isChecked(), await part('accounts').isDisabled()], [false, true]);
        await form.locator('[value=encrypted]').check();
        assert.equal(await part('accounts').isChecked(), true);
        await form.locator('[value=plain]').check();
        for (const name of ['rules', 'proxy', 'lists', 'branding', 'settings']) await part(name).uncheck();
        assert.equal(await part('rules').evaluate(input => input.validity.customError), true);
        for (const name of ['proxy', 'lists', 'branding', 'settings']) await part(name).check();
        assert.equal(await form.locator('#backupPartial').isVisible(), true);
        const [readable] = await Promise.all([page.waitForEvent('download'), form.locator('[type=submit]').click()]);
        const plain = readFileSync(await readable.path(), 'utf8');
        assert.deepEqual(Object.keys(JSON.parse(plain).parts).sort(), ['branding', 'lists', 'proxy', 'settings']);
        assert.match(readable.suggestedFilename(), /-partial\.json$/);

        writeFileSync(filterPath, '^two\\.example$\n^three\\.example$\n');
        const branded = await page.evaluate(async () => {
            const form = document.getElementById('brandingForm');
            form.elements.name.value = 'Temporary name';
            const loaded = new Promise(resolve => addEventListener('beforeunload', resolve));
            form.requestSubmit();
            await loaded;
            return true;
        }).catch(() => true);
        assert.ok(branded);
        await page.locator('.shell-brand-name').filter({ hasText: 'Temporary name' }).waitFor();
        await page.waitForLoadState();

        const choose = (name, text) => page.locator('#backupFile').setInputFiles({ name, mimeType: 'application/json', buffer: Buffer.from(text) });
        await choose('other.json', '{"pfsense": true}');
        await page.locator('#backupMessage[data-state=error]').waitFor();
        await choose('node.json', plain);
        await page.locator('#restoreParts').getByText(words.plain).waitFor();
        await page.locator('#restoreForm [data-backup-close]').click();
        await choose('node.json', encrypted);
        const restore = page.locator('#restoreForm');
        await restore.locator('[name=passphrase]').fill('not the passphrase');
        await page.keyboard.press('Enter');
        await page.locator('#restoreError').filter({ hasText: words.wrong }).waitFor();
        await restore.locator('[name=passphrase]').fill(passphrase);
        await page.keyboard.press('Enter');
        await page.locator('#restoreParts').waitFor();
        const box = name => restore.locator(`[type=checkbox][value=${name}]`);
        assert.deepEqual(await Promise.all(['rules', 'proxy', 'branding', 'notifications', 'accounts'].map(name => box(name).isChecked())), [true, false, true, false, false]);
        await restore.getByText(words.same).first().waitFor();
        await restore.locator('summary').click();
        assert.deepEqual((await restore.locator('.history-diff code').allTextContents()), ['three.example', 'one.example']);
        for (const theme of ['light', 'dark']) {
            for (const width of [360, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                const area = await page.locator('#restoreDialog').boundingBox();
                assert.ok(area.x >= 0 && area.x + area.width <= width, JSON.stringify(area));
                assert.equal(await restore.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `restore dialog at ${width}`);
                if (process.env.PP_BACKUP_SHOTS) await page.screenshot({ path: `${process.env.PP_BACKUP_SHOTS}/${locale}-${theme}-${width}.png` });
            }
        }
        // A change after the review stops the restore, and the choices stay as they were.
        await box('rules').uncheck();
        writeFileSync(filterPath, '^four\\.example$\n');
        await page.locator('#restoreSubmit').click();
        await confirm(page, password);
        await page.locator('#restoreError').filter({ hasText: /\S/ }).waitFor();
        assert.deepEqual([await box('rules').isChecked(), await box('branding').isChecked()], [false, true]);
        await page.locator('#restoreSubmit').click();
        await Promise.all([page.waitForEvent('load'), confirm(page, password)]);
        await page.locator('#backupMessage').filter({ hasText: words.done }).waitFor();
        assert.equal(await page.locator('.shell-brand-name').textContent(), 'ProxyPermit');
        assert.equal(readFileSync(filterPath, 'utf8'), '^four\\.example$\n');
        writeFileSync(filterPath, '^one\\.example$  # Portal\n^two\\.example$\n');
    }
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

// Save, reload and test notifications against a mail server that really receives the message.
async function checkNotifications(page, base) {
    const received = [];
    const server = require('node:net').createServer(socket => {
        let data = false;
        socket.on('error', () => {});
        socket.write('220 test\r\n');
        require('node:readline').createInterface({ input: socket }).on('line', line => {
            if (data) {
                if (line === '.') { data = false; socket.write('250 ok\r\n'); } else received.push(line);
            } else if (line === 'data' || line === 'DATA') { data = true; socket.write('354 go\r\n'); }
            else if (/^quit/i.test(line)) socket.end('221 bye\r\n');
            else socket.write('250 ok\r\n');
        });
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const form = page.locator('#notifyForm'), message = page.locator('#notifyMessage');
    try {
        for (const [locale, words] of [['en', { saved: /^Saved\. Send/, sent: 'E-mail: sent.', subject: 'Test message from ProxyPermit', off: /are off/, monday: 'Monday', next: /Next weekly summary: /, asked: /summary is being made/ }],
            ['nl', { saved: /^Opgeslagen\. Verstuur/, sent: 'E-mail: verstuurd.', subject: 'Testbericht van ProxyPermit', off: /staan uit/, monday: 'maandag', next: /Volgend weekoverzicht: /, asked: /overzicht wordt gemaakt/ }]]) {
            await page.setViewportSize({ width: 1440, height: 900 });
            // The recommended step opens the form at once, and is done after saving.
            await openGroup(page, base, locale, 'start');
            const step = page.locator('[data-step=notifications]');
            assert.equal(await step.getAttribute('data-done'), 'false');
            await step.locator('a').click();
            await form.waitFor();
            assert.equal(await page.locator('#notifyEmail').isVisible(), false);
            assert.equal(await page.locator('#notifyTest').isVisible(), false);
            await form.locator('[name=useEmail]').check();
            await form.locator('[name=security]').selectOption('tls');
            assert.equal(await form.locator('[name=port]').inputValue(), '465');
            await form.locator('[name=security]').selectOption('none');
            await form.locator('[name=recipients]').fill('one@example.com, two@example.com');
            await form.locator('[name=sender]').fill('proxypermit@example.com');
            await form.locator('[name=host]').fill('127.0.0.1');
            await form.locator('[name=port]').fill(String(server.address().port));
            await form.locator('[value=updates]').uncheck();
            // Off at first. The choice stays when the messages are turned off.
            assert.equal(await form.locator('[name=summary]').inputValue(), locale === 'en' ? '' : '0');
            await form.locator('[name=summary]').selectOption({ label: words.monday });
            await page.locator('#notifySave').click();
            await message.filter({ hasText: words.saved }).waitFor();
            assert.equal(await step.getAttribute('data-done'), 'true');
            assert.equal(await page.locator('#notifications [data-setup]').evaluate(button => button === document.activeElement), true);
            await page.reload();
            await openForm(page, 'notifications');
            await form.locator('[name=useEmail]:checked').waitFor();
            assert.equal(await form.locator('[name=recipients]').inputValue(), 'one@example.com, two@example.com');
            assert.equal(await form.locator('[value=updates]').isChecked(), false);
            assert.equal(await form.locator('[name=summary]').inputValue(), '0');
            assert.match(await page.locator('#notifyStatus').textContent(), words.next);
            // The timer of the server makes the summary, and this test server has none.
            const saved = await page.evaluate(() => fetch('/api/settings/notifications').then(answer => answer.json()));
            await page.route('**/notifications/summary', route => route.fulfill({ json: { ...saved, summaryRequested: true } }));
            await page.locator('#notifySummary').click();
            await message.filter({ hasText: words.asked }).waitFor();
            assert.deepEqual([await page.locator('#notifySummary').isDisabled(), await page.locator('#notifyTest').isDisabled()], [true, false]);
            await page.unroute('**/notifications/summary');
            // Only with a summary, and only when the proxy leaves refusals out of the log.
            const silent = page.locator('#notifySilent');
            assert.equal(await silent.isVisible(), false);
            await page.route('**/api/settings/notifications', route => route.fulfill({ json: { ...saved, refusalsRecorded: false } }));
            await page.reload();
            await openForm(page, 'notifications');
            await silent.waitFor();
            assert.equal(await silent.locator('a').getAttribute('href'), '/proxy#record-notice');
            await form.locator('[name=summary]').selectOption('');
            assert.equal(await silent.isVisible(), false);
            await page.unroute('**/api/settings/notifications');
            await page.reload();
            await openForm(page, 'notifications');
            await form.locator('[name=useEmail]:checked').waitFor();
            // The server allows one test message every ten seconds, for all sessions together.
            for (let attempt = 0; ; attempt += 1) {
                const answer = page.waitForResponse(response => response.url().endsWith('/notifications/test'));
                await page.locator('#notifyTest').click();
                if ((await answer).status() !== 429 || attempt > 12) break;
                await wait(1000);
            }
            await message.filter({ hasText: words.sent }).waitFor();
            assert.ok(received.some(line => line.includes(words.subject)), received.join('\n'));
            await form.locator('[name=useWebhook]').check();
            await form.locator('[name=url]').fill('https://hooks.example.com/services/secret-part');
            await page.locator('#notifySave').click();
            await message.filter({ hasText: words.saved }).waitFor();
            await openForm(page, 'notifications');
            assert.match(await form.locator('[name=url]').getAttribute('placeholder'), /hooks\.example\.com$/);
            assert.equal((await page.content()).includes('secret-part'), false);
            for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `notifications at ${width}`);
                if (process.env.PP_NOTIFY_SHOTS) await page.locator('#notifications').screenshot({ path: `${process.env.PP_NOTIFY_SHOTS}/${locale}-${theme}-${width}.png` });
            }
            await form.locator('[name=useEmail]').uncheck();
            await form.locator('[name=useWebhook]').uncheck();
            await page.locator('#notifySave').click();
            await message.filter({ hasText: words.off }).waitFor();
        }
    } finally {
        server.close();
    }
    await page.goto(base + '/?lang=en');
}

async function checkAuditForward(page, base) {
    const received = [];
    const server = net.createServer(socket => socket.on('data', data => received.push(data.toString())).on('error', () => {}));
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const form = page.locator('#forwardForm'), message = page.locator('#forwardMessage'), field = name => form.locator(`[name=${name}]`);
    try {
        for (const [locale, words] of [['en', { arrived: /accepted the connection/, down: /refused the connection/, saved: /^Saved\. New/, waiting: /Nothing has been sent yet/, off: /stays on this node/ }],
            ['nl', { arrived: /accepteerde de verbinding/, down: /weigerde de verbinding/, saved: /^Opgeslagen\. Nieuwe/, waiting: /nog niets verstuurd/, off: /blijft op deze node/ }]]) {
            await page.setViewportSize({ width: 1440, height: 900 });
            await openGroup(page, base, locale, 'audit-forward');
            const setup = page.locator('#audit-forward [data-setup]');
            await setup.waitFor();
            await setup.focus();
            assert.equal(await field('host').isVisible(), false);
            await page.keyboard.press('Space');
            await field('host').fill('left.example.com');
            // Cancel forgets what was typed.
            await setup.press('Enter');
            assert.equal(await form.isVisible(), false);
            await setup.press('Enter');
            assert.deepEqual([await field('host').inputValue(), await field('enabled').isChecked()], ['', true]);
            assert.equal(await field('port').inputValue(), '6514');
            assert.equal(await field('ca').isVisible(), true);
            await field('protocol').selectOption('udp');
            assert.deepEqual([await field('port').inputValue(), await field('ca').isVisible(), await field('newline').isVisible()], ['514', false, false]);
            await field('protocol').selectOption('tcp');
            for (const theme of ['light', 'dark']) for (const width of [320, 768, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `log server at ${width}`);
                if (process.env.PP_FORWARD_SHOTS) await page.locator('#audit-forward').screenshot({ path: `${process.env.PP_FORWARD_SHOTS}/${locale}-${theme}-${width}.png` });
            }
            await field('host').fill('127.0.0.1');
            await field('port').fill('1');
            await page.waitForTimeout(2100); // The console limits how often someone can test.
            await page.locator('#forwardTest').click();
            await message.filter({ hasText: words.down }).waitFor();
            await field('port').fill(String(server.address().port));
            await page.waitForTimeout(2100);
            await page.locator('#forwardTest').click();
            await message.filter({ hasText: words.arrived }).waitFor();
            assert.match(received.at(-1), /^\d+ <110>1 \S+ \S+ proxypermit - audit_forward_test - \{/);
            await field('host').press('Enter');
            await confirm(page, password);
            await message.filter({ hasText: words.saved }).waitFor();
            await page.reload();
            await page.locator('#forwardState').filter({ hasText: words.waiting }).waitFor();
            assert.deepEqual([await field('host').inputValue(), await field('protocol').inputValue(), await page.locator('#forwardBadge').isVisible()], ['127.0.0.1', 'tcp', true]);
            await openForm(page, 'audit-forward');
            await field('enabled').uncheck();
            await page.locator('#forwardSave').click();
            await confirm(page, password);
            await message.filter({ hasText: words.off }).waitFor();
            assert.match(received.join(''), /audit_forward_changed/);
            received.length = 0;
        }
    } finally {
        server.close();
    }
}

async function checkBackupSchedule(page, base) {
    const form = page.locator('#scheduleForm'), message = page.locator('#scheduleMessage'), field = name => form.locator(`[name=${name}]`);
    const passphrase = 'browser schedule passphrase', key = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGtra2tra2tra2tra2tra2tra2tra2tra2tra2tra2tra2tr';
    for (const [locale, words] of [['en', { monday: 'Monday', saved: /^Saved\. Choose/, made: 'The backup was made.', none: /No backup has been made/, last: /Last backup: /, files: 'Backups on this server: 1', off: /backup is off/ }],
        ['nl', { monday: 'maandag', saved: /^Opgeslagen\. Kies/, made: 'De back-up is gemaakt.', none: /nog geen back-up/, last: /Laatste back-up: /, files: 'Back-ups op deze server: 2', off: /staat uit/ }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'backup-schedule');
        await openForm(page, 'backup-schedule');
        assert.equal(await field('weekday').isVisible(), false);
        await field('every').selectOption('week');
        assert.equal(await field('weekday').locator('option').first().textContent(), words.monday);
        // The server has to be checked before its settings can be saved.
        await page.route('**/api/settings/backup-schedule/server', route => route.fulfill({ json: { hostKey: key, fingerprint: 'SHA256:browser' } }));
        await field('kind').selectOption('sftp');
        await page.waitForFunction(() => document.getElementById('schedulePublicKey').value.startsWith('ssh-ed25519 '));
        await field('host').fill('backup.example.com');
        assert.equal(await field('host').evaluate(input => input.validity.customError), true);
        await page.locator('#scheduleScan').click();
        await page.locator('#scheduleFingerprint').filter({ hasText: 'SHA256:browser' }).waitFor();
        assert.equal(await field('host').evaluate(input => input.validity.customError), false);
        for (const kind of ['sftp', 'webdav']) {
            await field('kind').selectOption(kind);
            for (const theme of ['light', 'dark']) for (const width of [320, 768, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `automatic backup at ${width}`);
                if (process.env.PP_SCHEDULE_SHOTS) await page.locator('#backup-schedule').screenshot({ path: `${process.env.PP_SCHEDULE_SHOTS}/${kind}-${locale}-${theme}-${width}.png` });
            }
        }
        await field('host').evaluate(input => { input.value = 'other.example.com'; input.dispatchEvent(new Event('input', { bubbles: true })); });
        assert.equal(await page.locator('#scheduleFingerprint').textContent(), '');
        await field('kind').selectOption('');
        await field('passphrase').fill(passphrase);
        await field('repeat').fill('another passphrase');
        assert.equal(await field('repeat').evaluate(input => input.validity.customError), true);
        await field('repeat').fill(passphrase);
        await page.keyboard.press('Enter');
        await confirm(page, password);
        await message.filter({ hasText: words.saved }).waitFor();
        if (locale === 'en') await page.locator('#scheduleState').filter({ hasText: words.none }).waitFor();
        await page.locator('#scheduleRun').click();
        await message.filter({ hasText: words.made }).waitFor();
        await page.locator('#scheduleState').filter({ hasText: words.last }).waitFor();
        const files = page.locator('#scheduleFiles');
        assert.equal(await files.locator('summary').textContent(), words.files);
        await files.locator('summary').click();
        const [download] = await Promise.all([page.waitForEvent('download'), files.locator('a').first().click()]);
        assert.match(readFileSync(await download.path(), 'utf8'), /"encrypted"/);
        await page.unroute('**/api/settings/backup-schedule/server');
        await openForm(page, 'backup-schedule');
        await field('enabled').uncheck();
        await page.locator('#scheduleSave').click();
        await confirm(page, password);
        await message.filter({ hasText: words.off }).waitFor();
    }
}

async function checkHttpRedirect(page, base) {
    // The fixture has no HTTPS of its own, so the answers of the server are simulated.
    const state = page.locator('#redirectState'), button = page.locator('#http-redirect [data-setup]');
    for (const [locale, words] of [['en', { first: /First let the console use HTTPS/, off: /^Off\./, active: /^Active: http:\/\/127\.0\.0\.1 leads to https:\/\/127\.0\.0\.1:8444\./, busy: /already uses port 80/, on: 'Turn on', stop: 'Turn off' }],
        ['nl', { first: /Laat de console eerst HTTPS gebruiken/, off: /^Uit\./, active: /^Actief: http:\/\/127\.0\.0\.1 leidt naar https:\/\/127\.0\.0\.1:8444\./, busy: /gebruikt poort 80 al/, on: 'Aanzetten', stop: 'Uitzetten' }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'http-redirect');
        await state.filter({ hasText: words.first }).waitFor();
        assert.equal(await button.isVisible(), false);
        const answer = { enabled: false, obstacle: null, port: 8444, listening: false, error: null };
        let asked = 0;
        await page.route('**/api/settings/http-redirect', route => {
            const body = route.request().postDataJSON();
            if (body) { assert.equal(body.password, password); Object.assign(answer, { enabled: body.enabled, listening: false }); }
            else if (answer.enabled && (asked += 1) > 1) answer.listening = !answer.error;
            return route.fulfill({ json: answer });
        });
        await page.reload();
        await state.filter({ hasText: words.off }).waitFor();
        assert.equal(await button.textContent(), words.on);
        await button.focus();
        await page.keyboard.press('Enter');
        await confirm(page, password);
        await state.filter({ hasText: words.active }).waitFor();
        assert.equal(await button.textContent(), words.stop);
        for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `redirect at ${width}`);
            if (process.env.PP_REDIRECT_SHOTS) await page.locator('#http-redirect').screenshot({ path: `${process.env.PP_REDIRECT_SHOTS}/r-${locale}-${theme}-${width}.png` });
        }
        Object.assign(answer, { listening: false, error: 'Another program on this server already uses port 80.' });
        await page.reload();
        await state.filter({ hasText: words.busy }).waitFor();
        assert.equal(await state.getAttribute('data-state'), 'error');
        answer.error = null;
        await press(page, 'http-redirect');
        await confirm(page, password);
        await state.filter({ hasText: words.off }).waitFor();
        await page.unroute('**/api/settings/http-redirect');
    }
}

// The two functions that such a file may use, as browsers offer them.
function proxyFor(text, host) {
    const number = ip => ip.split('.').reduce((sum, part) => sum * 256 + Number(part), 0);
    const inNet = (ip, net, mask) => (number(ip) & number(mask)) === (number(net) & number(mask));
    return new Function('isPlainHostName', 'isInNet', 'host', `${text}; return FindProxyForURL('http://' + host + '/', host);`)(name => !name.includes('.'), inNet, host);
}

async function checkScriptAccess(page, base) {
    const card = page.locator('#script-access'), message = page.locator('#tokensMessage'), fresh = page.locator('#tokensNew');
    const field = name => page.locator(`#tokensForm [name=${name}]`), rows = page.locator('#tokensList li');
    const ask = (token, method = 'GET', body = null) => page.request.fetch(`${base}/api/v1/rules`, { method, headers: { Authorization: `Bearer ${token}` }, ...(body && { data: body }) });
    for (const [locale, words] of [['en', { on: 'On', off: 'Off', name: 'Use a name of at most 40', ready: 'The token is ready.', facts: /^Read and change filter rules · valid until .+ · never used · made by /, only: 'only from 127.0.0.0/8', used: 'last used on', event: 'Filter rules changed by a script', gone: 'The token is gone.' }],
        ['nl', { on: 'Aan', off: 'Uit', name: 'Gebruik een naam van maximaal 40', ready: 'Het token is klaar.', facts: /^Filterregels lezen en wijzigen · geldig tot .+ · nooit gebruikt · gemaakt door /, only: 'alleen vanaf 127.0.0.0/8', used: 'laatst gebruikt op', event: 'Filterregels gewijzigd door een script', gone: 'Het token is verwijderd.' }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'script-access');
        await page.locator('#tokensBadge').filter({ hasText: words.off }).waitFor();
        await openForm(page, 'script-access');
        await field('name').fill('ansible!');
        await field('name').press('Enter');
        await confirm(page, password);
        await message.filter({ hasText: words.name }).waitFor();
        await field('name').fill('ansible');
        await field('access').selectOption('rules');
        await field('networks').fill('127.0.0.1/8\n::1');
        await page.locator('#tokensForm [type=submit]').click();
        await confirm(page, password);
        await message.filter({ hasText: words.ready }).waitFor();
        await page.locator('#tokensBadge').filter({ hasText: words.on }).waitFor();
        const token = await fresh.locator('input').inputValue();
        assert.match(token, /^ppa_[A-Za-z0-9_-]{43}$/);
        assert.equal(await fresh.locator('input').evaluate(input => document.activeElement === input), true);
        assert.equal(await fresh.locator('code').textContent(), `curl -H 'Authorization: Bearer ${token}' ${base}/api/v1/rules`);
        assert.equal(await page.locator('#tokensForm').isVisible(), false);
        assert.match(await rows.locator('small').textContent(), words.facts);
        assert.ok((await rows.locator('small').textContent()).includes(words.only));
        for (const theme of ['light', 'dark']) for (const width of [320, 390, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `script access at ${width}`);
            if (process.env.PP_DEVICE_SHOTS) await card.screenshot({ path: `${process.env.PP_DEVICE_SHOTS}/s-${locale}-${theme}-${width}.png` });
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
        // The token works, and the change has the name of the script.
        const answer = await ask(token, 'POST', { address: 'script.example', description: 'Ansible' });
        assert.deepEqual([answer.status(), (await answer.json()).rules], [200, [{ rule: 'script.example', result: 'added' }]]);
        assert.ok((await (await ask(token)).json()).rules.some(rule => rule.address === 'script.example'));
        const removed = await page.request.delete(`${base}/api/v1/rules?address=script.example`, { headers: { Authorization: `Bearer ${token}` } });
        assert.equal((await removed.json()).changed, 1);
        await page.reload();
        await rows.locator('small').filter({ hasText: words.used }).waitFor();
        assert.equal(await fresh.isVisible(), false);
        if (process.env.PP_DOC_SCREENSHOTS) {
            await openForm(page, 'script-access');
            await field('name').evaluate(input => input.blur());
            await card.screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'script-access.png') });
            await page.reload();
        }
        await rows.getByRole('button').press('Enter');
        await confirm(page, password);
        await message.filter({ hasText: words.gone }).waitFor();
        await page.locator('#tokensBadge').filter({ hasText: words.off }).waitFor();
        assert.equal(await page.locator('#tokensList').isVisible(), false);
        assert.equal((await ask(token)).status(), 404);
        await page.goto(`${base}/?lang=${locale}`);
        await page.locator('#activityList').filter({ hasText: words.event }).waitFor();
    }
    await page.goto(`${base}/settings?lang=en`);
}

async function checkDeviceSetup(page, base) {
    // The service on port 80 does not run here, so only its state is simulated.
    const card = page.locator('#device-setup'), state = page.locator('#devicesState'), message = page.locator('#devicesMessage');
    const field = name => page.locator(`#devicesForm [name=${name}]`);
    let error = null;
    const answer = async route => {
        const response = await route.fetch(), data = await response.json();
        return route.fulfill({ response, json: 'settings' in data ? { ...data, listening: Boolean(data.settings) && !error, error } : data });
    };
    for (const [locale, words] of [['en', { active: /^Active\./, busy: /already uses port 80/, line: 'Line 2 is not a domain or an IPv4 network.', copied: 'Copied', on: 'On', off: 'Off' }],
        ['nl', { active: /^Actief\./, busy: /gebruikt poort 80 al/, line: 'Regel 2 is geen domein of IPv4-netwerk.', copied: 'Gekopieerd', on: 'Aan', off: 'Uit' }]]) {
        error = null;
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.route('**/api/settings/device-setup', answer);
        await openGroup(page, base, locale, 'device-setup');
        await page.locator('#devicesBadge').filter({ hasText: words.off }).waitFor();
        assert.equal(await page.locator('#devicesAddress').isVisible(), false);
        await openForm(page, 'device-setup');
        assert.equal(await field('direct').inputValue(), '10.0.0.0/8\n172.16.0.0/12\n192.168.0.0/16');
        await field('address').fill('proxy.example.com');
        await field('direct').fill('*.Office.example\nnot a domain');
        await field('address').press('Enter');
        await confirm(page, password);
        await message.filter({ hasText: words.line }).waitFor();
        assert.equal(await field('address').inputValue(), 'proxy.example.com');
        await field('direct').fill('*.Office.example\n10.0.0.0/8');
        await page.locator('#devicesForm [type=submit]').click();
        await confirm(page, password);
        await state.filter({ hasText: words.active }).waitFor();
        await page.locator('#devicesBadge').filter({ hasText: words.on }).waitFor();
        assert.equal(await page.locator('#devicesAddress input').inputValue(), 'http://proxy.example.com/proxy.pac');
        const text = await page.evaluate(async () => (await fetch(document.querySelector('#devicesAddress a[download]').href)).text());
        for (const [host, expected] of [['www.example.com', 'PROXY'], ['office.example', 'DIRECT'], ['A.B.Office.Example.', 'DIRECT'], ['notoffice.example', 'PROXY'], ['office.example.com', 'PROXY'],
            ['intranet', 'DIRECT'], ['10.20.30.40', 'DIRECT'], ['11.0.0.1', 'PROXY'], ['2606:4700::1111', 'PROXY']]) {
            assert.equal(proxyFor(text, host).split(' ')[0], expected, host);
        }
        await page.context().grantPermissions(['clipboard-read', 'clipboard-write'], { origin: base });
        await page.locator('#devicesCopy').click();
        await message.filter({ hasText: words.copied }).waitFor();
        assert.equal(await page.evaluate(() => navigator.clipboard.readText()), 'http://proxy.example.com/proxy.pac');
        await page.locator('.devices-help summary').press('Enter');
        await page.locator('.devices-help dl').waitFor();
        for (const theme of ['light', 'dark']) for (const width of [320, 390, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `device setup at ${width}`);
            if (process.env.PP_DEVICE_SHOTS) await card.screenshot({ path: `${process.env.PP_DEVICE_SHOTS}/d-${locale}-${theme}-${width}.png` });
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
        await openForm(page, 'device-setup');
        if (process.env.PP_DEVICE_SHOTS) await card.screenshot({ path: `${process.env.PP_DEVICE_SHOTS}/f-${locale}.png` });
        if (process.env.PP_DOC_SCREENSHOTS) {
            await page.locator('.devices-help summary').press('Enter');
            await field('address').evaluate(input => input.blur());
            await card.screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'device-setup.png') });
        }
        error = 'Another program on this server already uses port 80.';
        await page.reload();
        await state.filter({ hasText: words.busy }).waitFor();
        assert.equal(await state.getAttribute('data-state'), 'error');
        error = null;
        await openForm(page, 'device-setup');
        await field('enabled').uncheck();
        assert.equal(await field('address').isVisible(), false);
        await page.locator('#devicesForm [type=submit]').click();
        await confirm(page, password);
        await page.locator('#devicesBadge').filter({ hasText: words.off }).waitFor();
        assert.equal(await page.locator('#devicesAddress').isVisible(), false);
        // Node B follows node A.
        await page.unroute('**/api/settings/device-setup');
        await page.route('**/api/settings/device-setup', async route => {
            const response = await route.fetch();
            return route.fulfill({ response, json: { ...await response.json(), followed: true } });
        });
        await page.reload();
        await state.filter({ hasText: 'Node A' }).waitFor();
        assert.equal(await page.locator('#device-setup [data-setup]').isVisible(), false);
        await page.unroute('**/api/settings/device-setup');
    }
}

async function checkMonitoring(page, base) {
    const message = page.locator('#metricsMessage'), token = page.locator('#metricsToken input');
    for (const [locale, words] of [['en', { off: /^Off\./, ready: /token is ready/, replace: 'Replace token', stopped: 'Monitoring is off.' }],
        ['nl', { off: /^Uit\./, ready: /token is klaar/, replace: 'Token vervangen', stopped: 'Monitoring staat uit.' }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'metrics');
        await page.locator('#metricsState').filter({ hasText: words.off }).waitFor();
        assert.equal((await page.request.get(base + '/metrics')).status(), 404);
        await press(page, 'metrics');
        await confirm(page, password);
        await message.filter({ hasText: words.ready }).waitFor();
        const value = await token.inputValue();
        assert.match(value, /^ppm_/);
        assert.equal(await token.evaluate(input => input.selectionEnd - input.selectionStart), value.length);
        assert.match(await page.locator('#metricsToken code').textContent(), new RegExp(`targets: \\['${new URL(base).host}'\\]`));
        const answer = await page.request.get(base + '/metrics', { headers: { Authorization: 'Bearer ' + value } });
        assert.match(await answer.text(), /^proxypermit_filter_rules \d+$/m);
        for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `monitoring at ${width}`);
            if (process.env.PP_METRICS_SHOTS) await page.locator('#metrics').screenshot({ path: `${process.env.PP_METRICS_SHOTS}/${locale}-${theme}-${width}.png` });
        }
        await page.reload();
        await openForm(page, 'metrics');
        await page.locator('#metricsCreate').filter({ hasText: words.replace }).waitFor();
        assert.equal(await page.locator('#metricsToken').isVisible(), false);
        await page.locator('#metricsRemove').click();
        await confirm(page, password);
        await message.filter({ hasText: words.stopped }).waitFor();
        assert.equal((await page.request.get(base + '/metrics', { headers: { Authorization: 'Bearer ' + value } })).status(), 404);
    }
}

async function checkSignIns(page, base) {
    const attempt = await page.context().browser().newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0' });
    const failed = await attempt.request.post(base + '/api/auth/login', { data: { username: 'typed-secret', password: 'wrong' }, headers: { 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0' } });
    assert.equal(failed.status(), 401);
    await attempt.close();
    for (const language of ['nl', 'en']) {
        await openGroup(page, base, language, 'sign-ins');
        const rows = page.locator('#signInList li');
        await rows.first().waitFor();
        assert.match(await rows.first().textContent(), /127\.0\.0\.0\/24Firefox · Linux/);
        assert.equal(await page.locator('#sign-ins').getByText('typed-secret').count(), 0);
        assert.match(await page.locator('#signInNote').textContent(), language === 'nl' ? /Logs en privacy/ : /Logs and privacy/);
        const item = { time: '2026-12-05T22:03:57Z', success: true, event: 'login_success', user: 'former', removed: true, address: '10.0.0.0/24', name: '', client: '', method: 'local', newAddress: false };
        await page.route('**/api/sign-ins', route => route.fulfill({ json: { items: [item], everyone: true, days: 30, addressMode: 'full', partial: false } }));
        await page.reload();
        await rows.getByText(language === 'nl' ? 'Verwijderd account' : 'Removed account').waitFor();
        assert.match(await page.locator('#signInNote').textContent(), language === 'nl' ? /nooit is bewaard/ : /never stored/);
        await page.unroute('**/api/sign-ins');
        await page.reload();
        await rows.first().waitFor();
        await page.locator('#signInFailed').check();
        assert.equal(await page.locator('#signInList li[data-result=success]').count(), 0);
        for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            await page.setViewportSize({ width, height: 900 });
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
            await page.locator('#signInFailed').uncheck();
            if (process.env.PP_SIGNIN_SHOT) await page.locator('#sign-ins').screenshot({ path: `${process.env.PP_SIGNIN_SHOT}-${language}-${theme}-${width}.png` });
        }
    }
    await page.goto(base + '/?lang=en');
}

// Check an address against the saved rules, and start a rule for an address without one. This node has a blocklist.
async function checkAddress(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8');
    writeFileSync(filterPath, '^(.+\\.)?one\\.example(:[0-9]+)?$  # Portal\n^two\\.example$\n');
    const dialog = page.locator('#ruleCheckDialog'), outcome = page.locator('#ruleCheckOutcome');
    for (const [locale, words] of [['en', { match: 'www.one.example is blocked.', none: 'three.example is allowed.', bad: /Enter a host name/ }],
        ['nl', { match: 'www.one.example wordt geblokkeerd.', none: 'three.example is toegestaan.', bad: /Vul een hostnaam/ }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(base + '/?lang=' + locale);
        await page.locator('.rule-card').first().waitFor();
        await page.locator('#searchInput').fill('two.example');
        await page.locator('#openRuleCheck').click();
        const input = page.locator('#ruleCheckAddress');
        assert.equal(await input.inputValue(), 'two.example');
        await input.fill('https://www.one.example/page');
        await page.keyboard.press('Enter');
        await outcome.filter({ hasText: /\S/ }).waitFor();
        assert.equal(await outcome.textContent(), words.match);
        assert.match(await page.locator('#ruleCheckRules li').textContent(), /\*\.one\.example Portal/);
        assert.equal(await page.locator('#ruleCheckAdd').isVisible(), false);
        await input.fill('not an address');
        assert.equal(await outcome.textContent(), '');
        await page.keyboard.press('Enter');
        await outcome.filter({ hasText: words.bad }).waitFor();
        await input.fill('three.example');
        await page.keyboard.press('Enter');
        await outcome.filter({ hasText: words.none }).waitFor();
        for (const [theme, width] of [['light', 1440], ['dark', 1440], ['light', 390], ['dark', 320]]) {
            await page.setViewportSize({ width, height: 800 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const area = await dialog.boundingBox();
            assert.ok(area.x >= 0 && area.x + area.width <= width, JSON.stringify(area));
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
            if (process.env.PP_CHECK_SHOTS) await page.waitForTimeout(400), await page.screenshot({ path: `${process.env.PP_CHECK_SHOTS}/check-${locale}-${theme}-${width}.png` });
        }
        await page.locator('#ruleCheckAdd').click();
        assert.equal(await page.locator('#domainInput').inputValue(), 'three.example');
        await page.locator('#submitButton:not([disabled])').waitFor();
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#ruleDialog').evaluate(element => element.open), false);
    }
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

// A click next to a window closes it, on every page. Unsaved input asks first, and selecting text does not close anything.
async function checkOutsideClick(page, base) {
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const path of ['/', '/lists', '/proxy', '/settings']) {
        await page.goto(base + path + '?lang=en');
        await page.waitForLoadState('networkidle');
        const ids = await page.evaluate(() => [...document.querySelectorAll('dialog')].filter(item => !item.open).map(item => item.id));
        assert.ok(ids.length > 1 && ids.every(Boolean), path);
        for (const id of ids) {
            await page.evaluate(name => {
                const dialog = document.getElementById(name);
                // Some windows belong to a part of the page that is shown only when it applies.
                for (let area = dialog.parentElement; area; area = area.parentElement) {
                    area.hidden = false;
                    if (area.tagName === 'DETAILS') area.open = true;
                }
                dialog.showModal();
            }, id);
            await page.mouse.click(3, 3);
            assert.equal(await page.evaluate(name => document.getElementById(name).open, id), false, `${path} #${id} stays open`);
        }
    }
    await page.goto(base + '/?lang=en');
    await page.locator('.rule-card').first().waitFor();
    const exporting = page.locator('#exportModal'), editing = page.locator('#editModal');
    await page.locator('button[onclick="openExportModal()"]').click();
    await exporting.waitFor();
    await page.mouse.click(3, 3);
    await exporting.waitFor({ state: 'hidden' });
    const edit = page.locator('.rule-card').first().getByRole('button', { name: 'Edit' });
    await edit.click();
    await editing.waitFor();
    await page.mouse.click(3, 3);
    await editing.waitFor({ state: 'hidden' });
    await edit.click();
    const description = page.locator('#editDescription');
    const original = await description.inputValue();
    await description.fill('changed text');
    const box = await description.boundingBox();
    await page.mouse.move(box.x + 40, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(3, 3);
    await page.mouse.up();
    assert.equal(await editing.isVisible(), true);
    page.once('dialog', question => question.dismiss());
    await page.mouse.click(3, 3);
    assert.equal(await description.inputValue(), 'changed text');
    await description.fill(original);
    await page.mouse.click(3, 3);
    await editing.waitFor({ state: 'hidden' });
}

// Select rules, also through a search and with Shift, remove them in one change and look at the layout.
// Rules that are switched off, and rules that work only on certain days and hours.
async function checkRuleHours(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8'), stored = () => readFileSync(filterPath, 'utf8');
    const zone = await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone);
    const later = (new Date().getDay() + 2) % 7;  // Monday is 0 here, so this is the day after tomorrow.
    const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    for (const [locale, words] of [['en', { off: 'Off', outside: 'Outside its hours', switchOff: 'Switch off', switchOn: 'Switch on', always: 'Every day 00:00–00:00', next: 'The rule ends on the next day.', asleep: 'does not work now', question: /No filter rules remain/, exists: /it is switched off/ }],
        ['nl', { off: 'Uit', outside: 'Buiten de tijden', switchOff: 'Uitzetten', switchOn: 'Aanzetten', always: 'Elke dag 00:00–00:00', next: 'De regel stopt op de volgende dag.', asleep: 'werkt nu niet', question: /geen filterregels over/, exists: /maar is uitgezet/ }]]) {
        writeFileSync(filterPath, '# Office\n^portal\\.example(:[0-9]+)?$  # Portal\n^mail\\.example(:[0-9]+)?$\n');
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(base + '/?lang=' + locale);
        const card = name => page.locator('.rule-card').filter({ hasText: name }), idle = page.locator('[data-rule-kind=idle]');
        const changed = async (path, action) => {
            const answer = page.waitForResponse(response => response.request().method() !== 'GET' && response.url().includes(path));
            await action();
            assert.equal((await answer).status(), 200);
        };
        await card('portal.example').waitFor();
        assert.equal(await idle.isVisible(), false);
        assert.equal(await card('Office').getByRole('button', { name: words.switchOff }).count(), 0);

        // One rule off with the keyboard: it stays in the list and explains a blocked address.
        await changed('/api/entries/switch', () => card('portal.example').getByRole('button', { name: words.switchOff }).press('Enter'));
        await card('portal.example').locator('.entry-type.idle').filter({ hasText: words.off }).waitFor();
        assert.match(stored(), /\n#\[off\] \^portal.*\$ {2}# Portal\n/);
        assert.equal(await idle.locator('.value').textContent(), '1');
        await idle.click();
        assert.equal(await page.locator('.rule-card').count(), 1);
        await idle.click();
        await page.locator('#openRuleCheck').click();
        await page.locator('#ruleCheckAddress').fill('portal.example');
        await page.keyboard.press('Enter');
        await page.locator('#ruleCheckReason').filter({ hasText: words.asleep }).waitFor();
        assert.match(await page.locator('#ruleCheckRules li').textContent(), new RegExp(`portal\\.example ${words.off} Portal`));
        await page.keyboard.press('Escape');
        await page.locator('#openRuleDialog').click();
        await page.locator('#domainInput').fill('portal.example');
        await page.locator('#submitButton:enabled').click();
        await page.locator('#ruleSaveError').filter({ hasText: words.exists }).waitFor();

        // A new rule with hours that are not now.
        await page.locator('#domainInput').fill('games.example');
        const day = number => page.locator('#ruleHoursFields [type=checkbox]').nth(number);
        assert.equal(await page.locator('#ruleHoursFields').isVisible(), false);
        await page.locator('#ruleHours').selectOption('hours');
        assert.deepEqual(await page.locator('#ruleHoursFields [type=checkbox]').evaluateAll(items => items.map(item => item.checked)), [true, true, true, true, true, false, false]);
        assert.ok((await page.locator('#ruleHoursHelp').textContent()).includes(zone));
        await page.locator('#submitButton:enabled').waitFor();
        for (let number = 0; number < 5; number += 1) await day(number).uncheck();
        assert.equal(await page.locator('#submitButton').isDisabled(), true);
        await day(later).focus();
        await page.keyboard.press('Space');
        await page.locator('#submitButton:enabled').waitFor();
        await page.locator('#ruleHoursFields [data-time=end]').fill('06:00');
        assert.ok((await page.locator('#ruleHoursHelp').textContent()).includes(words.next));
        await page.locator('#ruleHoursFields [data-time=end]').fill('17:30');
        assert.ok(!(await page.locator('#ruleHoursHelp').textContent()).includes(words.next));
        for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 320], ['dark', 1440]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            assert.equal(await page.locator('#ruleDialog').evaluate(dialog => dialog.scrollWidth <= dialog.clientWidth + 1), true, `rule hours at ${width}`);
            await page.locator('#ruleHoursFields').scrollIntoViewIfNeeded();
            if (process.env.PP_DEVICE_SHOTS) await page.locator('#ruleDialog').screenshot({ path: `${process.env.PP_DEVICE_SHOTS}/h-${locale}-${theme}-${width}.png` });
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
        if (process.env.PP_DOC_SCREENSHOTS) {
            await page.locator('#ruleHoursFields [data-time=end]').evaluate(input => input.blur());
            await page.locator('#ruleHoursFields').screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'rule-hours.png') });
        }
        await changed('/api/entries', () => page.locator('#submitButton').click());
        await card('games.example').locator('.entry-type.idle').filter({ hasText: words.outside }).waitFor();
        assert.ok(stored().includes(`#[waiting] ^games\\.example(:[0-9]+)?$  # [${names[later]} 08:00-17:30 ${zone}]\n`), stored());
        assert.match(await card('games.example').locator('.rule-until').textContent(), /08:00–17:30$/);
        for (const [theme, width] of [['light', 1440], ['dark', 390], ['light', 320], ['dark', 1440]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `rules that are off at ${width}`);
            if (process.env.PP_DEVICE_SHOTS) await page.locator('#filter-rules').screenshot({ path: `${process.env.PP_DEVICE_SHOTS}/o-${locale}-${theme}-${width}.png` });
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });

        if (process.env.PP_DOC_SCREENSHOTS) await page.locator('#entriesList').screenshot({ animations: 'disabled', path: path.join(root, 'docs/assets', locale, 'rules-off.png') });

        // Other hours: every day and night, so the rule works now.
        await card('games.example').locator('button[onclick^=editEntry]').click();
        assert.equal(await page.locator('#editHours').inputValue(), 'hours');
        for (const box of await page.locator('#editHoursFields [type=checkbox]').all()) await box.check();
        for (const time of await page.locator('#editHoursFields [type=time]').all()) await time.fill('00:00');
        await page.locator('#saveEditButton:enabled').waitFor();
        await changed('/api/entries/', () => page.locator('#saveEditButton').click());
        await card('games.example').locator('.rule-until').filter({ hasText: words.always }).waitFor();
        assert.equal(await card('games.example').locator('.entry-type.idle').count(), 0);

        // Several rules at once; the last active rule asks first.
        await page.waitForFunction(() => !document.getElementById('editModal').classList.contains('show'));
        await page.locator('#openSelection').click();
        await page.locator('#selectionAll').click();
        await page.locator('#selectionOff').click();
        assert.match(await page.locator('#confirmMessage').textContent(), words.question);
        // Someone else adds a rule while the question is open, so the numbers of the chosen rules now mean other rules.
        const before = stored(), requests = [];
        let release;
        await page.route('**/api/entries', async route => {
            requests.push(route);
            const response = await route.fetch();
            if (requests.length === 1) await new Promise(resolve => { release = resolve; });
            return route.fulfill({ response });
        });
        await page.evaluate(() => { loadEntries(); });
        while (!release) await wait(20);
        writeFileSync(filterPath, '^someone\\.example(:[0-9]+)?$\n' + before);
        // The first answer is older than this change, so the list is read once more.
        await page.evaluate(() => loadEntries());
        release();
        await card('someone.example').waitFor();
        const refused = page.waitForResponse(response => response.url().includes('/api/entries/switch'));
        await page.locator('#confirmOk').click();
        assert.equal((await refused).status(), 409);
        assert.equal(stored(), '^someone\\.example(:[0-9]+)?$\n' + before);
        writeFileSync(filterPath, before);
        await card('someone.example').waitFor({ state: 'detached' });
        await page.unroute('**/api/entries');
        await page.locator('#selectionAll').click();
        await page.locator('#selectionOff').click();
        await changed('/api/entries/switch', () => page.locator('#confirmOk').click());
        await page.waitForFunction(() => document.querySelectorAll('.rule-card .entry-type.idle').length === 3);
        await page.locator('#openSelection').click();
        await page.locator('#selectionAll').click();
        assert.equal(await page.locator('#selectionOff').isDisabled(), true);
        await changed('/api/entries/switch', () => page.locator('#selectionOn').click());
        await page.waitForFunction(() => !document.querySelector('.rule-card .entry-type.idle'));
        assert.ok(!stored().includes('#['), stored());
        await page.locator('#activityList').filter({ hasText: locale === 'en' ? 'Filter rules switched on' : 'Filterregels aangezet' }).waitFor();
    }
    writeFileSync(filterPath, original);
    await page.goto(base + '/?lang=en');
}

async function checkRuleSelection(page, base, filterPath) {
    const original = readFileSync(filterPath, 'utf8');
    const rule = name => `^${name}\\.example\\.org(:[0-9]+)?$`;
    for (const [locale, words] of [['en', { two: '2 selected', hidden: 'Not shown in the current search: 1.', history: /under History/, none: /No filter rules remain/ }],
        ['nl', { two: '2 geselecteerd', hidden: 'Niet zichtbaar in de huidige zoekopdracht: 1.', history: /via Geschiedenis/, none: /geen filterregels over/ }]]) {
        writeFileSync(filterPath, ['ads-1', 'ads-2', 'ads-3', 'mail', 'files'].map(rule).join('\n') + '\n');
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(base + '/?lang=' + locale);
        await page.locator('.rule-card').nth(4).waitFor();
        const bar = page.locator('#selectionBar'), boxes = page.locator('.rule-select'), remove = page.locator('#selectionRemove');
        assert.equal(await bar.isVisible(), false);
        await page.locator('#openSelection').click();
        assert.equal(await boxes.count(), 5);
        assert.equal(await remove.isDisabled(), true);
        await boxes.nth(0).click();
        await boxes.nth(2).click({ modifiers: ['Shift'] });
        assert.deepEqual(await boxes.evaluateAll(items => items.map(item => item.checked)), [true, true, true, false, false]);
        await page.locator('#selectionNone').click();
        assert.equal(await page.locator('.rule-select:checked').count(), 0);
        // A choice stays when the list is searched again.
        await boxes.nth(3).focus();
        await page.keyboard.press('Space');
        await page.locator('#searchInput').fill('ads-2');
        await page.locator('#selectionAll').click();
        assert.equal(await page.locator('#selectionCount').textContent(), words.two);
        for (const [theme, width] of [['light', 1440], ['dark', 1920], ['light', 1300], ['light', 1000], ['light', 700], ['light', 320], ['dark', 390]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `rule selection at ${width}`);
            const outside = await page.locator('#filter-rules').evaluate(card => {
                const { left, right } = card.getBoundingClientRect();
                return [...card.querySelectorAll('button, input')].filter(item => item.offsetParent)
                    .filter(item => item.getBoundingClientRect().left < left || item.getBoundingClientRect().right > right).map(item => item.id || item.className);
            });
            assert.deepEqual(outside, [], `controls outside the card at ${width}`);
            if (process.env.PP_SELECT_SHOT) {
                await page.locator('#filter-rules').scrollIntoViewIfNeeded();
                await page.waitForTimeout(400);
                await page.locator('#filter-rules').screenshot({ path: `${process.env.PP_SELECT_SHOT}-${locale}-${theme}-${width}.png` });
            }
        }
        await remove.click();
        const question = page.locator('#confirmMessage');
        assert.match(await question.textContent(), words.history);
        assert.ok((await question.textContent()).includes(words.hidden));
        assert.doesNotMatch(await question.textContent(), words.none);
        const sent = page.waitForResponse('**/api/entries/remove');
        await page.locator('#confirmOk').click();
        assert.equal((await sent).status(), 200);
        assert.deepEqual(readFileSync(filterPath, 'utf8').trim().split(/\r?\n/), ['ads-1', 'ads-3', 'files'].map(rule));
        await bar.waitFor({ state: 'hidden' });
        await page.locator('#searchInput').fill('');
        await page.waitForFunction(() => document.querySelectorAll('.rule-card').length === 3 && !document.querySelector('.rule-select'));
        // Removing the last rules asks for extra attention.
        await page.locator('#openSelection').click();
        await page.locator('#selectionAll').click();
        await remove.click();
        assert.match(await question.textContent(), words.none);
        await page.locator('#confirmCancel').click();
        assert.equal(await page.locator('.rule-select:checked').count(), 3);
        await page.locator('#openSelection').click();
        assert.equal(await page.locator('.entry-drag-handle').count(), 3);
    }
    writeFileSync(filterPath, original);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base + '/?lang=en');
}

// Sign-in protection, and logs and privacy: dependent fields, a refusal, a change that works at once and the layout.
async function checkServerSettings(page, base) {
    const card = page.locator('#server-settings'), dialog = page.locator('#serverSettingsDialog'), form = page.locator('#serverSettingsForm');
    const privacy = page.locator('#privacy-retention'), protection = card.locator('[data-server-settings]');
    const field = name => form.locator(`[name=${name}]`);
    for (const [locale, words] of [['en', { attempts: 'After 7 failed attempts in 5 minutes', wrong: /incorrect/, saved: /were saved/, short: /longest lockout/, full: 'Full address' }],
        ['nl', { attempts: 'Na 7 mislukte pogingen in 5 minuten', wrong: /klopt niet/, saved: /zijn opgeslagen/, short: /langste blokkering/, full: 'Volledig adres' }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'server-settings');
        await protection.click();
        assert.deepEqual([await field('AUTH_LOGIN_MAX_ATTEMPTS').isVisible(), await field('LOG_IP_MODE').isVisible()], [true, false]);
        assert.equal(await field('AUTH_LOGIN_MAX_LOCKOUT_SECONDS').isDisabled(), true);
        await field('AUTH_LOGIN_RATE_LIMIT_ENABLED').uncheck();
        assert.equal(await field('AUTH_LOGIN_MAX_ATTEMPTS').isDisabled(), true);
        await field('AUTH_LOGIN_RATE_LIMIT_ENABLED').check();
        await field('AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED').check();
        assert.equal(await field('AUTH_LOGIN_MAX_LOCKOUT_SECONDS').isDisabled(), false);
        for (const [theme, width] of [['light', 1440], ['dark', 1440], ['light', 320], ['dark', 390]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const area = await dialog.boundingBox();
            assert.ok(area.x >= 0 && area.x + area.width <= width, JSON.stringify(area));
            assert.equal(await form.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `server settings at ${width}`);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
            if (process.env.PP_SERVER_SHOT) {
                await page.waitForTimeout(400);
                await page.screenshot({ path: `${process.env.PP_SERVER_SHOT}-${locale}-${theme}-${width}.png` });
            }
        }
        await field('AUTH_LOGIN_MAX_ATTEMPTS').fill('7');
        await field('AUTH_LOGIN_MAX_LOCKOUT_SECONDS').fill('1');
        await form.locator('[type=submit]').click();
        await confirm(page, password);
        await page.locator('#serverSettingsError').filter({ hasText: words.short }).waitFor();
        await field('AUTH_LOGIN_DYNAMIC_LOCKOUT_ENABLED').uncheck();
        await field('AUTH_LOGIN_MAX_LOCKOUT_SECONDS').evaluate(input => { input.value = '15'; });
        // A wrong password keeps the window open, and Cancel returns to the form as it was.
        const asked = page.locator('#confirmPassword');
        await form.locator('[type=submit]').click();
        await confirm(page, 'not the password');
        await page.locator('#confirmPasswordError').filter({ hasText: words.wrong }).waitFor();
        assert.equal(await page.evaluate(() => document.activeElement.name), 'password');
        for (const [theme, width] of [['light', 320], ['dark', 390], ['light', 1440], ['dark', 1440]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const area = await asked.boundingBox();
            assert.ok(area.x >= 0 && area.x + area.width <= width, JSON.stringify(area));
            assert.equal(await asked.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `password window at ${width}`);
            if (process.env.PP_SERVER_SHOT) await page.waitForTimeout(400), await page.screenshot({ path: `${process.env.PP_SERVER_SHOT}-password-${locale}-${theme}-${width}.png` });
        }
        await page.locator('#confirmPasswordCancel').click();
        await asked.waitFor({ state: 'hidden' });
        // The form listens again after the close event, which follows a moment later.
        await page.evaluate(() => new Promise(done => requestAnimationFrame(() => setTimeout(done))));
        assert.deepEqual([await dialog.isVisible(), await field('AUTH_LOGIN_MAX_ATTEMPTS').inputValue()], [true, '7']);
        await field('AUTH_LOGIN_MAX_ATTEMPTS').press('Enter');
        await asked.waitFor();
        await page.keyboard.press('Escape');
        await asked.waitFor({ state: 'hidden' });
        assert.equal(await dialog.isVisible(), true);
        await field('AUTH_LOGIN_MAX_ATTEMPTS').focus();
        await form.locator('[type=submit]').click();
        await confirm(page, password);
        await card.locator('[data-server-settings-message]').filter({ hasText: words.saved }).waitFor();
        assert.equal(await card.locator('dd').first().textContent(), words.attempts);
        // The other card opens the privacy part of the same settings.
        await group(page, 'messages');
        await privacy.locator('[data-server-settings]').click();
        assert.deepEqual([await field('AUTH_LOGIN_MAX_ATTEMPTS').isVisible(), await field('LOG_IP_MODE').isVisible()], [false, true]);
        for (const width of [320, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            assert.equal(await form.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `privacy settings at ${width}`);
        }
        await field('LOG_IP_MODE').selectOption('full');
        await field('LOG_RETENTION_DAYS').fill('60');
        await form.locator('[type=submit]').click();
        await confirm(page, password);
        await privacy.locator('[data-server-settings-message]').filter({ hasText: words.saved }).waitFor();
        assert.deepEqual([await privacy.locator('dd strong').nth(1).textContent(), await privacy.locator('dd').nth(3).textContent()], ['60', words.full]);
        if (process.env.PP_SERVER_SHOT) await card.screenshot({ path: `${process.env.PP_SERVER_SHOT}-card-${locale}.png` });
        // Back to the starting values; an untouched form then closes without a question.
        await privacy.locator('[data-server-settings]').click();
        assert.equal(await field('LOG_RETENTION_DAYS').inputValue(), '60');
        await field('LOG_RETENTION_DAYS').fill('30');
        await field('LOG_IP_MODE').selectOption('masked');
        await form.locator('[type=submit]').click();
        await confirm(page, password);
        await privacy.locator('dd strong').nth(1).filter({ hasText: '30' }).waitFor();
        // The message comes from the script of the new page, so from here on the buttons work.
        await privacy.locator('[data-server-settings-message]').filter({ hasText: words.saved }).waitFor();
        await group(page, 'users');
        await protection.click();
        await field('AUTH_LOGIN_MAX_ATTEMPTS').fill('5');
        await form.locator('[type=submit]').click();
        await confirm(page, password);
        await card.locator('dd').first().filter({ hasText: words.attempts.replace('7', '5') }).waitFor();
        await card.locator('[data-server-settings-message]').filter({ hasText: words.saved }).waitFor();
        await protection.click();
        await page.keyboard.press('Escape');
        await dialog.waitFor({ state: 'hidden' });
    }
}

// One group at a time: the menu, links to a card, Back, another language, the search and every width.
async function checkSettingsGroups(page, base) {
    const names = ['start', 'account', 'users', 'console', 'availability', 'messages', 'maintenance'];
    const visible = () => page.locator('.settings-group:visible').evaluateAll(groups => groups.map(item => item.dataset.group));
    const current = () => page.locator('.settings-menu [aria-current]').evaluateAll(links => links.map(link => link.hash));
    for (const [locale, words] of [['en', { users: 'Users and sign-in', radius: 'RADIUS', other: 'nl' }], ['nl', { users: 'Gebruikers en inloggen', radius: 'RADIUS', other: 'en' }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(base + '/settings?lang=' + locale);
        assert.deepEqual([await visible(), await current()], [['start'], ['#start']]);
        // The number in the menu, the text and the list agree.
        const open = await page.locator('.steps-list [data-done=false]').count(), all = await page.locator('.steps-list li').count();
        assert.equal(all, 7);
        assert.equal(await page.locator('#stepsOpen').textContent(), String(open));
        assert.match(await page.locator('#stepsProgress').textContent(), new RegExp(`^${all - open} (of|van) ${all} `));
        await page.locator('.settings-menu a[href="#users"]').focus();
        await page.keyboard.press('Enter');
        await page.locator('#users-group-title').filter({ hasText: words.users }).waitFor();
        assert.deepEqual([await visible(), await current()], [['users'], ['#users']]);
        await page.reload();
        assert.deepEqual(await visible(), ['users']);
        await page.goBack();
        await page.waitForFunction(() => document.querySelector('.settings-group:not([hidden])').dataset.group === 'start');
        // A step leads to its card, and the keyboard continues there.
        await page.locator('[data-step=admins] a').click();
        await page.waitForFunction(() => document.activeElement.id === 'accounts-title');
        assert.deepEqual(await visible(), ['users']);
        // Search leads to a card in another group, and another language stays there.
        await page.keyboard.press('Control+k');
        await page.locator('#commandInput').fill('prometheus');
        await page.keyboard.press('Enter');
        await page.waitForFunction(() => location.hash === '#metrics' && document.querySelector('.settings-group:not([hidden])').dataset.group === 'messages');
        assert.deepEqual(await visible(), ['messages']);
        assert.equal(await page.locator('#metrics').evaluate(card => card.getBoundingClientRect().top < innerHeight), true);
        await page.locator(`.locale-switch a[lang=${words.other}]`).click();
        await page.waitForFunction(value => document.documentElement.lang === value && location.hash === '#metrics', words.other);
        await page.locator('.settings-group:visible').waitFor();
        assert.deepEqual(await visible(), ['messages']);
        await page.goto(base + '/settings?lang=' + locale);
        for (const theme of ['light', 'dark']) for (const width of [320, 768, 1000, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            for (const name of names) {
                await group(page, name);
                await page.waitForFunction(value => document.querySelector('.settings-group:not([hidden])').dataset.group === value, name);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${name} at ${width}`);
                const box = await page.locator('.settings-menu [aria-current]').evaluate(link => {
                    const [own, menu] = [link.getBoundingClientRect(), link.parentElement.getBoundingClientRect()];
                    return own.left >= menu.left - 1 && own.right <= menu.right + 1;
                });
                assert.ok(box, `the menu shows ${name} at ${width}`);
                if (process.env.PP_GROUP_SHOTS) await page.screenshot({ path: `${process.env.PP_GROUP_SHOTS}/${name}-${locale}-${theme}-${width}.png`, fullPage: true });
            }
        }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(base + '/?lang=en');
}

// The update server: the choices, a refusal, a saved change and the layout of the dialog.
async function checkUpdateServer(page, base) {
    const dialog = page.locator('#updateSourceDialog'), form = page.locator('#updateSourceForm');
    const address = form.locator('[name=source]');
    for (const [locale, words] of [['en', { off: /check is off/, wrong: /incorrect/ }], ['nl', { off: /staat uit/, wrong: /klopt niet/ }]]) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await openGroup(page, base, locale, 'updates');
        await page.locator('#updateSourceButton').click();
        assert.equal(await form.locator('[value=official]').isChecked(), true);
        assert.equal(await address.isVisible(), false);
        await form.locator('[value=other]').check();
        assert.equal(await address.isVisible(), true);
        for (const [theme, width] of [['light', 1440], ['dark', 1440], ['light', 320], ['dark', 390]]) {
            await page.setViewportSize({ width, height: 900 });
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
            const area = await dialog.boundingBox();
            assert.ok(area.x >= 0 && area.x + area.width <= width, JSON.stringify(area));
            assert.equal(await form.locator('.workspace-dialog-body').evaluate(node => node.scrollWidth <= node.clientWidth), true, `update server at ${width}`);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
            if (process.env.PP_UPDATE_SHOT) await page.waitForTimeout(400), await page.screenshot({ path: `${process.env.PP_UPDATE_SHOT}-source-${locale}-${theme}-${width}.png` });
        }
        // Without the daily check nothing is contacted, so this really saves.
        await form.locator('[name=enabled]').uncheck();
        await form.locator('[value=official]').check();
        await form.locator('[type=submit]').click();
        await confirm(page, 'not the password');
        await page.locator('#confirmPasswordError').filter({ hasText: words.wrong }).waitFor();
        await confirm(page, password);
        await dialog.waitFor({ state: 'hidden' });
        await page.locator('#updateMessage').filter({ hasText: words.off }).waitFor();
    }
    let sent;
    const answer = { enabled: true, current: '1.4.2', host: 'git.example.com', source: 'https://git.example.com/api/v1/repos/team/proxypermit/releases/latest',
        official: false, latest: '1.4.2', newer: false, signed: true, checked: 1, error: null };
    await page.route('**/api/updates/source', route => { sent = route.request().postDataJSON(); return route.fulfill({ json: answer }); });
    await page.locator('#updateSourceButton').click();
    await form.locator('[name=enabled]').check();
    await form.locator('[value=other]').check();
    await address.fill('git.example.com/team/proxypermit');
    await page.keyboard.press('Enter');
    await confirm(page, password);
    await dialog.waitFor({ state: 'hidden' });
    assert.deepEqual([sent.enabled, sent.source], [true, 'git.example.com/team/proxypermit']);
    assert.equal(await page.locator('#updateSource').textContent(), 'git.example.com');
    await page.locator('#updateSourceButton').click();
    assert.equal(await address.inputValue(), answer.source);
    await page.keyboard.press('Escape');
    await page.unroute('**/api/updates/source');
}

async function checkConsoleUpdate(page, base) {
    const release = { enabled: true, current: '1.4.2', host: 'releases.example.test', invalidSource: false, latest: '9.9.9',
        newer: true, signed: true, url: null, checked: 1765600000, error: null };
    let obstacle = null; let job = null; let current = '1.4.2'; let failures = 0; const posted = [];
    await page.route('**/api/updates', route => route.fulfill({ json: release }));
    await page.route('**/api/updates/job', route => {
        if (route.request().method() === 'POST') {
            const body = route.request().postDataJSON(); posted.push(body);
            if (body.action === 'install' && body.password !== 'right') return route.fulfill({ status: 401, json: { error: 'Password or authenticator code is incorrect.' } });
            const id = String(posted.length).repeat(32);
            job = { id, action: body.action, version: body.version, phase: 'running', created: 1 };
            const done = body.action === 'prepare'
                ? { phase: 'prepared', current: '1.4.2', signer: 'SHA256:browserfixture', expires: Date.now() / 1000 + 600, steps: ['Back up <b>configuration</b>'], notes: [] }
                : { phase: 'complete', previous: '1.4.2' };
            if (body.action === 'install') failures = 1;
            setTimeout(() => { job = { ...job, ...done }; if (body.action === 'install') current = '9.9.9'; }, 500);
            return route.fulfill({ status: 202, json: { id, queued: true } });
        }
        if (failures > 0 && job.phase === 'complete') { failures -= 1; return route.abort(); }
        return route.fulfill({ json: { obstacle, current, job } });
    });
    const message = page.locator('#updateInstallMessage');
    const shows = text => page.waitForFunction(value => document.getElementById('updateInstallMessage').textContent.includes(value), text);
    release.signed = false;
    await openGroup(page, base, 'en', 'updates');
    await shows('has not been signed');
    assert.equal(await page.locator('#updateVerify').isVisible(), false);
    release.signed = true; obstacle = 'protected-cluster';
    await page.reload();
    await shows('protected cluster');
    assert.equal(await page.locator('#updateVerify').isVisible(), false);
    obstacle = null;
    await page.reload();
    await page.getByRole('button', { name: 'Download and verify' }).click();
    await shows('Version 9.9.9 is verified');
    await page.getByRole('button', { name: 'Review and install' }).click();
    assert.equal(await page.locator('#updateDialogSummary').textContent(), 'Version 9.9.9 will replace version 1.4.2 on this node.');
    assert.equal(await page.locator('#updateSigner').textContent(), 'SHA256:browserfixture');
    assert.equal(await page.locator('#updateSteps li').first().textContent(), 'Back up <b>configuration</b>');
    for (const width of [390, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        const box = await page.locator('#updateDialog').boundingBox();
        assert.ok(box.x >= 0 && box.x + box.width <= width, JSON.stringify(box));
        if (process.env.PP_UPDATE_SHOT) await page.screenshot({ path: `${process.env.PP_UPDATE_SHOT}-${width}.png` });
    }
    await page.locator('#updateForm [name=password]').fill('wrong');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.getElementById('updateError').textContent);
    await page.locator('#updateForm [name=password]').fill('right');
    await page.keyboard.press('Enter');
    await shows('is being installed');
    if (process.env.PP_UPDATE_SHOT) await page.locator('#updates').screenshot({ path: `${process.env.PP_UPDATE_SHOT}-card.png` });
    await shows('The console is restarting');
    await shows('Version 9.9.9 is installed');
    assert.equal(await page.locator('#updateReload').isVisible(), true);
    assert.deepEqual(posted.map(body => body.action), ['prepare', 'install', 'install']);
    assert.equal(await message.isVisible(), true);
    await page.unroute('**/api/updates/job');
    await page.unroute('**/api/updates');
    await page.goto(base + '/?lang=en');
}

async function checkStaleRuleActions(page, base) {
    for (const language of ['en', 'nl']) {
        await page.goto(base + '/?lang=' + language);
        await page.locator('.entry-item').first().waitFor();
        const initial = (await (await page.request.get(base + '/api/entries')).json()).entries[0];
        const replace = async content => {
            const revision = (await (await page.request.get(base + '/api/entries')).json()).revision;
            const response = await page.request.put(base + '/api/entries/0', {
                data: { content, is_comment: true, auto_restart: false, revision }
            });
            assert.equal(response.status(), 200);
        };
        const message = language === 'en' ? 'The rules changed. Refresh the list before making changes.'
            : 'De regels zijn gewijzigd. Ververs de lijst voordat je wijzigingen aanbrengt.';
        try {
            await page.locator('button[onclick="editEntry(0)"]').click();
            await page.locator('#editDescription').fill('My unsaved edit');
            await replace('Another administrator changed this rule');
            // A background refresh must not update the revision of an already-open editor.
            await page.evaluate(() => loadEntries());
            const conflict = page.waitForResponse(response => response.request().method() === 'PUT' && response.url().endsWith('/api/entries/0'));
            await page.locator('#saveEditButton').click();
            assert.equal((await conflict).status(), 409);
            await page.getByText(message, { exact: true }).first().waitFor();
            assert.equal(await page.locator('#editDescription').inputValue(), 'My unsaved edit');
            await page.evaluate(() => closeEditModal(true));
            await page.evaluate(() => loadEntries());
            await page.locator('button[onclick="deleteEntry(0)"]').click();
            await page.locator('#confirmModal.show').waitFor();
            await replace('Keep this newer version');
            await page.evaluate(() => loadEntries());
            const deletion = page.waitForResponse(response => response.request().method() === 'DELETE' && response.url().includes('/api/entries/0?'));
            await page.locator('#confirmOk').click();
            assert.equal((await deletion).status(), 409);
            const current = (await (await page.request.get(base + '/api/entries')).json()).entries[0];
            assert.equal(current.content, 'Keep this newer version');
        } finally {
            await replace(initial.content);
        }
    }
    await page.goto(base + '/?lang=en');
}

async function main() {
    const state = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-playwright-'));
    let processHandle, browser;
    try {
        const port = await fixturePort();
        const base = `http://127.0.0.1:${port}`;
        const file = name => path.join(state, name);
        const accounts = file('accounts.json');
        const filter = file('filter.txt');
        const config = file('tinyproxy.conf');
        const hash = execFileSync(python, ['-c', 'import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.read()))'],
                                  { input: password, encoding: 'utf8' }).trim();
        writeFileSync(accounts, JSON.stringify({ admin: { password_hash: hash, revision: 'browser-v1' } }));
        writeFileSync(filter, '# browser fixture\n');
        writeFileSync(config, `Port 3128\nAllow 127.0.0.1\nFilter "${filter.replaceAll('\\', '/')}"\nFilterType ere\n`);
        processHandle = spawn(python, ['-m', 'flask', '--app', 'wsgi:app', 'run', '--port', String(port)], {
            cwd: root, stdio: 'ignore', env: {
                ...process.env, FLASK_SECRET_KEY: 'playwright-isolated-fixture', ENABLE_AUTH: 'true', PROXYPERMIT_MANAGED_LOGGING: 'true',
                UPDATE_CHECK: 'false', UPDATE_CHECK_CACHE: file('update-check.json'),
                AUTH_ACCOUNTS_FILE: accounts, ENABLE_RADIUS: 'false', SESSION_COOKIE_SECURE: 'false',
                MANAGER_SCHEME: 'http', DEPLOYMENT_MODE: 'standalone', DEMO_MODE: 'true',
                WHITELIST_PATH: filter, TINYPROXY_CONFIG_PATH: config, SESSION_STATE_FILE: file('session.json'),
                NONCE_STORE_FILE: file('nonces.json'), AUDIT_LOG_PATH: file('audit.log'),
                PROXYPERMIT_ACCESS_SAFETY_FILE: file('access-safety.json'), WHITELIST_ENTRY_LOG_PATH: file('entries.json')
            }
        });
        for (let attempt = 0; ; attempt++) {
            try { if ((await fetch(base)).ok) break; } catch { /* Wait for the fixture. */ }
            if (attempt === 299) throw new Error('Fixture did not start');
            await wait(100);
        }
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
        const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
        if (process.env.PP_DOC_SCREENSHOTS) await showRelease(page);
        await checkConnectivity(page, base, false);
        async function checkBrand() {
            const mark = page.locator('.shell-brand img');
            assert.equal(await mark.evaluate(async image => {
                await image.decode();
                return image.naturalWidth > 0 && image.clientWidth === image.clientHeight &&
                    image.src === document.querySelector('link[rel="icon"]').href;
            }), true);
            assert.match((await page.request.get(await page.locator('link[rel="icon"]').evaluate(link => link.href)))
                .headers()['content-type'], /image\/svg\+xml/);
        }
        const openSettings = async name => {
            await page.getByRole('link', { name: 'Settings', exact: true }).click();
            await page.locator('.settings-menu').getByRole('link', { name }).click();
            await page.getByRole('heading', { name, level: 2 }).first().waitFor();
        };
        await page.goto(base + '/?lang=en');
        for (const route of ['/', '/lists', '/proxy', '/settings']) {
            const response = await page.request.get(base + route);
            const html = await response.text();
            assert.match(html, /id="loginForm"/);
            assert.doesNotMatch(html, /id="(?:shellNavigation|appConfig|workspace)"/);
            assert.equal(response.headers()['cache-control'], 'no-store');
        }
        const apiMissing = await page.request.get(base + '/api/missing');
        assert.equal(apiMissing.status(), 404);
        assert.equal(apiMissing.headers()['cache-control'], 'no-store');
        assert.deepEqual(await apiMissing.json(), { success: false, error: 'Endpoint not found.' });
        const missing = await page.goto(base + '/missing?lang=en');
        assert.equal(missing.status(), 404);
        assert.equal(missing.headers()['cache-control'], 'no-store');
        await page.getByRole('heading', { name: 'Page not found', exact: true }).waitFor();
        assert.equal(await page.locator('#loginForm, #shellNavigation, #workspace').count(), 0);
        await page.getByRole('link', { name: 'Nederlands' }).click();
        await page.getByRole('heading', { name: 'Pagina niet gevonden', exact: true }).waitFor();
        assert.equal(await page.getByRole('link', { name: 'Inloggen', exact: true }).getAttribute('href'), '/?lang=nl');
        await page.goto(base + '/?lang=en');
        await page.setViewportSize({ width: 320, height: 460 });
        await page.emulateMedia({ colorScheme: 'dark' });
        await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
        assert.equal(await page.locator('.signin-card').evaluate(card => getComputedStyle(card).backgroundColor), 'rgb(25, 36, 44)');
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        const signInTheme = page.getByRole('button', { name: 'Dark mode' });
        assert.equal(await signInTheme.getAttribute('aria-pressed'), 'true');
        assert.equal(await signInTheme.locator('.theme-sun').isVisible(), true);
        await page.locator('#loginUsername').fill('admin');
        await signInTheme.press('Space');
        assert.equal(await signInTheme.getAttribute('aria-pressed'), 'false');
        assert.equal(await signInTheme.locator('.theme-moon').isVisible(), true);
        assert.equal(await page.locator('html').getAttribute('data-theme'), 'light');
        assert.equal(await page.locator('#loginUsername').inputValue(), 'admin');
        await page.locator('#loginPassword').fill('unsent browser password');
        const reveal = page.getByRole('button', { name: 'Show password' });
        await reveal.press('Space');
        assert.equal(await page.locator('#loginPassword').getAttribute('type'), 'text');
        await page.getByRole('link', { name: 'Nederlands' }).click();
        await page.getByRole('heading', { name: 'Inloggen' }).waitFor();
        assert.equal(await page.locator('#loginUsername').inputValue(), 'admin');
        assert.equal(await page.locator('#loginPassword').inputValue(), 'unsent browser password');
        await page.getByRole('button', { name: 'Wachtwoord tonen' }).click();
        assert.equal(await page.locator('#loginPassword').getAttribute('type'), 'password');
        const dutchTheme = page.getByRole('button', { name: 'Donkere modus' });
        assert.equal(await dutchTheme.getAttribute('aria-pressed'), 'false');
        await dutchTheme.click();
        assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
        await page.evaluate(() => localStorage.removeItem('proxypermit-theme'));
        await page.getByRole('link', { name: 'English' }).click();
        await page.getByRole('heading', { name: 'Sign in' }).waitFor();
        assert.equal(await page.locator('#loginPassword').inputValue(), 'unsent browser password');
        await page.locator('#loginPassword').clear();
        const feedback = page.locator('#loginFeedback');
        await page.locator('#loginButton').click();
        await page.keyboard.press('Enter');
        await page.keyboard.press('Enter');
        assert.equal(await feedback.textContent(), 'Enter a username and password');
        await page.locator('#loginUsername').fill('admin');
        await page.mouse.click(4, 4);
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#loginUsername').inputValue(), 'admin');
        assert.equal(await feedback.textContent(), '');
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.emulateMedia({ colorScheme: 'light' });
        let loginRequests = 0;
        page.on('request', request => {
            if (request.url().endsWith('/api/auth/login')) loginRequests++;
        });
        let releaseLogin;
        const holdLogin = new Promise(resolve => { releaseLogin = resolve; });
        await page.route('**/api/auth/login', async route => {
            await holdLogin;
            await route.continue();
        }, { times: 1 });
        await page.locator('#loginPassword').fill(password);
        await page.keyboard.press('Enter');
        const dutch = page.getByRole('link', { name: 'Nederlands' });
        try {
            assert.equal(await dutch.getAttribute('aria-disabled'), 'true');
            await dutch.press('Enter');
            assert.equal(await page.locator('html').getAttribute('lang'), 'en');
            assert.equal(await page.locator('#loginButton').isDisabled(), true);
        } finally {
            releaseLogin();
        }
        await page.locator('#workspace').waitFor();
        assert.equal(loginRequests, 1);
        assert.equal((await page.goto(base + '/missing?lang=en')).status(), 404);
        await page.getByRole('heading', { name: 'Page not found', exact: true }).waitFor();
        const home = page.getByRole('link', { name: 'Back to overview' });
        for (const mode of ['light', 'dark']) {
            await page.evaluate(value => { document.documentElement.dataset.theme = value; }, mode);
            const contrast = await home.evaluate(async link => {
                await Promise.all(link.getAnimations().map(animation => animation.finished));
                const style = getComputedStyle(link);
                const luminance = color => color.match(/[0-9.]+/g).slice(0, 3).map(Number)
                    .map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); })
                    .reduce((sum, v, index) => sum + v * [0.2126, 0.7152, 0.0722][index], 0);
                const a = luminance(style.color), b = luminance(style.backgroundColor);
                return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
            });
            assert.ok(contrast >= 4.5, `${mode} 404 home link contrast: ${contrast}`);
        }
        await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; });
        await home.click();
        await page.locator('#workspace').waitFor();
        // PP_BROWSER_PART runs a part, so that several can run at the same time:
        // accessibility, spoken, console, workspace, or workspace-1, workspace-2 and workspace-3 for a third of the workspace each.
        const part = process.env.PP_BROWSER_PART || 'all';
        const thirds = [
            [checkWorkspaceTools, checkConsoleUpdate, checkUpdateServer, checkServerSettings, checkSettingsGroups],
            [checkRuleSelection, checkAddress, checkOutsideClick, checkFilterHistory, checkRegexRule, checkTemporaryRule, checkRuleHours, checkBlocked, checkUnused, checkBackupSchedule],
            [checkLogFile, checkSignIns, checkNotifications, checkMonitoring, checkAuditForward, checkHttpRedirect, checkDeviceSetup, checkScriptAccess, checkNodeBackup, checkHouseStyle],
        ];
        if (part === 'accessibility' || part === 'all') await checkAccessibility(page, base);
        if (part === 'spoken' || part === 'all') await checkSpoken(page, base);
        if (part === 'accessibility' || part === 'spoken') {
            console.log(`Playwright ${part} checks passed.`);
            return;
        }
        if (part !== 'console') {
            for (const check of part.startsWith('workspace-') ? thirds[Number(part.slice(10)) - 1] : thirds.flat()) await check(page, base, filter);
        }
        if (part.startsWith('workspace')) {
            console.log('Playwright workspace tools passed.');
            return;
        }
        await checkConnectivity(page, base, true);
        await checkBackupAndStatus(page, base);
        await checkModeAndCapture(page, base, filter);
        await checkRecording(page, base);
        await checkOverview(page, base);
        await checkStaleRuleActions(page, base);
        await checkBrand();
        const remove = page.locator('.entry-item .button-danger').first();
        for (const mode of ['light','dark']) {
            await page.evaluate(value=>{document.documentElement.dataset.theme=value},mode);
            await remove.hover();
            const contrast=await remove.evaluate(button=>{
                const style=getComputedStyle(button);
                const luminance=color=>{
                    const values=color.match(/[0-9.]+/g).slice(0,3).map(Number).map(v=>{
                        v/=255;return v<=0.04045?v/12.92:Math.pow((v+0.055)/1.055,2.4);
                    });
                    return values[0]*0.2126+values[1]*0.7152+values[2]*0.0722;
                };
                const a=luminance(style.color),b=luminance(style.backgroundColor);
                return (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
            });
            assert.ok(contrast>=4.5, `${mode} remove hover contrast: ${contrast}`);
        }
        await page.evaluate(()=>{document.documentElement.dataset.theme='light'});
        await page.mouse.move(0,0);
        assert.equal(await page.locator('.sidebar').evaluate(sidebar => {
            const locale = sidebar.querySelector('.locale-switch').getBoundingClientRect();
            const toggle = sidebar.querySelector('.theme-toggle').getBoundingClientRect();
            const footer = sidebar.querySelector('.sidebar-footer').getBoundingClientRect();
            return Math.abs(locale.left - footer.left) < 1 && locale.right < toggle.left &&
                Math.abs(locale.top + locale.height / 2 - toggle.top - toggle.height / 2) < 1;
        }), true);
        assert.equal(await page.locator('.header-logo').count(), 0);
        assert.equal(await page.locator('.shell-label').first().evaluate(label => getComputedStyle(label).fontSize), '12px');
        const rulesLink = page.getByRole('link', { name: 'Filter rules' });
        await rulesLink.click();
        await page.locator('.shell-nav a[aria-current=location]').waitFor();
        assert.equal(await rulesLink.getAttribute('aria-current'), 'location');
        assert.equal(new URL(page.url()).hash, '#filter-rules');
        // The page scrolls smoothly to the rules; a click during that movement can miss the button on a busy computer.
        await page.waitForFunction(() => new Promise(done => { const before = scrollY; setTimeout(() => done(scrollY === before), 200); }));
        await page.getByRole('button', { name: 'New rule' }).click();
        await page.locator('#ruleDialog[open]').waitFor();
        const bounds = await page.locator('#ruleDialog').boundingBox();
        assert.ok(Math.abs(bounds.x + bounds.width / 2 - 720) < 4, JSON.stringify(bounds));
        assert.ok(Math.abs(bounds.y + bounds.height / 2 - 450) < 4, JSON.stringify(bounds));
        await page.keyboard.press('Escape');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'openRuleDialog');
        await page.getByRole('button', { name: 'New rule' }).click();
        await page.locator('#domainInput').fill('not a domain');
        await page.locator('#regexPreview[data-state=error]').waitFor();
        assert.equal(await page.locator('#submitButton').isDisabled(), true);
        await page.locator('#domainInput').fill('example.com');
        await page.locator('#regexPreview[data-state=valid]').waitFor();
        page.once('dialog', prompt => prompt.dismiss());
        await page.mouse.click(5, 5);
        assert.equal(await page.locator('#domainInput').inputValue(), 'example.com');
        assert.equal(await page.locator('#ruleDialog').isVisible(), true);
        await page.locator('#autoRestart').uncheck();
        await page.locator('#submitButton').click();
        await page.locator('#ruleDialog').waitFor({ state: 'hidden' });
        assert.match(readFileSync(filter, 'utf8'), /example/);
        const rulesStat = page.locator('.stat-card').filter({ has: page.locator('#totalEntries') });
        await rulesStat.getByText('Filter rule', { exact: true }).waitFor();
        assert.equal(await page.locator('#totalEntries').textContent(), '1');
        assert.equal(await page.locator('#regexEntries').textContent(), '0', 'A plain domain does not count as regex');
        assert.equal(await page.locator('#commentEntries + .label').textContent(), 'Comment');
        const savedFilter = readFileSync(filter, 'utf8');
        const refresh = async () => {
            await page.locator('#refreshStatusButton:not([aria-busy])').click();
            assert.equal(await page.locator('#refreshStatusButton').getAttribute('aria-busy'), 'true');
            assert.equal(await page.locator('#statusChecked').textContent(), 'Refreshing status…');
            await page.locator('#refreshStatusButton:not([aria-busy])').waitFor();
        };
        await refresh();
        assert.match(await page.locator('#statusChecked').textContent(), /^Updated at \d\d:\d\d:\d\d$/);
        await page.route('**/api/status', route => route.abort());
        await refresh();
        assert.equal(await page.locator('#statusChecked').textContent(), 'Status could not be refreshed');
        await page.unroute('**/api/status');
        writeFileSync(filter, savedFilter + '\n# external comment\n');
        await refresh();
        await page.locator('.stat-card').getByText('Comments', { exact: true }).waitFor();
        assert.equal(await page.locator('#totalEntries').textContent(), '1');
        writeFileSync(filter, savedFilter);
        await refresh();
        await page.locator('.stat-card').getByText('Comment', { exact: true }).waitFor();
        await page.getByRole('button', { name: 'Collapse navigation' }).click();
        assert.equal(await page.locator('.sidebar').evaluate(sidebar => {
            const rail = sidebar.getBoundingClientRect();
            const theme = sidebar.querySelector('.theme-toggle').getBoundingClientRect();
            return Math.abs(theme.x + theme.width / 2 - rail.x - rail.width / 2) < 1 &&
                [...sidebar.querySelectorAll('.shell-brand, .shell-toggle, .shell-nav a')].every(control => {
                const box = control.getBoundingClientRect();
                return box.width === 40 && box.height === 40 && Math.abs(box.left + box.width / 2 - rail.left - rail.width / 2) < 1;
            });
        }), true);
        await openSettings('High availability');
        await page.route('**/api/settings/ha/network', route => route.fulfill({json:{networks:[
            {interface:'ens18',address:'192.0.2.11',prefix:24,network:'192.0.2.0/24',dynamic:false,suggestedVip:'192.0.2.10/24'},
            {interface:'ens19',address:'198.51.100.11',prefix:24,network:'198.51.100.0/24',dynamic:false,suggestedVip:'198.51.100.10/24'},
            {interface:'enp0s3',address:'10.0.2.15',prefix:24,network:'10.0.2.0/24',dynamic:true,suggestedVip:'10.0.2.10/24'}
        ]}}));
        await page.getByText('Validate HA settings', { exact: true }).click();
        const haForm = page.locator('#haPreviewForm');
        await page.locator('#haDetectedNetwork option[value="0"]').waitFor({state:'attached'});
        await page.locator('#haDetectedNetwork').selectOption('0');
        assert.equal(await haForm.locator('[name=interface]').inputValue(), 'ens18');
        assert.equal(await haForm.locator('[name=nodeA]').inputValue(), '192.0.2.11');
        assert.equal(await haForm.locator('[name=clients]').inputValue(), '192.0.2.0/24');
        assert.equal(await haForm.locator('[name=vip]').inputValue(), '192.0.2.10/24');
        await haForm.locator('[name=clients]').fill('192.0.2.128/25');
        await page.locator('#haDetectedNetwork').selectOption('1');
        assert.equal(await haForm.locator('[name=clients]').inputValue(), '192.0.2.128/25');
        await page.locator('#haDetectedNetwork').selectOption('0');
        await page.locator('#haDetectedNetwork').selectOption('2');
        assert.equal(await haForm.locator('[name=vip]').inputValue(), '');
        assert.equal(await haForm.getByRole('button', {name:'Validate HA plan'}).isDisabled(), true);
        await page.locator('#haDetectedNetwork').selectOption('0');
        assert.equal(await haForm.getByRole('button', {name:'Validate HA plan'}).isDisabled(), false);
        assert.equal(await haForm.evaluate(form => {
            for (const [left,right] of [['node','interface'],['nodeA','nodeB'],['vip','clients']]) {
                if (Math.abs(form.elements[left].getBoundingClientRect().top-form.elements[right].getBoundingClientRect().top)>1) return false;
            }
            return true;
        }), true);
        await haForm.getByLabel('Node', { exact: true }).selectOption('b');
        await haForm.getByLabel('Network interface').fill('ens18');
        await haForm.getByLabel('IPv4 address of node A').fill('192.0.2.11');
        await haForm.getByLabel('IPv4 address of node B').fill('192.0.2.12');
        await haForm.getByLabel('Virtual IPv4 address with prefix').fill('192.0.2.10/24');
        await haForm.getByLabel('Allowed client network with prefix').fill('192.0.2.0/24');
        await haForm.getByRole('button', { name: 'Validate HA plan' }).click();
        const haResult = page.locator('#haPreviewResult');
        await haResult.waitFor();
        assert.match(await haResult.textContent(), /--plan --mode ha --ha-node b/);
        await page.getByText('UFW rules for this node', { exact: true }).click();
        const firewall = await page.locator('#haFirewallRules').textContent();
        assert.match(firewall, /allow in on ens18 from 192\.0\.2\.11 to 192\.0\.2\.12 proto vrrp comment 'ProxyPermit HA IN/);
        assert.match(firewall, /allow out on ens18 from 192\.0\.2\.12 to 192\.0\.2\.11 proto vrrp comment 'ProxyPermit HA OUT/);
        assert.equal(await page.locator('.shell-toggle').getAttribute('aria-expanded'), 'false');
        await group(page, 'account');
        const theme = page.getByRole('combobox', { name: 'Theme' });
        await page.emulateMedia({ colorScheme: 'dark' });
        await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
        assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
        await theme.selectOption('light');
        assert.equal(await page.locator('html').getAttribute('data-theme'), 'light');
        await theme.selectOption('dark');
        const shellTheme = page.getByRole('button', { name: 'Dark mode' });
        await shellTheme.click();
        assert.equal(await theme.inputValue(), 'light');
        await shellTheme.click();
        assert.equal(await theme.inputValue(), 'dark');
        // Update notice with a mocked release source; the fixture itself never contacts a source.
        let updateChecks = 0;
        await page.route('**/api/updates**', route => {
            if (route.request().method() === 'POST') updateChecks += 1;
            return route.fulfill({ json: { enabled: true, current: '1.4.2', host: 'releases.example.test', invalidSource: false,
                latest: '9.9.9', newer: true, url: 'https://releases.example.test/v9.9.9', checked: 1765600000, error: null } });
        });
        await page.reload();
        await page.locator('.shell-nav a[href="/settings"][data-update]').waitFor();
        await group(page, 'updates');
        assert.equal(await page.locator('#updateNotice').isHidden(), true, 'the footer stays hidden in a collapsed sidebar');
        assert.equal(await page.locator('.shell-nav a[data-update]').getAttribute('title'), 'Settings: Version 9.9.9 available');
        await page.locator('.shell-toggle').click();
        await page.locator('#updateNotice').waitFor();
        assert.equal(await page.locator('#updateNotice').textContent(), 'Version 9.9.9 available');
        assert.equal(await page.locator('#updateNotice').getAttribute('href'), '/settings#updates');
        await page.locator('#updateNotes:not([hidden])').waitFor();
        assert.equal(await page.locator('#updateNotes').getAttribute('href'), 'https://releases.example.test/v9.9.9');
        assert.match(await page.locator('#updateMessage').textContent(), /Version 9\.9\.9 is available/);
        assert.equal(await page.locator('#updateSource').textContent(), 'releases.example.test');
        await page.getByRole('button', { name: 'Check now' }).click();
        await page.waitForFunction(() => !document.getElementById('updateCheckButton').disabled);
        assert.equal(updateChecks, 1);
        await page.unroute('**/api/updates**');
        await page.reload();
        await page.waitForFunction(() => document.getElementById('updateCheckButton').disabled);
        assert.match(await page.locator('#updateMessage').textContent(), /check is off/);
        assert.equal(await page.locator('#updateNotice').isHidden(), true);
        assert.equal(await page.locator('.shell-nav a[data-update]').count(), 0);
        await page.locator('.shell-toggle').click();
        assert.equal(await page.locator('.shell-toggle').getAttribute('aria-expanded'), 'false');
        const settingsUrl = page.url();
        await page.getByRole('link', { name: 'Live logs' }).click();
        await page.locator('#loggingModal').waitFor();
        await page.keyboard.press('Escape');
        assert.equal(page.url(), settingsUrl);
        await page.getByRole('link', { name: 'Proxy configuration' }).click();
        await checkBrand();
        assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
        assert.equal(await page.locator('.change-bar').evaluate(bar => getComputedStyle(bar).backgroundColor), 'rgb(25, 36, 44)');
        const logsLink = page.getByRole('link', { name: 'Live logs' });
        async function checkDialogLayout(dialog) {
            const layout = await dialog.evaluate(element => {
                const header = element.querySelector('header').getBoundingClientRect();
                const close = element.querySelector('.modal-close-btn:not(.log-window-tool)').getBoundingClientRect();
                const overflow = [...element.querySelectorAll('.workspace-panel, .workspace-dialog-body, .log-container')]
                    .filter(part => part.scrollWidth > part.clientWidth + 1)
                    .map(part => part.className);
                return { overflow, inset: header.right - close.right, closeWidth: close.width, closeHeight: close.height };
            });
            assert.deepEqual(layout.overflow, []);
            assert.ok(layout.inset >= 10 && layout.closeWidth >= 36 && layout.closeHeight >= 36, JSON.stringify(layout));
        }
        const proxyUrl = page.url();
        await logsLink.click();
        await page.locator('#loggingModal .modal-header h3').waitFor();
        assert.equal(page.url(), proxyUrl);
        await checkDialogLayout(page.locator('#loggingModal'));
        const lowContrastTitles = await page.locator('.modal-header h3, .rule-dialog-header h2').evaluateAll(headings => {
            function luminance(color) {
                const channels = color.match(/[\d.]+/g).slice(0, 3).map(value => Number(value) / 255);
                return channels.reduce((sum, channel, index) => sum + [0.2126, 0.7152, 0.0722][index] *
                    (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4), 0);
            }
            return headings.filter(heading => {
                const text = luminance(getComputedStyle(heading).color);
                const panel = heading.closest('.modal-content, .rule-dialog');
                const surface = luminance(getComputedStyle(panel).backgroundColor);
                return (Math.max(text, surface) + 0.05) / (Math.min(text, surface) + 0.05) < 4.5;
            }).map(heading => heading.textContent.trim());
        });
        assert.deepEqual(lowContrastTitles, []);
        await page.locator('#loggingModal .modal-close-btn:not(.log-window-tool)').click();
        await page.waitForFunction(() => window.location.hash === '');
        // The name in the sidebar keeps clear of the collapse button at every width.
        for (const width of [1440, 960, 900, 651]) {
            await page.setViewportSize({ width, height: 900 });
            const gap = await page.evaluate(() => {
                const text = document.createRange();
                text.selectNodeContents(document.querySelector('.shell-brand-text'));
                return document.querySelector('.shell-toggle').getBoundingClientRect().left - text.getBoundingClientRect().right;
            });
            assert.ok(gap >= 6, `sidebar name at ${width}: ${gap}`);
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        // Dock the log window below the page: the page stays usable and the panel follows navigation.
        const logWindow = page.locator('#loggingModal');
        const logState = () => logWindow.evaluate(dialog => ({ open: dialog.open, modal: dialog.matches(':modal'),
            docked: dialog.classList.contains('is-docked'), width: dialog.style.width }));
        await logsLink.click();
        await page.locator('#logDockToggle').click();
        assert.deepEqual(await logState(), { open: true, modal: false, docked: true, width: '' });
        assert.equal(await page.locator('#logDockToggle').getAttribute('aria-pressed'), 'true');
        assert.equal(await page.locator('#logWindowResize').isVisible(), false);
        let dockBox = await logWindow.boundingBox();
        assert.ok(Math.abs(dockBox.y + dockBox.height - 900) <= 1 && Math.abs(dockBox.height - 360) <= 2, JSON.stringify(dockBox));
        assert.equal(await page.evaluate(() => getComputedStyle(document.body).overflow), 'visible');
        await page.locator('.shell-nav a[href="/settings"]').click();
        await page.waitForURL(/\/settings/);
        await page.locator('#loggingModal.is-docked[open]').waitFor();
        await checkDockedNavigation(page);
        await page.locator('#logDockResizer').focus();
        await page.keyboard.press('ArrowUp');
        await page.keyboard.press('ArrowUp');
        assert.equal(await page.locator('#logDockResizer').getAttribute('aria-valuenow'), '50');
        dockBox = await logWindow.boundingBox();
        assert.ok(Math.abs(dockBox.height - 450) <= 2, JSON.stringify(dockBox));
        const resizer = await page.locator('#logDockResizer').boundingBox();
        await page.mouse.move(resizer.x + 300, resizer.y + 2);
        await page.mouse.down();
        await page.mouse.move(resizer.x + 300, 900 - 270, { steps: 3 });
        await page.mouse.up();
        assert.equal(await page.locator('#logDockResizer').getAttribute('aria-valuenow'), '30');
        assert.ok(await page.evaluate(() => {
            const main = document.querySelector('body > main, body > .container');
            return parseFloat(getComputedStyle(main).paddingBottom) >= 270;
        }));
        await page.locator('#logDockToggle').click();
        assert.deepEqual(await logState(), { open: true, modal: true, docked: false, width: '' });
        const floating = await logWindow.boundingBox();
        // A click maximizes the window and a second click restores the chosen size.
        const maximize = page.getByRole('button', { name: 'Maximize window' });
        await maximize.click();
        const largest = await logWindow.boundingBox();
        assert.ok(largest.width > floating.width && largest.height > floating.height
            && Math.abs(largest.width - (1440 - 24)) <= 1 && Math.abs(largest.height - (900 - 24)) <= 1, JSON.stringify(largest));
        assert.equal(await page.locator('#logWindowResize').getAttribute('aria-pressed'), 'true');
        await page.getByRole('button', { name: 'Restore window size' }).click();
        assert.deepEqual(await logWindow.boundingBox(), floating);
        await maximize.click();
        await page.keyboard.press('Home');
        assert.deepEqual(await logWindow.boundingBox(), floating);
        // Keyboard alternative to the resize corner: arrows resize, Shift takes larger steps, Home restores.
        await page.locator('#logWindowResize').focus();
        await page.keyboard.press('ArrowLeft');
        await page.keyboard.press('ArrowLeft');
        await page.keyboard.press('Shift+ArrowUp');
        let keyed = await logWindow.boundingBox();
        assert.ok(Math.abs(keyed.width - (floating.width - 48)) <= 1 && Math.abs(keyed.height - (floating.height - 96)) <= 1,
            JSON.stringify({ floating, keyed }));
        assert.ok(await page.evaluate(() => localStorage.getItem('proxypermit-log-window-size')));
        for (let step = 0; step < 80; step += 1) await page.keyboard.press('Shift+ArrowRight');
        keyed = await logWindow.boundingBox();
        assert.ok(keyed.x >= 0 && keyed.x + keyed.width <= 1440 && keyed.width <= 1440 - 24 + 1, JSON.stringify(keyed));
        await page.keyboard.press('Home');
        assert.deepEqual(await logState(), { open: true, modal: true, docked: false, width: '' });
        assert.equal(await page.evaluate(() => localStorage.getItem('proxypermit-log-window-size')), null);
        await page.mouse.move(floating.x + floating.width - 3, floating.y + floating.height - 3);
        await page.mouse.down();
        await page.mouse.move(floating.x + floating.width - 203, floating.y + floating.height - 103, { steps: 4 });
        await page.mouse.up();
        const resized = await logState();
        assert.ok(resized.width && parseFloat(resized.width) < floating.width, JSON.stringify(resized));
        await page.locator('#loggingModal .modal-close-btn:not(.log-window-tool)').click();
        await page.waitForFunction(() => !document.getElementById('loggingModal').open
            && localStorage.getItem('proxypermit-log-window-size'));
        await page.goto(proxyUrl);
        await logsLink.click();
        assert.deepEqual(await logState(), { ...resized, open: true, modal: true, docked: false });
        await page.locator('#logDockToggle').click();
        await page.setViewportSize({ width: 390, height: 700 });
        await page.waitForFunction(() => document.getElementById('loggingModal').matches(':modal'));
        assert.deepEqual(await logState(), { open: true, modal: true, docked: false, width: '' });
        assert.equal(await page.locator('#logDockToggle').isVisible(), false);
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.waitForFunction(() => document.getElementById('loggingModal').classList.contains('is-docked'));
        assert.deepEqual(await logState(), { open: true, modal: false, docked: true, width: '' });
        await page.locator('#logDockToggle').click();
        await page.locator('#loggingModal .modal-close-btn:not(.log-window-tool)').click();
        await page.evaluate(() => localStorage.removeItem('proxypermit-log-window-size'));
        await page.waitForFunction(() => window.location.hash === '');
        const logRequests = [];
        let logFailure = false;
        let logBusy = 0;
        let routineLogs = false;
        let longLogView = false;
        let deltaLogMode = '';
        let holdLogResponse;
        const logEndpoint = /\/api\/logs(?:\?|$)/;
        await page.route(logEndpoint, async route => {
            const url = new URL(route.request().url());
            logRequests.push(url);
            if (holdLogResponse) {
                const waitForRelease = holdLogResponse;
                holdLogResponse = null;
                await waitForRelease;
            }
            if (logBusy) {
                logBusy--;
                await route.fulfill({ status: 503, json: { success: false, busy: true, error: 'Other log searches are still running. Try again in a moment.' } });
                return;
            }
            if (logFailure) {
                await route.fulfill({ status: 503, json: { error: 'Fixture log failure' } });
                return;
            }
            if (deltaLogMode) {
                const after = url.searchParams.get('after');
                const older = { timestamp: '2026-11-27T13:52:00Z', service: 'manager', level: 'INFO', message: 'Older retained entry' };
                const latest = { timestamp: '2026-11-27T13:54:15Z', service: 'manager', level: 'WARNING', message: 'Newest entry' };
                const repeated = { timestamp: '2026-11-27T13:54:00Z', service: 'manager', level: 'WARNING', message: 'Client trust alert',
                    kind: 'client-certificate-trust', repetitions: after ? 4 : 2 };
                const recovery = deltaLogMode === 'broken' && !after;
                const otherNode = deltaLogMode === 'other-node';
                await route.fulfill({ json: {
                    logs: after ? [latest, repeated] : otherNode ? [{ ...latest, message: 'Another node’s logs' }]
                        : recovery ? [{ ...latest, message: 'Full fallback entry' }, older] : [repeated, older],
                    pagination: { anchor: after ? '2026-11-27T13:54:20Z' : '2026-11-27T13:54:10Z',
                        source: otherNode ? 'node-b-view' : 'node-a-view',
                        ...(after && { replaceSince: '2026-11-27T13:53:00Z' }) },
                    coverage: { incomplete: deltaLogMode === 'broken' && Boolean(after) }
                } });
                return;
            }
            if (longLogView) {
                await route.fulfill({ json: { logs: Array.from({ length: 70 }, (_, index) => ({
                    timestamp: '2026-11-27T13:54:00+00:00', service: 'manager', level: 'INFO', message: `Reading row ${index}`
                })) } });
                return;
            }
            if (routineLogs) {
                const timestamp = 'Nov 08 22:18:15';
                await route.fulfill({ json: { logs: [
                    { timestamp, service: 'tinyproxy', level: 'INFO', message: 'Reloading config file finished' },
                    { timestamp, service: 'tinyproxy', level: 'INFO', message: 'Initializing tinyproxy ...' },
                    { timestamp, service: 'tinyproxy', level: 'WARNING', message: 'FLAGS is unset' },
                    { timestamp, service: 'manager', level: 'WARNING', message: 'SSLV3_ALERT_CERTIFICATE_UNKNOWN',
                        repetitions: 3, kind: 'client-certificate-trust' },
                    { timestamp, service: 'manager', level: 'WARNING', message: 'SSLV3_ALERT_CERTIFICATE_EXPIRED',
                        kind: 'tls-certificate-validity' },
                    { timestamp, service: 'audit', level: 'INFO', message: 'AUDIT event=whitelist_add, username=admin',
                        audit: { event: 'whitelist_add', username: 'admin' } }
                ] } });
                return;
            }
            await route.fulfill({ json: {
                logs: [{ timestamp: '<img src=x>', service: 'manager', level: 'INFO',
                    message: 'literal <img src=x> [proxy.example]', meta: { client_name: 'node" onclick="injected' } }],
                pagination: { total: 1, offset: 0, hasMore: false }
            } });
        });
        await logsLink.click();
        const logs = page.locator('#loggingModal');
        await logs.getByText('literal <img src=x> [proxy.example]', { exact: true }).waitFor();
        assert.equal(logRequests.at(-1).searchParams.get('limit'), '100');
        assert.equal(logRequests.at(-1).searchParams.get('recent'), '1');
        longLogView = true;
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.getByText('Reading row 69', { exact: true }).waitFor();
        const pane = logs.locator('#logContainer');
        let releaseResponse;
        holdLogResponse = new Promise(resolve => { releaseResponse = resolve; });
        const inflightRequest = page.waitForRequest(request => logEndpoint.test(request.url()));
        const inflightRefresh = page.evaluate(() => refreshLogs('auto'));
        await inflightRequest;
        const scrollTop = await pane.evaluate(element => {
            element.scrollTop = 500;
            element.dispatchEvent(new Event('scroll'));
            return element.scrollTop;
        });
        assert.ok(scrollTop >= 40);
        longLogView = false;
        releaseResponse();
        await inflightRefresh;
        assert.equal(await logs.getByText('Reading row 69', { exact: true }).count(), 1);
        const whileReading = logRequests.length;
        await page.evaluate(() => refreshLogs('auto'));
        assert.equal(logRequests.length, whileReading);
        assert.equal(await pane.evaluate(element => element.scrollTop), scrollTop);
        await pane.evaluate(element => {
            element.scrollTop = 0;
            element.dispatchEvent(new Event('scroll'));
        });
        await logs.getByText('literal <img src=x> [proxy.example]', { exact: true }).waitFor();
        deltaLogMode = 'working';
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.getByText('×2', { exact: true }).waitFor();
        await page.evaluate(() => refreshLogs('auto'));
        assert.equal(logRequests.at(-1).searchParams.get('after'), '2026-11-27T13:54:10Z');
        assert.equal(logRequests.at(-1).searchParams.get('source'), 'node-a-view');
        await logs.getByText('Newest entry', { exact: true }).waitFor();
        assert.equal(await logs.getByText('Older retained entry', { exact: true }).count(), 1);
        assert.equal(await logs.getByText('×2', { exact: true }).count(), 0);
        await logs.getByText('×4', { exact: true }).waitFor();
        deltaLogMode = 'broken';
        await page.evaluate(() => refreshLogs('auto'));
        assert.ok(logRequests.at(-2).searchParams.has('after'));
        assert.equal(logRequests.at(-1).searchParams.has('after'), false);
        await logs.getByText('Full fallback entry', { exact: true }).waitFor();
        deltaLogMode = 'other-node';
        await page.evaluate(() => refreshLogs('auto'));
        assert.equal(logRequests.at(-2).searchParams.get('source'), 'node-a-view');
        assert.equal(logRequests.at(-1).searchParams.has('after'), false);
        await logs.getByText('Another node’s logs', { exact: true }).waitFor();
        assert.equal(await logs.getByText('Older retained entry', { exact: true }).count(), 0);
        deltaLogMode = '';
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.getByText('literal <img src=x> [proxy.example]', { exact: true }).waitFor();
        const historyRequest = page.waitForRequest(request => {
            const url = new URL(request.url());
            return url.pathname === '/api/logs' && url.searchParams.get('scan_limit') === '12000';
        });
        await logs.locator('#logOpenHistory').click();
        assert.equal(new URL((await historyRequest).url()).searchParams.has('recent'), false);
        await logs.locator('#logLiveBanner').click();
        await page.setViewportSize({ width: 1178, height: 856 });
        await page.locator('html').evaluate(html => { html.dataset.theme = 'light'; });
        assert.equal(await logs.locator('#logContainer').evaluate(pane => getComputedStyle(pane).backgroundColor), 'rgb(243, 246, 248)');
        await checkDialogLayout(logs);
        await page.locator('html').evaluate(html => { html.dataset.theme = 'dark'; });
        assert.equal(await logs.locator('img, [onclick="injected"]').count(), 0);
        assert.equal(await logs.locator('.log-chip').getAttribute('data-filter-value'), 'node" onclick="injected');
        const search = logs.locator('#logFilter');
        await search.fill('[proxy.example]');
        await logs.locator('mark').filter({ hasText: '[proxy.example]' }).waitFor();
        assert.ok(logRequests.every(url => !url.searchParams.has('q')));
        await search.press('Enter');
        await logs.getByText('1 result for “[proxy.example]”').waitFor();
        assert.equal(logRequests.at(-1).searchParams.get('q'), '[proxy.example]');
        await logs.locator('#logLiveBanner').click();
        assert.equal(await search.inputValue(), '');
        await logs.locator('#autoRefreshBtn').click();
        const freshness = logs.locator('#logFreshness');
        await freshness.waitFor();
        await logs.locator('#logLoadingStatusText').filter({ hasText: 'Done' }).waitFor();
        const lastFetched = await freshness.innerText();
        assert.match(lastFetched, /^Last fetched at \d{2}:\d{2}:\d{2}$/);
        logFailure = true;
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.getByText('Fixture log failure').waitFor();
        assert.equal(await logs.locator('.log-row').count(), 1);
        assert.equal(await freshness.innerText(), 'May be out of date · ' + lastFetched);
        const simulateConnection = state => page.evaluate(state => {
            window.dispatchEvent(new CustomEvent('proxypermit:connection', { detail: { state } }));
        }, state);
        const pausedRequestCount = logRequests.length;
        await simulateConnection('offline');
        await simulateConnection('online');
        assert.equal(logRequests.length, pausedRequestCount);
        assert.equal(await freshness.getAttribute('data-stale'), '');
        logFailure = false;
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.locator('#logLoadingStatusText').filter({ hasText: 'Done' }).waitFor();
        await logs.locator('#logFreshness:not([data-stale])').waitFor();
        // A busy server is asked again by itself, without an error and for the same window.
        const beforeBusy = logRequests.length;
        logBusy = 2;
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await page.waitForFunction(() => !logRequestPending);
        await logs.locator('#logLoadingStatusText').filter({ hasText: 'Done' }).waitFor();
        const repeated = logRequests.slice(beforeBusy);
        assert.equal(repeated.length, 3);
        assert.match(repeated[0].searchParams.get('window'), /^[0-9a-f]{16}$/);
        assert.equal(new Set(repeated.map(url => url.searchParams.get('window'))).size, 1);
        await logs.locator('#autoRefreshBtn').click();
        // Automatic refreshes wait while the tab is hidden or the last read was slow.
        const skipped = await page.evaluate(async () => {
            const original = window.fetch;
            let calls = 0;
            window.fetch = (...values) => { if (String(values[0]).includes('/api/logs?limit=100')) calls++; return original(...values); };
            Object.defineProperty(document, 'hidden', { configurable: true, value: true });
            await refreshLogs('auto');
            const hidden = calls;
            delete document.hidden;
            logNextAutomatic = Date.now() + 60000;
            pollLogs();
            const resting = calls;
            logNextAutomatic = 0;
            pollLogs();
            window.fetch = original;
            return { hidden, resting, asked: calls };
        });
        assert.deepEqual({ hidden: skipped.hidden, resting: skipped.resting }, { hidden: 0, resting: 0 });
        assert.ok(skipped.asked >= 1);
        await simulateConnection('offline');
        await logs.locator('#logFreshness[data-stale]').waitFor();
        const recoveredRequest = page.waitForRequest(request => request.url().includes('/api/logs?'));
        await simulateConnection('online');
        await recoveredRequest;
        await logs.locator('#logFreshness:not([data-stale])').waitFor();
        await logs.locator('#autoRefreshBtn').click();
        routineLogs = true;
        await logs.getByRole('button', { name: 'Refresh now' }).click();
        await logs.getByText('Tinyproxy · 2 routine messages').click();
        await logs.getByText('Initializing tinyproxy ...').waitFor();
        await logs.getByText('FLAGS is unset').waitFor();
        await logs.getByText('×3', { exact: true }).waitFor();
        await logs.getByText('A client did not trust the management HTTPS certificate.', { exact: false }).waitFor();
        await logs.getByText('TLS certificate expired or outside its validity period', { exact: true }).waitFor();
        await logs.getByText('SSLV3_ALERT_CERTIFICATE_EXPIRED', { exact: true }).waitFor();
        assert.equal(await logs.getByText('SSLV3_ALERT_CERTIFICATE_UNKNOWN', { exact: true }).count(), 0);
        await logs.locator('.log-options > summary').click();
        const routineRequest = page.waitForRequest(request => request.url().includes('/api/logs?') && request.url().includes('routine=include'));
        await logs.locator('#logRoutineMessages').check();
        await routineRequest;
        await logs.locator('#logRoutineMessages').uncheck();
        await logs.getByText('Filter rule added by admin').click();
        await logs.getByText('AUDIT event=whitelist_add, username=admin').waitFor();
        await logs.locator('.log-period > summary').click();
        await logs.locator('#logSince').fill('2026-11-10T10:00');
        await logs.locator('#logUntil').fill('2026-11-10T11:00');
        const datedRequest=page.waitForRequest(request=>request.url().includes('/api/logs?') && request.url().includes('since='));
        await logs.getByRole('button',{name:'Apply date range'}).click();
        const range=new URL((await datedRequest).url());
        assert.match(range.searchParams.get('since'), /Z$/);
        assert.match(range.searchParams.get('until'), /Z$/);
        assert.equal(await logs.locator('#autoRefreshBtn').isDisabled(), true);
        await logs.locator('#logClearPeriod').click();
        assert.equal(await logs.locator('#logSince').inputValue(),'');
        assert.equal(await logs.locator('#logUntil').inputValue(),'');
        await logs.locator('.log-period > summary').click();

        await page.setViewportSize({ width: 390, height: 700 });
        await checkDialogLayout(logs);
        assert.ok(await logs.locator('#logContainer').evaluate(pane => pane.clientHeight >= 100 && pane.scrollWidth <= pane.clientWidth));
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.keyboard.press('Escape');
        await logs.waitFor({ state: 'hidden' });
        assert.equal(page.url(), proxyUrl);
        await page.unroute(logEndpoint);
        const auditResponse = await page.request.get(base + '/api/logs?service=audit&q=whitelist_add');
        assert.equal(auditResponse.status(), 200);
        assert.equal(auditResponse.headers()['cache-control'], 'no-store');
        const auditLogs = (await auditResponse.json()).logs;
        assert.ok(auditLogs.some(log => log.audit?.event === 'whitelist_add' && log.audit.username === 'admin' &&
            log.message.includes('event=whitelist_add')));
        const liveApi = base + '/api/logs?service=audit&recent=1';
        const auditPage = (await (await page.request.get(liveApi)).json()).pagination;
        assert.match(auditPage.source, /^[0-9a-f]{24}$/);
        const after = '&after=' + encodeURIComponent(auditPage.anchor) + '&source=';
        const sameSource = await (await page.request.get(liveApi + after + auditPage.source)).json();
        assert.ok(sameSource.pagination.replaceSince);
        const otherSource = await (await page.request.get(liveApi + after + 'different-source')).json();
        assert.equal(otherSource.pagination.replaceSince, undefined);
        await page.getByRole('link', { name: 'Overview', exact: true }).click();
        await page.getByRole('button', { name: 'New rule' }).click();
        assert.equal(await page.locator('#ruleDialog').evaluate(dialog => getComputedStyle(dialog).backgroundColor), 'rgb(25, 36, 44)');
        await page.keyboard.press('Escape');
        await page.locator('button[onclick="openImportModal()"]').click();
        const importDialog = page.locator('#importModal');
        assert.equal(await importDialog.locator('.modal-content').evaluate(panel => getComputedStyle(panel).backgroundColor), 'rgb(25, 36, 44)');
        await page.setViewportSize({ width: 811, height: 529 });
        await page.locator('html').evaluate(html => { html.dataset.theme = 'light'; });
        await checkDialogLayout(importDialog);
        await page.locator('html').evaluate(html => { html.dataset.theme = 'dark'; });
        await page.setViewportSize({ width: 2560, height: 1440 });
        await importDialog.locator('#importContent').fill(Array.from({ length: 240 }, (_, index) => `import${index}.example`).join('\n'));
        await importDialog.locator('#importPreviewToggle').click();
        const largeImport = await importDialog.boundingBox();
        assert.ok(largeImport.width <= 640 && largeImport.height <= 580, JSON.stringify(largeImport));
        await checkDialogLayout(importDialog);
        const importTitle = await importDialog.locator('#importTitle').boundingBox();
        await page.mouse.move(importTitle.x + 10, importTitle.y + 5);
        await page.mouse.down();
        await page.mouse.move(importTitle.x - 290, importTitle.y - 195, { steps: 4 });
        await page.mouse.up();
        const movedImport = await importDialog.boundingBox();
        assert.ok(Math.abs(movedImport.x - (largeImport.x - 300)) <= 1 && Math.abs(movedImport.y - (largeImport.y - 200)) <= 1,
            JSON.stringify({ largeImport, movedImport }));
        await page.mouse.move(movedImport.x + 30, movedImport.y + 20);
        await page.mouse.down();
        await page.mouse.move(-4000, -4000, { steps: 2 });
        await page.mouse.up();
        const clampedImport = await importDialog.boundingBox();
        assert.ok(clampedImport.x >= 7 && clampedImport.y >= 7, JSON.stringify(clampedImport));
        await importDialog.locator('#importTitle').dblclick();
        assert.deepEqual(await importDialog.boundingBox(), largeImport);
        await importDialog.locator('#importContent').focus();
        await page.keyboard.press('Alt+Shift+ArrowRight');
        await page.keyboard.press('Alt+Shift+ArrowRight');
        await page.keyboard.press('Alt+Shift+ArrowDown');
        const keyedImport = await importDialog.boundingBox();
        assert.ok(Math.abs(keyedImport.x - largeImport.x - 48) <= 1 && Math.abs(keyedImport.y - largeImport.y - 24) <= 1,
            JSON.stringify({ largeImport, keyedImport }));
        await page.keyboard.press('Alt+Shift+Home');
        assert.deepEqual(await importDialog.boundingBox(), largeImport);
        await page.setViewportSize({ width: 811, height: 529 });
        await page.locator('#importContent').fill('draft.example');
        page.once('dialog', prompt => prompt.dismiss());
        await page.mouse.click(5, 5);
        assert.equal(await page.locator('#importContent').inputValue(), 'draft.example');
        page.once('dialog', prompt => prompt.accept());
        await page.keyboard.press('Escape');
        await importDialog.waitFor({ state: 'hidden' });
        await page.setViewportSize({ width: 390, height: 640 });
        await page.locator('button[onclick="openImportModal()"]').click();
        await checkDialogLayout(importDialog);
        const narrowTitle = await importDialog.locator('#importTitle').boundingBox();
        await page.mouse.move(narrowTitle.x + 10, narrowTitle.y + 5);
        await page.mouse.down();
        await page.mouse.move(narrowTitle.x + 60, narrowTitle.y + 80, { steps: 2 });
        await page.mouse.up();
        assert.equal(await importDialog.evaluate(dialog => dialog.style.translate), '');
        assert.equal(await importDialog.locator('#importMode').inputValue(), 'append');
        assert.equal(await importDialog.locator('#importButton').isDisabled(), true);
        await importDialog.locator('#importFile').setInputFiles({
            name: 'filter.txt', mimeType: 'text/plain', buffer: Buffer.from('file-import.example\n')
        });
        await importDialog.locator('#importPreview').getByText('Expected changes').waitFor();
        await importDialog.locator('#importMode').selectOption('replace');
        assert.equal(await importDialog.locator('#importButton').isDisabled(), true);
        await importDialog.locator('#importConfirmReplace').check();
        assert.equal(await importDialog.locator('#importButton').isEnabled(), true);
        const importFooter = await importDialog.locator('footer').boundingBox();
        assert.ok(importFooter.y + importFooter.height <= 640);
        await importDialog.locator('#importMode').selectOption('append');
        await importDialog.locator('#importAutoRestart').uncheck();
        await importDialog.locator('#importButton').click();
        await importDialog.locator('#importFeedback[data-state=success]').waitFor();
        assert.ok(readFileSync(filter, 'utf8').includes('file\\-import\\.example'));
        assert.equal(await importDialog.locator('#importButton').isDisabled(), true);
        await page.keyboard.press('Escape');
        await importDialog.waitFor({ state: 'hidden' });
        await page.route('**/api/import', route => route.fulfill({ status: 400, json: {
            success: false, error: 'No valid rules', errors: ['Line 1: invalid rule']
        } }), { times: 1 });
        await page.locator('button[onclick="openImportModal()"]').click();
        // The preview reads other notations as the import does, and names the lines it cannot use.
        await importDialog.locator('#importContent').fill('acl office dstdomain .squid.example www.squid.example\ninvalid import input');
        await importDialog.locator('#importPreview').getByText('*.squid.example').waitFor();
        await importDialog.getByText('View import errors').click();
        await importDialog.getByText(/^Line 2: /).waitFor();
        await importDialog.locator('#importContent').fill('invalid import input');
        await importDialog.locator('#importPreview').getByText('Rules: 1, not used: 1').waitFor();
        await importDialog.locator('#importButton').click();
        await importDialog.getByText('No valid rules').waitFor();
        await importDialog.getByText('View import errors').click();
        await importDialog.getByText('Line 1: invalid rule').waitFor();
        assert.equal(await importDialog.locator('#importContent').inputValue(), 'invalid import input');
        page.once('dialog', prompt => prompt.accept());
        await page.keyboard.press('Escape');
        await importDialog.waitFor({ state: 'hidden' });
        await page.setViewportSize({ width: 1440, height: 900 });
        await openSettings('Users and sign-in');
        await checkBrand();
        // The choice is filled in when the page has finished loading.
        await page.waitForFunction(() => document.getElementById('themePreference').value === 'dark');
        assert.equal((await page.request.post(base + '/api/settings/accounts', { data: {} })).status(), 403);
        await page.setViewportSize({ width: 390, height: 700 });
        await page.getByRole('button', { name: 'Add account' }).click();
        const accountActions = page.locator('#accountDialog .rule-dialog-actions');
        const accountButtons = await accountActions.locator('button').all();
        const [cancelAccount, submitAccount] = await Promise.all(accountButtons.map(button => button.boundingBox()));
        assert.ok(submitAccount.x - (cancelAccount.x + cancelAccount.width) >= 11);
        assert.ok(await accountActions.locator('button').evaluateAll(buttons => buttons.every(button => button.offsetHeight >= 40)));
        await page.locator('#accountName').fill('reviewer');
        await page.locator('#newAccountPassword').fill(secondPassword);
        await page.locator('#accountSubmit').click();
        await confirm(page, password);
        await page.getByText('reviewer', { exact: true }).waitFor();
        await page.setViewportSize({ width: 1440, height: 900 });
        const other = await browser.newContext();
        assert.equal((await other.request.post(base + '/api/auth/login', { data: { username: 'reviewer', password: secondPassword } })).status(), 200);
        const monitorPage = await other.newPage();
        await monitorPage.goto(base + '/?lang=en');
        await monitorPage.locator('#rulesAccessNotice:not([hidden])').waitFor();
        assert.match(await monitorPage.locator('#rulesAccessNotice').textContent(), /monitor role/);
        assert.equal(await monitorPage.locator('#openRuleDialog').isVisible(), false);
        assert.equal(await monitorPage.locator('.shell-nav a[href="/proxy"]').count(), 0);
        assert.equal(await monitorPage.locator('.entry-item[draggable="true"]').count(), 0);
        for (const locale of ['en', 'nl']) {
            await monitorPage.goto(base + '/settings?lang=' + locale);
            assert.equal(await monitorPage.locator('#updates, #updateNotice').count(), 0);
            for (const mode of ['light', 'dark']) {
                await monitorPage.locator('#themePreference').selectOption(mode);
                await monitorPage.setViewportSize({ width: 390, height: 844 });
                assert.equal(await monitorPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
                assert.equal(await monitorPage.locator('[data-action="password"]').isVisible(), true);
                assert.equal(await monitorPage.locator('[data-action="totp-start"]').isVisible(), true);
                assert.equal(await monitorPage.locator('#accounts-title').count(), 0);
                assert.equal(await monitorPage.locator('#haPreviewForm').count(), 0);
                await monitorPage.goto(base + '/?lang=' + locale);
                await monitorPage.locator('.rule-card .rule-body').first().waitFor();
                assert.equal(await monitorPage.locator('button[onclick="openExportModal()"]').isVisible(), false);
                assert.equal((await other.request.get(base + '/api/export')).status(), 403);
                for (const width of [320, 390, 1440]) {
                    await monitorPage.setViewportSize({ width, height: 900 });
                    const geometry = await monitorPage.locator('.rule-card').first().evaluate(card => ({
                        card: card.getBoundingClientRect().width,
                        text: card.querySelector('.rule-body').getBoundingClientRect().width,
                        overflow: document.documentElement.scrollWidth > innerWidth
                    }));
                    assert.ok(geometry.text >= geometry.card - 26, JSON.stringify({ locale, mode, width, ...geometry }));
                    assert.equal(geometry.overflow, false);
                }
                await monitorPage.goto(base + '/settings?lang=' + locale);

            }
        }
        await page.getByRole('button', { name: 'Change role reviewer' }).click();
        await page.locator('#accountRole').selectOption('manager');
        await page.locator('#accountSubmit').click();
        await confirm(page, password);
        await page.locator('[data-action=role][data-username=reviewer][data-role=manager]').click();
        assert.equal(await page.locator('#accountRole').inputValue(), 'manager', 'The dialog starts with the present role');
        await page.keyboard.press('Escape');
        await page.locator('#accountDialog').waitFor({ state: 'hidden' });
        assert.equal((await other.request.get(base + '/api/config')).status(), 401);
        assert.equal((await other.request.post(base + '/api/auth/login', { data: { username: 'reviewer', password: secondPassword } })).status(), 200);
        await monitorPage.goto(base + '/proxy?lang=en');
        await monitorPage.locator('#validate:not([disabled])').waitFor();
        assert.equal((await other.request.get(base + '/api/proxy/config')).status(), 200);
        assert.equal((await other.request.post(base + '/api/auth/force-logout', { data: {} })).status(), 403);
        await monitorPage.close();
        await page.getByRole('button', { name: 'Remove account reviewer' }).click();
        await page.locator('#currentAccountPassword').fill(password);
        await page.locator('#accountSubmit').click();
        await page.locator('.settings-accounts').getByText('reviewer', { exact: true }).waitFor({ state: 'detached' });
        assert.equal((await other.request.get(base + '/api/config')).status(), 401);
        await page.setViewportSize({ width: 390, height: 700 });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        const mobileNav = page.locator('.sidebar');
        const mobileNavToggle = mobileNav.locator('.shell-toggle');
        assert.equal(await mobileNavToggle.getAttribute('aria-expanded'), 'false');
        const collapsedHeight = (await mobileNav.boundingBox()).height;
        // The header moves its buttons after the resize, so wait for the layout.
        await page.waitForFunction(() => {
            const [navigation, theme] = ['.shell-toggle', '.theme-toggle'].map(name => document.querySelector('.sidebar ' + name).getBoundingClientRect());
            return Math.abs(navigation.top - theme.top) < 1 && navigation.right < theme.left;
        });
        await mobileNavToggle.click();
        assert.equal(await mobileNav.locator('.locale-switch').isVisible(), true);
        await mobileNavToggle.click();
        assert.equal((await mobileNav.boundingBox()).height, collapsedHeight);
        await group(page, 'account');
        await page.getByRole('button', { name: 'Set up 2FA' }).click();
        await page.locator('#currentAccountPassword').fill(password);
        await page.locator('#accountSubmit').click();
        await page.locator('#enrollmentSecret').waitFor();
        assert.equal(await page.locator('#enrollmentQr').evaluate(async image => {
            await image.decode();
            return image.naturalWidth > 100 && image.src.startsWith('data:image/png;base64,');
        }), true);
        const secret = await page.locator('#enrollmentSecret').inputValue();
        const code = execFileSync(python, ['-c', 'import sys,pyotp; print(pyotp.TOTP(sys.stdin.read()).now())'],
                                  { input: secret, encoding: 'utf8' }).trim();
        await page.locator('#accountOtp').fill(code);
        await page.locator('#accountSubmit').click();
        await page.getByRole('button', { name: 'Disable 2FA' }).waitFor();
        // With 2FA, saving also asks for a code.
        const proofs = [];
        await page.route('**/api/settings/metrics', route => {
            const body = route.request().postDataJSON();
            if (!body) return route.continue();
            proofs.push([body.password, body.otp]);
            return route.fulfill({ status: 401, json: { error: 'The password or authenticator code is incorrect.' } });
        });
        await group(page, 'metrics');
        await press(page, 'metrics');
        await page.locator('#confirmPassword [name=otp]').fill('123456');
        await page.locator('#confirmPassword [name=password]').fill(password);
        await page.keyboard.press('Enter');
        await page.locator('#confirmPasswordError').filter({ hasText: /incorrect/ }).waitFor();
        assert.deepEqual([proofs, await page.locator('#confirmPassword [name=otp]').inputValue()], [[[password, '123456']], '']);
        await page.locator('#confirmPasswordCancel').click();
        await page.unroute('**/api/settings/metrics');
        await group(page, 'account');
        const signin = await other.newPage();
        await signin.goto(base + '/proxy?lang=en');
        await signin.locator('#loginUsername').fill('admin');
        await signin.locator('#loginPassword').fill(password);
        await signin.locator('#loginButton').click();
        await signin.locator('#loginOtp').waitFor();
        assert.equal(await signin.evaluate(() => document.activeElement.id), 'loginOtp');
        await signin.locator('#loginOtp').evaluate(input => {
            const clipboardData = new DataTransfer();
            clipboardData.setData('text/plain', '123 456');
            input.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }));
        });
        assert.equal(await signin.locator('#loginOtp').inputValue(), '123456');
        assert.deepEqual(await signin.locator('.signin-code-cells span').allTextContents(), ['1', '2', '3', '4', '5', '6']);
        await signin.keyboard.press('ArrowLeft');
        assert.equal(await signin.locator('.signin-code-cells [data-current]').count(), 1);
        await signin.locator('#loginOtp').fill(code);
        await signin.locator('#loginButton').click();
        await signin.locator('#loginFeedback').filter({ hasText: /.+/ }).waitFor();
        assert.equal((await other.request.post(base + '/api/auth/login', { data: { username: 'admin', password, otp: code } })).status(), 401);
        // The adjacent time step is accepted and has not been consumed by enrollment.
        const freshCode = execFileSync(python, ['-c', 'import sys,time,pyotp; print(pyotp.TOTP(sys.stdin.read()).at(time.time() + 30))'],
                                       { input: secret, encoding: 'utf8' }).trim();
        await signin.locator('#loginOtp').fill(freshCode);
        await signin.locator('#loginButton').click();
        await signin.locator('#workspace').waitFor().catch(async error => {
            throw new Error(`Signed in with a fresh code, but the page shows: ${await signin.locator('body').innerText()}`, { cause: error });
        });
        assert.equal(new URL(signin.url()).pathname, '/proxy');
        const events = readFileSync(file('audit.log'), 'utf8').split('\n').filter(Boolean).map(JSON.parse);
        assert.ok(events.some(event => event.username === 'admin' && event.event === 'account_create' && event.target_account === 'reviewer'));
        assert.ok(events.some(event => event.username === 'admin' && event.event === 'account_totp_confirm'));
        for (const viewport of [
            { width: 320, height: 568 }, { width: 390, height: 844 },
            { width: 768, height: 1024 }, { width: 844, height: 390 },
            { width: 1440, height: 560 }, { width: 2560, height: 1440 }
        ]) {
            await page.setViewportSize(viewport);
            for (const route of ['/', '/lists', '/proxy', '/settings']) {
                await page.goto(base + route);
                await page.locator('#workspace').waitFor();
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true,
                             `Horizontal overflow on ${route} at ${viewport.width}×${viewport.height}`);
            }
            await page.goto(base);
            await page.getByRole('button', { name: 'New rule' }).click();
            const footer = await page.locator('#ruleDialog .rule-dialog-footer').boundingBox();
            assert.ok(footer && footer.y >= 0 && footer.y + footer.height <= viewport.height,
                      `Dialog actions clipped at ${viewport.width}×${viewport.height}`);
            await page.keyboard.press('Escape');
        }
        await page.setViewportSize({ width: 1440, height: 900 });
        const assetErrors = [];
        page.on('pageerror', error => { if (error.message.includes('RuleView')) assetErrors.push(error.message); });
        for (const language of ['nl', 'en']) {
            await page.route('**/static/js/rules.js*', route => route.abort());
            await page.goto(`${base}/?lang=${language}`);
            await page.locator('#ruleAssetNotice').waitFor({ state: 'visible' });
            assert.match(await page.locator('#ruleAssetNotice').textContent(), language === 'nl' ? /opgeslagen regels/ : /saved rules/);
            await page.unroute('**/static/js/rules.js*');
            await page.locator('#reloadRuleInterface').click();
            await page.locator('#ruleAssetNotice').waitFor({ state: 'hidden' });
            await page.locator('#entriesList .entry-item').first().waitFor();
        }
        assert.deepEqual(assetErrors, []);
        await page.getByRole('button', { name: 'Sign out' }).click();
        await page.locator('#loginForm').waitFor();
        assert.equal(await page.locator('#shellNavigation').count(), 0);
        await page.goBack();
        await page.locator('#loginForm').waitFor();
        assert.equal(await page.locator('#shellNavigation').count(), 0);
        console.log('Playwright: sign-in, navigation, responsive dialogs, import, logs, theme, accounts, 2FA and audit passed.');
    } finally {
        if (browser) await browser.close();
        if (processHandle && processHandle.exitCode === null) {
            const exited = new Promise(resolve => processHandle.once('exit', resolve));
            processHandle.kill();
            await exited;
        }
        const target = path.resolve(state);
        if (path.dirname(target) === path.resolve(os.tmpdir()) && path.basename(target).startsWith('proxypermit-playwright-')) {
            rmSync(target, { recursive: true, force: true });
        }
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
