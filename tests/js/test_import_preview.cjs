const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../..');
const manager = fs.readFileSync(path.join(root, 'app/static/js/manager.js'), 'utf8');
function declaration(name) {
    const match = manager.match(new RegExp(`function ${name}\\([^)]*\\) \\{[\\s\\S]*?\\n\\}`));
    assert.ok(match, `Missing ${name}`);
    return match[0];
}
for (const locale of ['nl', 'en']) {
    const messages = JSON.parse(fs.readFileSync(path.join(root, 'app/i18n/catalogs', locale + '.json'), 'utf8'));
    const preview = { innerHTML: '' };
    const nodes = { importPreview: preview, 'locale-data': { textContent: JSON.stringify({ locale, messages }) } };
    const context = { window: {}, _importPreviewExpanded: false,
        document: { getElementById: id => nodes[id], createElement: () => ({ textContent: '', get innerHTML() {
            return String(this.textContent).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        } }) } };
    vm.createContext(context);
    vm.runInContext(fs.readFileSync(path.join(root, 'app/static/js/i18n.js'), 'utf8'), context);
    context.I18n = context.window.I18n;
    for (const name of ['escapeHtml', 'showImportPreview']) vm.runInContext(declaration(name), context);
    const none = { count: 0, sample: [] };
    const some = sample => ({ count: sample.length, sample });
    const show = data => { context.showImportPreview({ mode: 'append', comments: 0, skipped: 0, added: none, removed: none, ...data }); return preview.innerHTML; };
    const has = (html, en, nl) => assert.ok(html.includes(locale === 'en' ? en : nl), html);
    let html = show({ total: 3, comments: 1, skipped: 1, added: some(['new.example', '# Eigen tekst &#10; <img src=x>']) });
    has(html, 'Rules: 3', 'Regels: 3');
    has(html, ', comments: 1', ', opmerkingen: 1');
    has(html, ', not used: 1', ', niet gebruikt: 1');
    has(html, 'Add (new): 2', 'Toevoegen (nieuw): 2');
    assert.ok(html.includes('Eigen tekst &amp;#10; &lt;img src=x&gt;'));
    html = show({ mode: 'replace', total: 2, added: some(['a.example', 'b.example']), removed: some(['old.example']) });
    has(html, 'Add: 2, remove: 1', 'Toevoegen: 2, verwijderen: 1');
    assert.ok(html.includes('old.example'));
    html = show({ total: 10, added: some(Array.from({ length: 10 }, (_, index) => `host${index}.example`)) });
    has(html, 'Show all (2 more)', 'Toon alles (2 meer)');
}
console.log('Import preview localization, counts and escaping checks passed.');
