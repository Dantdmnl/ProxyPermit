'use strict';

// Added and removed filter rules or settings, one per line. Shared by the change history, rule management and backups.
(() => {
    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };

    function difference(result) {
        const box = element('div', 'history-diff');
        if (result.reordered) box.append(element('p', 'history-meta', I18n.t('Only the order of the rules changed.')));
        else if (!result.removedCount && !result.addedCount) box.append(element('p', 'history-meta', I18n.t('No differences.')));
        const rows = element('ul');
        for (const [side, sign, label] of [['removed', '−', I18n.t('Removed')], ['added', '+', I18n.t('Added')]]) {
            for (const line of result[side]) {
                const row = element('li');
                const mark = element('span', 'history-sign', sign);
                mark.setAttribute('aria-hidden', 'true');
                row.dataset.side = side;
                row.append(mark, element('span', 'sr-only', label + ': '), element('code', '', line.kind === 'comment' ? '# ' + line.text : line.text));
                if (line.description) row.append(element('span', 'history-description', line.description));
                rows.append(row);
            }
            const hidden = result[side + 'Count'] - result[side].length;
            if (hidden > 0) rows.append(element('li', 'history-more', side === 'added' ? I18n.msg`${hidden} more added lines` : I18n.msg`${hidden} more removed lines`));
        }
        if (rows.childElementCount) box.append(rows);
        return box;
    }

    window.ruleDifference = difference;
})();
