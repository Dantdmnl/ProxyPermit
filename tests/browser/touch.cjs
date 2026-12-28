// The console on phones and tablets: Safari's engine for iPhone and iPad, Chromium for Android.
'use strict';
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { mkdirSync, mkdtempSync, readFileSync, writeFileSync, rmSync } = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const playwright = require('playwright');
const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const password = 'isolated touch passphrase';
const shots = process.env.PP_TOUCH_SCREENSHOTS;
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const devices = [
    ['iPhone SE', 'webkit', 'nl', 'light'], ['iPhone 13 landscape', 'webkit', 'en', 'dark'], ['iPad (gen 7)', 'webkit', 'en', 'light'],
    ['Pixel 5', 'chromium', 'en', 'dark'], ['Pixel 5 landscape', 'chromium', 'nl', 'light']
];
const rules = ['# Office', '(^|\\.)example\\.com$ # Main site', '^github\\.com$ # Source control',
    '(^|\\.)a-very-long-name\\.that-has-to-wrap\\.on-a-small-screen\\.example\\.org$ # A long description on a phone', '^last\\.example\\.net$'];

async function startConsole(state, hash) {
    const file = name => path.join(state, name);
    mkdirSync(state);
    writeFileSync(file('accounts.json'), JSON.stringify({ admin: { password_hash: hash, revision: 'touch-fixture' } }));
    writeFileSync(file('filter.txt'), rules.join('\n') + '\n');
    writeFileSync(file('tinyproxy.conf'), `Port 3128\nAllow 127.0.0.1\nFilter "${file('filter.txt').replaceAll('\\', '/')}"\nFilterType ere\nFilterDefaultDeny Yes\n`);
    const listener = net.createServer();
    await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
    const port = listener.address().port;
    await new Promise(resolve => listener.close(resolve));
    const child = spawn(python, ['-m', 'flask', '--app', 'wsgi:app', 'run', '--port', String(port)], {
        cwd: root, stdio: 'ignore', env: {
            ...process.env, FLASK_SECRET_KEY: 'touch-test-isolated', ENABLE_AUTH: 'true', AUTH_ACCOUNTS_FILE: file('accounts.json'),
            UPDATE_CHECK: 'false', UPDATE_CHECK_CACHE: file('updates.json'), ENABLE_RADIUS: 'false', SESSION_COOKIE_SECURE: 'false',
            MANAGER_SCHEME: 'http', DEPLOYMENT_MODE: 'standalone', DEMO_MODE: 'true', WHITELIST_PATH: file('filter.txt'),
            TINYPROXY_CONFIG_PATH: file('tinyproxy.conf'), SESSION_STATE_FILE: file('sessions.json'), NONCE_STORE_FILE: file('nonces.json'),
            AUDIT_LOG_PATH: file('audit.log'), PROXYPERMIT_ACCESS_SAFETY_FILE: file('access.json'), WHITELIST_ENTRY_LOG_PATH: file('entries.json')
        }
    });
    const base = `http://127.0.0.1:${port}`;
    for (let attempt = 0; attempt < 150; attempt++) {
        try { if ((await fetch(base)).ok) return { base, child, order: () => readFileSync(file('filter.txt'), 'utf8').trim().split(/\r?\n/) }; } catch { /* still starting */ }
        await pause(100);
    }
    child.kill();
    throw new Error('The console did not start');
}

// Everything fits, a finger can hit every control, and Safari does not zoom in on a field.
function problems() {
    const scope = [...document.querySelectorAll('dialog[open], .modal.show')].pop() || document;
    const found = [], shown = element => element.checkVisibility({ visibilityProperty: true }) && element.getClientRects().length && !element.closest('.sr-only');
    const name = element => `${element.tagName.toLowerCase()}#${element.id} "${(element.getAttribute('aria-label') || element.innerText || '').trim().slice(0, 30)}"`;
    const page = document.documentElement;
    if (page.scrollWidth > page.clientWidth) found.push(`the page is ${page.scrollWidth - page.clientWidth}px too wide`);
    if (scope !== document) {
        const box = scope.getBoundingClientRect();
        if (box.top < -1 || box.left < -1 || box.right > innerWidth + 1 || box.bottom > innerHeight + 1) found.push('the window is partly off screen');
        if (scope.scrollWidth > scope.clientWidth) found.push('the window is too wide');
    }
    const scrolls = element => {
        for (let parent = element.parentElement; parent; parent = parent.parentElement)
            if (/auto|scroll/.test(getComputedStyle(parent).overflowX) && parent.scrollWidth > parent.clientWidth) return true;
        return false;
    };
    for (const element of [...scope.querySelectorAll('button, a[href], summary, input, select, textarea, [role=button]')].filter(shown)) {
        const mark = ['checkbox', 'radio'].includes(element.type), box = (mark && element.labels[0] || element).getBoundingClientRect();
        if (element.matches('input, select, textarea') && !mark && !['file', 'color', 'range'].includes(element.type)
            && parseFloat(getComputedStyle(element).fontSize) < 16) found.push(`${name(element)} of type ${element.type} makes Safari zoom in`);
        if (!(element.tagName === 'A' && getComputedStyle(element).display === 'inline') && element.type !== 'file'
            && (box.height < 24 || box.width < 24)) found.push(`${name(element)} is ${Math.round(box.width)}x${Math.round(box.height)}`);
        // Also catches a control that its own window cuts off.
        const window = element.closest('dialog, .modal-content')?.getBoundingClientRect(), edge = Math.min(innerWidth, window?.right ?? innerWidth);
        if ((box.right > edge + 1 || box.left < -1) && !scrolls(element)) found.push(`${name(element)} is cut off`);
    }
    return found;
}

