// RADIUS from the browser to a small RADIUS server on real UDP.
// Run like settings.cjs. PP_RADIUS_SHOTS=folder also saves pictures.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const dgram = require('node:dgram');
const { spawn, execFileSync } = require('node:child_process');
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { group, openGroup, openForm, confirm } = require('./settings-page.cjs');

const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const password = 'radius browser passphrase', secret = 'browser-shared-secret';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const md5 = (...parts) => crypto.createHash('md5').update(Buffer.concat(parts)).digest();

/** The server side of RFC 2865 and RFC 3579, written apart from the Python client. */
async function radiusServer() {
    const socket = dgram.createSocket('udp4');
    const state = { delay: 0, names: [], users: { ada: ['ada passphrase', 'PP-Admin'], eve: ['eve passphrase', 'Visitors'] } };
    const attribute = (type, value) => Buffer.concat([Buffer.from([type, value.length + 2]), value]);
    socket.on('message', async (packet, from) => {
        const authenticator = packet.subarray(4, 20), found = {};
        for (let at = 20; at < packet.length; at += packet[at + 1]) found[packet[at]] = { at: at + 2, value: packet.subarray(at + 2, at + packet[at + 1]) };
        const unsigned = Buffer.from(packet);
        unsigned.fill(0, found[80].at, found[80].at + 16);
        if (!crypto.createHmac('md5', secret).update(unsigned).digest().equals(found[80].value)) return;
        let previous = authenticator;
        const clear = [];
        for (let at = 0; at < found[2].value.length; at += 16) {
            const block = found[2].value.subarray(at, at + 16), key = md5(Buffer.from(secret), previous);
            clear.push(Buffer.from(block.map((byte, index) => byte ^ key[index])));
            previous = block;
        }
        const name = found[1].value.toString(), given = Buffer.concat(clear).toString().replace(/\0+$/, '');
        state.names.push(name);
        await wait(state.delay);
        const [expected, role] = state.users[name] || [];
        const reply = Buffer.concat([Buffer.from([expected === given ? 2 : 3, packet[1], 0, 0]), authenticator, attribute(80, Buffer.alloc(16)),
            ...(role ? [attribute(11, Buffer.from(role))] : [])]);
        reply.writeUInt16BE(reply.length, 2);
        crypto.createHmac('md5', secret).update(reply).digest().copy(reply, 22);
        md5(reply, Buffer.from(secret)).copy(reply, 4);
        socket.send(reply, from.port, from.address, () => {});
    });
    await new Promise(resolve => socket.bind(0, '127.0.0.1', resolve));
    return { socket, state, port: socket.address().port };
}

