// Subscribed filter lists from the browser to a small HTTPS server.
// Run like settings.cjs. PP_LISTS_SHOTS=folder also saves pictures.
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const https = require('node:https');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { showRelease } = require('./settings-page.cjs');

const root = path.resolve(__dirname, '../..');
const python = process.env.PP_TEST_PYTHON || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
// A certificate that only this test trusts.
const certificate = `
import datetime, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
key, name, now = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')]), datetime.datetime.now(datetime.timezone.utc)
made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
        .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]), False).add_extension(x509.BasicConstraints(True, None), True).sign(key, hashes.SHA256()))
open(sys.argv[1], 'wb').write(made.public_bytes(serialization.Encoding.PEM))
open(sys.argv[2], 'wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
`;

/** The picture in the documentation, with an example of every state. */
async function picture(context, base, locale) {
    const nl = locale === 'nl', checked = Date.UTC(2026, 11, 25, 2, 14) / 1000, page = await context.newPage();
    const source = (name, url, values) => ({ id: url, name, url, kind: 'block', hours: 24, enabled: true, subdomains: true, automatic: true, used: true, error: '', checked, previous: false, ...values });
    await page.route('**/api/filter-lists', route => route.fulfill({ json: {
        sources: [source(nl ? 'Advertenties' : 'Advertising', 'https://lists.example.com/ads.txt', { count: 11842, changed: checked - 86400, skipped: 37, previous: true }),
            source(nl ? 'Schadelijke websites' : 'Malicious websites', 'https://security.example.net/hosts.txt', { count: 2310, changed: checked - 5 * 86400, waiting: { reason: 'large' } })],
        exclusions: [{ name: 'newsletter.example.org', parents: null }, { name: 'shop.example.com', parents: null }], conflicts: [], limit: 20000, night: true, mode: 'blocklist',
        problem: null, locked: false, admin: true, revision: 'x', applied: { count: 14152, error: '' } } }));
    await showRelease(page);
    await page.setViewportSize({ width: 1360, height: 1040 });
    await page.goto(`${base}/lists?lang=${locale}`);
    await page.locator('.list-items > li').nth(3).waitFor();
    await page.screenshot({ animations: 'disabled', fullPage: true, path: path.join(root, 'docs/assets', locale, 'filter-lists.png') });
    await page.close();
}