async function check([device, engine, locale, theme], hash, state) {
    const label = `${device}, ${locale}, ${theme}`, app = await startConsole(state, hash);
    let browser;
    try {
        browser = await playwright[engine].launch();
        const { defaultBrowserType, ...profile } = playwright.devices[device];
        const context = await browser.newContext({ ...profile, colorScheme: theme });
        const page = await context.newPage(), errors = [], layout = [], t = (en, nl) => locale === 'en' ? en : nl;
        // WebKit reports a request that ends because the page is left as an access control error.
        page.on('pageerror', error => { if (!/due to access control checks/.test(error.message)) errors.push(error.message); });
        const inspect = async where => {
            await pause(250);
            if (shots) await page.screenshot({ path: path.join(shots, `${device} ${where}.png`.replace(/[^\w.]+/g, '-')) });
            layout.push(...(await page.evaluate(problems)).map(problem => `${where}: ${problem}`));
            // Each system has its own fonts, so the page must also fit with wide letters.
            const wide = await page.evaluateHandle(() => {
                const style = document.createElement('style');
                style.textContent = "* { font-family: Verdana, 'DejaVu Sans', sans-serif !important; }";
                return document.head.appendChild(style);
            });
            layout.push(...(await page.evaluate(problems)).map(problem => `${where}, wide letters: ${problem}`));
            await wide.evaluate(style => style.remove());
        };
        const open = async (url = '/') => {
            await page.goto(`${app.base}${url}?lang=${locale}`);
            if (url === '/') await page.locator('.rule-card').first().waitFor();
        };
        const unfold = () => page.evaluate(() => document.querySelectorAll('details').forEach(element => { element.open = true; }));

        await page.goto(`${app.base}/?lang=${locale}`);
        assert.equal(await page.evaluate(() => matchMedia('(pointer: coarse)').matches), true, 'The profile must be a touchscreen');
        await inspect('sign-in');
        await page.locator('#loginForm input:not([type=hidden]):visible').first().fill('admin');
        await page.locator('#loginForm input[type=password]').first().fill(password);
        await page.locator('#loginForm button[type=submit]').tap();
        await page.locator('.rule-card').first().waitFor();
        await unfold();
        await inspect('overview');

        const windows = [[t('New rule', 'Nieuwe regel'), '#ruleDialog'], [t('Check an address', 'Adres controleren'), 'dialog[open]'],
            [t('Blocked', 'Geblokkeerd'), 'dialog[open]'],
            [t('History', 'Geschiedenis'), 'dialog[open]'], [t('Import', 'Importeren'), 'dialog[open]']];
        const refused = (host, more) => ({ host, count: 12, first: 1797000000, last: 1797000000, allowed: false, usable: true, ...more });
        await page.route('**/api/filter/blocked?*', route => route.fulfill({ json: { total: 3, requests: 36, partial: false, since: 0, mode: 'allowlist', silent: true,
            hosts: [refused('a-very-long-name.that-has-to-wrap.on-a-small-screen.example.org'), refused('cdn.example', { allowed: true }), refused('192.0.2.0/24', { usable: false })] } }));
        for (const [button, dialog] of windows) {
            await page.getByRole('button', { name: button }).first().tap();
            await page.locator(dialog).waitFor();
            if (button === t('Blocked', 'Geblokkeerd')) await page.locator('#blockedList li').nth(2).waitFor();
            await inspect(button);
            await open();
        }

        // Unused rules, from the bar above a selection.
        const { revision, entries } = await (await page.request.get(new URL('/api/entries', page.url()).href)).json();
        await page.route('**/api/filter/usage', route => route.fulfill({ json: { revision, mode: 'allowlist', obstacle: 'silent', counted: 60,
            rules: entries.filter(entry => entry.type !== 'comment').map(entry => ({ id: entry.id, seen: 20700, used: null, days: 50 })) } }));
        await page.locator('#openSelection').tap();
        await page.locator('#openUnused').tap();
        await page.locator('#unusedList li').first().waitFor();
        await inspect('unused rules');
        await open();

        // Live logs, from the menu. On a phone the menu starts closed and closes again after a choice.
        const phone = page.viewportSize().width <= 650, link = page.locator('[data-open-live-logs]').first();
        assert.equal(await link.isVisible(), !phone, `${label}: menu`);
        if (phone) { await page.locator('.shell-toggle').tap(); await inspect('menu'); }
        await link.tap();
        await page.locator('#loggingModal[open]').waitFor();
        assert.equal(await link.isVisible(), !phone, `${label}: menu after a choice`);
        assert.equal(await page.locator('#logWindowResize').isVisible(), page.viewportSize().width > 720);
        await page.locator('#loggingModal details').evaluateAll(items => items.forEach(element => { element.open = true; }));
        await inspect('logs');
        await page.locator('#loggingModal .modal-close-btn[onclick]').tap();
        assert.equal(await page.locator('#loggingModal').evaluate(dialog => dialog.open), false);

        await checkOrder(page, context, engine, app, open, label);
        for (const url of ['/lists', '/proxy', '/settings']) { await open(url); await unfold(); await inspect(url); }
        for (const link of await page.locator('.settings-menu a').all()) {
            await link.tap();
            await page.waitForFunction(() => document.querySelector('.settings-menu [aria-current]').hash === location.hash);
            for (const button of await page.locator('[data-setup][aria-expanded]:visible').all()) await button.tap();
            await unfold();
            await inspect(`/settings${new URL(page.url()).hash}`);
        }
        assert.deepEqual({ layout, errors }, { layout: [], errors: [] }, label);
    } finally {
        if (shots && browser) await browser.contexts()[0]?.pages()[0]?.screenshot({ path: path.join(shots, `${device}-last.png`.replace(/[^\w.]+/g, '-')) }).catch(() => {});
        if (browser) await browser.close();
        const stopped = new Promise(resolve => app.child.once('exit', resolve));
        app.child.kill();
        await stopped;
    }
}

