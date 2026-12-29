// Company sign-in from the browser to a stand-in identity provider over real TLS.
// Run like settings.cjs. PP_COMPANY_SHOTS=folder also saves pictures.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { spawn, execFileSync } = require('node:child_process');
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const https = require('node:https');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { group, openForm, confirm } = require('./settings-page.cjs');

const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const password = 'company browser passphrase';
const client = { id: 'console-client', secret: 'client-secret-value' };
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

const CERTIFICATE = `
import datetime, ipaddress, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as s
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
key, now = ec.generate_private_key(ec.SECP256R1()), datetime.datetime.now(datetime.timezone.utc)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'identity provider test')])
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1)).not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False).sign(key, hashes.SHA256()))
open(sys.argv[1], 'wb').write(cert.public_bytes(s.Encoding.PEM))
open(sys.argv[2], 'wb').write(key.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()))
`;

async function provider(certificate, key) {
    const pair = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
    const codes = new Map();
    const state = { person: 'ada', roles: ['PP.Admin'], prompts: [] };
    const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
    const server = https.createServer({ cert: readFileSync(certificate), key: readFileSync(key) }, (request, response) => {
        const url = new URL(request.url, state.issuer);
        const json = (value, status = 200) => { response.writeHead(status, { 'Content-Type': 'application/json' }); response.end(JSON.stringify(value)); };
        if (url.pathname.endsWith('/.well-known/openid-configuration')) {
            return json({ issuer: state.issuer, authorization_endpoint: state.issuer + '/authorize', token_endpoint: state.issuer + '/token', jwks_uri: state.issuer + '/keys' });
        }
        if (url.pathname.endsWith('/keys')) return json({ keys: [{ ...pair.publicKey.export({ format: 'jwk' }), kid: 'k1', use: 'sig' }] });
        if (url.pathname.endsWith('/authorize')) {
            // A small page, so that the test signs in like a person does.
            state.prompts.push(url.searchParams.get('prompt'));
            const code = crypto.randomUUID();
            codes.set(code, Object.fromEntries(url.searchParams));
            const back = new URL(url.searchParams.get('redirect_uri'));
            back.searchParams.set('code', code);
            back.searchParams.set('state', url.searchParams.get('state'));
            response.writeHead(200, { 'Content-Type': 'text/html' });
            return response.end(`<!doctype html><title>Example login</title><a id="continue" href="${back.href.replaceAll('&', '&amp;')}">Continue as ${state.person}</a>`);
        }
        let body = '';
        request.on('data', part => { body += part; });
        request.on('end', () => {
            const form = new URLSearchParams(body), grant = codes.get(form.get('code'));
            codes.delete(form.get('code'));
            const secret = 'Basic ' + Buffer.from(`${client.id}:${client.secret}`).toString('base64');
            const challenge = crypto.createHash('sha256').update(form.get('code_verifier') || '').digest('base64url');
            if (!grant || request.headers.authorization !== secret || challenge !== grant.code_challenge || form.get('redirect_uri') !== grant.redirect_uri) {
                return json({ error: 'invalid_grant' }, 400);
            }
            const now = Math.floor(Date.now() / 1000);
            const unsigned = encode({ alg: 'RS256', kid: 'k1' }) + '.' + encode({ iss: state.issuer, aud: client.id, sub: 'id-' + state.person,
                iat: now, exp: now + 300, auth_time: now, nonce: grant.nonce, preferred_username: state.person + '@example.com', roles: state.roles });
            return json({ id_token: unsigned + '.' + crypto.sign('sha256', Buffer.from(unsigned), pair.privateKey).toString('base64url') });
        });
        return undefined;
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    state.issuer = `https://127.0.0.1:${server.address().port}/tenant`;
    return { server, state };
}

async function main() {
    const folder = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-company-'));
    const file = name => path.join(folder, name);
    let handle, browser, login;
    try {
        execFileSync(python, ['-c', CERTIFICATE, file('idp.pem'), file('idp.key')]);
        login = await provider(file('idp.pem'), file('idp.key'));
        const { state } = login;
        const listener = net.createServer();
        await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
        const { port } = listener.address();
        await new Promise(resolve => listener.close(resolve));
        const base = `http://127.0.0.1:${port}`;
        const hash = execFileSync(python, ['-c', 'import sys; from werkzeug.security import generate_password_hash; print(generate_password_hash(sys.stdin.read()))'],
            { input: password, encoding: 'utf8' }).trim();
        writeFileSync(file('accounts.json'), JSON.stringify({ admin: { password_hash: hash, revision: 'browser-v1' } }));
        writeFileSync(file('filter.txt'), '# browser fixture\n');
        writeFileSync(file('tinyproxy.conf'), `Port 3128\nAllow 127.0.0.1\nFilter "${file('filter.txt').replaceAll('\\', '/')}"\nFilterType ere\n`);
        handle = spawn(python, ['-m', 'flask', '--app', 'wsgi:app', 'run', '--port', String(port)], {
            cwd: root, stdio: 'ignore', env: { ...process.env, SSL_CERT_FILE: file('idp.pem'), FLASK_SECRET_KEY: 'playwright-isolated-fixture', ENABLE_AUTH: 'true',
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
        const visit = async () => (await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1440, height: 900 } })).newPage();
        const shot = async (target, name) => { if (process.env.PP_COMPANY_SHOTS) await target.screenshot({ path: `${process.env.PP_COMPANY_SHOTS}/${name}.png` }); };
        const sizes = async (page, target, name) => {
            for (const theme of ['light', 'dark']) for (const width of [320, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${name} at ${width}`);
                await shot(page.locator(target), `${name}-${theme}-${width}`);
            }
            await page.setViewportSize({ width: 1440, height: 900 });
        };

        // A local administrator turns it on.
        const admin = await visit();
        await admin.goto(base + '/settings?lang=en');
        assert.equal(await admin.locator('#companyLogin').count(), 0);
        await admin.locator('#loginUsername').fill('admin');
        await admin.locator('#loginPassword').fill(password);
        await admin.locator('#loginButton').click();
        const form = admin.locator('#companyForm'), message = admin.locator('#companyMessage');
        await admin.locator('#workspace').waitFor();
        await group(admin, 'company');
        await openForm(admin, 'company');
        const fill = async values => { for (const [name, value] of Object.entries(values)) await form.locator(`[name=${name}]`).fill(value); };
        const save = async pattern => {
            await admin.locator('#companySave').click();
            await confirm(admin, password);
            await message.filter({ hasText: pattern }).waitFor();
        };
        assert.equal(await form.locator('[name=enabled]').isChecked(), true);
        assert.equal(await form.locator('[name=redirect]').inputValue(), base + '/auth/company/callback');
        await fill({ issuer: state.issuer + '/wrong', clientId: client.id, clientSecret: client.secret, label: 'Example', admin: 'PP.Admin', monitor: 'PP.Monitor' });
        await save(/another issuer address/);
        await fill({ issuer: state.issuer });
        await save(/^Saved\. Test it/);
        assert.equal(await form.isVisible(), false);
        assert.equal(await admin.locator('#companyBadge').textContent(), 'On');
        await openForm(admin, 'company');
        assert.equal(await form.locator('[name=clientSecret]').getAttribute('placeholder'), 'Saved');
        assert.equal((await admin.content()).includes(client.secret), false);
        await sizes(admin, '#company', 'settings');

        for (const [locale, words] of [['en', { button: 'Sign in with Example', refused: /has no access/, confirmed: 'Confirmed with your company account.' }],
            ['nl', { button: 'Aanmelden met Example', refused: /geen toegang/, confirmed: 'Bevestigd met je bedrijfsaccount.' }]]) {
            const page = await visit();
            await page.goto(`${base}/settings?lang=${locale}`);
            const button = page.getByRole('link', { name: words.button });
            await button.waitFor();
            await sizes(page, '.signin-card', 'signin-' + locale);
            // Without a role the sign-in page explains why; reachable with the keyboard.
            state.roles = [];
            await button.focus();
            await page.keyboard.press('Enter');
            await page.locator('#continue').click();
            await page.locator('#loginFeedback').filter({ hasText: words.refused }).waitFor();
            state.roles = ['PP.Admin'];
            await page.locator('#companyLogin').click();
            await page.locator('#continue').click();
            await page.locator('#steps-title').waitFor();
            assert.equal(new URL(page.url()).pathname + new URL(page.url()).search, '/settings');
            assert.equal(await page.locator('[data-action=password], [data-action^=totp]').count(), 0);
            await group(page, 'account');
            await sizes(page, '.settings-panel:has(#profile-title)', 'account-' + locale);
            await group(page, 'users');

            // A sensitive change opens the provider in a small window and then continues by itself.
            const name = 'colleague-' + locale;
            await page.locator('[data-action=create]').click();
            await page.locator('#accountName').fill(name);
            await page.locator('#newAccountPassword').fill('a long new passphrase');
            await page.locator('#accountSubmit').click();
            const asked = page.locator('#confirmPassword');
            await asked.waitFor();
            assert.equal(await asked.locator('[name=password]').isVisible(), false);
            await shot(asked, 'confirm-' + locale);
            const window = async (action, person) => {
                state.person = person;
                const [popup] = await Promise.all([page.waitForEvent('popup'), action()]);
                const closed = person === 'ada' ? popup.waitForEvent('close') : null;
                await popup.locator('#continue').click();
                if (closed) await closed;
                else await popup.locator('[data-result=failed]').waitFor();
                return popup;
            };
            const refused = await window(() => asked.locator('[type=submit]').click(), 'eve');
            await page.locator('#confirmPassword .company-confirm-note[data-state=error]').waitFor();
            await refused.close(); // Only after its message arrived.
            assert.equal(readFileSync(file('accounts.json'), 'utf8').includes(name), false);
            const reloaded = page.waitForEvent('load');
            await window(() => asked.locator('[type=submit]').click(), 'ada');
            await reloaded;
            await page.locator('.settings-accounts').getByText(name).waitFor();
            assert.equal(state.prompts.at(-1), 'login');
            await page.context().close();
        }

        // Turning it off ends the company sessions and removes the button.
        await admin.reload();
        await openForm(admin, 'company');
        await form.locator('[name=enabled]:checked').uncheck();
        await save(/Company sign-in is off/);
        assert.equal(readFileSync(file('accounts.json'), 'utf8').includes('@example.com'), false);
        console.log('Playwright company sign-in passed.');
    } finally {
        await browser?.close();
        handle?.kill();
        login?.server.close();
        if (handle) await new Promise(resolve => { if (handle.exitCode !== null || handle.signalCode) resolve(); else handle.once('exit', resolve); });
        rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