async function main() {
    const directory = mkdtempSync(path.join(os.tmpdir(), 'proxypermit-lists-'));
    const file = name => path.join(directory, name);
    let handle, browser, server;
    try {
        execFileSync(python, ['-c', certificate, file('cert.pem'), file('key.pem')]);
        const served = { '/ads.txt': Array.from({ length: 400 }, (_, index) => `0.0.0.0 ads${index}.example`).join('\n') + '\n0.0.0.0 wide.example\nnot a domain\n' };
        server = https.createServer({ cert: readFileSync(file('cert.pem')), key: readFileSync(file('key.pem')) }, (request, response) => {
            response.writeHead(served[request.url] ? 200 : 404).end(served[request.url]);
        });
        await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
        const list = `https://localhost:${server.address().port}`;
        const port = await new Promise(resolve => { const probe = net.createServer().listen(0, '127.0.0.1', () => { const { port: free } = probe.address(); probe.close(() => resolve(free)); }); });
        const base = `http://127.0.0.1:${port}`, own = '# Office\n^own\\.example(:[0-9]+)?$  # Own rule\n';
        writeFileSync(file('filter.txt'), own);
        writeFileSync(file('tinyproxy.conf'), `Port 3128\nAllow 127.0.0.1\nFilter "${file('filter.txt').replaceAll('\\', '/')}"\nFilterType ere\nFilterDefaultDeny No\n`);
        handle = spawn(python, ['-m', 'flask', '--app', 'wsgi:app', 'run', '--port', String(port)], {
            cwd: root, stdio: 'ignore', env: { ...process.env, FLASK_SECRET_KEY: 'playwright-isolated-fixture', ENABLE_AUTH: 'false', SSL_CERT_FILE: file('cert.pem'),
                UPDATE_CHECK: 'false', UPDATE_CHECK_CACHE: file('update-check.json'), ENABLE_RADIUS: 'false',
                SESSION_COOKIE_SECURE: 'false', MANAGER_SCHEME: 'http', DEPLOYMENT_MODE: 'standalone', DEMO_MODE: 'true', WHITELIST_PATH: file('filter.txt'),
                TINYPROXY_CONFIG_PATH: file('tinyproxy.conf'), SESSION_STATE_FILE: file('session.json'), NONCE_STORE_FILE: file('nonces.json'),
                AUDIT_LOG_PATH: file('audit.log'), PROXYPERMIT_ACCESS_SAFETY_FILE: file('access-safety.json'), WHITELIST_ENTRY_LOG_PATH: file('entries.json') } });
        for (let attempt = 0; ; attempt += 1) {
            try { if ((await fetch(base)).ok) break; } catch { /* Wait for the fixture. */ }
            if (attempt === 299) throw new Error('Fixture did not start');
            await wait(100);
        }
        browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
        const context = await browser.newContext({ viewport: { width: 1440, height: 900 } }), page = await context.newPage(), errors = [];
        page.on('pageerror', error => errors.push(error.message));
        page.setDefaultTimeout(15000);
        const shot = async name => { if (process.env.PP_LISTS_SHOTS) await wait(300).then(() => page.screenshot({ path: `${process.env.PP_LISTS_SHOTS}/${name}.png`, fullPage: true })); };
        const rules = () => readFileSync(file('filter.txt'), 'utf8');
        const message = page.locator('#listsMessage'), form = page.locator('#listForm'), review = page.locator('#reviewDialog');
        const row = name => page.locator('.list-items > li').filter({ hasText: name });

        // From the menu to an empty page.
        await page.goto(base + '/?lang=en');
        await page.locator('.shell-nav a[href="/lists"]').click();
        await page.locator('#listsEmpty').waitFor();
        assert.equal(await page.locator('.shell-nav [aria-current=page]').getAttribute('href'), '/lists');
        await shot('empty');

        // The dialog explains what is wrong and keeps the input. The proxy uses a blocklist, so that is the default.
        await page.locator('#listAdd').focus();
        await page.keyboard.press('Enter');
        assert.equal(await form.locator('[name=name]').evaluate(field => field === document.activeElement), true);
        assert.equal(await form.locator('[name=kind][value=block]').isChecked(), true);
        assert.equal(await form.locator('[name=automatic]').isChecked(), true);
        await form.locator('[name=kind][value=allow]').check();
        assert.equal(await form.locator('[name=automatic]').isChecked(), false);
        assert.equal(await page.locator('#listAllowWarning').isVisible(), true);
        await form.locator('[name=kind][value=block]').check();
        await form.locator('[name=name]').fill('Advertising');
        await form.locator('[name=url]').fill('http://localhost/ads.txt');
        await page.keyboard.press('Enter');
        await page.locator('#listError').filter({ hasText: /https/ }).waitFor();
        await shot('add');
        await form.locator('[name=url]').fill(list + '/ads.txt');
        await page.locator('#listSave').click();

        // The review opens by itself; nothing is active before the decision.
        await review.waitFor();
        assert.match(await review.locator('#reviewReason').textContent(), /first version/);
        assert.equal(await review.locator('#reviewAddedTitle').textContent(), 'Added: 401');
        assert.equal(await review.locator('#reviewAdded li').last().textContent(), 'and 201 more');
        assert.equal(await review.locator('#reviewRemovedTitle').isVisible(), false);
        assert.equal(rules(), own);
        await shot('review');
        await page.keyboard.press('Escape');
        await review.waitFor({ state: 'hidden' });
        assert.equal(await row('Advertising').locator('.settings-badge').textContent(), 'Waits for you');
        await row('Advertising').getByRole('button', { name: 'Review: Advertising' }).click();
        await page.locator('#reviewAccept').click();
        await message.filter({ hasText: /is active/ }).waitFor();
        assert.equal(await page.locator('#listsActive').textContent(), '401 domains active');
        assert.match(await row('Advertising').locator('.list-facts').textContent(), /1 line skipped/);
        assert.ok(rules().startsWith(own) && rules().includes('ads399'));

        // A wider domain needs a choice; until then the least access applies.
        const exclude = async name => { await page.locator('#exclusionForm [name=name]').fill(name); await page.keyboard.press('Enter'); await row(name).waitFor(); };
        await exclude('ads1.example');
        await exclude('cdn.wide.example');
        const choice = row('cdn.wide.example').locator('select');
        assert.equal(await choice.inputValue(), '');
        await row('cdn.wide.example').getByText('For now, wide.example stays in the lists.').waitFor();
        await shot('conflict');
        await choice.selectOption('drop');
        await message.filter({ hasText: 'Saved.' }).waitFor();
        assert.equal(/wide|ads1\\/.test(rules()), false);
        assert.equal(await page.locator('#listsActive').textContent(), '399 domains active');

        // A source that fails, a large change and the way back.
        served['/ads.txt'] = '';
        await row('Advertising').getByRole('button', { name: /^Refresh now/ }).click();
        await page.locator('#listsMessage[data-state=error]').waitFor();
        assert.equal(await row('Advertising').locator('.settings-badge').textContent(), 'Refresh failed');
        assert.ok(rules().includes('ads399'));
        served['/ads.txt'] = 'only.example\n';
        await row('Advertising').getByRole('button', { name: /^Refresh now/ }).click();
        await row('Advertising').getByRole('button', { name: /^Review/ }).click();
        await review.locator('#reviewReason').filter({ hasText: /25 percent/ }).waitFor();
        await page.locator('#reviewAccept').click();
        await page.locator('#listsActive').filter({ hasText: '1 domain active' }).waitFor();
        page.once('dialog', dialog => dialog.accept());
        await row('Advertising').getByRole('button', { name: /^Return to previous/ }).click();
        await page.locator('#listsActive').filter({ hasText: '399 domains active' }).waitFor();

        // The other pages say where a decision comes from.
        await page.goto(base + '/proxy?lang=en');
        await page.locator('#filter-load').click();
        await page.locator('#filter-subscribed').waitFor();
        assert.equal(await page.locator('#filter').inputValue(), own);
        await page.goto(base + '/?lang=en');
        await page.locator('.rule-card').first().waitFor();
        assert.equal(await page.locator('.rule-card', { hasText: 'ads' }).count(), 0);
        await page.locator('#openRuleCheck').click();
        await page.locator('#ruleCheckAddress').fill('www.ads5.example');
        await page.keyboard.press('Enter');
        await page.locator('#ruleCheckReason').filter({ hasText: 'This domain is in the filter lists: Advertising.' }).waitFor();
        assert.equal(await page.locator('#ruleCheckOutcome').getAttribute('data-state'), 'blocked');

        // Both languages and themes, on a phone, a tablet and a desktop.
        for (const locale of ['en', 'nl']) {
            await page.goto(`${base}/lists?lang=${locale}`);
            await row('Advertising').waitFor();
            await page.locator('.list-limit').evaluate(element => { element.open = true; });
            for (const theme of ['light', 'dark']) for (const width of [320, 768, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
                assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `Lists at ${width} in ${locale}`);
                await shot(`page-${locale}-${theme}-${width}`);
            }
            await page.setViewportSize({ width: 1440, height: 900 });
            if (process.env.PP_DOC_SCREENSHOTS) await picture(context, base, locale);
        }
        page.once('dialog', dialog => dialog.accept());
        await row('Advertising').getByRole('button', { name: /^Verwijderen/ }).click();
        await page.locator('#listsEmpty').waitFor();
        assert.equal(rules(), own);
        assert.deepEqual(errors, []);
        console.log('Filter list checks passed.');
    } finally {
        if (browser) await browser.close();
        if (server) { server.closeAllConnections(); server.close(); }
        if (handle && handle.exitCode === null) {
            const stopped = new Promise(resolve => handle.once('exit', resolve));
            handle.kill();
            await stopped;
        }
        rmSync(directory, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
