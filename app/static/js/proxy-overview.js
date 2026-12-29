'use strict';
// The settings of the draft in plain words, with the way to change or remove each. The text of the draft stays the only source.
window.ProxyOverview = (() => {
    const { t } = I18n;
    const MARKER = '# ProxyPermit anti-lockout';
    const LABELS = {
        Port: 'Port of the proxy', Listen: 'Listens on', Bind: 'Address for outgoing connections', Timeout: 'Idle connections end after (seconds)', MaxClients: 'Clients at the same time',
        Allow: 'Client network with access', Deny: 'Client network without access', BasicAuth: 'Client that signs in to the proxy', ConnectPort: 'Port that clients may reach over HTTPS',
        Filter: 'Filter file', FilterDefaultDeny: 'Filter mode', FilterType: 'Pattern type', FilterURLs: 'Filter complete URLs', FilterCaseSensitive: 'Capital letters matter in rules',
        Upstream: 'Route through another proxy', LogLevel: 'What is recorded', Syslog: 'Logs to the system', LogFile: 'Log file', User: 'Account of the service', Group: 'Group of the service',
        AddHeader: 'Header that is added', Anonymous: 'Header that is passed on', DisableViaHeader: 'Hide the proxy from websites', ViaProxyName: 'Name of the proxy for websites'
    };
    // The order matters here: for clients the first match counts, for routes the last one.
    const ORDERED = { Allow: 'clients', Deny: 'clients', Upstream: 'routes' };

    function read(content, schema) {
        const known = new Map(schema.map(spec => [spec.name.toLowerCase(), spec])), rows = [];
        let fixed = false;
        content.split('\n').forEach((raw, index) => {
            if (raw === MARKER + ' BEGIN') fixed = true;
            else if (raw === MARKER + ' END') fixed = false;
            const [, name, value] = raw.match(/^\s*([A-Za-z]+)\s+(.*?)\s*$/) || [];
            if (!name) return;
            const spec = known.get(name.toLowerCase());
            rows.push({ index, raw, value, fixed, spec, name: spec?.name || name, section: spec?.section || 'System' });
        });
        return rows;
    }

    // Never show a password of a client or of an upstream proxy.
    function shown(row, levels) {
        const plain = row.value.replace(/"/g, '');
        if (row.name === 'BasicAuth') return (row.value.match(/^"([^"]*)"|^\S+/) || [''])[0].replace(/"/g, '');
        if (row.name === 'Upstream') {
            const [kind, ...rest] = row.value.replace(/\S*@/, '').split(/\s+/).map(part => part.replace(/"/g, ''));
            if (kind.toLowerCase() === 'none') return I18n.msg`${rest[0] || ''}: directly, without another proxy`;
            return rest.length > 1 ? I18n.msg`${rest[1]} through ${rest[0]}` : I18n.msg`Everything through ${rest[0] || ''}`;
        }
        if (row.name === 'FilterDefaultDeny') return t(/^(yes|on)$/i.test(plain) ? 'Allowlist' : 'Blocklist');
        if (row.name === 'LogLevel') return t(levels.find(([name]) => name.toLowerCase() === plain.toLowerCase())?.[1] || plain);
        return /^(yes|on)$/i.test(plain) ? t('Aan') : /^(no|off)$/i.test(plain) ? t('Uit') : plain;
    }

    function overview({ container, status, schema, content, levels, editable, change, choose }) {
        const opened = new Set(['Access']);
        let drawn = '';

        function button(text, label, action, disabled = false) {
            const element = document.createElement('button');
            element.type = 'button';
            element.className = 'secondary';
            element.textContent = t(text);
            element.setAttribute('aria-label', `${t(text)}: ${label}`);
            element.disabled = disabled;
            element.addEventListener('click', action);
            return element;
        }

        // Only change the line that is shown; the text can have been edited by hand in the meantime.
        function edit(row, action, message, focus) {
            const lines = content().split('\n');
            if (lines[row.index] !== row.raw) return;
            action(lines);
            change(lines.join('\n'));
            status.textContent = message(read(lines.join('\n'), schema()));
            const buttons = [...container.querySelectorAll(`details[data-section="${row.section}"] button:not(:disabled)`)];
            (container.querySelector(`[data-line="${focus}"] button:not(:disabled)`) || buttons.at(-1) || container.querySelector('summary'))?.focus();
        }

        function remove(row, text) {
            edit(row, lines => lines.splice(row.index, 1), rows => {
                const left = names => rows.some(item => names.includes(item.name));
                if (row.name === 'ConnectPort' && !left(['ConnectPort'])) return t('Without a port here, clients reach every port. Add the ports that they need, or 0 for none.');
                if (['Allow', 'Deny'].includes(row.name) && !left(['Allow', 'Deny'])) return t('Add a client network before you publish. Without one, anyone could use the proxy.');
                return I18n.msg`Removed from your draft: ${text}. Publish to apply it.`;
            }, row.index);
        }

        function item(row, rows) {
            const line = document.createElement('li'), about = document.createElement('div'), name = document.createElement('span'), value = document.createElement('code'), actions = document.createElement('div');
            const text = shown(row, levels), label = t(LABELS[row.name] || row.name);
            line.dataset.line = row.index;
            about.className = 'setting-about';
            actions.className = 'actions';
            name.textContent = label;
            name.title = row.name;
            value.textContent = text;
            about.append(name, value);
            if (row.fixed || !row.spec) {
                const note = document.createElement('small');
                note.textContent = t(row.fixed ? 'Fixed, so that management keeps access' : 'Managed by a system administrator');
                about.append(note);
            } else if (editable()) {
                const group = rows.filter(other => ORDERED[row.name] && ORDERED[other.name] === ORDERED[row.name] && !other.fixed);
                const place = group.indexOf(row);
                if (place > 0 && (row.name === 'Upstream' || new Set(group.map(other => other.name)).size > 1)) {
                    const before = group[place - 1];
                    actions.append(button('Move up', text, () => edit(row, lines => { [lines[before.index], lines[row.index]] = [lines[row.index], lines[before.index]]; },
                        () => I18n.msg`Moved up in your draft: ${text}. Publish to apply it.`, before.index)));
                }
                actions.append(row.spec.repeatable ? button('Remove', text, () => remove(row, text)) : button('Change', label, () => choose(row.spec, row.value.replace(/"/g, ''))));
            }
            line.append(about, actions);
            return line;
        }

        return () => {
            const key = [content(), editable(), schema().length].join('\u0000');
            if (key === drawn) return;
            drawn = key;
            const rows = read(content(), schema()), sections = new Map([['Access', []]]);
            for (const row of rows) sections.set(row.section, [...(sections.get(row.section) || []), row]);
            container.replaceChildren(...[...sections].filter(([, items]) => items.length).map(([section, items]) => {
                const details = document.createElement('details'), summary = document.createElement('summary'), count = document.createElement('span'), list = document.createElement('ul');
                details.dataset.section = section;
                details.open = opened.has(section);
                details.addEventListener('toggle', () => opened[details.open ? 'add' : 'delete'](section));
                count.className = 'badge';
                count.textContent = items.length;
                summary.append(t(section), ' ', count);
                list.className = 'setting-list';
                list.append(...items.map(row => item(row, rows)));
                details.append(summary, list);
                return details;
            }));
        };
    }
    return Object.freeze({ overview, read, shown });
})();
