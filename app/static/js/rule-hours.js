'use strict';

// On which days and hours a filter rule works: the fields in both rule windows and the label in the list.
(() => {
    const here = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    // 1 January 2024 was a Monday.
    const name = (day, weekday = 'short') => new Date(Date.UTC(2024, 0, 1 + day)).toLocaleDateString(I18n.tag, { weekday, timeZone: 'UTC' });

    // Three or more days in a row become a range: Mon–Fri, Sun.
    function days(chosen) {
        if (chosen.length === 7) return I18n.t('Every day');
        const runs = [];
        for (const day of chosen) {
            if (runs.length && runs.at(-1).at(-1) === day - 1) runs.at(-1).push(day);
            else runs.push([day]);
        }
        return runs.map(run => run.length > 2 ? `${name(run[0])}–${name(run.at(-1))}` : run.map(day => name(day)).join(', ')).join(', ');
    }
    const text = hours => `${days(hours.days)} ${hours.start}–${hours.end}${hours.zone === here ? '' : ` (${hours.zone})`}`;

    function field(id, changed = () => {}) {
        const select = document.getElementById(id), area = document.getElementById(id + 'Fields'), help = document.getElementById(id + 'Help');
        const boxes = [...area.querySelectorAll('[type=checkbox]')], [start, end] = ['start', 'end'].map(key => area.querySelector(`[data-time=${key}]`));
        let zone = here;
        boxes.forEach((box, day) => {
            box.nextElementSibling.textContent = name(day);
            box.setAttribute('aria-label', name(day, 'long'));
        });

        function show() {
            area.hidden = select.value === 'always';
            help.textContent = [I18n.msg`Times in ${zone}.`, start.value && end.value && end.value <= start.value ? I18n.t('The rule ends on the next day.') : '',
                I18n.t('Outside these hours the rule does not work. Connections that are open stay open.')].filter(Boolean).join(' ');
            changed();
        }
        for (const input of [select, ...boxes, start, end]) input.addEventListener('input', show);
        return {
            load(hours) {
                select.value = hours ? 'hours' : 'always';
                zone = hours?.zone || here;
                boxes.forEach((box, day) => { box.checked = hours ? hours.days.includes(day) : day < 5; });
                start.value = hours?.start || '08:00';
                end.value = hours?.end || '17:00';
                show();
            },
            valid: () => select.value === 'always' || boxes.some(box => box.checked) && Boolean(start.value && end.value),
            request: () => ({ hours: select.value === 'always' ? null : { days: boxes.flatMap((box, day) => box.checked ? [day] : []), start: start.value, end: end.value, zone } })
        };
    }
    window.RuleHours = Object.freeze({ field, text });
})();