async function checkOrder(page, context, engine, app, open, label) {
    const saved = async expected => {
        for (let attempt = 0; attempt < 50 && app.order().join() !== expected.join(); attempt++) await pause(100);
        assert.deepEqual(app.order(), expected, `${label}: order`);
    };
    const handle = index => page.locator('.rule-card .entry-drag-handle').nth(index);
    const [a, b, c, d, e] = app.order();

    // The keyboard: two quick presses are one change, and the focus follows the rule.
    await open();
    await handle(0).focus();
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('ArrowDown');
    await saved([b, c, a, d, e]);
    await page.waitForFunction(() => document.activeElement.closest('.rule-card')?.dataset.entryId === '2');
    await page.keyboard.press('Home');
    await saved([a, b, c, d, e]);

    // A finger: drag the second rule above the first one.
    await open();
    await page.locator('#entriesList').evaluate(element => element.scrollIntoView({ block: 'start' }));
    const from = await handle(1).boundingBox(), to = await page.locator('.rule-card').first().boundingBox();
    const x = from.x + from.width / 2, start = from.y + from.height / 2, end = to.y + to.height / 2, steps = 6;
    if (engine === 'chromium') {
        const session = await context.newCDPSession(page);
        const touch = (type, y) => session.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] });
        await touch('touchStart', start);
        for (let step = 1; step <= steps; step++) { await touch('touchMove', start + (end - start) * step / steps); await pause(20); }
        assert.equal(await page.locator('.rule-card.lifted').count(), 1, `${label}: the rule follows the finger`);
        await touch('touchEnd');
    } else {
        // WebKit has no way to send a real touch gesture, so this sends the events that one would cause.
        await handle(1).evaluate(async (element, { x, start, end, steps }) => {
            element.setPointerCapture = () => {};
            const send = (type, clientY) => element.dispatchEvent(new PointerEvent(type,
                { pointerId: 7, pointerType: 'touch', isPrimary: true, bubbles: true, cancelable: true, clientX: x, clientY }));
            send('pointerdown', start);
            for (let step = 1; step <= steps; step++) { send('pointermove', start + (end - start) * step / steps); await new Promise(requestAnimationFrame); }
            send('pointerup', end);
        }, { x, start, end, steps });
    }
    await saved([b, a, c, d, e]);
}

(async () => {
    const state = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-touch-'));
    if (shots) mkdirSync(shots, { recursive: true });
    try {
        const hash = execFileSync(python, ['-c', 'import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.read()))'],
            { input: password, encoding: 'utf8' }).trim();
        const chosen = devices.filter(([device]) => !process.env.PP_TOUCH_DEVICE || device === process.env.PP_TOUCH_DEVICE);
        const results = await Promise.allSettled(chosen.map((device, index) => check(device, hash, path.join(state, String(index)))));
        const failed = results.filter(result => result.status === 'rejected').map(result => result.reason);
        if (failed.length) throw new AggregateError(failed, `${failed.length} of ${chosen.length} devices failed`);
        console.log(`Playwright touch: ${chosen.map(([device]) => device).join(', ')} passed.`);
    } finally {
        rmSync(state, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
})().catch(error => { for (const item of error.errors || [error]) console.error(item.message || item); process.exitCode = 1; });
