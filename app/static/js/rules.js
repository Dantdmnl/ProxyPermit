'use strict';
(() => {
    const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);
    // Mirrors domain_from_pattern on the server: a name only when the pattern means exactly that name.
    const generated = /^(?:(\^\(\.\+\\\.\)\??|\(\^\|\\\.\)|\^\(\[A-Za-z0-9-\]\+\\\.\)\*)|\^)((?:[A-Za-z0-9]|\\?-)+(?:\\\.(?:[A-Za-z0-9]|\\?-)+)+)(?:\(:\[0-9\]\+\)\?)?\$$/;
    function domainFromPattern(pattern) {
        const match = generated.exec(String(pattern ?? '').trim());
        if (!match) return '';
        const name = match[2].replaceAll('\\', '');
        if (/^[0-9.]+$/.test(name)) return !match[1] && /^(?:(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])(?:\.|$)){4}$/.test(name) ? name : '';
        return (match[1] ? '*.' : '') + name;
    }
    // A domain rule is stored as a pattern, but for its reader it is a domain.
    const kind = entry => entry.type === 'regex' && entry.domain_hint ? 'domain' : entry.type;
    function render(entry, readOnly = false) {
        if (!Number.isInteger(entry.id) || entry.id < 0) throw new TypeError('Invalid rule ID');
        const id = entry.id;
        const type = ['domain', 'regex', 'comment', 'empty'].includes(entry.type) ? kind(entry) : 'regex';
        const labels = { domain: 'Domein', regex: 'Regex', comment: 'Opmerking', empty: 'Leeg' };
        const t = window.I18n.t;
        const primary = type === 'comment' ? entry.content || entry.display : entry.domain_hint || entry.display || entry.content;
        const pattern = entry.domain_hint && entry.display && entry.domain_hint !== entry.display
            ? `<details class="rule-pattern"><summary>${escape(t('Technisch patroon'))}</summary><code>${escape(entry.display)}</code></details>` : '';
        const warning = entry.matches_everything
            ? `<p class="rule-warning">${escape(t('This pattern matches every destination. Edit or remove it.'))}</p>` : '';
        const part = entry.used_part && !entry.matches_everything
            ? `<p class="rule-warning">${escape(window.I18n.msg`Tinyproxy uses only ${entry.used_part} of this rule, so it matches more than it shows. Edit or remove it.`)}</p>` : '';
        // The timer on the server removes an ended rule within a minute; one that stays longer is held by a draft or an error.
        const over = entry.expires && entry.expires * 1000 <= Date.now();
        const late = over && entry.expires * 1000 <= Date.now() - 180000;
        const until = entry.expires ? `<p class="rule-until${over ? ' over' : ''}">${escape(late ? t('This rule has ended, but it is still active.') : over ? t('This rule has ended and is about to be removed.') : window.I18n.msg`Until ${window.RuleExpiry.moment(entry.expires)}`)}</p>` : '';
        const idle = entry.state && entry.state !== 'on';
        const state = idle ? `<span class="entry-type idle">${escape(t(entry.state === 'off' ? 'Uit' : 'Outside its hours'))}</span>` : '';
        const hours = entry.hours ? `<p class="rule-until">${escape(window.RuleHours.text(entry.hours))}</p>` : '';
        // Every rule has the same buttons, so their names say which rule they are for.
        const named = text => escape(`${t(text)}: ${primary || t('Lege regel')}`);
        const power = entry.state ? `<button type="button" class="button button-secondary" ${readOnly ? 'aria-disabled="true"' : ''} aria-label="${named(entry.state === 'off' ? 'Switch on' : 'Switch off')}" onclick="switchRules([${id}], ${entry.state === 'off'})"><svg class="icon" aria-hidden="true"><use href="#i-power"/></svg><span>${escape(t(entry.state === 'off' ? 'Switch on' : 'Switch off'))}</span></button>` : '';
        const edit = type !== 'empty' ? `<button type="button" class="button button-secondary" ${readOnly ? 'aria-disabled="true"' : ''} aria-label="${named('Bewerk')}" onclick="editEntry(${id})"><svg class="icon" aria-hidden="true"><use href="#i-edit"/></svg><span>${escape(t('Bewerk'))}</span></button>` : '';
        return `<article class="entry-item rule-card ${type}${entry.state === 'off' ? ' off' : ''}" draggable="${!readOnly}" data-entry-id="${id}">
            <span class="entry-drag-handle" role="button" tabindex="0" ${readOnly ? 'aria-disabled="true"' : ''} aria-keyshortcuts="ArrowUp ArrowDown Home End"
                title="${escape(t('Drag to move, or use the arrow keys'))}" aria-label="${escape(window.I18n.msg`Move ${primary || t('Lege regel')}`)}">⠿</span>
            <div class="rule-body"><div class="rule-heading"><span class="entry-type ${type}">${escape(t(labels[type]))}</span>${state}<span class="rule-title">${escape(primary || t('Lege regel'))}</span></div>
            ${entry.description ? `<p class="rule-description">${escape(entry.description)}</p>` : ''}${hours}${until}${warning}${part}${pattern}</div>
            <div class="entry-actions">${power}${edit}<button type="button" class="button button-danger" ${readOnly ? 'aria-disabled="true"' : ''} aria-label="${named('Verwijder')}" onclick="deleteEntry(${id})"><svg class="icon" aria-hidden="true"><use href="#i-delete"/></svg><span>${escape(t('Verwijder'))}</span></button></div>
        </article>`;
    }
    window.RuleView = Object.freeze({ render, domainFromPattern, kind });
})();