async function main() {
    const directory = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-radius-'));
    const file = name => path.join(directory, name);
    let handle, browser, server;
    try {
        server = await radiusServer();
        const { state } = server;
        const port = await new Promise(resolve => { const probe = net.createServer().listen(0, '127.0.0.1', () => { const { port: free } = probe.address(); probe.close(() => resolve(free)); }); });
        const base = `http://127.0.0.1:${port}`;
        const hash = execFileSync(python, ['-c', 'import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.read()))'],
            { input: password, encoding: 'utf8' }).trim();
        writeFileSync(file('accounts.json'), JSON.stringify({ admin: { password_hash: hash, revision: 'browser-v1' } }));
        writeFileSync(file('filter.txt'), '# browser fixture\n');
        writeFileSync(file('tinyproxy.conf'), `Port 3128\nAllow 127.0.0.1\nFilter "${file('filter.txt').replaceAll('\\', '/')}"\nFilterType ere\n`);
        handle = spawn(python, ['-m', 'flask', '--app', 'wsgi:app', 'run', '--port', String(port)], {
            cwd: root, stdio: 'ignore', env: { ...process.env, FLASK_SECRET_KEY: 'playwright-isolated-fixture', ENABLE_AUTH: 'true',
                UPDATE_CHECK: 'false', UPDATE_CHECK_CACHE: file('update-check.json'), AUTH_ACCOUNTS_FILE: file('accounts.json'), ENABLE_RADIUS: 'false',
                SESSION_COOKIE_SECURE: 'false', MANAGER_SCHEME: 'http', DEPLOYMENT_MODE: 'standalone', DEMO_MODE: 'true', WHITELIST_PATH: file('filter.txt'),
                TINYPROXY_CONFIG_PATH: file('tinyproxy.conf'), SESSION_STATE_FILE: file('session.json'), NONCE_STORE_FILE: file('nonces.json'),
                AUDIT_LOG_PATH: file('audit.log'), PROXYPERMIT_ACCESS_SAFETY_FILE: file('access-safety.json'), WHITELIST_ENTRY_LOG_PATH: file('entries.json') } });
        for (let attempt = 0; ; attempt += 1) {
            try { if ((await fetch(base)).ok) break; } catch { /* Wait for the fixture. */ }
            if (attempt === 299) throw new Error('Fixture did not start');
            await wait(100);
        }
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
        const visit = async () => (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
        const shot = async (target, name) => { if (process.env.PP_RADIUS_SHOTS) await target.screenshot({ path: `${process.env.PP_RADIUS_SHOTS}/${name}.png` }); };
        const signIn = async (page, name, value) => {
            await page.locator('#loginUsername').fill(name);
            await page.locator('#loginPassword').fill(value);
            await page.locator('#loginButton').click();
        };

        const admin = await visit();
        await admin.goto(base + '/settings?lang=en');
        assert.equal(await admin.locator('#loginForm').getAttribute('data-wait'), '0');
        await signIn(admin, 'admin', password);
        const form = admin.locator('#radiusForm'), message = admin.locator('#radiusMessage'), results = admin.locator('#radiusResults li');
        await admin.locator('#workspace').waitFor();
        await group(admin, 'radius');
        const fill = async values => { for (const [name, value] of Object.entries(values)) await form.locator(`[name=${name}]`).fill(value); };
        await admin.locator('#radius [data-setup]').waitFor();
        await admin.locator('#radius [data-setup]').focus();
        await admin.keyboard.press('Enter');
        await form.waitFor();
        await fill({ address1: '127.0.0.1', port1: String(server.port), secret1: secret, wait: '3', admin: 'PP-Admin', monitor: 'PP-Monitor' });

        // The test tells apart a refusal, a missing role and success, and Enter starts it.
        for (const [name, value, state_, pattern] of [['ada', 'wrong', 'error', /refused/], ['eve', 'eve passphrase', 'warning', /Visitors/], ['ada', 'ada passphrase', 'success', /System administrator/]]) {
            await wait(2100); // The console limits how often someone can test.
            await fill({ testName: name, testPassword: value });
            await admin.keyboard.press('Enter');
            await results.filter({ hasText: pattern }).waitFor();
            assert.equal(await results.getAttribute('data-state'), state_);
        }
        for (const locale of ['en', 'nl']) {
            const page = locale === 'en' ? admin : await admin.context().newPage();
            if (locale === 'nl') {
                await openGroup(page, base, 'nl', 'radius');
                await openForm(page, 'radius');
            }
            for (const theme of ['light', 'dark']) for (const width of [320, 768, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `RADIUS card at ${width}`);
                await shot(page.locator('#radius'), `card-${locale}-${theme}-${width}`);
            }
            await page.setViewportSize({ width: 1440, height: 900 });
            if (locale === 'nl') await page.close();
        }
        await admin.locator('#radiusSave').click();
        await confirm(admin, 'not the password');
        await admin.locator('#confirmPasswordError').filter({ hasText: /incorrect/ }).waitFor();
        assert.equal(await form.locator('[name=secret1]').inputValue(), secret);
        await confirm(admin, password);
        await message.filter({ hasText: /^Saved/ }).waitFor();
        assert.equal(await form.locator('[name=secret1]').inputValue(), '');
        assert.equal(await form.locator('[name=secret1]').getAttribute('placeholder'), 'Saved');
        assert.equal((await admin.content()).includes(secret), false);

        // Someone without a role, and then a slow approval that the sign-in page waits for.
        const ada = await visit();
        await ada.goto(base + '/settings?lang=en');
        await signIn(ada, 'eve', 'eve passphrase');
        await ada.locator('#loginFeedback').filter({ hasText: /no access/ }).waitFor();
        state.delay = 3500;
        await openForm(admin, 'radius');
        await fill({ wait: '10' });
        await admin.locator('#radiusSave').click();
        await confirm(admin, password);
        await message.filter({ hasText: /^Saved/ }).waitFor();
        await ada.reload();
        await signIn(ada, 'Ada', 'ada passphrase');
        await ada.locator('#loginFeedback').filter({ hasText: /phone/ }).waitFor();
        await shot(ada, 'waiting');
        await ada.locator('#workspace').waitFor();
        await group(ada, 'radius');
        await ada.locator('#radius').getByText('Use a local administrator account').waitFor();
        state.delay = 0;
        assert.equal(await ada.locator('#radiusForm').count(), 0);
        await ada.locator('.settings-accounts li').filter({ hasText: 'ada' }).getByText('RADIUS').waitFor();

        // The own RADIUS password confirms a change.
        const create = async value => {
            await ada.locator('[data-action=create]').click();
            await ada.locator('#accountName').fill('colleague');
            await ada.locator('#newAccountPassword').fill('a long new passphrase');
            await ada.locator('#accountSubmit').click();
            await confirm(ada, value);
        };
        await create('wrong');
        await ada.locator('#confirmPasswordError').getByText(/incorrect or your role changed/).waitFor();
        assert.equal(readFileSync(file('accounts.json'), 'utf8').includes('colleague'), false);
        const reloaded = ada.waitForEvent('load');
        await confirm(ada, 'ada passphrase');
        await reloaded;
        await ada.locator('.settings-accounts').getByText('colleague').waitFor();
        await ada.locator('.sign-in-list').getByText('RADIUS').first().waitFor();
        assert.equal(state.names.includes('admin'), false); // A local account is never sent.

        // Turning it off signs the RADIUS user out.
        await openForm(admin, 'radius');
        await form.locator('[name=enabled]').uncheck();
        await admin.locator('#radiusSave').click();
        await confirm(admin, password);
        await message.filter({ hasText: /RADIUS is off/ }).waitFor();
        await ada.reload();
        await ada.locator('#loginForm').waitFor();
        assert.equal(/passphrase|browser-shared/.test(readFileSync(file('audit.log'), 'utf8')), false);
        console.log('Playwright RADIUS sign-in passed.');
    } finally {
        await browser?.close();
        handle?.kill();
        server?.socket.close();
        await wait(300);
        rmSync(directory, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
