const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../..');
function renderer(locale) {
    const messages = JSON.parse(fs.readFileSync(path.join(root, 'app/i18n/catalogs', locale + '.json'), 'utf8'));
    const context = { window: { RuleHours: { text: hours => 'hours ' + hours.start } }, document: { getElementById: () => ({ textContent: JSON.stringify({ locale, messages }) }) } };
    vm.createContext(context);
    for (const name of ['i18n.js', 'rules.js']) vm.runInContext(fs.readFileSync(path.join(root, 'app/static/js', name), 'utf8'), context);
    return context.window.RuleView;
}
for (const locale of ['nl', 'en']) {
    const { render, domainFromPattern } = renderer(locale);
    const html = render({ id: 1, type: 'regex', domain_hint: '*.example.com', display: '^example\\.com$', description: 'User <script>data</script>' });
    assert.ok(html.includes('class="rule-body"'));
    assert.ok(html.indexOf('class="entry-actions"') > html.indexOf('class="rule-body"'));
    assert.ok(html.includes('*.example.com'));
    assert.ok(html.includes('User &lt;script&gt;data&lt;/script&gt;'));
    assert.ok(html.includes('href="#i-edit"'));
    assert.ok(html.includes('href="#i-delete"'));
    assert.ok(html.includes(locale === 'en' ? '>Edit</span>' : '>Bewerk</span>'));
    assert.ok(html.includes(locale === 'en' ? 'Technical pattern' : 'Technisch patroon'));
    assert.ok(!html.includes('Oorspronkelijk:'));
    // The browser and the server must give the same rule the same name.
    const names = JSON.parse(fs.readFileSync(path.join(root, 'tests/fixtures/rule-names.json'), 'utf8'));
    for (const [pattern, name] of Object.entries(names)) assert.equal(domainFromPattern(pattern), name || '', pattern);
    const expression = render({ id: 2, type: 'regex', domain_hint: null, display: '^mirror[0-9]+\\.example\\.net$' });
    assert.ok(expression.includes('<span class="rule-title">^mirror[0-9]+\\.example\\.net$</span>'));
    assert.ok(html.includes('class="entry-type domain"'), 'A plain domain is not presented as regex');
    assert.ok(expression.includes('class="entry-type regex"'));
    assert.ok(!expression.includes('rule-warning'));
    assert.ok(render({ id: 3, type: 'regex', display: '||ads^', matches_everything: true }).includes('rule-warning'));
    const partial = render({ id: 7, type: 'regex', display: '^intern <b>portal$', used_part: '^intern<' });
    assert.ok(partial.includes('rule-warning') && partial.includes(locale === 'en' ? 'uses only ^intern&lt; of this rule' : 'gebruikt alleen ^intern&lt; van deze regel'));
    const off = render({ id: 4, type: 'regex', display: 'x', state: 'off', hours: { start: '08:00' } });
    assert.ok(off.includes('rule-card regex off') && off.includes(locale === 'en' ? '>Off</span>' : '>Uit</span>') && off.includes('switchRules([4], true)') && off.includes('hours 08:00'));
    assert.ok(render({ id: 5, type: 'regex', display: 'x', state: 'waiting' }).includes('switchRules([5], false)'));
    assert.ok(!render({ id: 6, type: 'comment', content: 'x' }).includes('switchRules'));
    assert.throws(() => render({ id: '1);alert(1)', type: 'regex' }), /Invalid rule ID/);
}
console.log('Rule layout, localization and escaping checks passed.');
