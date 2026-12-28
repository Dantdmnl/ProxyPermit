'use strict';

// How long a filter rule stays active: the fields in both rule windows and the label in the list.
(() => {
    const moment = seconds => new Date(seconds * 1000).toLocaleString(I18n.tag, { dateStyle: 'medium', timeStyle: 'short' });
    const local = date => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

    function field(id, changed = () => {}) {
        const select = document.getElementById(id), exact = document.getElementById(id + 'Moment'), help = document.getElementById(id + 'Help');
        const keep = select.querySelector('[value=keep]');

        function show() {
            const chosen = select.value === 'moment';
            if (chosen && exact.hidden) {
                exact.min = local(new Date(Date.now() + 120000));
                exact.max = local(new Date(Date.now() + 365 * 86400000));
                exact.value = exact.value || local(new Date(Date.now() + 86400000));
            }
            exact.hidden = !chosen;
            help.hidden = select.value === 'none';
            changed();
        }
        select.addEventListener('change', () => { show(); if (!exact.hidden) exact.focus(); });
        exact.addEventListener('input', changed);
        return {
            // An existing rule keeps its end time until someone chooses another one.
            load(expires) {
                keep.hidden = keep.disabled = !expires;
                keep.textContent = expires ? I18n.msg`Until ${moment(expires)}` : '';
                select.value = expires ? 'keep' : 'none';
                exact.value = '';
                show();
            },
            valid: () => select.value !== 'moment' || Boolean(exact.value) && exact.validity.valid,
            // The part of the request; the server counts a period from its own clock.
            request() {
                if (select.value === 'keep') return {};
                if (select.value === 'moment') return { expires_at: Math.floor(new Date(exact.value).getTime() / 1000) };
                return { expires_in: select.value === 'none' ? null : Number(select.value) };
            }
        };
    }
    window.RuleExpiry = Object.freeze({ field, moment });
})();
